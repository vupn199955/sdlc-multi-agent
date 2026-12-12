DELIVERY_PENDING = "pending"
DELIVERY_FAILED = "failed"
DELIVERY_CLOSED = "closed"
DELIVERY_NO_CHANGES = "no_changes"
DELIVERY_PUBLISHED = "published"
DELIVERY_INTERRUPTED = "interrupted"
DELIVERY_UNPUBLISHED = "unpublished"
RETRYABLE = frozenset({DELIVERY_PENDING, DELIVERY_FAILED})
CLOSED_MESSAGE = "This pull request is closed or merged. Start a new session for further edits."
LEGACY_MESSAGE = "This conversation used the shared checkout. Start a new session for further edits."
NO_UNIT_TESTS = "No applicable unit tests were found."
TURN_INSTRUCTIONS = (
    "Work on the user's task in this worktree. The service manages Git commits, pushes, and pull requests. "
    "Leave your edits in the worktree. Do not commit, push, or change branches. "
    "For validation, run only unit tests relevant to the changes. Use the repository's unit-test command "
    "when it covers those tests. For a mixed suite, select specific unit-test classes or cases. "
    "Skip integration, end-to-end, database-backed, and real-socket tests. Avoid full-suite discovery "
    "when it would run any of those tests. "
    "Provide a readable reply, a summary of the changes, and unit-test results. Report unit-test failures "
    "as failed and applicable unit tests you could not run as not_run, with the reason in your reply. "
    "Return an empty checks list when no unit tests apply. "
    "Set complete to true once the requested work is finished. For a request to publish existing edits, "
    "validate the edits already in this worktree and mark the task complete when the edits and unit-test "
    "validation are ready. Returning the completion report hands off publishing to the service. "
    "Do not wait for a commit, push, or pull request before marking the work complete."
)

GIT_ENV_KEYS = {"PATH", "HOME", "LANG", "TMPDIR", "SSH_AUTH_SOCK", "SYSTEMROOT", "XDG_CONFIG_HOME"}
GITHUB_ENV_KEYS = {"GH_CONFIG_DIR", "GH_TOKEN", "GITHUB_TOKEN"}
COMMAND_TIMEOUT_SECONDS = 90

CODEX_BLOCKED_ENV_KEYS = GITHUB_ENV_KEYS | {"GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "SSH_AUTH_SOCK"}
CODEX_CONFIG_OVERRIDES = (
    "sandbox_workspace_write.network_access=false",
    "sandbox_workspace_write.writable_roots=[]",
    'shell_environment_policy.include_only=["PATH", "HOME", "LANG", "LC_*", "TMPDIR", "TERM"]',
)
