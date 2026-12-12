import re

CLONE_TIMEOUT_SECONDS = 120
SSH_URL_PATTERN = re.compile(
    r"(?:git@github\.com:|ssh://git@github\.com/)"
    r"(?P<owner>[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,37}[a-zA-Z0-9])?)/"
    r"(?P<name>[a-zA-Z0-9_.-]{1,100})\.git",
    re.ASCII,
)
DUPLICATE_MESSAGE = "This repository is already onboarded."
