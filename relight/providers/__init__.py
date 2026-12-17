"""One module per agent. Each has `default_root()` and `sessions(root, before)`."""
from . import agy, claude, codex, copilot

PROVIDERS = {"claude": claude, "gemini": agy, "codex": codex, "copilot": copilot}
