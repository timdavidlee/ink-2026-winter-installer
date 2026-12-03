"""Move a lab's starter file forward or back to the start of any hands-on step.

Each lab that supports this has a `checkpoints/` folder: `steps.toml` lists the hands-on steps
in the lab's LAB.md, and each step names the checkpoint file it starts from. Your own file is saved to
`.lab_backups/` before it is replaced, so nothing you wrote is lost.

uv run python -m ink_2026_winter_ai_course.workshops.lab_steps status
uv run python -m ink_2026_winter_ai_course.workshops.lab_steps goto 4
uv run python -m ink_2026_winter_ai_course.workshops.lab_steps forward      # finish this step for me
uv run python -m ink_2026_winter_ai_course.workshops.lab_steps back         # undo my edits on this step
uv run python -m ink_2026_winter_ai_course.workshops.lab_steps restore      # put my last saved file back

Run it from the lab's folder, or pass --lab with a lab name (agent_anatomy_101) or a path.
"""

import argparse
import filecmp
import json
import shutil
import sys
import tomllib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
LABS = {
    "agent_anatomy_101": HERE.parent / "workshops_v2" / "agent_anatomy_101",
    "agent_flows_v2": HERE.parent / "workshops_v2" / "agent_flows",
    "flow_patterns": HERE.parent / "workshops_v2" / "flow_patterns",
    "search_and_agents": HERE.parent / "workshops_v2" / "search_and_agents",
    "agent_optimization": HERE.parent / "workshops_v2" / "agent_optimization",
    "mcp": HERE.parent / "workshops_v2" / "mcp",
    "tool_management": HERE.parent / "workshops_v2" / "tool_management",
    "eval_hillclimbing": HERE.parent / "workshops_v2" / "eval_hillclimbing",
    "code_review": HERE.parent / "workshops_v2" / "code_review",
    "hallucination": HERE.parent / "workshops_v2" / "hallucination",
    "product_specs": HERE.parent / "workshops_v2" / "product_specs",
    "decision_extract": HERE.parent / "workshops_v2" / "decision_extract",
    "eval_driven_ai_design": HERE.parent / "workshops_v2" / "eval_driven_ai_design",
}
BACKUPS = ".lab_backups"


@dataclass(frozen=True)
class Step:
    n: int
    title: str
    start: str  # checkpoint file this step starts from
    run: str  # what to run next
    expect: str  # what the participant should see


@dataclass(frozen=True)
class Lab:
    folder: Path
    file: str  # the participant's file, e.g. starter.py
    steps: tuple[Step, ...]

    @property
    def target(self) -> Path:
        return self.folder / self.file

    @property
    def backups(self) -> Path:
        return self.folder / BACKUPS

    def step(self, n: int) -> Step:
        for s in self.steps:
            if s.n == n:
                return s
        raise SystemExit(f"No step {n}. Steps are 1 to {self.steps[-1].n}.")

    def checkpoint(self, step: Step) -> Path:
        return self.folder / "checkpoints" / step.start


def load_lab(folder: Path) -> Lab:
    """Read a lab's checkpoints/steps.toml."""
    spec = tomllib.loads((folder / "checkpoints" / "steps.toml").read_text())
    steps = tuple(
        Step(n=s["n"], title=s["title"], start=s["start"], run=s["run"], expect=s["expect"])
        for s in spec["step"]
    )
    return Lab(folder=folder, file=spec["file"], steps=steps)


def find_lab(name: str | None) -> Lab:
    """Pick the lab from --lab, or from the folder this runs in (or one above it)."""
    if name:
        folder = LABS.get(name, Path(name).expanduser())
        if not (folder / "checkpoints" / "steps.toml").exists():
            raise SystemExit(f"No lab at {name}. Labs: {', '.join(LABS)}.")
        return load_lab(folder.resolve())
    cwd = Path.cwd().resolve()
    for folder in (cwd, *cwd.parents):
        if (folder / "checkpoints" / "steps.toml").exists():
            return load_lab(folder)
    raise SystemExit(f"Not in a lab folder. Run this from one, or add --lab ({', '.join(LABS)}).")


def _state_file(lab: Lab) -> Path:
    return lab.backups / "state.json"


def current_step(lab: Lab) -> int | None:
    """Return the step the participant is on: the last goto, or the checkpoint the file matches."""
    state = _state_file(lab)
    if state.exists():
        return int(json.loads(state.read_text())["step"])
    for s in lab.steps:  # the first step that starts from this file: its run hasn't happened yet
        if filecmp.cmp(lab.target, lab.checkpoint(s), shallow=False):
            return s.n
    return None


def _save_state(lab: Lab, n: int) -> None:
    lab.backups.mkdir(exist_ok=True)
    _state_file(lab).write_text(json.dumps({"step": n}) + "\n")


def backup(lab: Lab) -> Path | None:
    """Copy the participant's file to .lab_backups/, unless it matches a checkpoint already."""
    if any(filecmp.cmp(lab.target, lab.checkpoint(s), shallow=False) for s in lab.steps):
        return None
    lab.backups.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%H%M%S-%f")
    saved = lab.backups / f"{lab.target.stem}-{stamp}{lab.target.suffix}"
    shutil.copy2(lab.target, saved)
    return saved


