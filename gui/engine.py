"""Runs the C engine as a child process and reads its JSON events."""
import json
import os
import queue
import subprocess
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "build", "syncviz" + (".exe" if os.name == "nt"
                                               else ""))
# Without this flag Windows would open a console window for the engine.
_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def available():
    return os.path.isfile(EXE)


class Engine:
    """One live simulation. Events are taken from .events by the GUI thread;
    the value None marks the end of the stream."""

    def __init__(self, args):
        self.events = queue.Queue()
        self.raw = []                      # original lines, for saving
        self.proc = subprocess.Popen(
            [EXE] + args + ["--json", "--control"], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", bufsize=1, creationflags=_FLAGS)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            try:
                event = json.loads(line)
            except ValueError:             # an error message, not JSON
                event = {"ev": "error", "text": line.strip()}
            else:
                if event["ev"] != "tick":
                    self.raw.append(line)
            self.events.put(event)
        self.proc.wait()
        self.events.put(None)

    def send(self, command):
        try:
            self.proc.stdin.write(command + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError):
            pass                           # the engine has already finished

    def close(self):
        """Closing stdin tells the engine to stop."""
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def run_summary(args):
    """Run a simulation to its end and return the summary event."""
    out = subprocess.run([EXE] + args + ["--json"], capture_output=True,
                         text=True, encoding="utf-8", creationflags=_FLAGS,
                         stdin=subprocess.DEVNULL)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or "the engine failed")
    return json.loads(out.stdout.splitlines()[-1])
