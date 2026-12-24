"""A local Git log of every change to the notes.

The repository is kept outside the vault, in `.storage`. In it, a sync client or an
action that writes files could reach it, and it would clash with a repository of the
user's own. Nothing is ever pushed anywhere. Imports nothing from Home Assistant;
everything here blocks, so call it through the executor.
"""

from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

#: Text is logged. Pictures and attached files aren't: a log keeps every version, and
#: the files can be up to 1 GB each. Later lines win.
_EXCLUDE = """\
*
!*/
!*.md
!*.base
!*.canvas
!*.txt
.trash/
.images/
.files/
.obsidian/
"""

_CONFIG = {
    "user.name": "Notes Vault",
    "user.email": "notes-vault@localhost",
    "core.hooksPath": os.devnull,
    "core.autocrlf": "false",
    "core.fileMode": "false",
    "commit.gpgSign": "false",
    # Tidying up in the background could outlive Home Assistant.
    "gc.autoDetach": "false",
    "maintenance.autoDetach": "false",
}

_VERBS = {"A": "Add", "D": "Delete", "R": "Rename"}

#: A lock this old, in seconds, was left by a Git that didn't get to finish.
_STALE_LOCK = 600
_TIMEOUT = 600
_MAX_LISTED = 200
#: How far back the versions of one note go.
_MAX_VERSIONS = 200


class HistoryError(Exception):
    """Git could not record the changes."""


class GitMissingError(HistoryError):
    """There is no Git here."""


def _describe(changes: list[tuple[str, ...]]) -> str:
    """Return the message for a set of changes, each a status and its paths."""
    lines = [
        f"{_VERBS.get(status[0], 'Change')} {' to '.join(paths)}"
        for status, *paths in changes
    ]
    if len(lines) == 1:
        return lines[0]
    verbs = {line.split(" ", 1)[0] for line in lines}
    verb = verbs.pop() if len(verbs) == 1 else "Change"
    more = len(lines) - _MAX_LISTED
    listed = "\n".join(lines[:_MAX_LISTED]) + (f"\nand {more} more" if more > 0 else "")
    return f"{verb} {len(lines)} files\n\n{listed}"


@dataclass(slots=True)
class Version:
    """A file as it was at one entry in the log."""

    id: str
    time: str
    data: bytes
    #: What made the change, as `record` was told. Empty if nothing was.
    by: list[str]


#: Ahead of the lines in a message that say what changed a file.
_BY = "By: "
#: How many entries `recent` looks at.
_MAX_RECENT = 400
_CHANGES = {"A": "added", "D": "deleted", "R": "renamed"}


def _source(sources: Mapping[str, set[str]], path: str) -> set[str] | None:
    """Return what changed a file, or a folder it's in."""
    for part in (path, *(p.as_posix() for p in PurePosixPath(path).parents)):
        if by := sources.get(part):
            return by
    return None


def _credits(message: str) -> dict[str, list[str]]:
    """Read back what changed each file from the message of an entry."""
    found = {}
    for line in message.splitlines():
        if line.startswith(_BY):
            by, _, path = line.removeprefix(_BY).partition("\t")
            found[path] = by.split("+")
    return found


