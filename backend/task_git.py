import json
import logging
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

GIT_ENV_KEYS = {"PATH", "HOME", "LANG", "TMPDIR", "SSH_AUTH_SOCK", "SYSTEMROOT", "XDG_CONFIG_HOME"}
GITHUB_ENV_KEYS = {"GH_CONFIG_DIR", "GH_TOKEN", "GITHUB_TOKEN"}
COMMAND_TIMEOUT_SECONDS = 90


class TaskGitError(Exception):
    pass


def run_command(
    args: list[str], *, error: str, cwd: Path | None = None, data: str | None = None, github: bool = False,
) -> str:
    env_keys = GIT_ENV_KEYS | GITHUB_ENV_KEYS if github else GIT_ENV_KEYS
    env = {key: value for key, value in os.environ.items() if key in env_keys or key.startswith("LC_")}
    env.update(
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="ssh",
        GIT_SSH_COMMAND="ssh -o BatchMode=yes -o StrictHostKeyChecking=yes",
        GH_PROMPT_DISABLED="1",
    )
    try:
        completed = subprocess.run(
            args, cwd=cwd, env=env, input=data, stdin=subprocess.DEVNULL if data is None else None,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=COMMAND_TIMEOUT_SECONDS, check=True,
        )
        return completed.stdout
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("%s (%s, exit=%s)", error, type(exc).__name__, getattr(exc, "returncode", None))
        raise TaskGitError(error) from exc


def git(cwd: Path, *args: str, error: str, data: str | None = None) -> str:
    return run_command(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", *args],
        cwd=cwd, data=data, error=error,
    ).strip()


@dataclass(frozen=True)
class PullRequest:
    url: str
    closed: bool


@dataclass(frozen=True)
class TaskRepository:
    clone: Path
    ssh_url: str
    owner: str
    name: str

    def fetch_default_branch(self) -> tuple[str, str]:
        error = "Could not resolve the GitHub default branch. Check repository access over SSH."
        advertised = git(self.clone, "ls-remote", "--symref", self.ssh_url, "HEAD", error=error)
        prefix = "ref: refs/heads/"
        base = next(
            (line[len(prefix):-len("\tHEAD")] for line in advertised.splitlines()
             if line.startswith(prefix) and line.endswith("\tHEAD")),
            "",
        )
        if not base:
            raise TaskGitError("The repository needs a default branch with at least one commit.")
        source = f"refs/heads/{base}"
        tracking = f"refs/remotes/origin/{base}"
        error = "Could not fetch the GitHub default branch. Check repository access over SSH."
        git(self.clone, "fetch", "--no-tags", "--", self.ssh_url, f"+{source}:{tracking}", error=error)
        return base, git(self.clone, "rev-parse", "--verify", f"{tracking}^{{commit}}", error=error)

    def worktree_path(self, branch: str) -> Path:
        return self.clone.parent / ".worktrees" / self.clone.name / branch.removeprefix("codex/")

    def ensure_worktree(self, cwd: Path, branch: str, base_commit: str, *, create: bool) -> None:
        error = "The task worktree is unavailable. Restore it or start a new session."
        if cwd != self.worktree_path(branch) or cwd.resolve() != cwd:
            raise TaskGitError(error)
        if not cwd.exists() and create:
            try:
                cwd.parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise TaskGitError("Could not create the task worktree directory.") from exc
            ref = f"refs/heads/{branch}"
            create_error = "Could not create the task worktree. Check the project clone and worktree directory."
            existing = git(self.clone, "for-each-ref", "--format=%(refname) %(objectname)", ref, error=create_error)
            if not existing:
                git(self.clone, "worktree", "add", "-b", branch, "--", str(cwd), base_commit, error=create_error)
            elif existing == f"{ref} {base_commit}":
                git(self.clone, "worktree", "add", "--", str(cwd), branch, error=create_error)
            else:
                raise TaskGitError("The task branch changed during setup. Start a new session.")
        if not cwd.is_dir():
            raise TaskGitError(error)
        common = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir", error=error)
        root = git(cwd, "rev-parse", "--show-toplevel", error=error)
        head = git(cwd, "symbolic-ref", "HEAD", error=error)
        if Path(common).resolve() != self.clone / ".git" or Path(root).resolve() != cwd or head != f"refs/heads/{branch}":
            raise TaskGitError(error)

    def push(self, commit: str, branch: str) -> None:
        git(
            self.clone, "push", "--", self.ssh_url, f"{commit}:refs/heads/{branch}",
            error="Could not push the task branch. Check GitHub SSH write access and branch rules.",
        )

    def pull_request(self, branch: str) -> PullRequest | None:
        error = "Could not check the pull request. Check the backend GitHub CLI login and repository access."
        result = self.github(
            "--method", "GET", "-f", "state=all", "-f", f"head={self.owner}:{branch}",
            error=error,
        )
        if not isinstance(result, list) or len(result) > 1:
            raise TaskGitError(error)
        return self.parse_pr(result[0], error) if result else None

    def open_pull_request(self, branch: str, base: str, title: str, body: str) -> PullRequest:
        error = "Could not open the pull request. Check the backend GitHub CLI login and repository permissions."
        result = self.github(
            "--method", "POST", "--input", "-", error=error,
            data=json.dumps({"head": branch, "base": base, "title": title, "body": body, "draft": False}),
        )
        return self.parse_pr(result, error)

    def github(self, *args: str, error: str, data: str | None = None) -> object:
        output = run_command(
            ["gh", "api", "--hostname", "github.com", f"repos/{self.owner}/{self.name}/pulls", *args],
            error=error, data=data, github=True,
        )
        try:
            return json.loads(output)
        except ValueError as exc:
            raise TaskGitError(error) from exc

    def parse_pr(self, value: object, error: str) -> PullRequest:
        if isinstance(value, dict) and value.get("state") in ("open", "closed"):
            number = value.get("number")
            if type(number) is int and number > 0:
                url = f"https://github.com/{self.owner}/{self.name}/pull/{number}"
                return PullRequest(url, value["state"] == "closed")
        raise TaskGitError(error)


def head_commit(cwd: Path) -> str:
    return git(cwd, "rev-parse", "--verify", "HEAD", error="Could not read the task branch commit.")


def prepare_commit(cwd: Path, parent: str, title: str) -> str | None:
    error = "Could not stage the task changes. Check the worktree for Git conflicts."
    git(cwd, "add", "--all", "--", ".", error=error)
    tree = git(cwd, "write-tree", error=error)
    parent_tree = git(cwd, "rev-parse", "--verify", f"{parent}^{{tree}}", error=error)
    if tree == parent_tree:
        return None
    return git(
        cwd, "commit-tree", tree, "-p", parent, data=f"{title}\n",
        error="Could not commit the task changes. Configure the backend user's Git author name and email.",
    )


def install_commit(cwd: Path, branch: str, commit: str, parent: str) -> None:
    if head_commit(cwd) != commit:
        git(
            cwd, "update-ref", "-m", "Publish coding task", f"refs/heads/{branch}", commit, parent,
            error="The task branch changed before the commit could be applied.",
        )
