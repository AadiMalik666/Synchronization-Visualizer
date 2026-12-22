"""Timeline of thread states and the strategy comparison chart."""
import tkinter as tk

import theme
from theme import px, font


class Timeline(tk.Canvas):
    """Gantt chart: one row per thread, coloured by state."""
    WINDOW = 15000            # simulated ms visible in the live view

    def __init__(self, parent):
        super().__init__(parent, bg=theme.CARD, highlightthickness=0)
        self.show_all = tk.BooleanVar(value=False)

    def draw(self, model):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        x = px(12)
        for fill, _, label in theme.STATE.values():
            self.create_rectangle(x, px(9), x + px(12), px(21), fill=fill,
                                  outline="")
            item = self.create_text(x + px(18), px(15), text=label,
                                    anchor="w", fill=theme.MUTED,
                                    font=font(12))
            x = self.bbox(item)[2] + px(18)
        if model is None:
            self.create_text(w / 2, h / 2, fill=theme.MUTED, font=font(13),
                             text="The timeline appears when a simulation "
                                  "runs.")
            return

        left, right, top, bottom = px(52), w - px(14), px(32), h - px(24)
        if self.show_all.get():
            t0, t1 = 0.0, max(model.now, 1000.0)
        else:
            t1 = max(model.now, self.WINDOW)
            t0 = t1 - self.WINDOW
        scale = (right - left) / (t1 - t0)

        step = next((s for s in (1000, 2000, 5000, 10000, 30000, 60000,
                                 300000, 600000)
                     if s * scale >= px(56)), 3600000)
        tick = -(-int(t0) // step) * step          # round up to a full step
        while tick <= t1:
            gx = left + (tick - t0) * scale
            self.create_line(gx, top, gx, bottom, fill=theme.LINE)
            self.create_text(gx, bottom + px(11), text="%d s" % (tick / 1000),
                             fill=theme.MUTED, font=font(11))
            tick += step

        gap = (bottom - top) / len(model.threads)
        bar = max(px(3), gap * 0.68)
        for i, t in enumerate(model.threads):
            y = top + gap * (i + 0.5)
            self.create_text(left - px(8), y, text=t.name, anchor="e",
                             fill=theme.INK, font=font(12, True))
            current = (t.since, model.now, t.state)
            for a, b, state in reversed(t.segments + [current]):
                if b < t0:
                    break                 # older segments are off-screen
                x1 = left + (max(a, t0) - t0) * scale
                x2 = left + (b - t0) * scale
                if x2 - x1 >= 0.5:
                    self.create_rectangle(x1, y - bar / 2, x2, y + bar / 2,
                                          fill=theme.STATE[state][0],
                                          outline="")


class ComparisonChart(tk.Canvas):
    """Small bar charts, one per metric, sharing the strategy labels."""

    def __init__(self, parent):
        super().__init__(parent, bg=theme.CARD, highlightthickness=0)
        self.message = ("Press “Run comparison” to test every "
                        "strategy with the current settings.")
        self.metrics = []      # (title, unit format, [value, ...])
        self.rows = []         # (strategy title, remark)
        self.bind("<Configure>", lambda e: self.draw())

    def set_message(self, text):
        self.message, self.metrics = text, []
        self.draw()

    def set_results(self, rows, metrics):
        self.rows, self.metrics, self.message = rows, metrics, ""
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if not self.metrics:
            self.create_text(w / 2, h / 2, text=self.message, width=w * 0.8,
                             fill=theme.MUTED, font=font(13))
            return
        left, top = px(170), px(34)
        col = (w - left) / len(self.metrics)
        gap = min(px(48), (h - top - px(8)) / len(self.rows))
        for i, (title, remark) in enumerate(self.rows):
            y = top + gap * (i + 0.5)
            self.create_text(px(12), y - (px(7) if remark else 0),
                             text=title, anchor="w", fill=theme.INK,
                             font=font(12, True))
            if remark:
                self.create_text(px(12), y + px(8), text=remark, anchor="w",
                                 fill=theme.ALERT, font=font(11))
        for c, (title, fmt, values) in enumerate(self.metrics):
            x0 = left + col * c
            self.create_text(x0, px(15), text=title, anchor="w",
                             fill=theme.MUTED, font=font(12, True))
            peak = max(values + [1e-9])
            room = col - px(78)            # leave space for the value
            self.create_line(x0, top, x0, top + gap * len(self.rows),
                             fill=theme.LINE)
            for i, v in enumerate(values):
                y = top + gap * (i + 0.5)
                length = room * v / peak
                if length >= 1:
                    self.create_rectangle(x0, y - px(8), x0 + length,
                                          y + px(8), fill=theme.ACCENT,
                                          outline="")
                self.create_text(x0 + length + px(6), y, text=fmt % v,
                                 anchor="w", fill=theme.INK, font=font(12))
