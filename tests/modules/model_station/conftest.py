"""Made-up allowed commands and one secret's shape built at run time. Nothing here is real."""

from sds.modules.model_station.allowed_commands import AllowedCommand, AllowedCommands

TEST = ("uv", "run", "pytest")
FORMAT = ("uv", "run", "ruff", "format")
ALLOWED = AllowedCommands((AllowedCommand(TEST, paths=False), AllowedCommand(FORMAT, paths=True)))


def secret_shaped() -> str:
    """A GitHub token's shape, built at run time so no file holds one."""
    return "ghp_" + "".join(chr(ord("a") + (n * 7) % 26) for n in range(36))
