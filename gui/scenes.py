"""Animated drawings of the three problems."""
import math
import tkinter as tk

import theme
from theme import px, font


class Scene(tk.Canvas):
    """Redraws the whole picture each frame; tokens glide to their targets."""

    def __init__(self, parent):
        super().__init__(parent, bg=theme.CARD, highlightthickness=1,
                         highlightbackground=theme.LINE, height=px(330))
        self.pos = {}

    def reset(self):
        self.pos.clear()

    def draw(self, model):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if model is None:
            self._welcome(w, h)
            return
        {"pc": self._pc, "rw": self._rw, "dp": self._dp}[model.problem](
            model, w, h)

    # ---- helpers --------------------------------------------------------

    def text(self, x, y, s, size=12, color=theme.INK, bold=False, **kw):
        self.create_text(x, y, text=s, fill=color, font=font(size, bold),
                         **kw)

    def _glide(self, key, x, y):
        ox, oy = self.pos.get(key, (x, y))
        nx, ny = ox + (x - ox) * 0.25, oy + (y - oy) * 0.25
        self.pos[key] = (nx, ny)
        return nx, ny

    def token(self, thread, x, y, r, square=False):
        fill, ink, _ = theme.STATE[thread.state]
        make = self.create_rectangle if square else self.create_oval
        make(x - r, y - r, x + r, y + r, fill=fill, outline=theme.CARD,
             width=px(2))
        self.create_text(x, y, text=thread.name, fill=ink,
                         font=(font()[0], -int(max(px(9), r * 0.8)), "bold"))

    def _welcome(self, w, h):
        self.text(w / 2, h / 2 - px(16), "Choose a problem and press Start",
                  18, bold=True)
        self.text(w / 2, h / 2 + px(14), "Every circle will be a real "
                  "thread running in the C engine.", 13, theme.MUTED)

    # ---- producer-consumer ----------------------------------------------

    def _pc(self, m, w, h):
        producers = [t for t in m.threads if t.role == "producer"]
        consumers = [t for t in m.threads if t.role == "consumer"]
        cx, cy = w / 2, h / 2 + px(8)
        ring = min(h * 0.33, w * 0.16)
        slot_r = min(px(26), ring * math.pi / m.capacity * 0.8, ring * 0.36)

        self.text(w * 0.14, px(18), "PRODUCERS", 11, theme.MUTED, True)
        self.text(cx, px(18), "SHARED BUFFER", 11, theme.MUTED, True)
        self.text(w * 0.86, px(18), "CONSUMERS", 11, theme.MUTED, True)

        def slot(i):
            a = 2 * math.pi * i / m.capacity - math.pi / 2
            return a, cx + ring * math.cos(a), cy + ring * math.sin(a)

        # Slots sit on a ring because the array is used as a circle.
        self.create_oval(cx - ring, cy - ring, cx + ring, cy + ring,
                         outline=theme.LINE, width=px(2))

        # Threads slide towards the buffer: working, waiting, critical.
        reach = {"working": 0.10, "waiting": 0.20, "critical": 0.28,
                 "exiting": 0.16}
        for group, mirrored in ((producers, False), (consumers, True)):
            gap = (h - px(50)) / len(group)
            r = min(px(22), gap * 0.4)
            for i, t in enumerate(group):
                f = reach[t.state]
                y = px(38) + gap * (i + 0.5)
                x, y = self._glide(t.name, w * (1 - f if mirrored else f), y)
                if t.state == "critical":
                    # The index has moved on once the item is transferred.
                    index = m.shared["out" if mirrored else "in"]
                    if t.op != "read":
                        index -= 1
                    _, sx, sy = slot(index)
                    self.create_line(x, y, sx, sy, width=px(3),
                                     fill=theme.STATE["critical"][0])
                self.token(t, x, y, r)

        s = m.shared
        for i, item in enumerate(s["buffer"]):
            a, x, y = slot(i)
            self.create_oval(x - slot_r, y - slot_r, x + slot_r, y + slot_r,
                             fill=theme.ACCENT if item else theme.CARD,
                             outline=theme.ACCENT if item else "#A9B4C0",
                             width=px(2))
            if item:
                self.text(x, y, str(item), 13 if slot_r > px(16) else 10,
                          "#FFFFFF", True)
            marks = [n for n in ("in", "out") if s[n] == i]
            d = ring - slot_r - px(14)
            if marks and d > px(34):
                self.text(cx + d * math.cos(a), cy + d * math.sin(a),
                          "/".join(marks), 11, theme.ACCENT, True)
        self.text(cx, cy - px(6), "%d / %d" % (s["count"], m.capacity), 18,
                  bold=True)
        self.text(cx, cy + px(12), "count", 11, theme.MUTED)

    # ---- readers-writers ------------------------------------------------

    def _rw(self, m, w, h):
        top, bottom = px(34), h - px(12)
        lanes = [("WORKING", 0.02, 0.30), ("WAITING", 0.32, 0.60),
                 ("SHARED DATA", 0.62, 0.98)]
        s = m.shared
        for name, a, b in lanes:
            busy = name == "SHARED DATA" and (s["readers"] or s["writers"])
            self.create_rectangle(
                w * a, top, w * b, bottom, fill=theme.BG,
                outline=theme.STATE["critical"][0] if busy else theme.LINE,
                width=px(2) if busy else 1)
            self.text(w * (a + b) / 2, px(18), name, 11, theme.MUTED, True)

        dx, dy = w * 0.89, (top + bottom) / 2
        self.create_rectangle(dx - px(46), dy - px(48), dx + px(46),
                              dy + px(48), fill=theme.CARD,
                              outline="#A9B4C0", width=px(2))
        self.text(dx, dy - px(24), "version", 11, theme.MUTED)
        self.text(dx, dy, str(s["version"]), 24, bold=True)
        if s["writers"]:
            inside = "1 writer"
        else:
            inside = "%d reader%s" % (s["readers"],
                                      "" if s["readers"] == 1 else "s")
        self.text(dx, dy + px(28), inside, 11, theme.MUTED)

        lane_x = {"working": 0.16, "waiting": 0.44, "critical": 0.72,
                  "exiting": 0.61}
        gap = (bottom - top) / len(m.threads)
        r = min(px(20), gap * 0.42)
        for i, t in enumerate(m.threads):
            x, y = self._glide(t.name, w * lane_x[t.state],
                               top + gap * (i + 0.5))
            self.token(t, x, y, r, square=t.role == "writer")
            if t.state == "waiting":
                self.text(x + r + px(8), y, "for " + t.obj, 11, theme.MUTED,
                          anchor="w")

    # ---- dining philosophers --------------------------------------------

    def _dp(self, m, w, h):
        n = len(m.threads)
        cx, cy = w / 2, h / 2
        seat = h / 2 - px(34)
        r = min(px(27), seat * math.pi / n * 0.62)
        table = seat - r - px(8)
        owner, wants = m.shared["owner"], m.shared["wants"]

        def at(position, radius):
            a = 2 * math.pi * position / n - math.pi / 2
            return cx + radius * math.cos(a), cy + radius * math.sin(a)

        self.create_oval(cx - table, cy - table, cx + table, cy + table,
                         fill="#EFE7DA", outline="#D6C7AE", width=px(2))

        # Fork f lies between philosophers f-1 and f; it moves to its owner.
        fork_at = []
        for f in range(n):
            place, color = f - 0.5, "#6B7683"
            if owner[f] >= 0:
                place = f - 0.22 if owner[f] == f else f - 0.78
                state = m.threads[owner[f]].state
                color = ("#B97F00" if state == "waiting"
                         else theme.STATE[state][0])
            x, y = self._glide("fork%d" % f, *at(place, table - px(18)))
            fork_at.append((x, y))
            a = math.atan2(y - cy, x - cx)
            ux, uy = math.cos(a) * px(12), math.sin(a) * px(12)
            self.create_line(x - ux, y - uy, x + ux, y + uy, fill=color,
                             width=px(5), capstyle="round")
            self.text(x - ux * 1.9, y - uy * 1.9, "F%d" % (f + 1), 10,
                      theme.MUTED)

        for i, t in enumerate(m.threads):
            x, y = at(i, seat)
            if wants[i] >= 0 and owner[wants[i]] not in (-1, i):
                self.create_line(x, y, *fork_at[wants[i]], arrow="last",
                                 fill=theme.ALERT if m.deadlock
                                 else "#B97F00", width=px(2), dash=(5, 3))
            self.token(t, x, y, r)
            label = {"working": "thinking", "waiting": "hungry",
                     "critical": "eating", "exiting": "leaving"}[t.state]
            side = 1 if x >= cx - 1 else -1
            self.text(x + side * (r + px(8)), y, label, 12, theme.MUTED,
                      anchor="w" if side > 0 else "e")

        self.text(cx, cy - px(6), str(m.shared["meals"]), 22, bold=True)
        self.text(cx, cy + px(14), "meals", 11, theme.MUTED)
