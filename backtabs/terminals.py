"""Open one tab per command in iTerm2, Terminal.app or tmux."""
import os
import shlex
import shutil
import subprocess
import time

# Each command goes to the tab created for it, by window id, never to whichever
# window happens to be in front. Returns the window id for the next call.
ITERM = """on run argv
tell application "iTerm2"
  if item 2 of argv is "" then
    set w to (create window with default profile)
    set s to current session of w
  else
    set w to window id ((item 2 of argv) as integer)
    tell w to set t to (create tab with default profile)
    set s to current session of t
  end if
  tell s to write text (item 1 of argv)
  return id of w
end tell
end run"""

# Terminal.app has no scriptable "new tab", so it gets one window per session.
APPLE = """on run argv
tell application "Terminal" to do script (item 1 of argv)
end run"""


def command_line(session):
    return f"cd {shlex.quote(session.cwd)} && {shlex.join(session.argv())}"


def detect():
    if os.environ.get("TMUX"):
        return "tmux"
    program = os.environ.get("TERM_PROGRAM")
    return {"iTerm.app": "iterm", "Apple_Terminal": "terminal"}.get(program)


def open_all(sessions, terminal):
    if terminal == "tmux" and not shutil.which("tmux"):
        raise RuntimeError("tmux is not installed")
    window_id = ""
    for index, session in enumerate(sessions):
        line = command_line(session)
        if terminal == "tmux":
            window = subprocess.run(
                ["tmux", "new-window", "-d", "-P", "-F", "#{window_id}"],
                check=True, capture_output=True, text=True).stdout.strip()
            subprocess.run(["tmux", "send-keys", "-t", window, "-l", line], check=True)
            subprocess.run(["tmux", "send-keys", "-t", window, "Enter"], check=True)
        else:
            script = ITERM if terminal == "iterm" else APPLE
            result = subprocess.run(["osascript", "-e", script, line, window_id],
                                    check=True, capture_output=True, text=True)
            window_id = result.stdout.strip() if terminal == "iterm" else ""
            time.sleep(1)
