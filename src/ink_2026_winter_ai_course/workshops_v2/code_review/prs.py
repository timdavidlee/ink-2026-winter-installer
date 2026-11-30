"""The reviewed repo and its pull requests: build the local `payments-service` git repo, and get
each PR's diff, description, ticket, and context card from it.

    uv run lab code_review prs.py            # build payments-service/ from scratch, then list the PRs

Each PR is a branch on top of `main`. A diff is a local git comparison (`git diff main...<branch>`),
so there is no GitHub, no API, and no token. The helper numbers every line of the diff with its
line in the new file, so a finding can name a line.
"""

import hashlib
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE / ".repo_src"  # one folder per branch: the files that branch adds or changes
REPO = HERE / "payments-service"  # the built repo (git-ignored)
PULLS = ".pulls"  # in the repo, on main: one folder per PR with its description, ticket, cards


@dataclass(frozen=True)
class PR:
    n: int
    branch: str
    title: str
    base: str = "main"


PRS = {
    0: PR(0, "pr-0-uzs", "Accept Uzbek som (UZS)"),
    1: PR(1, "pr-1-settlement-export", "Payments export as CSV"),
    2: PR(2, "pr-2-fx-quote", "FX quotes for the checkout page"),
    3: PR(3, "pr-3-status-cache", "Cache payment statuses"),
    4: PR(4, "pr-4-merchant-refunds", "Merchant refunds endpoint"),
    5: PR(5, "pr-5-refund-window", "Refuse refunds after the 30-day window"),
    6: PR(6, "pr-6-partial-refunds", "Partial refunds, plus a rename and dependency bumps"),
    7: PR(7, "pr-7-fee-quotes", "Fee quotes for the pricing page"),
}
# PR 6's second branch: the author's fixes after the first review round, on top of PR 6.
FIXES = PR(6, "pr-6-partial-refunds-fixes", "Fix review comments", base="pr-6-partial-refunds")

# Fixed author and dates, and no user git config, so every build gives the same commits and the
# same diff text on every machine. Offline replay depends on the diff text being identical.
_ENV = {
    "GIT_AUTHOR_NAME": "Tulpar Pay engineer",
    "GIT_AUTHOR_EMAIL": "dev@tulpar-pay.example",
    "GIT_COMMITTER_NAME": "Tulpar Pay engineer",
    "GIT_COMMITTER_EMAIL": "dev@tulpar-pay.example",
    "GIT_AUTHOR_DATE": "2026-11-20T10:00:00+00:00",
    "GIT_COMMITTER_DATE": "2026-11-20T10:00:00+00:00",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}
_OPTIONS = ("-c", "commit.gpgsign=false", "-c", "core.hooksPath=", "-c", "core.autocrlf=false")
_DIFF = (
    "--no-color",
    "--no-ext-diff",
    "--no-renames",
    "--diff-algorithm=myers",
    "--indent-heuristic",
    "--unified=3",
    "--src-prefix=a/",
    "--dst-prefix=b/",
)


def git(*args: str, repo: Path = REPO) -> str:
    """Run one git command in the repo and return its output."""
    out = subprocess.run(
        ["git", *_OPTIONS, "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, **_ENV},
    )
    return out.stdout


def _overlay(repo: Path, folder: Path) -> None:
    """Copy one branch's files over the working tree; delete the paths listed in _DELETE."""
    for src in sorted(folder.rglob("*")):
        rel = src.relative_to(folder)
        if src.is_dir() or "__pycache__" in rel.parts:
            continue
        if rel.as_posix() == "_DELETE":
            for line in src.read_text(encoding="utf-8").split():
                (repo / line).unlink()
            continue
        dst = repo / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)


def build(target: Path = REPO, *, quiet: bool = False) -> Path:
    """Build the repo at `target`: main, then one branch per PR, checked out on main. An existing
    folder there is deleted first, with anything you changed in it."""
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    git("init", "-q", "-b", "main", repo=target)
    _overlay(target, SOURCE / "main")
    git("add", "-A", repo=target)
    git("commit", "-q", "-m", "payments-service 3.14.0", repo=target)
    for pr in [*PRS.values(), *([FIXES] if (SOURCE / FIXES.branch).exists() else [])]:
        git("checkout", "-q", "-b", pr.branch, pr.base, repo=target)
        _overlay(target, SOURCE / pr.branch)
        git("add", "-A", repo=target)
        git("commit", "-q", "-m", pr.title, repo=target)
    git("checkout", "-q", "main", repo=target)
    _stamp_file(target).write_text(source_hash(), encoding="utf-8")
    if not quiet:
        branches = git("branch", "--format=%(refname:short)", repo=target).split()
        print(
            f"Built {target.name}/ with {len(branches)} branches: main, one per PR, "
            f"and {FIXES.branch} (PR 6 after the author's fixes)"
        )
    return target


