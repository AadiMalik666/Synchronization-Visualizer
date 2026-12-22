"""Colours, fonts and ttk styling shared by the whole interface."""
import tkinter.font as tkfont
from tkinter import ttk

BG = "#F3F5F8"          # window
CARD = "#FFFFFF"        # panels and canvases
LINE = "#D7DDE5"        # borders and grid lines
INK = "#1D2733"         # main text
MUTED = "#5E6B7A"       # secondary text
ACCENT = "#1F5FA8"      # buttons, selection, bars
HEADER = "#14263B"
ALERT = "#C62F2F"
ALERT_BG = "#FCE9E9"

STATE = {               # thread state -> (fill, text on that fill, label)
    "working": ("#6F8CAB", "#FFFFFF", "Working"),
    "waiting": ("#F0B437", "#2B2000", "Waiting"),
    "critical": ("#17845A", "#FFFFFF", "Critical section"),
    "exiting": ("#A79BC4", "#1D1730", "Leaving"),
}

_scale = 1.0
_sans = "TkDefaultFont"
_mono = "TkFixedFont"


def px(n):
    """Convert a design size to pixels on this display."""
    return max(1, int(round(n * _scale)))


def font(size=13, bold=False, mono=False):
    # A negative size means pixels, so text and layout scale together.
    return (_mono if mono else _sans, -px(size), "bold" if bold else "normal")


def setup(root):
    global _scale, _sans, _mono
    _scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
    # Never let the design grow larger than the screen.
    _scale = min(_scale, root.winfo_screenwidth() / 1240.0,
                 root.winfo_screenheight() / 800.0)
    _scale = max(0.8, _scale)
    families = set(tkfont.families(root))

    def pick(names, default):
        return next((n for n in names if n in families), default)

    _sans = pick(("Segoe UI", "Ubuntu", "Noto Sans", "DejaVu Sans"),
                 tkfont.nametofont("TkDefaultFont").actual("family"))
    _mono = pick(("Consolas", "Ubuntu Mono", "DejaVu Sans Mono"),
                 tkfont.nametofont("TkFixedFont").actual("family"))

    root.configure(bg=BG)
    root.option_add("*TCombobox*Listbox.font", font(13))
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=BG, foreground=INK, font=font(13),
                bordercolor=LINE, lightcolor=CARD, darkcolor=LINE,
                troughcolor="#E3E8EE", focuscolor=ACCENT)
    s.configure("Card.TFrame", background=CARD)
    s.configure("Card.TLabel", background=CARD)
    s.configure("Muted.TLabel", background=CARD, foreground=MUTED,
                font=font(12))
    s.configure("Title.TLabel", background=CARD, font=font(13, True))
    s.configure("Card.TCheckbutton", background=CARD)
    s.map("Card.TCheckbutton", background=[("active", CARD)])
    s.configure("Card.Horizontal.TScale", background=CARD)

    s.configure("TButton", padding=(px(10), px(6)), background=CARD,
                relief="raised", borderwidth=1, bordercolor="#B4BFCC",
                darkcolor=CARD)
    s.map("TButton", background=[("disabled", BG), ("active", "#E8EEF6")],
          foreground=[("disabled", "#9AA5B1")])
    s.configure("Primary.TButton", background=ACCENT, foreground="#FFFFFF",
                font=font(13, True), relief="flat")
    s.map("Primary.TButton",
          background=[("disabled", "#B9C7D8"), ("active", "#184C87")],
          foreground=[("disabled", "#FFFFFF")])
    s.configure("Problem.Toolbutton", background=CARD, anchor="w",
                padding=(px(10), px(7)), relief="flat")
    s.map("Problem.Toolbutton",
          background=[("selected", "#DFEAF7"), ("active", "#EEF3F9")],
          foreground=[("selected", ACCENT)])

    s.configure("TNotebook", background=BG, borderwidth=0)
    s.configure("TNotebook.Tab", padding=(px(14), px(6)), background=BG,
                foreground=MUTED)
    # clam shifts the selected tab unless every state has equal padding.
    s.map("TNotebook.Tab", padding=[("selected", (px(14), px(6)))],
          expand=[("selected", (0, 0, 0, 0))], background=[("selected", CARD)],
          foreground=[("selected", INK)])
    s.configure("TCombobox", padding=px(4), fieldbackground=CARD,
                arrowsize=px(14))
    s.map("TCombobox", fieldbackground=[("readonly", CARD)],
          selectbackground=[("readonly", CARD)],
          selectforeground=[("readonly", INK)])
    s.configure("Treeview", rowheight=px(24), background=CARD,
                fieldbackground=CARD, borderwidth=0)
    s.configure("Treeview.Heading", font=font(12, True), background=BG,
                relief="flat", padding=px(4))
    s.map("Treeview", background=[("selected", "#DFEAF7")],
          foreground=[("selected", INK)])
