"""Find the owner's own XMage installation and let Commander Lab's client reuse its card images.

Nothing here writes to the owner's installation, image collection or preferences:

- Discovery reads the XMage client's Java preferences (Windows registry, read-only), desktop and
  Start-menu shortcuts whose name mentions XMage, and the install's `installed.properties`.
  It never searches the disk.
- Commander Lab's own client (the mage-bench build, which must match the lab's server version) gets:
  * a private, writable image folder (`data/xmage-client/images`, gitignored) for downloads, mana
    symbols, temp files and XMage's start-up clean-up, seeded with copies of the owner's small
    `symbols` and `default` folders;
  * the owner's image folder as a read-only fallback for card and token images (engine patch
    0002 adds `-Dxmage.images.readOnlyFallbackDir`; only image reads consult it);
  * private in-memory preferences seeded from a snapshot of the owner's client settings
    (`commanderlab.SeededPreferencesFactory`), so the registry is never written.

Why not connect the owner's client directly: XMage's server refuses any client whose version is not
exactly its own (`MageServerImpl.connectUser`, "Wrong client version"), and the lab's server is the
pinned mage-bench fork (1.4.61 V1) while the owner's install is a newer release.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .engine import REPO_ROOT

PREFS_NODE = r"Software\JavaSoft\Prefs\mage\client"
PRIVATE_CLIENT_DIR = REPO_ROOT / "data" / "xmage-client"
SECRET_HINTS = ("password", "cookie", "token")
LAB_SERVER_VERSION = "1.4.61"


def decode_java_pref(s: str) -> str:
    """Undo java.util.prefs.WindowsPreferences name/value encoding.

    Java writes '/' before each upper-case letter, '//' for '\\', '\\' for '/', and '/!xxxx' for
    other characters outside printable ASCII.
    """
    out: list[str] = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == "/" and i + 1 < len(s):
            nxt = s[i + 1]
            if nxt == "/":
                out.append("\\")
                i += 2
                continue
            if nxt == "!" and i + 5 < len(s) + 1:
                try:
                    out.append(chr(int(s[i + 2:i + 6], 16)))
                    i += 6
                    continue
                except ValueError:
                    pass
            out.append(nxt)
            i += 2
            continue
        if c == "\\":
            out.append("/")
            i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def read_registry_prefs(node: str = PREFS_NODE) -> dict[str, str]:
    """The XMage client's own preference values (top-level node only), decoded. Read-only."""
    if os.name != "nt":
        return {}
    import winreg

    prefs: dict[str, str] = {}
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, node, 0, winreg.KEY_READ)
    except OSError:
        return prefs
    with key:
        i = 0
        while True:
            try:
                name, value, _ = winreg.EnumValue(key, i)
            except OSError:
                break
            i += 1
            prefs[decode_java_pref(name)] = decode_java_pref(str(value))
    return prefs


def _shortcut_targets() -> list[Path]:
    """Targets of .lnk files named like XMage on the desktop and in the Start menu (no disk search)."""
    if os.name != "nt":
        return []
    import subprocess

    roots = [Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu",
             Path(os.environ.get("PROGRAMDATA", "")) / "Microsoft/Windows/Start Menu",
             Path.home() / "Desktop", Path(os.environ.get("PUBLIC", "")) / "Desktop",
             Path.home() / "OneDrive" / "Desktop"]
    links = [p for r in roots if r.is_dir() for p in r.rglob("*.lnk") if re.search(r"x?mage", p.name, re.I)]
    out: list[Path] = []
    for link in links:
        quoted = str(link).replace("'", "''")
        ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{quoted}'); "
              "Write-Output $s.TargetPath; Write-Output $s.WorkingDirectory")
        try:
            res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True,
                                 text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            continue
        for line in res.stdout.splitlines():
            if line.strip():
                out.append(Path(line.strip()))
    return out


def _install_root_from(path: Path) -> Path | None:
    """Walk up from a shortcut target to the folder holding xmage/mage-client (or mage-client)."""
    p = path if path.is_dir() else path.parent
    for cand in [p, *p.parents][:4]:
        if (cand / "xmage" / "mage-client").is_dir() or (cand / "mage-client").is_dir():
            return cand
    return None


def _read_properties(path: Path) -> dict[str, str]:
    props: dict[str, str] = {}
    if not path.is_file():
        return props
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "!")) or "=" not in line:
            continue
        k, v = line.split("=", 1)
        props[k.strip()] = v.strip().replace("\\:", ":").replace("\\=", "=")
    return props


@dataclass
class XMageInstall:
    root: Path
    client_dir: Path
    found_by: str
    version: str | None = None            # installed.properties xmage.version
    client_jar_version: str | None = None  # from lib/mage-client-<v>.jar
    bundled_java: str | None = None
    client_javaopts: str | None = None
    images_dir: Path | None = None
    images_use_default: bool = True
    images_saved_as_zip: bool = False
    image_set_folders: int = 0
    deck_folder: Path | None = None
    prefs_count: int = 0
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return {k: (str(v) if isinstance(v, Path) else v) for k, v in d.items()}

    @property
    def compatible_with_lab_server(self) -> bool:
        return (self.client_jar_version or "") == LAB_SERVER_VERSION


