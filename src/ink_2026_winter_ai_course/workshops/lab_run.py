"""Run a lab's script from any folder in the course repo.

    uv run lab                                       # list the labs
    uv run lab code_review                           # list the scripts in one lab
    uv run lab code_review starter.py baseline --offline
    uv run lab eval_hillclimbing holdout.py --offline

It goes to the lab's folder and runs `python <script> <args>` there, so it does the same as
`cd src/ink_2026_winter_ai_course/workshops_v2/<lab>` then `uv run python <script> <args>`.
"""

import difflib
import os
import subprocess
import sys
from pathlib import Path

LABS_DIR = Path(__file__).resolve().parent.parent / "workshops_v2"
USAGE = "Usage: uv run lab <lab> <script.py> [arguments]"


def lab_names() -> list[str]:
    """Return the lab folder names: every folder in workshops_v2 that has a LAB.md."""
    return sorted(p.name for p in LABS_DIR.iterdir() if (p / "LAB.md").is_file())


def lab_scripts(lab_dir: Path) -> list[str]:
    """Return the scripts a participant runs in one lab (top-level .py files, no _plumbing)."""
    return sorted(
        p.name
        for p in lab_dir.glob("*.py")
        if not p.name.startswith("_") and p.name != "conftest.py"
    )


def find_lab(name: str) -> Path | None:
    """Turn a lab name, a dashed name, or a path ending in the lab folder into the lab's folder."""
    key = Path(name.rstrip("/\\")).name.replace("-", "_")
    return LABS_DIR / key if key in lab_names() else None


def main(argv: list[str] | None = None) -> int:
    """Run one lab script from its lab folder, or list the labs or a lab's scripts."""
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] in ("-h", "--help"):
        print(USAGE)
        print("\nLabs:")
        for name in lab_names():
            print(f"  {name}")
        return 0 if args else 2

    lab_dir = find_lab(args[0])
    if lab_dir is None:
        print(f"No lab is called {args[0]!r}.", file=sys.stderr)
        close = difflib.get_close_matches(args[0].replace("-", "_"), lab_names(), n=1)
        if close:
            print(
                f"Did you mean: uv run lab {close[0]} {' '.join(args[1:])}".rstrip(),
                file=sys.stderr,
            )
        print("Run `uv run lab` to list the labs.", file=sys.stderr)
        return 2

    if len(args) < 2:
        print(USAGE)
        print(f"\nScripts in {lab_dir.name}:")
        for script in lab_scripts(lab_dir):
            print(f"  {script}")
        return 2

    script = args[1]
    if not (lab_dir / script).is_file():
        print(f"{lab_dir.name} has no script called {script!r}.", file=sys.stderr)
        close = difflib.get_close_matches(script, lab_scripts(lab_dir), n=1)
        if close:
            print(f"Did you mean: uv run lab {lab_dir.name} {close[0]}", file=sys.stderr)
        print(f"Run `uv run lab {lab_dir.name}` to list its scripts.", file=sys.stderr)
        return 2

    os.chdir(lab_dir)
    command = [sys.executable, script, *args[2:]]
    if os.name == "posix":
        os.execv(sys.executable, command)  # becomes the script: Ctrl-C and exit codes act as usual
    try:
        return subprocess.call(command)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