def source_hash() -> str:
    """A hash of every file in .repo_src: the version of the repo the recordings were made on."""
    h = hashlib.sha256()
    for f in sorted(SOURCE.rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            h.update(f.relative_to(SOURCE).as_posix().encode())
            h.update(f.read_bytes())
    return h.hexdigest()[:16]


def _stamp_file(repo: Path) -> Path:
    return repo / ".git" / "lab-source-hash"


def ensure_repo() -> Path:
    """Build the repo if it is not there yet, or if it was built from older sources. Safe when
    several processes ask at once (parallel tests): each builds in its own folder, and the first
    to finish moves its folder into place."""
    stamp = _stamp_file(REPO)
    if stamp.exists() and stamp.read_text(encoding="utf-8") == source_hash():
        return REPO
    if (REPO / ".git").exists():
        print(f"{REPO.name}/ was built from older sources: rebuilding it")
        shutil.rmtree(REPO, ignore_errors=True)
    tmp = REPO.with_name(f".{REPO.name}-{os.getpid()}")
    try:
        build(tmp, quiet=True)
        tmp.rename(REPO)
    except OSError:  # another process got there first
        pass
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return REPO


def raw_diff(branch: str, base: str = "main", repo: Path = REPO) -> str:
    """git's own diff of the branch against where it left `base`, with the index lines removed."""
    text = git("diff", *_DIFF, f"{base}...{branch}", repo=repo)
    return "".join(line for line in text.splitlines(keepends=True) if not line.startswith("index "))


def numbered(diff: str) -> str:
    """Prefix every added and context line with its line number in the new file."""
    out = []
    new = 0
    for line in diff.splitlines():
        if line.startswith("@@"):
            # @@ -a,b +c,d @@
            new = int(line.split("+", 1)[1].split(",")[0].split(" ")[0])
            out.append(line)
        elif line.startswith(("diff --git", "--- ", "+++ ", "new file", "deleted file", "similar")):
            out.append(line)
        elif line.startswith("-"):
            out.append(f"{'':>5} {line}")
        elif line.startswith(("+", " ")):
            out.append(f"{new:>5} {line}")
            new += 1
        else:
            out.append(line)
    return "\n".join(out) + "\n"


def branch_diff(branch: str, base: str = "main", repo: Path | None = None) -> str:
    """Any branch's diff against `base`, numbered with new-file lines."""
    return numbered(raw_diff(branch, base, repo or ensure_repo()))


def diff(n: int, repo: Path | None = None) -> str:
    """PR n's diff, numbered with new-file lines."""
    pr = PRS[n]
    return numbered(raw_diff(pr.branch, pr.base, repo or ensure_repo()))


def changed_files(n: int, repo: Path | None = None, *, deleted: bool = True) -> list[str]:
    """The files PR n changes; deleted=False leaves out the files it deletes."""
    pr = PRS[n]
    only = [] if deleted else ["--diff-filter=d"]
    names = git(
        "diff",
        "--no-renames",
        "--name-only",
        *only,
        f"{pr.base}...{pr.branch}",
        repo=repo or ensure_repo(),
    )
    return names.split()


def pull_file(n: int, name: str, repo: Path | None = None) -> str:
    """One of PR n's files from `.pulls/` on main: description.md, ticket.md, context.md, ..."""
    return git("show", f"main:{PULLS}/pr-{n}/{name}", repo=repo or ensure_repo())


def file_at(n: int, path: str, repo: Path | None = None) -> str:
    """A whole file as it is on PR n's branch."""
    return git("show", f"{PRS[n].branch}:{path}", repo=repo or ensure_repo())


if __name__ == "__main__":
    build()
    for pr in PRS.values():
        print(f"  PR {pr.n}  {pr.branch:<28} {pr.title}")
    print(f"        {FIXES.branch:<28} PR 6 after the author's fixes (stretch Part 6)")
