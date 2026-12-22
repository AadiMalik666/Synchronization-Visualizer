#!/usr/bin/env python3
"""Synchronization Visualizer - graphical front end.

This program only draws. Threads, semaphores and monitors run in the C
engine (build/syncviz), which reports each operation as a JSON event."""
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import catalog
import engine
import theme
from charts import ComparisonChart, Timeline
from model import Model
from scenes import Scene
from theme import font, px

FRAME_MS = 33
LOG_LIMIT = 3000
TEAM = [("Muhammad Zia Ullah", "01-134242-155"),
        ("Abdul Ahad Razaq", "01-134242-154"),
        ("Muhammad Abdullah", "01-134242-058")]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        theme.setup(self)
        self.title("Synchronization Visualizer")
        self.geometry("%dx%d" % (px(1220), px(760)))
        self.minsize(px(1040), px(680))

        self.engine = None
        self.model = None
        self.paused = False
        self.last_trace = []
        self.compare_results = queue.Queue()
        self.params = {}               # engine option -> IntVar

        self.problem = tk.StringVar(value="pc")
        self.strategy = tk.StringVar()
        self.speed = tk.DoubleVar(value=1.0)
        self.force = tk.BooleanVar(value=True)

        self._build_header()
        body = ttk.Frame(self, padding=px(10))
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        self._build_controls(body)
        self._build_centre(body)
        self._build_side(body)

        self._problem_changed()
        self._update_buttons()
        self.protocol("WM_DELETE_WINDOW", self._quit)
        self.bind("<F5>", lambda e: self.start())
        self.bind("<F6>", lambda e: self.toggle_pause())
        self.bind("<F7>", lambda e: self.step())
        self.bind("<F8>", lambda e: self.stop())
        self.after(FRAME_MS, self._frame)

    # ---- layout ---------------------------------------------------------

    def _build_header(self):
        bar = tk.Frame(self, bg=theme.HEADER)
        bar.pack(fill="x")
        tk.Label(bar, text="Synchronization Visualizer", bg=theme.HEADER,
                 fg="#FFFFFF", font=font(18, True)).pack(
            side="left", padx=px(16), pady=px(9))
        tk.Label(bar, text="Operating Systems semester project",
                 bg=theme.HEADER, fg="#B7C6D8", font=font(13)).pack(
            side="left")
        tk.Button(bar, text="About", command=self._about, bg=theme.HEADER,
                  fg="#FFFFFF", activebackground="#24405F",
                  activeforeground="#FFFFFF", relief="flat", bd=0,
                  font=font(13), padx=px(12)).pack(side="right", padx=px(8))

    @staticmethod
    def _card(parent, **grid):
        outer = tk.Frame(parent, bg=theme.LINE)
        outer.grid(**grid)
        inner = ttk.Frame(outer, style="Card.TFrame", padding=px(12))
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        return inner

    def _build_controls(self, body):
        card = self._card(body, row=0, column=0, sticky="ns")
        width = px(236)
        ttk.Frame(card, style="Card.TFrame", width=width, height=1).pack()

        # Buttons are packed from the bottom so they always stay visible.
        buttons = ttk.Frame(card, style="Card.TFrame")
        buttons.pack(side="bottom", fill="x")
        buttons.columnconfigure((0, 1), weight=1, uniform="b")
        self.start_btn = ttk.Button(buttons, style="Primary.TButton",
                                    command=self.start)
        self.pause_btn = ttk.Button(buttons, command=self.toggle_pause)
        self.step_btn = ttk.Button(buttons, text="Step (F7)",
                                   command=self.step)
        self.stop_btn = ttk.Button(buttons, text="Stop (F8)",
                                   command=self.stop)
        self.save_btn = ttk.Button(buttons, text="Save log…",
                                   command=self._save)
        self.start_btn.grid(row=0, column=0, columnspan=2, sticky="ew")
        for button, row, col in ((self.pause_btn, 1, 0),
                                 (self.step_btn, 1, 1),
                                 (self.stop_btn, 2, 0),
                                 (self.save_btn, 2, 1)):
            button.grid(row=row, column=col, sticky="ew", pady=(px(5), 0),
                        padx=(px(5) if col else 0, 0))

        speed = ttk.Frame(card, style="Card.TFrame")
        speed.pack(side="bottom", fill="x", pady=(px(4), px(8)))
        self.speed_label = self._value_row(speed, "Speed", "1.0x")
        ttk.Scale(speed, from_=0.2, to=5.0, variable=self.speed,
                  style="Card.Horizontal.TScale",
                  command=self._speed_changed).pack(fill="x")

        ttk.Label(card, text="Problem", style="Title.TLabel").pack(anchor="w")
        for key, info in catalog.PROBLEMS.items():
            ttk.Radiobutton(card, text=info["title"], value=key,
                            variable=self.problem,
                            style="Problem.Toolbutton",
                            command=self._problem_changed).pack(
                fill="x", pady=1)

        ttk.Label(card, text="Strategy", style="Title.TLabel").pack(
            anchor="w", pady=(px(10), px(3)))
        self.strategy_box = ttk.Combobox(card, state="readonly",
                                         font=font(13))
        self.strategy_box.pack(fill="x")
        self.strategy_box.bind("<<ComboboxSelected>>",
                               lambda e: self._strategy_changed())
        self.summary = ttk.Label(card, style="Muted.TLabel",
                                 wraplength=width)
        self.summary.pack(anchor="w", pady=(px(5), px(6)))

        self.param_frame = ttk.Frame(card, style="Card.TFrame")
        self.param_frame.pack(fill="x")

    @staticmethod
    def _value_row(parent, name, value):
        """A line with a name on the left and a value on the right."""
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text=name, style="Muted.TLabel").pack(side="left")
        label = ttk.Label(row, text=value, style="Card.TLabel",
                          font=font(12, True))
        label.pack(side="right")
        return label

    def _build_centre(self, body):
        centre = ttk.Frame(body)
        centre.grid(row=0, column=1, sticky="nsew", padx=px(10))
        centre.columnconfigure(0, weight=1)
        centre.rowconfigure(1, weight=3)
        centre.rowconfigure(2, weight=2)

        self.banner = tk.Label(centre, anchor="w", font=font(13, True),
                               padx=px(12), pady=px(7))
        self.banner.grid(row=0, column=0, sticky="ew", pady=(0, px(6)))
        self.scene = Scene(centre)
        self.scene.grid(row=1, column=0, sticky="nsew")

        self.tabs = ttk.Notebook(centre, height=px(250))
        self.tabs.grid(row=2, column=0, sticky="nsew", pady=(px(8), 0))
        self._build_timeline_tab()
        self._build_code_tab()
        self._build_log_tab()
        self._build_stats_tab()
        self._build_compare_tab()

    def _tab(self, title):
        frame = ttk.Frame(self.tabs, style="Card.TFrame", padding=px(6))
        self.tabs.add(frame, text=title)
        return frame

    def _build_timeline_tab(self):
        self.timeline_tab = self._tab("Timeline")
        self.timeline = Timeline(self.timeline_tab)
        ttk.Checkbutton(self.timeline_tab, text="Show whole run",
                        style="Card.TCheckbutton",
                        variable=self.timeline.show_all).pack(
            side="bottom", anchor="e")
        self.timeline.pack(fill="both", expand=True)

    def _build_code_tab(self):
        self.code_tab = self._tab("Code")
        row = ttk.Frame(self.code_tab, style="Card.TFrame")
        row.pack(fill="x", pady=(0, px(4)))
        ttk.Label(row, text="Follow thread", style="Muted.TLabel").pack(
            side="left")
        self.follow = ttk.Combobox(row, state="readonly", width=8,
                                   font=font(13))
        self.follow.pack(side="left", padx=px(8))
        self.code_status = ttk.Label(row, style="Card.TLabel")
        self.code_status.pack(side="left")
        self.code = self._text(self.code_tab)
        for state, (fill, ink, _) in theme.STATE.items():
            self.code.tag_configure(state, background=fill, foreground=ink)

    def _build_log_tab(self):
        self.log = self._text(self._tab("Event log"))
        for state in theme.STATE:
            color = {"waiting": "#946300", "critical": "#0F6B47",
                     "exiting": "#6A5C93"}.get(state, theme.INK)
            self.log.tag_configure(state, foreground=color)
        self.log.tag_configure("alert", foreground=theme.ALERT,
                               font=font(13, True, True))

    @staticmethod
    def _text(parent):
        box = tk.Text(parent, font=font(13, mono=True), bg=theme.CARD,
                      fg=theme.INK, relief="flat", wrap="none", height=5,
                      state="disabled", highlightthickness=0, padx=px(6))
        scroll = ttk.Scrollbar(parent, command=box.yview)
        box.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        box.pack(fill="both", expand=True)
        return box

    def _build_stats_tab(self):
        self.stats_tab = self._tab("Statistics")
        columns = [("name", "Thread", 70), ("role", "Role", 100),
                   ("state", "State", 120), ("ops", "Entries", 70),
                   ("avg", "Avg wait (ms)", 110),
                   ("max", "Longest wait (ms)", 130)]
        self.stats = ttk.Treeview(self.stats_tab, show="headings", height=5,
                                  columns=[c[0] for c in columns])
        for key, title, width in columns:
            side = "e" if key in ("ops", "avg", "max") else "w"
            self.stats.heading(key, text=title, anchor=side)
            self.stats.column(key, width=px(width), anchor=side)
        scroll = ttk.Scrollbar(self.stats_tab, command=self.stats.yview)
        self.stats.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.stats.pack(fill="both", expand=True)

    def _build_compare_tab(self):
        tab = self._tab("Compare")
        row = ttk.Frame(tab, style="Card.TFrame")
        row.pack(fill="x")
        self.compare_btn = ttk.Button(row, text="Run comparison",
                                      command=self.compare)
        self.compare_btn.pack(side="left")
        ttk.Label(row, style="Muted.TLabel",
                  text="  20 simulated seconds for each strategy").pack(
            side="left")
        self.chart = ComparisonChart(tab)
        self.chart.pack(fill="both", expand=True)

    def _build_side(self, body):
        card = self._card(body, row=0, column=2, sticky="ns")
        ttk.Label(card, text="Live metrics", style="Title.TLabel").pack(
            anchor="w")
        self.metrics = {}
        for key, name in (("time", "Simulated time"),
                          ("ops", "Critical sections"),
                          ("rate", "Throughput"),
                          ("wait", "Average wait"),
                          ("bad", "Anomalies")):
            self.metrics[key] = self._value_row(card, name, "–")
        ttk.Label(card, text="Synchronization objects",
                  style="Title.TLabel").pack(anchor="w",
                                             pady=(px(14), px(4)))
        self.objects = tk.Canvas(card, bg=theme.CARD, width=px(206),
                                 highlightthickness=0)
        self.objects.pack(fill="both", expand=True)

    # ---- settings -------------------------------------------------------

    def _problem_changed(self):
        info = catalog.PROBLEMS[self.problem.get()]
        self.strategy_box["values"] = [s[0] for s in
                                       info["strategies"].values()]
        self.strategy_box.current(0)
        for child in self.param_frame.winfo_children():
            child.destroy()
        self.params = {}
        for param in info["params"]:
            self._add_param(*param)
        if self.problem.get() == "dp":
            ttk.Checkbutton(self.param_frame, style="Card.TCheckbutton",
                            text="Everyone gets hungry together",
                            variable=self.force).pack(anchor="w",
                                                      pady=px(4))
        self._strategy_changed()

    def _add_param(self, option, name, low, high, default, step):
        var = tk.IntVar(value=default)
        label = self._value_row(self.param_frame, name, str(default))

        def moved(raw):
            value = int(round(float(raw) / step)) * step
            var.set(value)
            label.configure(text=str(value))

        ttk.Scale(self.param_frame, from_=low, to=high, value=default,
                  style="Card.Horizontal.TScale", command=moved).pack(
            fill="x", pady=(0, px(3)))
        self.params[option] = var

    def _strategy_changed(self):
        info = catalog.PROBLEMS[self.problem.get()]["strategies"]
        key = list(info)[self.strategy_box.current()]
        self.strategy.set(key)
        self.summary.configure(text=info[key][2])
        self.strategy_box.selection_clear()

    def _speed_changed(self, _value):
        self.speed_label.configure(text="%.1fx" % self.speed.get())
        if self.engine:
            self.engine.send("speed %.2f" % self.speed.get())

    def _arguments(self, strategy):
        args = [self.problem.get(), "--strategy", strategy]
        for option, var in self.params.items():
            args += [option, str(var.get())]
        if self.problem.get() == "dp" and self.force.get():
            args.append("--force-deadlock")
        return args

    # ---- running a simulation -------------------------------------------

    def start(self):
        self._close_engine()
        self.model = None
        self.paused = False
        self.scene.reset()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        try:
            self.engine = engine.Engine(
                self._arguments(self.strategy.get())
                + ["--duration", "0", "--speed", "%.2f" % self.speed.get()])
        except OSError as error:
            self.missing_engine(error)
        self._update_buttons()

    def toggle_pause(self):
        if self.engine:
            self.paused = not self.paused
            self.engine.send("pause" if self.paused else "resume")
            self._update_buttons()

    def step(self):
        if self.engine:
            self.paused = True
            self.engine.send("step")
            self._update_buttons()

    def stop(self):
        if self.engine:
            self.engine.send("stop")

    def _close_engine(self):
        if self.engine:
            self.last_trace = self.engine.raw
            self.engine.close()
            self.engine = None

    def missing_engine(self, error):
        messagebox.showerror(
            "Engine not available",
            "The C engine could not be started.\n\nBuild it first with "
            "“make” (Linux) or run_windows.bat (Windows).\n\n%s"
            % error, parent=self)

    def _update_buttons(self):
        running = self.engine is not None
        for button in (self.pause_btn, self.step_btn, self.stop_btn):
            button.state(["!disabled" if running else "disabled"])
        self.start_btn.configure(text="Restart (F5)" if running
                                 else "Start (F5)")
        self.pause_btn.configure(text="Resume (F6)" if self.paused
                                 else "Pause (F6)")
        self.save_btn.state(["!disabled" if running or self.last_trace
                             else "disabled"])

    # ---- frame loop -----------------------------------------------------

    def _frame(self):
        try:
            self._read_events()
            self._read_comparison()
            self.scene.draw(self.model)
            self._draw_banner()
            self._draw_side()
            tab = self.tabs.nametowidget(self.tabs.select())
            if tab is self.timeline_tab:
                self.timeline.draw(self.model)
            elif tab is self.code_tab:
                self._draw_code()
            elif tab is self.stats_tab:
                self._draw_stats()
        finally:
            self.after(FRAME_MS, self._frame)

    def _read_events(self):
        if not self.engine:
            return
        lines = []
        for _ in range(500):           # keep the window responsive
            try:
                e = self.engine.events.get_nowait()
            except queue.Empty:
                break
            if e is None:
                self._close_engine()
                self.paused = False
                self._update_buttons()
                break
            if e["ev"] == "start":
                self._new_model(e)
            elif e["ev"] == "error":
                lines.append((e["text"] + "\n", "alert"))
            else:
                self.model.apply(e)
                line = self._log_line(e)
                if line:
                    lines.append(line)
        self._append_log(lines)

    def _new_model(self, event):
        self.model = Model(event)
        names = [t.name for t in self.model.threads]
        self.follow["values"] = names
        if self.follow.get() not in names:
            self.follow.set(names[0])
        self.stats.delete(*self.stats.get_children())
        for name in names:
            self.stats.insert("", "end", iid=name)

    def _log_line(self, e):
        if e["ev"] == "op":
            return ("%8.3f s  %-4s %-11s %-11s %s\n" % (
                e["t"] / 1000, self.model.threads[e["tid"]].name, e["op"],
                e["obj"], e["note"]), e["state"])
        if e["ev"] == "anomaly":
            return ("%8.3f s  %-4s %s: %s\n" % (
                e["t"] / 1000, self.model.threads[e["tid"]].name,
                e["kind"].replace("_", " ").upper(), e["note"]), "alert")
        return None

    def _append_log(self, lines):
        if not lines:
            return
        at_end = self.log.yview()[1] > 0.99    # do not fight the scrollbar
        self.log.configure(state="normal")
        for text, tag in lines:
            self.log.insert("end", text, tag)
        extra = int(self.log.index("end-1c").split(".")[0]) - LOG_LIMIT
        if extra > 0:
            self.log.delete("1.0", "%d.0" % (extra + 1))
        self.log.configure(state="disabled")
        if at_end:
            self.log.see("end")

    # ---- drawing --------------------------------------------------------

    def _draw_banner(self):
        m = self.model
        bg, fg = "#E4EBF3", theme.INK
        if m is None:
            text = "Ready"
        else:
            info = catalog.PROBLEMS[m.problem]
            text = "%s – %s" % (info["title"],
                                     info["strategies"][m.strategy][0])
            if m.deadlock:
                bg, fg = theme.ALERT_BG, theme.ALERT
                text = "DEADLOCK   " + m.deadlock.replace("->", "→")
            elif m.anomalies:
                bg, fg = theme.ALERT_BG, theme.ALERT
                _, name, kind, note = m.anomalies[-1]
                text = "RACE CONDITION   %s by %s: %s" % (
                    kind.replace("_", " "), name, note)
            elif m.finished:
                text += "   (stopped)"
            elif self.paused:
                text += "   (paused)"
        self.banner.configure(text=text, bg=bg, fg=fg)

    def _draw_side(self):
        m = self.model
        if m is None:
            return
        self.metrics["time"].configure(text="%.1f s" % (m.now / 1000))
        self.metrics["ops"].configure(text=str(m.total_ops))
        self.metrics["rate"].configure(text="%.2f /s" % m.throughput)
        self.metrics["wait"].configure(text="%.0f ms" % m.average_wait)
        self.metrics["bad"].configure(
            text=str(len(m.anomalies)),
            foreground=theme.ALERT if m.anomalies else theme.INK)

        c = self.objects
        c.delete("all")
        w = c.winfo_width()
        if not m.objects:
            c.create_text(0, px(4), anchor="nw", width=w, font=font(12),
                          fill=theme.MUTED,
                          text="None. This strategy does not protect the "
                               "buffer.")
            return
        row = min(px(44), (c.winfo_height() - 1) / len(m.objects))
        for i, (obj, value) in enumerate(zip(m.objects, m.values)):
            mid = row * (i + 0.5)
            kind = obj["kind"]
            if kind == "condition":
                shown, busy = "%d waiting" % value, value > 0
            elif kind == "mutex":
                shown, busy = "free" if value else "locked", not value
            else:
                shown, busy = str(value), value == 0
            fill, ink = (theme.STATE["waiting"][:2] if busy
                         else ("#E4EBF3", theme.INK))
            tall = row >= px(36)
            c.create_text(0, mid - (px(8) if tall else 0), text=obj["name"],
                          anchor="w", fill=theme.INK, font=font(13, True))
            if tall:
                c.create_text(0, mid + px(9), text=kind, anchor="w",
                              fill=theme.MUTED, font=font(11))
            half = min(px(13), row / 2 - 2)
            c.create_rectangle(w - px(82), mid - half, w - 1, mid + half,
                               fill=fill, outline="")
            c.create_text(w - px(41), mid, text=shown, fill=ink,
                          font=font(12, True))

    def _draw_code(self):
        m = self.model
        if m is None:
            return
        thread = next((t for t in m.threads if t.name == self.follow.get()),
                      m.threads[0])
        lines = catalog.PROBLEMS[m.problem]["strategies"][m.strategy][1][
            thread.role]
        content = "\n".join(text for text, _ in lines)
        if self.code.get("1.0", "end-1c") != content:
            self.code.configure(state="normal")
            self.code.delete("1.0", "end")
            self.code.insert("1.0", content)
            self.code.configure(state="disabled")
        at = catalog.current_line(lines, thread.path)
        for state in theme.STATE:
            self.code.tag_remove(state, "1.0", "end")
        if thread.path:
            self.code.tag_add(thread.state, "%d.0" % (at + 1),
                              "%d.0" % (at + 2))
            self.code.see("%d.0" % (at + 1))
        self.code_status.configure(text="%s, last step: %s %s" % (
            theme.STATE[thread.state][2], thread.op.replace("_", " "),
            thread.obj))

    def _draw_stats(self):
        m = self.model
        if m is None:
            return
        for t in m.threads:
            self.stats.item(t.name, values=(
                t.name, t.role, theme.STATE[t.state][2], t.ops,
                "%.0f" % t.average_wait(m.now),
                "%.0f" % t.longest_wait(m.now)))

    # ---- comparison -----------------------------------------------------

    def compare(self):
        if not engine.available():
            self.missing_engine("File not found: " + engine.EXE)
            return
        problem = self.problem.get()
        jobs = [(key, self._arguments(key)
                 + ["--duration", "20000", "--speed", "5"])
                for key in catalog.PROBLEMS[problem]["strategies"]]
        self.compare_btn.state(["disabled"])
        self.chart.set_message("Running all strategies, about 4 "
                               "seconds…")
        threading.Thread(target=self._compare_worker, args=(problem, jobs),
                         daemon=True).start()

    def _compare_worker(self, problem, jobs):
        results = {}

        def run(key, args):
            try:
                results[key] = engine.run_summary(args)
            except (OSError, RuntimeError, ValueError) as error:
                results[key] = error

        workers = [threading.Thread(target=run, args=job) for job in jobs]
        for t in workers:
            t.start()
        for t in workers:
            t.join()
        # Tk is not thread-safe: hand the results to the frame loop.
        self.compare_results.put((problem, results))

    def _read_comparison(self):
        try:
            problem, results = self.compare_results.get_nowait()
        except queue.Empty:
            return
        self.compare_btn.state(["!disabled"])
        failed = [r for r in results.values() if isinstance(r, Exception)]
        if failed:
            self.chart.set_message("The comparison failed: %s" % failed[0])
            return

        rows, runs = [], []
        for key, info in catalog.PROBLEMS[problem]["strategies"].items():
            r = results[key]
            remark = ""
            if r["deadlock"]:
                remark = "deadlock"
            elif r["anomalies"]:
                remark = "%d race errors" % r["anomalies"]
            rows.append((info[0], remark))
            runs.append(r)

        def average(run, role=None):
            group = [t for t in run["threads"] if role in (None, t["role"])]
            waits = sum(t["waits"] for t in group)
            total = sum(t["wait_total"] for t in group)
            return total / waits if waits else 0.0

        metrics = [("Entries per second", "%.2f",
                    [r["throughput"] for r in runs])]
        if problem == "rw":
            metrics += [("Avg reader wait", "%.0f ms",
                         [average(r, "reader") for r in runs]),
                        ("Avg writer wait", "%.0f ms",
                         [average(r, "writer") for r in runs])]
        else:
            metrics.append(("Average wait", "%.0f ms",
                            [average(r) for r in runs]))
        metrics.append(("Longest wait", "%.0f ms",
                        [max(t["wait_max"] for t in r["threads"])
                         for r in runs]))
        self.chart.set_results(rows, metrics)

    # ---- other actions --------------------------------------------------

    def _save(self):
        trace = list(self.engine.raw if self.engine else self.last_trace)
        path = filedialog.asksaveasfilename(
            parent=self, defaultextension=".jsonl",
            initialfile="syncviz_trace.jsonl",
            filetypes=[("JSON lines", "*.jsonl"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.writelines(trace)
        except OSError as error:
            messagebox.showerror("Could not save", str(error), parent=self)

    def _about(self):
        members = "\n".join("%s  (%s)" % m for m in TEAM)
        messagebox.showinfo(
            "About",
            "Synchronization Visualizer\n\nReal POSIX threads run in a C "
            "engine; this window shows what they do.\n\nGroup members\n"
            + members, parent=self)

    def _quit(self):
        self._close_engine()
        self.destroy()


def main():
    if os.name == "nt":
        import ctypes
        try:                            # sharp text on high-DPI screens
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    try:
        app = App()
    except tk.TclError as error:
        sys.exit("Cannot open a window: %s" % error)
    if not engine.available():
        app.after(300, lambda: app.missing_engine("File not found: "
                                                  + engine.EXE))
    app.mainloop()


if __name__ == "__main__":
    main()
