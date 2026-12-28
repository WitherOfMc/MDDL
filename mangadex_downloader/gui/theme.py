"""Light (the system's own look) and dark colours, plus the window icon"""

import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

HERE = Path(__file__).parent

BG, FIELD, BUTTON, ACTIVE = "#1e1e24", "#2a2a32", "#353540", "#45455a"
TEXT, DIM, ACCENT = "#e8e8ee", "#7c7c88", "#4f46e5"


def set_icon(root):
    try:
        if sys.platform == "win32":
            root.iconbitmap(default=str(HERE / "icon.ico"))
        else:
            root.iconphoto(True, tk.PhotoImage(file=str(HERE / "icon.png")))
    except tk.TclError:
        pass  # a missing icon should not stop the app


class Theme:
    def __init__(self, root, texts, comboboxes):
        self.root = root
        self.texts = texts
        self.comboboxes = comboboxes
        self.style = ttk.Style(root)
        self.native = self.style.theme_use()
        self.root_bg = root.cget("background")
        self.text_colors = [
            {
                k: t.cget(k)
                for k in (
                    "background",
                    "foreground",
                    "highlightbackground",
                    "highlightcolor",
                )
            }
            for t in texts
        ]

    def apply(self, dark):
        if dark:
            # Native Windows themes ignore most colours, "clam" does not
            self.style.theme_use("clam")
            self._configure_dark()
        else:
            self.style.theme_use(self.native)

        self.root.configure(background=BG if dark else self.root_bg)
        for text, original in zip(self.texts, self.text_colors):
            colors = original
            if dark:
                colors = {
                    "background": FIELD,
                    "foreground": TEXT,
                    "highlightbackground": BUTTON,
                    "highlightcolor": ACCENT,
                }
            text.configure(**colors)
        for box in self.comboboxes:
            self._color_dropdown(box, dark)
        self._color_title_bar(dark)

    def _configure_dark(self):
        s = self.style
        s.configure(
            ".",
            background=BG,
            foreground=TEXT,
            fieldbackground=FIELD,
            bordercolor=BUTTON,
            lightcolor=BG,
            darkcolor=BG,
            troughcolor=FIELD,
            insertcolor=TEXT,
            selectbackground=ACCENT,
            selectforeground=TEXT,
        )
        s.map(".", foreground=[("disabled", DIM)])
        for name in ("TButton", "Treeview.Heading"):
            s.configure(name, background=BUTTON, foreground=TEXT)
            s.map(name, background=[("disabled", BG), ("active", ACTIVE)])
        s.configure("Treeview", background=FIELD, fieldbackground=FIELD)
        s.map(
            "Treeview",
            background=[("selected", ACCENT)],
            foreground=[("selected", TEXT)],
        )
        s.map("TCheckbutton", background=[("active", BG)])
        s.configure("TCheckbutton", indicatorbackground=FIELD, indicatorforeground=TEXT)
        s.map("TCombobox", fieldbackground=[("readonly", FIELD)])
        s.configure("TCombobox", arrowcolor=TEXT, background=BUTTON)
        s.configure("TScrollbar", background=BUTTON, arrowcolor=TEXT)
        s.map("TScrollbar", background=[("active", ACTIVE)])
        s.configure("Horizontal.TProgressbar", background=ACCENT)

    def _color_dropdown(self, box, dark):
        """The drop-down list of a combobox is a plain Tk widget, not a themed one"""
        popdown = self.root.tk.eval(f"ttk::combobox::PopdownWindow {box}")
        listbox = f"{popdown}.f.l"
        colors = (
            (FIELD, TEXT, ACCENT, TEXT)
            if dark
            else ("white", "black", "#0078d7", "white")
        )
        self.root.tk.call(
            listbox,
            "configure",
            "-background",
            colors[0],
            "-foreground",
            colors[1],
            "-selectbackground",
            colors[2],
            "-selectforeground",
            colors[3],
        )

    def _color_title_bar(self, dark):
        if sys.platform != "win32":
            return
        try:
            import ctypes

            self.root.update_idletasks()
            window = ctypes.windll.user32.GetParent(self.root.winfo_id())
            value = ctypes.c_int(dark)
            # 20 is "use immersive dark mode", 19 on older Windows 10 builds
            for attribute in (20, 19):
                if not ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    window, attribute, ctypes.byref(value), ctypes.sizeof(value)
                ):
                    break
            # Windows 10 only repaints the title bar when the window changes
            if self.root.winfo_viewable():
                alpha = self.root.attributes("-alpha")
                self.root.attributes("-alpha", 0.99)
                self.root.attributes("-alpha", alpha)
        except (AttributeError, OSError):
            pass
