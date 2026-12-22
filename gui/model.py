"""State of one simulation, rebuilt from the engine's events."""


class Thread:
    def __init__(self, info):
        self.name = info["name"]
        self.role = info["role"]
        self.state = "working"
        self.op = self.obj = self.note = ""
        self.since = 0.0          # when the current state began
        self.segments = []        # finished (start, end, state) intervals
        self.path = []            # recent (op, obj), for the code view
        self.ops = self.waits = 0
        self.wait_total = self.wait_max = 0.0

    def current_wait(self, now):
        return now - self.since if self.state == "waiting" else 0.0

    def average_wait(self, now):
        if not self.waits:
            return 0.0
        return (self.wait_total + self.current_wait(now)) / self.waits

    def longest_wait(self, now):
        return max(self.wait_max, self.current_wait(now))

    def enter(self, state, t):
        if state == self.state:
            return
        self.segments.append((self.since, t, self.state))
        if self.state == "waiting":
            w = t - self.since
            self.wait_total += w
            self.wait_max = max(self.wait_max, w)
        if state == "waiting":
            self.waits += 1
        if state == "critical":
            self.ops += 1
        self.state = state
        self.since = t


class Model:
    def __init__(self, start):
        self.problem = start["problem"]
        self.strategy = start["strategy"]
        self.capacity = start["capacity"]
        self.threads = [Thread(t) for t in start["threads"]]
        self.objects = start["objects"]
        self.values = [o["value"] for o in self.objects]
        self.shared = start["shared"]
        self.now = 0.0
        self.anomalies = []       # (time, thread name, kind, note)
        self.deadlock = None      # note describing the cycle
        self.finished = False

    def apply(self, e):
        self.now = max(self.now, e["t"])
        if e["ev"] == "op":
            t = self.threads[e["tid"]]
            t.enter(e["state"], e["t"])
            t.op, t.obj, t.note = e["op"], e["obj"], e["note"]
            t.path.append((e["op"], e["obj"]))
            del t.path[:-60]
            self.values = e["values"]
            self.shared = e["shared"]
        elif e["ev"] == "anomaly":
            self.anomalies.append((e["t"], self.threads[e["tid"]].name,
                                   e["kind"], e["note"]))
            if e["kind"] == "deadlock":
                self.deadlock = e["note"]
        elif e["ev"] == "summary":
            self.finished = True

    @property
    def total_ops(self):
        return sum(t.ops for t in self.threads)

    @property
    def throughput(self):
        return self.total_ops / (self.now / 1000) if self.now > 0 else 0.0

    @property
    def average_wait(self):
        waits = sum(t.waits for t in self.threads)
        total = sum(t.wait_total + t.current_wait(self.now)
                    for t in self.threads)
        return total / waits if waits else 0.0
