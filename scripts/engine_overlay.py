"""Compile the changed engine classes into a folder of their own: no install, no jar is touched.

    python scripts/engine_overlay.py <source tree> <engine root> <out folder>

The source tree is a git copy of the engine's sources whose first commit is the engine as installed (docs/performance/REGISTER.md);
every main source that differs from it is compiled against the installed engine. Name the folder in COMMANDER_LAB_PATCH_CLASSES.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from commander_lab.engine import find_java  # noqa: E402

MODULES = ("Mage.Client.Observer", "Mage.Client.Bridge", "Mage.Server")


def main() -> int:
    src, engine, out = (Path(a).resolve() for a in sys.argv[1:4])
    git = lambda *a: subprocess.run(["git", "-C", str(src), *a], capture_output=True, text=True, check=True).stdout.split()  # noqa: E731
    first = git("rev-list", "--max-parents=0", "HEAD")[0]
    names = sorted({*git("diff", "--name-only", first), *git("ls-files", "-o", "--exclude-standard")})
    files = [src / n for n in names if n.endswith(".java")]
    files += sorted((Path(__file__).resolve().parents[1] / "engine-tools" / "src").rglob("mage/client/bridge/*.java"))
    if out.exists():
        raise SystemExit(f"{out} exists: a build of classes is never changed, name a new folder")
    cp = [str(engine / m / "target" / "classes") for m in MODULES]
    plugin = engine / "Mage.Server.Plugins" / "Mage.Player.Human" / "target" / "classes"
    cp += [str(plugin)] + [(engine / m / "target" / "classpath.txt").read_text().strip() for m in MODULES]
    out.mkdir(parents=True)
    args = out.parent / f"{out.name}.args"
    quote = lambda s: '"' + str(s).replace("\\", "/") + '"'  # noqa: E731
    args.write_text("\n".join(["-nowarn", "-encoding UTF-8", "-parameters", "-proc:none", "-d " + quote(out), "-cp " + quote(os.pathsep.join(cp)), *map(quote, files)]), encoding="utf-8")
    res = subprocess.run([str(Path(find_java()).with_name("javac.exe" if os.name == "nt" else "javac")), f"@{args}"])
    args.unlink()
    if res.returncode:
        shutil.rmtree(out)
        return res.returncode
    print(f"{len(files)} sources, {sum(1 for _ in out.rglob('*.class'))} classes in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
