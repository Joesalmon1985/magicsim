"""Deck import, local checks and the XMage engine check for Commander decks.

Parsing is deliberately forgiving (MTGA/Moxfield/Archidekt style exports, plain
lists and XMage .dck files).  Local checks cover what can be decided from names
alone (size, commander count, singleton).  Colour identity, banlist, partner
rules and "does the engine implement this card" are decided by XMage itself via
engine_check(), which runs engine-tools' DeckCheck Java class.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOL_CLASSES = REPO_ROOT / "engine-tools" / "target" / "classes"
DEFAULT_ENGINE_ROOT = REPO_ROOT / "upstream" / "mage-bench"
DEFAULT_JAVA_HOME = r"C:\Program Files\Eclipse Adoptium\jdk-21.0.13.10002-hotspot"
PLACEHOLDER_PRINTING = "XXX:0"  # unknown set; XMage's importer falls back to name lookup

BASIC_LANDS = {"plains", "island", "swamp", "mountain", "forest", "wastes"} | {
    "snow-covered " + b for b in ("plains", "island", "swamp", "mountain", "forest", "wastes")
}
# Cards whose rules text lets a deck run any number (value None) or a stated maximum.
ANY_NUMBER = {
    "relentless rats": None,
    "rat colony": None,
    "persistent petitioners": None,
    "shadowborn apostle": None,
    "dragon's approach": None,
    "slime against humanity": None,
    "hare apparent": None,
    "templar knight": None,
    "cid, timeless artificer": None,
    "seven dwarves": 7,
    "nazgul": 9,
}

COMMANDER_HEADERS = {"commander", "commanders", "cmdr", "general"}
MAIN_HEADERS = {"deck", "main", "mainboard", "main deck", "maindeck", "library", "cards"}
IGNORED_HEADERS = {"sideboard", "side", "side board", "maybeboard", "maybe", "considering",
                   "companion", "tokens", "attractions", "stickers", "contraptions", "about"}
HEADER_RE = re.compile(r"^[\[\(]?\s*([A-Za-z ]+?)\s*[\]\)]?\s*:?\s*(?:\(\d+\))?\s*$")
QTY_RE = re.compile(r"^(\d+)\s*[xX]?\s+(.*)$")
TAG_RE = re.compile(r"\s*(\*CMDR\*|\^Commander\^|\[Commander(?:\{[^}]*\})?\]|\*[A-Za-z]{1,3}\*|\^[^^]*\^)\s*", re.I)
# Moxfield/Archidekt category tags after the card, e.g. "Sol Ring (SOC) 427 *F* #Ramp #Draw"
HASHTAG_RE = re.compile(r"(?:\s+#[A-Za-z][\w-]*)+\s*$")
BRACKET_PRINT_RE = re.compile(r"\s*\[([A-Za-z0-9_]{1,8})\s*:\s*([^\]\s]+)\]\s*")
PAREN_PRINT_RE = re.compile(r"\s+\(([A-Za-z0-9]{2,6})\)(?:\s+([\w★\-]+))?\s*$")


@dataclass
class Issue:
    severity: str  # "error" | "warning"
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.severity.upper()} [{self.code}] {self.message}"


@dataclass
class Deck:
    name: str = ""
    commanders: list[str] = field(default_factory=list)
    cards: list[tuple[int, str]] = field(default_factory=list)  # main deck, excluding commanders
    source_path: str | None = None
    parse_warnings: list[str] = field(default_factory=list)
    printings: dict[str, str] = field(default_factory=dict)  # name -> "SET:NUM" when the source gave one

    @property
    def main_count(self) -> int:
        return sum(q for q, _ in self.cards)

    @property
    def total_count(self) -> int:
        return self.main_count + len(self.commanders)


def _fold(name: str) -> str:
    s = unicodedata.normalize("NFKD", name)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.casefold().strip()


def _is_header(line: str) -> str | None:
    m = HEADER_RE.match(line)
    if not m:
        return None
    word = m.group(1).strip().lower()
    if word in COMMANDER_HEADERS or word in MAIN_HEADERS or word in IGNORED_HEADERS:
        return word
    return None


def parse_decklist(text: str, name: str | None = None, commanders: list[str] | None = None,
                   source_path: str | None = None) -> Deck:
    deck = Deck(name=name or "", source_path=source_path)
    section = "main"
    cmdrs: list[str] = []
    main: dict[str, int] = {}
    order: list[str] = []
    printings: dict[str, str] = {}

    for lineno, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#") or line.startswith("//"):
            body = line.lstrip("#/ ").strip()
            h = _is_header(body) if body else None
            if h:  # "// Commander" style section markers
                section = "commander" if h in COMMANDER_HEADERS else ("main" if h in MAIN_HEADERS else "ignore")
            continue
        up = line.upper()
        if up.startswith("NAME:") and not re.search(r"\[\w+:\w+\]", line):
            deck.name = deck.name or line[5:].strip()
            continue
        if up.startswith("AUTHOR:") or up.startswith("LAYOUT"):
            continue
        if re.match(r"^name\s+\S", line, re.I) and not main and not cmdrs:
            deck.name = deck.name or line[4:].strip()  # MTGA "Name Foo" header line
            continue
        h = _is_header(line)
        if h:
            section = "commander" if h in COMMANDER_HEADERS else ("main" if h in MAIN_HEADERS else "ignore")
            continue

        is_cmdr = False
        if up.startswith("SB:"):
            line = line[3:].strip()
            is_cmdr = True  # XMage keeps the commander in the sideboard slot
            line_section = "commander"
        else:
            line_section = section
        if TAG_RE.search(line) and re.search(r"\*CMDR\*|\^Commander\^|\[Commander", line, re.I):
            is_cmdr = True
        if line_section == "ignore" and not is_cmdr:
            continue
        if is_cmdr:
            line_section = "commander"

        line = HASHTAG_RE.sub("", line)
        qty = 1
        m = QTY_RE.match(line)
        if m:
            qty, line = int(m.group(1)), m.group(2).strip()
        printing = None
        bm = BRACKET_PRINT_RE.search(line)
        if bm:
            printing = f"{bm.group(1).upper()}:{bm.group(2)}"
            line = BRACKET_PRINT_RE.sub(" ", line, count=1)
        line = TAG_RE.sub(" ", line).strip()
        pm = PAREN_PRINT_RE.search(line)
        if pm and not bm:
            printing = f"{pm.group(1).upper()}:{pm.group(2) or ''}".rstrip(":")
            line = line[:pm.start()]
        card = re.sub(r"\s+", " ", line).strip()
        if not card:
            deck.parse_warnings.append(f"line {lineno}: could not read {raw.strip()!r}")
            continue
        if qty == 0:
            continue
        if printing and printing != PLACEHOLDER_PRINTING and printing not in ("XXX:0",):
            printings.setdefault(card, printing)
        if line_section == "commander":
            if card not in cmdrs:
                cmdrs.append(card)
            if qty > 1:
                deck.parse_warnings.append(f"line {lineno}: commander {card!r} has quantity {qty}; using 1")
        else:
            if card not in main:
                order.append(card)
            main[card] = main.get(card, 0) + qty

    if commanders:
        cmdrs = list(commanders)
        deck.parse_warnings.append("commanders overridden by caller")
    # a commander listed in the main section as well (Moxfield sometimes does this) is not counted twice
    for c in cmdrs:
        if c in main and main[c] == 1:
            del main[c]
            order.remove(c)
    deck.commanders = cmdrs
    deck.cards = [(main[n], n) for n in order]
    deck.printings = {n: p for n, p in printings.items() if n in main or n in cmdrs}
    if not cmdrs:
        deck.parse_warnings.append("no commander marked in the list")
    return deck


def parse_deck_file(path: str | os.PathLike, commanders: list[str] | None = None) -> Deck:
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    deck = parse_decklist(text, commanders=commanders, source_path=str(p))
    deck.name = deck.name or p.stem
    return deck


def local_checks(deck: Deck) -> list[Issue]:
    issues: list[Issue] = []
    for w in deck.parse_warnings:
        if w.startswith("no commander"):
            continue  # reported as an error below
        issues.append(Issue("warning", "parse", w))
    n = len(deck.commanders)
    if n == 0:
        issues.append(Issue("error", "no_commander", "no commander designated"))
    elif n > 2:
        issues.append(Issue("error", "too_many_commanders", f"{n} commanders; at most 2"))
    elif n == 2:
        issues.append(Issue("warning", "two_commanders",
                            "two commanders (partner/background/etc.); the engine decides if the pair is legal"))
    if deck.total_count != 100:
        issues.append(Issue("error", "size",
                            f"deck has {deck.total_count} cards including commanders (need 100)"))
    cmdr_folded = {_fold(c) for c in deck.commanders}
    for qty, name in deck.cards:
        f = _fold(name)
        if f in cmdr_folded:
            issues.append(Issue("error", "singleton", f"commander {name!r} is also in the main deck"))
            continue
        if f in BASIC_LANDS:
            continue
        if f in ANY_NUMBER:
            limit = ANY_NUMBER[f]
            if limit is not None and qty > limit:
                issues.append(Issue("error", "singleton", f"{name!r} x{qty} exceeds its limit of {limit}"))
            continue
        if qty > 1:
            issues.append(Issue("error", "singleton", f"{name!r} appears {qty} times (singleton)"))
    return issues


def to_dck(deck: Deck, printings: dict[str, str] | None = None) -> str:
    """XMage .dck text.  XMage's DckDeckImporter only matches lines with a [SET:NUM] tag, but when the tag is
    not found it falls back to a lookup by card name, so cards without a known printing get a placeholder tag."""
    pr = dict(deck.printings)
    pr.update(printings or {})

    def tag(name: str) -> str:
        p = pr.get(name) or PLACEHOLDER_PRINTING
        if ":" not in p:
            p = PLACEHOLDER_PRINTING
        return f"[{p}]"

    lines = []
    if deck.name:
        lines.append(f"NAME:{deck.name}")
    for qty, name in deck.cards:
        lines.append(f"{qty} {tag(name)} {name}")
    for name in deck.commanders:
        lines.append(f"SB: 1 {tag(name)} {name}")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- engine check

@dataclass
class EngineCheckResult:
    legal: bool = False
    errors: list[dict] = field(default_factory=list)  # {type, group, message}
    unknown_cards: list[str] = field(default_factory=list)
    card_count: int = 0
    commanders: list[str] = field(default_factory=list)
    import_messages: str = ""
    resolved_dck: str | None = None
    tool_error: str | None = None  # the Java tool itself failed (not a deck problem)


def _java_exe() -> str:
    home = os.environ.get("JAVA_HOME")
    for h in (home, DEFAULT_JAVA_HOME):
        if h and (Path(h) / "bin" / "java.exe").exists():
            return str(Path(h) / "bin" / "java.exe")
        if h and (Path(h) / "bin" / "java").exists():
            return str(Path(h) / "bin" / "java")
    return "java"


def _db_workdirs(engine_root: Path) -> list[Path]:
    """Working directories to try, in order.  XMage opens the card DB at the relative path ./db.
    1. The server's own Mage.Server dir: H2 runs in AUTO_SERVER mode, so this works while the server is up
       (the second process talks to the first over TCP) and needs no rescan.
    2. A private copy of the DB in a temp dir (only possible when no server holds the file).
    3. An empty temp dir: DeckCheck then scans all sets itself (slow, one time, then cached)."""
    dirs = [engine_root / "Mage.Server"]
    work = Path(tempfile.gettempdir()) / "commander_lab_enginecheck"
    src = engine_root / "Mage.Server" / "db" / "cards.h2.mv.db"
    dst = work / "db" / "cards.h2.mv.db"
    try:
        if src.exists() and not (dst.exists() and dst.stat().st_size > 0):
            (work / "db").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    except OSError:
        if dst.exists() and dst.stat().st_size == 0:
            dst.unlink()
    dirs.append(work)
    return dirs


# Several processes may check decks against one engine at once (the shards of a parallel bench start four seconds apart). XMage opens
# its card DB with H2's AUTO_SERVER: the first JVM owns the file and serves it, later ones connect to it over TCP. When the owning
# DeckCheck exits, a client mid-import reconnects, finds the lock file "recently modified" and fails; XMage's card repository logs
# the SQL error and returns nothing, so every card of the deck reads as unknown and the check still exits 0 (seen at least 11
# times as "0 cards recognised" and a shard with "no game record"; the H2 trace in Mage.Server/db/cards.h2.trace.db shows the
# failed reconnects). So deck checks of one engine run one at a time across processes, and a result that recognised no card of a
# deck that has cards is taken as an unreadable DB and repeated.
ENGINE_CHECK_TRIES = 3
ENGINE_LOCK_WAIT_S = 1800
ENGINE_RETRY_WAIT_S = 2.0


class _EngineLock:
    """An inter-process lock per engine root (a locked byte of a file in the temp dir); the OS frees it when the process dies."""

    def __init__(self, engine_root: Path, wait_s: float = ENGINE_LOCK_WAIT_S):
        import hashlib
        key = hashlib.sha1(str(Path(engine_root).resolve()).lower().encode("utf-8")).hexdigest()[:16]
        self.path = Path(tempfile.gettempdir()) / "commander_lab_enginecheck" / f"deckcheck-{key}.lock"
        self.wait_s = wait_s
        self.fd = None

    def __enter__(self):
        import time
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        deadline = time.monotonic() + self.wait_s
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    os.lseek(self.fd, 0, os.SEEK_SET)
                    msvcrt.locking(self.fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.monotonic() > deadline:
                    os.close(self.fd)
                    self.fd = None
                    raise TimeoutError(f"another deck check held {self.path} for {self.wait_s:.0f} s")
                time.sleep(0.25)

    def __exit__(self, *exc):
        if self.fd is None:
            return False
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(self.fd, 0, os.SEEK_SET)
                msvcrt.locking(self.fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fd, fcntl.LOCK_UN)
        finally:
            os.close(self.fd)
            self.fd = None
        return False


def _db_unread(data: dict) -> bool:
    """True when DeckCheck recognised no card at all of a deck that names cards: the card DB was not readable."""
    return not data.get("card_count") and bool(data.get("unknown_cards"))


def _check_key(dck_path, classpath: str) -> str:
    """The deck's bytes and the engine build it is checked against (the classpath and the jars' and tool's timestamps)."""
    import hashlib
    h = hashlib.sha1(Path(dck_path).read_bytes())
    h.update(classpath.encode("utf-8"))
    for part in classpath.split(os.pathsep):
        try:
            st = Path(part).stat()
            h.update(f"{part}|{st.st_mtime_ns}|{st.st_size}".encode("utf-8"))
        except OSError:
            h.update(f"{part}|-".encode("utf-8"))
    tool = TOOL_CLASSES / "commanderlab" / "DeckCheck.class"
    if tool.exists():
        h.update(str(tool.stat().st_mtime_ns).encode("utf-8"))
    return h.hexdigest()