def discover(explicit: str | None = None) -> XMageInstall | None:
    """Locate the owner's XMage install. Order: explicit path, COMMANDER_LAB_XMAGE_HOME, shortcuts."""
    prefs = read_registry_prefs()
    candidates: list[tuple[Path, str]] = []
    if explicit:
        candidates.append((Path(explicit), "argument"))
    if os.environ.get("COMMANDER_LAB_XMAGE_HOME"):
        candidates.append((Path(os.environ["COMMANDER_LAB_XMAGE_HOME"]), "COMMANDER_LAB_XMAGE_HOME"))
    if prefs.get("cardImagesUseDefault", "true") != "true" and prefs.get("cardImagesPath"):
        candidates.append((Path(prefs["cardImagesPath"]), "client preferences (cardImagesPath)"))
    candidates += [(t, "shortcut") for t in _shortcut_targets()]
    root = found_by = None
    for cand, how in candidates:
        r = _install_root_from(cand)
        if r is not None:
            root, found_by = r, how
            break
    if root is None:
        return None
    client = root / "xmage" / "mage-client" if (root / "xmage" / "mage-client").is_dir() else root / "mage-client"
    inst = XMageInstall(root=root, client_dir=client, found_by=found_by or "?")
    props = _read_properties(root / "installed.properties")
    inst.version = props.get("xmage.version")
    inst.bundled_java = props.get("java.version")
    inst.client_javaopts = props.get("xmage.client.javaopts")
    jars = sorted((client / "lib").glob("mage-client-*.jar")) if (client / "lib").is_dir() else []
    if jars:
        m = re.search(r"mage-client-([\d.]+)\.jar", jars[-1].name)
        inst.client_jar_version = m.group(1) if m else None
    inst.prefs_count = len(prefs)
    inst.images_use_default = prefs.get("cardImagesUseDefault", "true") == "true"
    inst.images_saved_as_zip = prefs.get("cardImagesSaveToZip", "false") == "true"
    if inst.images_use_default or not prefs.get("cardImagesPath"):
        inst.images_dir = client / "plugins" / "images"
    else:
        inst.images_dir = Path(prefs["cardImagesPath"])
    if inst.images_dir and inst.images_dir.is_dir():
        inst.image_set_folders = sum(1 for p in inst.images_dir.iterdir() if p.is_dir())
    else:
        inst.notes.append(f"image folder {inst.images_dir} not found")
    last_deck = prefs.get("lastDeckFolder") or prefs.get("newTableDeckFile")
    if last_deck:
        p = Path(last_deck)
        inst.deck_folder = p if p.is_dir() else p.parent
    if inst.images_saved_as_zip:
        inst.notes.append("images are stored as zip archives; the read-only fallback only reads plain folders")
    return inst


def find_card_image(images_dir: Path, card_name: str) -> Path | None:
    """First `<set>/<name>.full.jpg` (any art number) in the image folder, for diagnostics only."""
    stem = (card_name.replace("//", "-").replace("\\", "").replace("/", "").replace(":", "").replace("*", "")
            .replace("?", "").replace('"', "").replace("<", "").replace(">", "").replace("|", ""))
    for set_dir in images_dir.iterdir():
        if not set_dir.is_dir():
            continue
        exact = set_dir / f"{stem}.full.jpg"
        if exact.is_file():
            return exact
    for set_dir in images_dir.iterdir():
        if set_dir.is_dir():
            hits = list(set_dir.glob(f"{stem}.*full.jpg")) + list(set_dir.glob(f"{stem} *.full.jpg"))
            if hits:
                return hits[0]
    return None


_DCK_LINE = re.compile(r"^(?:SB:\s*)?(\d+)\s+\[([^:\]]+):([^\]]+)\]\s+(.+)$")


def image_coverage(images_dir: Path, dck: Path) -> tuple[int, int, list[str]]:
    """(cards with an image at the exact printing the engine uses, cards, missing names) for a .dck file.

    XMage looks for `<SET>/<name>.full.jpg`, or `<SET>/<name>.<collector number>.full.jpg` for cards
    printed with several arts (CardImageUtils.buildImagePathToCardOrToken). Read-only.
    """
    found = total = 0
    missing: list[str] = []
    for line in dck.read_text(encoding="utf-8", errors="replace").splitlines():
        m = _DCK_LINE.match(line.strip())
        if not m:
            continue
        _qty, set_code, number, name = m.groups()
        total += 1
        set_dir = images_dir / ("COX" if set_code.upper() == "CON" else set_code)
        stem = _file_stem(name.strip())
        if (set_dir / f"{stem}.full.jpg").is_file() or (set_dir / f"{stem}.{number}.full.jpg").is_file():
            found += 1
        else:
            missing.append(f"{name.strip()} [{set_code}:{number}]")
    return found, total, missing


