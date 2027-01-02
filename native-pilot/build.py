"""Compile the native pilot and the engine classes it needs into one folder: no install, no jar is touched.

    python native-pilot/build.py <engine source tree> <engine root> <out folder> [--again]

The source tree is that of scripts/engine_overlay.py; the out folder goes before everything else on the class path.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from commander_lab.engine import find_java  # noqa: E402


def class_path(engine: Path) -> list[str]:
    own = [engine / m / "target" / "classes" for m in ("Mage.Server",)]
    return [*map(str, own), (engine / "Mage.Server" / "target" / "classpath.txt").read_text().strip()]


def main() -> int:
    src, engine, out = (Path(a).resolve() for a in sys.argv[1:4])
    only = "--pilot-only" in sys.argv        # into a folder that scripts/engine_overlay.py has filled: the pilot for the real server
    if out.exists() and not only and "--again" in sys.argv:
        shutil.rmtree(out)
    git = lambda *a: subprocess.run(["git", "-C", str(src), *a], capture_output=True, text=True, check=True).stdout.split()  # noqa: E731
    first = git("rev-list", "--max-parents=0", "HEAD")[0]
    names = sorted({*git("diff", "--name-only", first), *git("ls-files", "-o", "--exclude-standard")})
    files = [src / n for n in names if n.endswith(".java") and n.startswith("Mage/")] if "--pilot-only" not in sys.argv else []
    files += sorted((ROOT / "native-pilot" / "src").rglob("*.java"))
    out.mkdir(parents=True, exist_ok=only)
    args = out.parent / f"{out.name}.args"
    quote = lambda s: '"' + str(s).replace("\\", "/") + '"'  # noqa: E731
    args.write_text("\n".join(["-nowarn", "-encoding UTF-8", "-parameters", "-proc:none", "-d " + quote(out), "-cp " + quote(os.pathsep.join([str(out), *class_path(engine)])), *map(quote, files)]), encoding="utf-8")
    res = subprocess.run([str(Path(find_java()).with_name("javac.exe" if os.name == "nt" else "javac")), f"@{args}"])
    args.unlink()
    if res.returncode:
        if not only:
            shutil.rmtree(out)
        return res.returncode
    (out.parent / f"{out.name}.cp").write_text('-cp "' + os.pathsep.join([str(out), *class_path(engine)]).replace("\\", "/") + '"', encoding="utf-8")
    print(f"{len(files)} sources, {sum(1 for _ in out.rglob('*.class'))} classes in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