def _cache_dir() -> Path:
    return Path(tempfile.gettempdir()) / "commander_lab_enginecheck" / "cache"


def _cache_get(key: str, resolved_out) -> dict | None:
    """A good answer for the same deck and build (a parallel bench's shards check the same four decks)."""
    j, dck = _cache_dir() / f"{key}.json", _cache_dir() / f"{key}.dck"
    try:
        data = json.loads(j.read_text(encoding="utf-8"))
        if resolved_out:
            if not dck.exists():
                return None
            Path(resolved_out).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dck, resolved_out)
        return data
    except (OSError, ValueError):
        return None


def _cache_put(key: str, data: dict, resolved_out) -> None:
    try:
        _cache_dir().mkdir(parents=True, exist_ok=True)
        if resolved_out and Path(resolved_out).exists():
            shutil.copyfile(resolved_out, _cache_dir() / f"{key}.dck")
        (_cache_dir() / f"{key}.json").write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


def engine_check(dck_path: str | os.PathLike, engine_root: str | os.PathLike | None = None,
                 resolved_out: str | os.PathLike | None = None, timeout: int = 600,
                 tries: int = ENGINE_CHECK_TRIES) -> EngineCheckResult:
    import time
    root = Path(engine_root or DEFAULT_ENGINE_ROOT)
    res = EngineCheckResult()
    try:
        cp_file = root / "Mage.Server" / "target" / "classpath.txt"
        if not TOOL_CLASSES.exists():
            raise FileNotFoundError(f"{TOOL_CLASSES} missing; build with: cd engine-tools && mvn -q package")
        classpath = os.pathsep.join([str(TOOL_CLASSES), cp_file.read_text().strip()])
        last = ""
        data = None
        with _EngineLock(root):
            key = _check_key(dck_path, classpath)
            cached = _cache_get(key, resolved_out)
            if cached is not None:
                data, tries = cached, 1
            for attempt in range(0 if cached is not None else max(1, tries)):
                for work in _db_workdirs(root):
                    cmd = [_java_exe(), "-Xmx1g", "-Dfile.encoding=UTF-8", "-cp", classpath, "commanderlab.DeckCheck",
                           str(Path(dck_path).resolve())]
                    if resolved_out:
                        cmd += ["--write-resolved", str(Path(resolved_out).resolve())]
                    proc = subprocess.run(cmd, cwd=work, capture_output=True, timeout=timeout)
                    out = proc.stdout.decode("utf-8", "replace").strip()
                    if proc.returncode == 0 and out.startswith("{"):
                        data = json.loads(out.splitlines()[-1])
                        break
                    last = f"DeckCheck exited {proc.returncode} in {work}: {proc.stderr.decode('utf-8', 'replace')[-600:]}"
                if data is not None and not _db_unread(data):
                    break
                if attempt + 1 < max(1, tries):
                    time.sleep(ENGINE_RETRY_WAIT_S * (attempt + 1))         # the last answer is kept in case every try reads nothing
            if data is not None and cached is None and not _db_unread(data):
                _cache_put(key, data, resolved_out)
        if data is None:
            raise RuntimeError(last)
    except Exception as e:  # noqa: BLE001 - surface any failure as data
        res.tool_error = f"{type(e).__name__}: {e}"
        return res
    res.legal = bool(data.get("legal"))
    res.errors = data.get("errors", [])
    res.unknown_cards = data.get("unknown_cards", [])
    res.card_count = data.get("card_count", 0)
    res.commanders = data.get("commanders", [])
    res.import_messages = data.get("import_messages", "")
    if data.get("validator_failure"):
        res.tool_error = data["validator_failure"]
    elif _db_unread(data):
        res.tool_error = f"the engine's card DB recognised no card of the deck in {max(1, tries)} tries (unreadable DB?)"
    if resolved_out and Path(resolved_out).exists():
        res.resolved_dck = str(Path(resolved_out))
    return res


