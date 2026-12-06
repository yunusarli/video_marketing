"""GitHub repositories: fetching a read-only copy of a branch (ADR-0017).

The only module that talks to GitHub. The token is handed to git through its environment for
one command, so it is never in a command line, a config file or the copy itself.
"""

import base64
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Any

BASE_URL = "https://github.com"
# The environment git gets. Nothing else of this process, which holds every other secret.
PASSED_ON = {
    "PATH", "HOME", "USERPROFILE", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP",
    "TMPDIR", "LANG", "LC_ALL", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR",
}  # fmt: skip
FETCH_TIMEOUT = 600.0

_ADDRESS = re.compile(
    r"^(?:(?:https?://)?github\.com/|git@github\.com:)"
    r"(?P<owner>[A-Za-z0-9][A-Za-z0-9-]*)/(?P<repo>[A-Za-z0-9._-]+?)(?:\.git)?(?:/.*)?$"
)
_BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")


class GitError(Exception):
    pass


def parse_github_url(address: str) -> str:
    """`owner/repository` from a GitHub address. Raises ValueError for anything else."""
    match = _ADDRESS.match(address.strip())
    if match is None or match["repo"] in (".", ".."):
        raise ValueError(
            f"{address.strip()!r} is not a GitHub repository address like "
            "https://github.com/owner/repository"
        )
    return f"{match['owner']}/{match['repo']}"


def check_branch(branch: str) -> str:
    branch = branch.strip()
    if branch and (not _BRANCH.match(branch) or ".." in branch):
        raise ValueError(f"{branch!r} is not a branch name")
    return branch


def remove_tree(folder: Path) -> None:
    """Delete a folder, including the read-only files git leaves on Windows."""

    def retry(function: Any, path: str, _: Any) -> None:
        os.chmod(path, stat.S_IWRITE)
        function(path)

    if folder.exists():
        shutil.rmtree(folder, onerror=retry)


class GitClient:
    def __init__(self, token: str, *, base_url: str = BASE_URL, timeout: float = FETCH_TIMEOUT):
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.token)

    def _basic(self) -> str:
        return base64.b64encode(f"x-access-token:{self.token}".encode()).decode()

    def _env(self) -> dict[str, str]:
        """What git runs with: the few variables it needs, and the token for GitHub only."""
        kept = {k: v for k, v in os.environ.items() if k.upper() in PASSED_ON}
        return {
            **kept,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_COUNT": "3",
            # Sent to this address only, so a redirect elsewhere does not carry the token.
            "GIT_CONFIG_KEY_0": f"http.{self.base_url}/.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {self._basic()}",
            "GIT_CONFIG_KEY_1": "credential.helper",
            "GIT_CONFIG_VALUE_1": "",
            # A link committed to a repository is written as a small text file, never as a
            # link that could point outside the copy.
            "GIT_CONFIG_KEY_2": "core.symlinks",
            "GIT_CONFIG_VALUE_2": "false",
        }

    def _git(self, args: list[str], cwd: Path) -> str:
        try:
            result = subprocess.run(
                ["git", *args],
                cwd=cwd,
                env=self._env(),
                capture_output=True,
                text=True,
                errors="replace",
                timeout=self.timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise GitError(f"The fetch took longer than {int(self.timeout)} seconds") from exc
        except OSError as exc:
            raise GitError(f"git could not be started: {exc}") from exc
        if result.returncode != 0:
            raise GitError(self._reason(result.stderr))
        return result.stdout.strip()

    def _reason(self, stderr: str) -> str:
        lines = [line.strip() for line in stderr.splitlines() if line.strip()]
        wanted = [line for line in lines if line.startswith(("fatal:", "remote:", "error:"))]
        text = " ".join(wanted or lines[-2:]) or "git failed without a message"
        if self.token:
            text = text.replace(self.token, "***").replace(self._basic(), "***")
        return text[:500]

    def fetch(self, repository: str, branch: str, target: Path) -> str:
        """Make `target` the latest state of the branch and return its commit.

        The new copy is built next to the old one and swapped in when complete, so a fetch
        that fails or is cut off leaves the previous copy as it was.
        """
        target.parent.mkdir(parents=True, exist_ok=True)
        fresh = target.with_name(target.name + ".new")
        old = target.with_name(target.name + ".old")
        remove_tree(fresh)
        if old.exists() and not target.exists():
            old.rename(target)  # an earlier fetch was cut off in the middle of its swap
        remove_tree(old)
        args = ["clone", "--quiet", "--depth", "1", "--single-branch", "--no-tags"]
        if branch:
            args += ["--branch", branch]
        args += ["--", f"{self.base_url}/{repository}.git", fresh.name]
        try:
            self._git(args, target.parent)
            commit = self._git(["rev-parse", "HEAD"], fresh)
            remove_tree(fresh / ".git")
        except GitError:
            remove_tree(fresh)
            raise
        try:
            if target.exists():
                target.rename(old)
            fresh.rename(target)
        except OSError as exc:
            # A file of the copy is in use. Keep what was there.
            if old.exists() and not target.exists():
                old.rename(target)
            remove_tree(fresh)
            raise GitError(f"The new copy could not be put in place: {exc}") from exc
        remove_tree(old)
        return commit