def goto(lab: Lab, n: int) -> str:
    """Replace the participant's file with the start of step n. Return what to tell them."""
    step = lab.step(n)
    saved = backup(lab)
    shutil.copyfile(lab.checkpoint(step), lab.target)
    _save_state(lab, n)
    lines = []
    if saved:
        lines.append(f"Saved your {lab.file} to {saved.relative_to(lab.folder)}")
    lines += [
        f"{lab.file} is now at the start of step {n}: {step.title}",
        f"Next, run: {step.run}",
        f"You should see: {step.expect}",
    ]
    return "\n".join(lines)


def restore(lab: Lab) -> str:
    """Put the newest saved copy back, saving the current file first."""
    saved = sorted(lab.backups.glob(f"{lab.target.stem}-*{lab.target.suffix}"))
    if not saved:
        return f"No saved copy of {lab.file} yet. Nothing changed."
    newest = saved[-1]
    current = backup(lab)
    shutil.copyfile(newest, lab.target)
    newest.unlink()
    _state_file(lab).unlink(missing_ok=True)
    lines = [f"Put back your {lab.file} from {newest.name}"]
    if current:
        lines.append(f"The file you had is saved as {current.relative_to(lab.folder)}")
    return "\n".join(lines)


def lab_name(lab: Lab) -> str:
    """Return the lab's name for --lab (agent_flows_v2), or its folder's name for a lab not in LABS."""
    return next((k for k, v in LABS.items() if v.resolve() == lab.folder), lab.folder.name)


def status(lab: Lab) -> str:
    n = current_step(lab)
    lines = [f"Lab: {lab_name(lab)} ({lab.file})"]
    for s in lab.steps:
        mark = "->" if s.n == n else "  "
        lines.append(f" {mark} {s.n}. {s.title}")
    if n is None:
        lines.append("Your file has your own edits, so the step is unknown. Use goto N.")
    else:
        step = lab.step(n)
        lines += [f"Next, run: {step.run}", f"You should see: {step.expect}"]
    return "\n".join(lines)


def _need_step(lab: Lab) -> int:
    n = current_step(lab)
    if n is None:
        raise SystemExit(
            "Which step are you on? Run goto N with the number from the step list (status):"
            " LAB.md's numbered steps come first, then the stretch steps."
        )
    return n


def _and(numbers: list[int]) -> str:
    """Return [1, 2, 3] as '1, 2, and 3', and [1, 2] as '1 and 2'."""
    words = [str(n) for n in numbers]
    return " and ".join(words) if len(words) < 3 else f"{', '.join(words[:-1])}, and {words[-1]}"


def forward(lab: Lab) -> str:
    """Fill in the current step and go to the start of the next one. Return what to tell them.

    Steps with nothing to write share a start file, so an untouched file can be the start of
    several steps. With no earlier goto, take the last of them: the step where the work is.
    """
    last = lab.steps[-1].n
    matches = [s.n for s in lab.steps if filecmp.cmp(lab.target, lab.checkpoint(s), shallow=False)]
    if _state_file(lab).exists() or len(matches) < 2:
        n = _need_step(lab)
        guessed = None
    else:
        n, guessed = matches[-1], matches
    to = min(n + 1, last)
    unchanged = filecmp.cmp(lab.target, lab.checkpoint(lab.step(to)), shallow=False)
    message = goto(lab, to)
    if guessed and to > n:
        message += (
            f"\nYour {lab.file} was the start of steps {_and(guessed)}, so this filled in step {n}."
            f" To do step {n} yourself: /lab-back {n} (no Claude Code: lab_steps back {n})."
        )
    elif unchanged and to > n:
        message += f"\n{lab.file} did not change: step {n} has nothing to write in {lab.file}."
    return message


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Move a lab file to the start of a hands-on step.")
    parser.add_argument("action", choices=("status", "goto", "forward", "back", "restore"))
    parser.add_argument("step", nargs="?", type=int, help="step number (goto, forward, back)")
    parser.add_argument("--lab", help=f"lab name ({', '.join(LABS)}) or folder")
    args = parser.parse_args(argv)
    lab = find_lab(args.lab)
    if args.action == "status":
        print(status(lab))
    elif args.action == "restore":
        print(restore(lab))
    elif args.action == "goto":
        if args.step is None:
            raise SystemExit("goto needs a step number, e.g. goto 4")
        print(goto(lab, args.step))
    elif args.action == "forward":
        print(goto(lab, args.step) if args.step is not None else forward(lab))
    else:  # back: the start of this step (undo my edits), or the step given
        n = args.step if args.step is not None else _need_step(lab)
        print(goto(lab, n))
    from ink_2026_winter_ai_course.workshops.lab_status import tracker_line  # imports this module

    if line := tracker_line(lab_name(lab)):
        print(line)


if __name__ == "__main__":
    sys.exit(main())