# --------------------------------------------------------------------------- combined report

def validate_deck_file(path: str | os.PathLike, engine_root: str | os.PathLike | None = None,
                       commanders: list[str] | None = None, resolved_out: str | os.PathLike | None = None) -> dict:
    """Parse + local checks, then the engine check when engine_root is given.  Returns a JSON-able dict."""
    deck = parse_deck_file(path, commanders=commanders)
    issues = local_checks(deck)
    report: dict = {
        "path": str(path), "name": deck.name, "commanders": deck.commanders,
        "main_count": deck.main_count, "total_count": deck.total_count,
        "local_issues": [vars(i) for i in issues], "engine": None,
    }
    local_ok = not any(i.severity == "error" for i in issues)
    engine_ok = None
    if engine_root is not None:
        p = Path(path)
        tmp = None
        if p.suffix.lower() != ".dck" or commanders:
            tmp = Path(tempfile.mkdtemp()) / (p.stem + ".dck")
            tmp.write_text(to_dck(deck), encoding="utf-8")
            p = tmp
        er = engine_check(p, engine_root, resolved_out=resolved_out)
        report["engine"] = vars(er)
        engine_ok = er.legal and er.tool_error is None
        if tmp:
            shutil.rmtree(tmp.parent, ignore_errors=True)
    report["ok"] = local_ok and (engine_ok is not False)
    return report