class History:
    """The log of one vault."""

    def __init__(self, git_dir: Path) -> None:
        """Set up the log. Nothing is created until something is recorded."""
        self.git_dir = git_dir

    def _git(self, root: Path, *args: str, text: str = "", when: str = "") -> bytes:
        # Neither the user's settings nor another repository's have a say in this one.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env |= {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "LC_ALL": "C",
        }
        if when:
            env |= {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
        config = [part for k, v in _CONFIG.items() for part in ("-c", f"{k}={v}")]
        command = [
            "git",
            f"--git-dir={self.git_dir}",
            f"--work-tree={root}",
            *config,
            *args,
        ]
        try:
            done = subprocess.run(
                command,
                cwd=root,
                env=env,
                input=text.encode(errors="surrogateescape"),
                capture_output=True,
                timeout=_TIMEOUT,
                check=False,
            )
        except FileNotFoundError as err:
            raise GitMissingError("Git is not installed") from err
        except (OSError, subprocess.TimeoutExpired) as err:
            raise HistoryError(str(err)) from err
        if done.returncode:
            raise HistoryError(done.stderr.decode(errors="replace").strip())
        return done.stdout

    def _prepare(self, root: Path) -> None:
        """Create the repository, or clear what a power cut left behind."""
        if not (self.git_dir / "HEAD").is_file():
            self.git_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            self._git(root, "init", "--quiet", "--initial-branch=main", "--template=")
        info = self.git_dir / "info"
        info.mkdir(exist_ok=True)
        (info / "exclude").write_text(_EXCLUDE, encoding="utf-8")
        for name in ("index.lock", "HEAD.lock", "refs/heads/main.lock"):
            lock = self.git_dir / name
            try:
                if time.time() - lock.stat().st_mtime > _STALE_LOCK:
                    lock.unlink()
            except FileNotFoundError:
                continue

    def record(
        self, root: Path, when: str = "", sources: Mapping[str, set[str]] | None = None
    ) -> str | None:
        """Record what changed in the vault since the last time.

        `when` is the time to log it under, in ISO format, and `sources` what changed
        which file. Returns the message, or None if nothing changed.
        """
        if not root.is_dir():
            # On a disk that's away, say. That isn't every note being deleted.
            raise HistoryError(f"{root} is not there")
        try:
            self._prepare(root)
        except OSError as err:
            raise HistoryError(str(err)) from err
        self._git(root, "add", "--all")
        out = self._git(
            root, "diff", "--cached", "--name-status", "-z", "--find-renames"
        )
        parts = iter(out.decode(errors="replace").split("\0"))
        changes = [
            (status, *(next(parts) for _ in range(2 if status[0] in "RC" else 1)))
            for status in parts
            if status
        ]
        if not changes:
            return None
        message = _describe(changes)
        credit = "".join(
            f"\n{_BY}{'+'.join(sorted(by))}\t{paths[-1]}"
            for _, *paths in changes
            if (by := _source(sources or {}, paths[-1]))
        )
        self._git(
            root,
            *("commit", "--quiet", "--no-verify", "--cleanup=verbatim", "--file=-"),
            text=f"{message}\n" + (f"{credit}\n" if credit else ""),
            when=when,
        )
        return message

    def _has_entries(self) -> bool:
        return (self.git_dir / "refs" / "heads" / "main").is_file() or (
            self.git_dir / "packed-refs"
        ).is_file()

    def recent(self, root: Path) -> Iterator[dict[str, Any]]:
        """Yield the latest changes to each file, the newest first.

        The very first entry is left out: it's the vault as it was found.
        """
        if not self._has_entries():
            return
        out = self._git(
            root,
            *("log", f"-{_MAX_RECENT}", "--find-renames", "--name-status", "-z"),
            "--format=%x01%P%x00%aI%x00%B",
        )
        for entry in out.decode(errors="replace").split("\1")[1:]:
            parents, when, message, *rest = entry.split("\0")
            if not parents:
                continue
            by = _credits(message)
            parts = iter([part.strip("\n") for part in rest if part.strip("\n")])
            for status in parts:
                paths = [next(parts) for _ in range(2 if status[0] in "RC" else 1)]
                yield {
                    "path": paths[-1],
                    "time": when,
                    "change": _CHANGES.get(status[0], "changed"),
                    "by": by.get(paths[-1], []),
                }

    def versions(self, root: Path, path: str) -> list[Version]:
        """Return the versions of a file, the newest first, renames followed."""
        if not self._has_entries():
            return []
        out = self._git(
            root,
            *("--literal-pathspecs", "log", "--follow", f"-{_MAX_VERSIONS}"),
            *("--format=%x01%H%x00%aI%x00%B", "--name-status", "-z", "--", path),
        )
        found = []
        for entry in out.decode(errors="surrogateescape").split("\1")[1:]:
            commit, when, message, *rest = (
                part.strip("\n") for part in entry.split("\0")
            )
            status, *paths = [part for part in rest if part]
            if status != "D":
                by = _credits(message).get(paths[-1], [])
                found.append((commit, when, paths[-1], by))
        if not found:
            return []
        wanted = "".join(f"{commit}:{name}\n" for commit, _, name, _ in found)
        blobs = self._git(root, "cat-file", "--batch", text=wanted)
        versions = []
        at = 0
        for commit, when, _, by in found:
            end = blobs.index(b"\n", at)
            size = int(blobs[at:end].rsplit(b" ", 1)[1])
            versions.append(Version(commit, when, blobs[end + 1 : end + 1 + size], by))
            at = end + size + 2
        return versions
