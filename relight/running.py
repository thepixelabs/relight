"""Which conversations are already running, so they aren't opened twice."""
import subprocess


def running_ids(sessions):
    """IDs from `sessions` that appear in a running process's command line.

    Only catches sessions started as `<tool> --resume <id>` and the like;
    one picked from a tool's own menu won't show its id.
    """
    try:
        out = subprocess.run(["ps", "-axo", "command="], check=True,
                             capture_output=True, text=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return set()
    return {s.id for s in sessions if s.id in out}