def render_report(report: dict) -> str:
    out = [f"{report['name'] or report['path']}: {'OK' if report['ok'] else 'PROBLEMS'}",
           f"  commanders: {', '.join(report['commanders']) or '(none)'}",
           f"  cards: {report['total_count']} (main {report['main_count']})"]
    for i in report["local_issues"]:
        out.append(f"  local {i['severity']} [{i['code']}] {i['message']}")
    e = report.get("engine")
    if e is not None:
        if e["tool_error"]:
            out.append(f"  engine tool error: {e['tool_error']}")
        out.append(f"  engine: {'legal' if e['legal'] else 'NOT legal'} ({e['card_count']} cards recognised)")
        for u in e["unknown_cards"]:
            out.append(f"  engine unknown card: {u}")
        for x in e["errors"]:
            out.append(f"  engine {x['type']}: {x['group']}: {x['message']}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Validate Commander decklists")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--engine", nargs="?", const=str(DEFAULT_ENGINE_ROOT), default=None,
                    help="also run the XMage engine check (optionally give the mage-bench root)")
    ap.add_argument("--commander", action="append", help="override commander (repeatable)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rc = 0
    for f in a.files:
        r = validate_deck_file(f, a.engine, commanders=a.commander)
        print(json.dumps(r, indent=2) if a.json else render_report(r))
        rc |= 0 if r["ok"] else 1
    return rc


if __name__ == "__main__":
    sys.exit(main())


# --------------------------------------------------------------------------- game preparation

class DeckRejected(ValueError):
    pass


def prepare_for_engine(path: str | os.PathLike, out_dir: str | os.PathLike,
                       engine_root: str | os.PathLike | None = None, validate: bool = True) -> tuple[Path, dict | None]:
    """Return a .dck the engine can load for this deck, validating it first.

    Plain-text decklists are converted to a resolved .dck (real set codes) in out_dir.
    Raises DeckRejected when local checks or XMage's own Commander validator fail.
    """
    p = Path(path)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if not validate and p.suffix.lower() == ".dck":
        return p, None
    resolved = out / (p.stem + ".resolved.dck")
    root = Path(engine_root or DEFAULT_ENGINE_ROOT)
    known = _known_deck(p, root)
    if known is not None and (known / "report.json").is_file():
        # the same list was accepted by the same engine before: a check starts a Java process and takes 5-10 s
        report = json.loads((known / "report.json").read_text(encoding="utf-8"))
        if p.suffix.lower() == ".dck":
            return p, report
        shutil.copyfile(known / "resolved.dck", resolved)
        return resolved, report
    report = validate_deck_file(p, engine_root=root, resolved_out=resolved)
    if not report["ok"]:
        raise DeckRejected(f"{p.name} failed validation:\n{render_report(report)}")
    if p.suffix.lower() != ".dck" and not resolved.exists():
        raise DeckRejected(f"{p.name}: engine did not produce a resolved deck file")
    if known is not None:
        _remember_deck(known, report, resolved if resolved.exists() else None)
    return (p if p.suffix.lower() == ".dck" else resolved), report


DECK_CACHE = REPO_ROOT / "data" / "cache" / "decks"


def _known_deck(path: Path, engine_root: Path) -> Path | None:
    """Where the accepted check of this very list (name and bytes) by this very engine is kept; None without an engine."""
    h = hashlib.sha256(f"{path.name}\0".encode())
    h.update(path.read_bytes())
    # the engine's cards and its Commander rules; not the card database, which every check touches
    jars = [*(engine_root / "Mage.Sets" / "target").glob("*.jar"), *(engine_root / "Mage.Server.Plugins" / "Mage.Deck.Constructed" / "target").glob("*.jar")]
    if len(jars) < 2:
        return None
    for f in (*sorted(jars), TOOL_CLASSES / "commanderlab" / "DeckCheck.class", Path(__file__)):
        try:
            st = f.stat()
        except OSError:
            return None
        h.update(f"{f.resolve()}|{st.st_size}|{st.st_mtime_ns}\0".encode())
    return DECK_CACHE / h.hexdigest()[:32]


def _remember_deck(where: Path, report: dict, resolved: Path | None) -> None:
    """Accepted lists only. The report is written last and in one step, so another worker never reads half an entry."""
    where.mkdir(parents=True, exist_ok=True)
    for name, data in (("resolved.dck", resolved.read_bytes() if resolved else None),
                       ("report.json", json.dumps(report, ensure_ascii=False, default=str).encode("utf-8"))):
        if data is not None:
            tmp = where / f"{name}.{os.getpid()}.tmp"
            tmp.write_bytes(data)
            try:
                os.replace(tmp, where / name)
            except OSError:                      # another worker has just written the same bytes
                tmp.unlink(missing_ok=True)