def _file_stem(card_name: str) -> str:
    return (card_name.replace("//", "-").replace("\\", "").replace("/", "").replace(":", "").replace("*", "")
            .replace("?", "").replace('"', "").replace("<", "").replace(">", "").replace("|", ""))


def snapshot_tree(path: Path, max_entries: int = 2_000_000) -> dict[str, tuple[int, int]]:
    """{relative path: (size, mtime_ns)} of every file under path, to prove it was left unchanged."""
    out: dict[str, tuple[int, int]] = {}
    for dirpath, _dirs, files in os.walk(path):
        for f in files:
            full = os.path.join(dirpath, f)
            try:
                st = os.stat(full)
            except OSError:
                continue
            out[os.path.relpath(full, path)] = (st.st_size, st.st_mtime_ns)
            if len(out) >= max_entries:
                return out
    return out


def prepare_client_profile(inst: XMageInstall | None, out_dir: Path, server_port: int, user: str,
                           private_dir: Path = PRIVATE_CLIENT_DIR, deck_folder: Path | None = None) -> dict[str, Any]:
    """Private images folder + preference seed for Commander Lab's GUI client. Returns JVM properties.
    deck_folder: where its deck window opens (default: where the owner's own client left it)."""
    images = private_dir / "images"
    images.mkdir(parents=True, exist_ok=True)
    jvm: dict[str, str] = {}
    seed: dict[str, str] = {}
    if inst is not None:
        prefs = read_registry_prefs()
        for k, v in prefs.items():
            low = k.lower()
            if "\\" in k or any(h in low for h in SECRET_HINTS):
                continue  # per-server sessions and secrets stay out of the seed file
            seed[f"mage/client|{k}"] = v
        if inst.images_dir and inst.images_dir.is_dir() and not inst.images_saved_as_zip:
            # Small helper folders are copied (read from the owner's folder, written only to ours).
            for sub in ("symbols", "default"):
                src = inst.images_dir / sub
                if src.is_dir() and not (images / sub).exists():
                    shutil.copytree(src, images / sub)
            jvm["xmage.images.readOnlyFallbackDir"] = str(inst.images_dir)
    seed["mage/client|cardImagesUseDefault"] = "false"
    seed["mage/client|cardImagesPath"] = str(images)
    seed["mage/client|cardImagesSaveToZip"] = "false"
    seed["mage/client|serverAddress"] = "localhost"
    seed["mage/client|serverPort"] = str(server_port)
    if deck_folder is not None:
        seed["mage/client|lastDeckFolder"] = str(deck_folder)
    out_dir.mkdir(parents=True, exist_ok=True)
    seed_file = out_dir / "client-prefs.properties"
    lines = ["# Commander Lab GUI client preferences (private copy; the owner's registry is never written)"]
    for k in sorted(seed):
        lines.append(f"{_prop_escape(k)}={_prop_escape(seed[k], value=True)}")
    seed_file.write_text("\n".join(lines) + "\n", encoding="latin-1", errors="replace")
    jvm["java.util.prefs.PreferencesFactory"] = "commanderlab.SeededPreferencesFactory"
    jvm["commanderlab.prefs.seed"] = str(seed_file)
    return {"jvm_properties": jvm, "seed_file": str(seed_file), "private_images": str(images),
            "seeded_keys": len(seed)}


def _prop_escape(s: str, value: bool = False) -> str:
    out = []
    for i, c in enumerate(s):
        if c == "\\":
            out.append("\\\\")
        elif c in "=: " and (not value or (c == " " and i == 0)):
            out.append("\\" + c)
        elif c == "\n":
            out.append("\\n")
        elif ord(c) > 0xFF:
            out.append(f"\\u{ord(c):04x}")
        else:
            out.append(c)
    return "".join(out)


def report(inst: XMageInstall | None) -> str:
    if inst is None:
        return ("No XMage installation found (checked COMMANDER_LAB_XMAGE_HOME, the client's preferences and "
                "XMage shortcuts on the desktop and Start menu). Set COMMANDER_LAB_XMAGE_HOME to its folder.")
    lines = [f"XMage install: {inst.root} (found by {inst.found_by})",
             f"  client folder:     {inst.client_dir}",
             f"  version:           {inst.version} (client jar {inst.client_jar_version})",
             f"  bundled Java:      {inst.bundled_java}; client options: {inst.client_javaopts}",
             f"  card images:       {inst.images_dir} ({inst.image_set_folders} folders, "
             f"{'default location' if inst.images_use_default else 'custom location'}, "
             f"{'zip' if inst.images_saved_as_zip else 'plain files'})",
             f"  deck folder:       {inst.deck_folder}",
             f"  client prefs:      {inst.prefs_count} values in HKCU\\{PREFS_NODE}",
             f"  lab server:        mage-bench {LAB_SERVER_VERSION} V1 -> owner's client "
             + ("is compatible" if inst.compatible_with_lab_server else
                "is NOT compatible (XMage requires an exact version match); the lab client reuses the images instead")]
    lines += [f"  note: {n}" for n in inst.notes]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report(discover(sys.argv[1] if len(sys.argv) > 1 else None)))
