#!/usr/bin/env python3
"""Integration tests: run the engine and check its trace independently.

Each case in cases.json is run with several seeds. The checks replay the
events and verify the safety rules without trusting the engine's own
claims about anomalies.

Usage: run_tests.py [number of seeds, default 2]"""
import json
import os
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(HERE, "..", "build",
                   "syncviz.exe" if os.name == "nt" else "syncviz")
RUN = ["--duration", "12000", "--speed", "10", "--json"]


class Failure(Exception):
    pass


def check(condition, message, event=None):
    if not condition:
        raise Failure(message + (" at event %s" % json.dumps(event)
                                 if event else ""))


def run(args, **kw):
    return subprocess.run([EXE] + args, capture_output=True, text=True,
                          timeout=60, **kw)


def check_objects(start, ops):
    """Logged semaphore values must equal initial + posts - acquires."""
    names = [o["name"] for o in start["objects"]]
    kinds = [o["kind"] for o in start["objects"]]
    values = [o["value"] for o in start["objects"]]
    for e in ops:
        if e["obj"] in names and kinds[names.index(e["obj"])] == "semaphore":
            i = names.index(e["obj"])
            values[i] += {"post": 1, "acquire": -1}.get(e["op"], 0)
            check(values[i] == e["values"][i], "wrong semaphore value", e)
        check(min(e["values"], default=0) >= 0, "negative value", e)


def check_pc(start, ops, _):
    inside, buffered = set(), []
    for e in ops:
        s = e["shared"]
        (inside.add if e["state"] == "critical" else inside.discard)(e["tid"])
        check(len(inside) <= 1, "two threads in the critical section", e)
        if e["op"] == "insert":
            buffered.append(e["note"])
        elif e["op"] == "remove":
            check(buffered and buffered[0] == e["note"], "not FIFO", e)
            buffered.pop(0)
        check(len(buffered) == s["count"] <= start["capacity"],
              "buffer count is wrong", e)
        check(sum(1 for x in s["buffer"] if x) == s["count"],
              "slots do not match count", e)
        check(s["produced"] - s["consumed"] == s["count"],
              "items were lost or duplicated", e)


def check_rw(start, ops, expect):
    inside = {"reader": set(), "writer": set()}
    most_readers = 0
    for e in ops:
        group = inside[start["threads"][e["tid"]]["role"]]
        (group.add if e["state"] == "critical" else group.discard)(e["tid"])
        r, w = len(inside["reader"]), len(inside["writer"])
        check(w <= 1, "two writers inside", e)
        check(not (r and w), "reader and writer inside together", e)
        most_readers = max(most_readers, r)
    if expect.get("shared_reading"):
        check(most_readers >= 2, "readers never read at the same time")


def check_dp(start, ops, _):
    n = len(start["threads"])
    eating = set()
    for e in ops:
        (eating.add if e["state"] == "critical"
         else eating.discard)(e["tid"])
        for p in eating:
            check(n == 1 or (p + 1) % n not in eating,
                  "neighbours eat together", e)
            check(e["shared"]["owner"][p] == p and
                  e["shared"]["owner"][(p + 1) % n] == p,
                  "eating without both forks", e)


def run_case(case, seed):
    expect = case["expect"]
    out = run(case["args"].split() + RUN + ["--seed", str(seed)])
    check(out.returncode == 0, "exit code %d: %s" % (out.returncode,
                                                     out.stderr))
    events = [json.loads(line) for line in out.stdout.splitlines()]
    start, end = events[0], events[-1]
    ops = [e for e in events if e["ev"] == "op"]
    check(start["ev"] == "start" and end["ev"] == "summary", "bad framing")
    check([e["seq"] for e in ops] == list(range(1, len(ops) + 1)),
          "events missing or out of order")
    times = [e["t"] for e in events[1:]]
    check(times == sorted(times), "time ran backwards")
    check_objects(start, ops)

    if expect.get("races"):
        check(end["anomalies"] > 0, "no race condition appeared")
        return end
    {"pc": check_pc, "rw": check_rw, "dp": check_dp}[start["problem"]](
        start, ops, expect)
    check(end["deadlock"] == expect.get("deadlock", False),
          "deadlock reported: %s" % end["deadlock"])
    if expect.get("deadlock"):
        # Really stuck: afterwards threads may still log the wait that
        # blocks them, but nobody acquires, eats or releases anything.
        at = next(i for i, e in enumerate(events) if e["ev"] == "anomaly")
        check(all(e["op"] == "wait" for e in events[at:] if e["ev"] == "op"),
              "threads kept running after the deadlock")
        return end
    check(end["anomalies"] == 0, "unexpected anomalies")
    check(end["ops"] >= expect.get("min_ops", 0), "too little progress")
    if "starved" in expect:
        # Starved: those threads together enter at most twice in 12 s.
        entries = sum(t["ops"] for t in end["threads"]
                      if t["role"] == expect["starved"])
        check(entries <= 2, "%ss entered %d times" % (expect["starved"],
                                                      entries))
    if expect.get("everyone"):
        check(all(t["ops"] for t in end["threads"]), "a thread starved")
    return end


def test_arguments():
    for bad in ("", "xx", "pc --a 0", "pc --a 9", "pc --a two", "dp --a 1",
                "dp --b 2", "pc --strategy waiter", "pc --speed 0",
                "pc --speed nan", "pc --capacity", "pc --bogus 1"):
        out = run(bad.split())
        check(out.returncode != 0, "accepted invalid arguments: " + bad)
    check(run(["--help"]).returncode == 0, "--help failed")


def test_control():
    """Pause must freeze the engine; closing stdin must end it."""
    p = subprocess.Popen([EXE, "dp", "--strategy", "monitor", "--json",
                          "--control", "--duration", "0", "--speed", "10"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True)
    events = []

    def read():
        # Keep reading, or a full pipe would block the engine.
        for line in p.stdout:
            events.append(json.loads(line))

    def send(command):
        p.stdin.write(command + "\n")
        p.stdin.flush()
        time.sleep(0.3)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    try:
        time.sleep(0.5)
        send("pause")
        before, count = events[-1]["t"], len(events)
        time.sleep(0.5)
        check(len(events) > count and events[-1]["t"] == before,
              "time kept running while paused")
        check(all(e["ev"] == "tick" for e in events[count:]),
              "a thread ran while paused")
        send("resume")
        check(events[-1]["t"] > before, "did not resume")
        p.stdin.close()
        check(p.wait(timeout=10) == 0, "bad exit code")
        reader.join(timeout=5)
        check(events[-1]["ev"] == "summary", "no summary after stop")
    finally:
        p.kill()


def main():
    seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    with open(os.path.join(HERE, "cases.json"), encoding="utf-8") as f:
        cases = json.load(f)
    tests = [("command-line validation", test_arguments),
             ("pause and shutdown", test_control)]
    for case in cases:
        def all_seeds(case=case):
            for seed in range(1, seeds + 1):
                run_case(case, seed)
        tests.append((case["name"], all_seeds))

    failures = 0
    for name, test in tests:
        try:
            test()
            print("PASS  " + name, flush=True)
        except (Failure, subprocess.TimeoutExpired) as error:
            failures += 1
            print("FAIL  %s\n      %s" % (name, error), flush=True)
    print("\n%d of %d tests passed" % (len(tests) - failures, len(tests)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
