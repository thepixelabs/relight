"""When did this machine last start?"""
import re
import subprocess


def boot_time():
    """Epoch seconds of the last boot, or None if it can't be determined."""
    try:
        with open("/proc/stat", encoding="ascii") as handle:
            for line in handle:
                if line.startswith("btime "):
                    return float(line.split()[1])
    except OSError:
        pass
    try:
        out = subprocess.run(["sysctl", "-n", "kern.boottime"], check=True,
                             capture_output=True, text=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    match = re.search(r"sec = (\d+)", out)
    return float(match.group(1)) if match else None
