"""Tkinter window: search, tick chapters, download"""

import logging
import os
import queue
import sys
import threading
import tkinter as tk
from collections import Counter
from tkinter import filedialog, messagebox, ttk

from . import backend, settings
from .theme import Theme, set_icon

CHECKED, UNCHECKED = "\u2611", "\u2610"


class _QueueLogHandler(logging.Handler):
    def __init__(self, post):
        super().__init__(logging.INFO)
        self.post = post

    def emit(self, record):
        self.post("log", self.format(record))


class App:
    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.languages = backend.languages()

        self.results = []
        self.manga = None
        self.chapters = {}  # id -> Chapter, in display order
        self.checked = set()
        self.listed_language = None
        self.search_request = 0
        self.chapter_request = 0
        self.downloading = False
        self.settings = settings.load()

        root.title("MangaDex Downloader")
        set_icon(root)
        root.geometry("1100x700")
        root.minsize(900, 560)
        root.protocol("WM_DELETE_WINDOW", self.close)

        self._build()
        self._update_buttons()
        self.theme = Theme(root, [self.log], self.comboboxes)
        self.theme.apply(self.dark.get())

        log = logging.getLogger("mangadex_downloader")
        log.setLevel(logging.INFO)
        log.addHandler(_QueueLogHandler(self.post))

        self._poll()

    # Layout

    def _build(self):
        self.comboboxes = []
        top = ttk.Frame(self.root, padding=8)
        top.pack(fill="x")

        self.query = tk.StringVar()
        entry = ttk.Entry(top, textvariable=self.query)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda e: self.search())
        entry.focus_set()

        self.language = tk.StringVar(value="English")
        combo = ttk.Combobox(
            top,
            textvariable=self.language,
            values=list(self.languages),
            state="readonly",
            width=20,
        )
        combo.pack(side="left", padx=6)
        self.comboboxes.append(combo)
        combo.bind("<<ComboboxSelected>>", lambda e: self.load_chapters())

        self.adult = tk.BooleanVar()
        ttk.Checkbutton(top, text="Include pornographic", variable=self.adult).pack(
            side="left", padx=6
        )
        self.search_button = ttk.Button(top, text="Search", command=self.search)
        self.search_button.pack(side="left")

        hint = ttk.Frame(self.root, padding=(8, 0))
        hint.pack(fill="x")
        ttk.Label(hint, text="Type a title, or paste a mangadex.org/title/... link").pack(
            side="left"
        )
        self.dark = tk.BooleanVar(value=self.settings["dark"])
        ttk.Checkbutton(
            hint, text="Dark mode", variable=self.dark, command=self.toggle_dark
        ).pack(side="right")

        # Bottom widgets are packed before the lists so they never get squeezed out
        bottom = ttk.Frame(self.root, padding=8)
        bottom.pack(side="bottom", fill="x")

        options = ttk.Frame(bottom)
        options.pack(fill="x")
        ttk.Label(options, text="Save to").pack(side="left")
        self.folder = tk.StringVar(value=self.settings["folder"])
        folder_entry = ttk.Entry(options, textvariable=self.folder)
        folder_entry.pack(side="left", fill="x", expand=True, padx=6)
        folder_entry.bind("<FocusOut>", lambda e: self.save_settings())
        ttk.Button(options, text="Browse...", command=self.browse).pack(side="left")
        ttk.Label(options, text="Format").pack(side="left", padx=(12, 4))
        self.save_as = tk.StringVar(value="cbz")
        format_box = ttk.Combobox(
            options,
            textvariable=self.save_as,
            values=backend.available_formats(),
            state="readonly",
            width=6,
        )
        format_box.pack(side="left")
        self.comboboxes.append(format_box)
        self.data_saver = tk.BooleanVar()
        ttk.Checkbutton(
            options, text="Smaller images", variable=self.data_saver
        ).pack(side="left", padx=8)

        names = ttk.Frame(bottom)
        names.pack(fill="x", pady=(6, 0))
        ttk.Label(names, text="File names").pack(side="left")
        self.group_last = tk.BooleanVar(value=self.settings["group_last"])
        self.hide_volume = tk.BooleanVar(value=self.settings["hide_volume"])
        for text, variable in (
            ("Group after chapter", self.group_last),
            ("Leave out volume", self.hide_volume),
        ):
            ttk.Checkbutton(
                names, text=text, variable=variable, command=self.change_names
            ).pack(side="left", padx=(8, 0))
        self.example = tk.StringVar()
        ttk.Label(names, textvariable=self.example).pack(side="left", padx=(16, 0))
        self.show_example()

        actions = ttk.Frame(bottom)
        actions.pack(fill="x", pady=6)
        self.download_button = ttk.Button(actions, command=self.download)
        self.download_button.pack(side="left")
        self.stop_button = ttk.Button(actions, text="Stop", command=self.stop)
        self.stop_button.pack(side="left", padx=6)
        self.progress = ttk.Progressbar(actions)
        self.progress.pack(side="left", fill="x", expand=True)

        self.status = tk.StringVar(value="Ready")
        ttk.Label(bottom, textvariable=self.status).pack(anchor="w")
        self.log = tk.Text(bottom, height=5, state="disabled", wrap="word")
        self.log.pack(fill="x", pady=(4, 0))

        panes = ttk.PanedWindow(self.root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=8, pady=4)

        left = ttk.Frame(panes)
        panes.add(left, weight=1)
        self.result_list = self._tree(left, [("title", "Manga", 280)])
        self.result_list.bind("<<TreeviewSelect>>", self.pick_manga)

        right = ttk.Frame(panes)
        panes.add(right, weight=3)
        tools = ttk.Frame(right)
        tools.pack(fill="x", pady=(0, 4))
        for text, command in (
            ("Select all", self.select_all),
            ("Select none", self.select_none),
            ("One per chapter", self.select_one_each),
            ("Tick highlighted", self.toggle_highlighted),
        ):
            ttk.Button(tools, text=text, command=command).pack(side="left", padx=(0, 4))

        preferred = ttk.Frame(right)
        preferred.pack(fill="x", pady=(0, 4))
        ttk.Label(preferred, text="Preferred group").pack(side="left")
        self.group = tk.StringVar()
        self.group_box = ttk.Combobox(
            preferred, textvariable=self.group, state="readonly", width=32
        )
        self.group_box.pack(side="left", padx=4)
        self.comboboxes.append(self.group_box)
        ttk.Button(
            preferred, text="Tick preferred group", command=self.select_preferred
        ).pack(side="left")

        self.chapter_list = self._tree(
            right,
            [
                ("check", CHECKED, 36),
                ("volume", "Vol.", 50),
                ("chapter", "Ch.", 55),
                ("name", "Title", 220),
                ("group", "Group", 160),
                ("pages", "Pages", 50),
                ("state", "Status", 110),
            ],
        )
        self.chapter_list.bind("<Button-1>", self.click_chapter)
        self.chapter_list.bind("<space>", lambda e: self.toggle_highlighted())

    def _tree(self, parent, columns):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings")
        for key, heading, width in columns:
            tree.heading(key, text=heading)
            tree.column(key, width=width, stretch=key in ("title", "name", "group"))
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        return tree

    # Threading: workers never touch widgets, they post events

    def post(self, *event):
        self.events.put(event)

    def run_in_background(self, job, on_success, on_error):
        def work():
            try:
                result = job()
            except Exception as e:
                self.post("call", on_error, e)
            else:
                self.post("call", on_success, result)

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        for _ in range(200):
            try:
                kind, *args = self.events.get_nowait()
            except queue.Empty:
                break

            if kind == "call":
                args[0](args[1])
            elif kind == "log":
                self.write_log(args[0])
            elif kind == "chapter":
                self.chapter_progress(*args)
            elif kind == "page":
                self.page_progress(*args)

        self.poll_id = self.root.after(100, self._poll)

    def write_log(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.delete("1.0", "end-500l")
        self.log.see("end")
        self.log.configure(state="disabled")

    # Search and chapter list

    def search(self):
        text = self.query.get().strip()
        if not text or self.downloading:
            return

        self.search_request += 1
        request = self.search_request
        adult = self.adult.get()
        self.status.set("Searching...")

        def done(results):
            if request != self.search_request or self.downloading:
                return
            self.clear_chapters()
            self.manga = None
            self.results = results
            self.result_list.delete(*self.result_list.get_children())
            for index, manga in enumerate(results):
                self.result_list.insert("", "end", iid=str(index), values=[manga.title])
            self.status.set(f"{len(results)} result(s)")
            if len(results) == 1:
                self.result_list.selection_set("0")

        def failed(error):
            if request == self.search_request:
                self.status.set(f"Search failed: {error}")

        self.run_in_background(lambda: backend.search(text, adult), done, failed)

    def pick_manga(self, _event=None):
        selection = self.result_list.selection()
        if not selection or self.downloading:
            return
        manga = self.results[int(selection[0])]
        if manga is not self.manga:
            self.manga = manga
            self.load_chapters()

    def clear_chapters(self):
        self.chapter_request += 1
        self.chapters = {}
        self.checked = set()
        self.group.set("")
        self.group_box.configure(values=[])
        self.chapter_list.delete(*self.chapter_list.get_children())
        self._update_buttons()

    def load_chapters(self):
        if self.manga is None or self.downloading:
            return

        self.clear_chapters()
        request = self.chapter_request
        manga = self.manga
        language = self.languages[self.language.get()]
        self.status.set(f"Loading chapters of {manga.title}...")

        def done(chapters):
            if request != self.chapter_request:
                return
            self.listed_language = language
            for chapter in chapters:
                self.chapters[chapter.id] = chapter
                self.chapter_list.insert(
                    "",
                    "end",
                    iid=chapter.id,
                    values=[
                        UNCHECKED,
                        "" if chapter.volume is None else chapter.volume,
                        "" if chapter.chapter is None else chapter.chapter,
                        chapter.title or ("Oneshot" if chapter.oneshot else ""),
                        chapter.groups_name,
                        chapter.pages,
                        "",
                    ],
                )
            # Most active group first
            counts = Counter(n for c in chapters for n in backend.group_names(c))
            groups = [name for name, _ in counts.most_common()]
            self.group_box.configure(values=groups)
            self.group.set(groups[0] if groups else "")
            self.status.set(
                f"{len(chapters)} chapter(s). Click a row to tick it."
                if chapters
                else "No downloadable chapters in this language."
            )

        def failed(error):
            if request == self.chapter_request:
                self.status.set(f"Could not load chapters: {error}")

        self.run_in_background(
            lambda: backend.list_chapters(manga.id, language), done, failed
        )

    # Ticking

    def set_checked(self, ids):
        if self.downloading:
            return
        self.checked = set(ids)
        for chapter_id in self.chapters:
            mark = CHECKED if chapter_id in self.checked else UNCHECKED
            self.chapter_list.set(chapter_id, "check", mark)
        self._update_buttons()

    def click_chapter(self, event):
        # Shift/Ctrl clicks only highlight, so a range can be ticked in one go
        if event.state & 0x0005:
            return
        if self.chapter_list.identify_region(event.x, event.y) != "cell":
            return
        row = self.chapter_list.identify_row(event.y)
        if row:
            self.set_checked(self.checked ^ {row})

    def toggle_highlighted(self):
        rows = set(self.chapter_list.selection())
        if rows <= self.checked:
            self.set_checked(self.checked - rows)
        else:
            self.set_checked(self.checked | rows)
        return "break"

    def select_all(self):
        self.set_checked(self.chapters)

    def select_none(self):
        self.set_checked(())

    def select_one_each(self):
        picked = {}
        for chapter_id, chapter in self.chapters.items():
            # Unnumbered chapters (oneshots) are all different works
            key = (chapter.volume, chapter.chapter or chapter_id)
            picked.setdefault(key, chapter_id)
        self.set_checked(picked.values())

    def select_preferred(self):
        if self.downloading or not self.group.get():
            return
        group = self.group.get()
        picked = backend.pick_preferred(self.chapters.values(), group)
        self.set_checked(picked)
        others = sum(
            group not in backend.group_names(self.chapters[i]) for i in picked
        )
        self.status.set(
            f"Ticked {len(picked)} chapter(s): {len(picked) - others} from {group}, "
            f"{others} from other groups."
        )

    # Downloading

    def browse(self):
        folder = filedialog.askdirectory(initialdir=self.folder.get())
        if folder:
            self.folder.set(folder)
            self.save_settings()

    def save_settings(self):
        folder = self.folder.get().strip()
        settings.save(
            {
                "folder": folder or self.settings["folder"],
                "dark": self.dark.get(),
                "group_last": self.group_last.get(),
                "hide_volume": self.hide_volume.get(),
            }
        )

    def show_example(self):
        name = "Ch. 33" if self.hide_volume.get() else "Vol. 7 Ch. 33"
        group = "[Akatsuki Scans]"
        parts = (name, group) if self.group_last.get() else (group, name)
        self.example.set("Example: " + " ".join(parts))

    def change_names(self):
        self.show_example()
        self.save_settings()

    def toggle_dark(self):
        self.theme.apply(self.dark.get())
        self.save_settings()

    def _update_buttons(self):
        count = len(self.checked)
        self.download_button.configure(
            text=f"Download selected ({count})",
            state="normal" if count and not self.downloading else "disabled",
        )
        self.stop_button.configure(state="normal" if self.downloading else "disabled")
        self.search_button.configure(
            state="disabled" if self.downloading else "normal"
        )

    def download(self):
        folder = self.folder.get().strip()
        if not folder:
            messagebox.showerror("No folder", "Choose a folder to save into.")
            return

        self.save_settings()
        self.downloading = True
        self.cancel.clear()
        self._update_buttons()
        self.progress.configure(value=0, maximum=len(self.checked))
        for chapter_id in self.checked:
            self.chapter_list.set(chapter_id, "state", "Queued")

        # Read all widget values here, on the UI thread
        args = (
            self.manga.id,
            self.listed_language,
            list(self.checked),
            folder,
            self.save_as.get(),
            self.data_saver.get(),
        )
        names = {
            "group_last": self.group_last.get(),
            "hide_volume": self.hide_volume.get(),
        }

        def job():
            return backend.download(
                *args,
                **names,
                cancel=self.cancel,
                on_chapter=lambda *a: self.post("chapter", *a),
                on_page=lambda *a: self.post("page", *a),
            )

        def done(result):
            ok, failed, path = result
            self.finish(f"Finished: {ok} downloaded, {failed} failed. Saved in {path}")

        def failed(error):
            if isinstance(error, backend.Cancelled):
                self.finish("Stopped. Download the same chapters again to resume.")
            else:
                self.finish(f"Download failed: {error}")

        self.run_in_background(job, done, failed)

    def chapter_progress(self, chapter_id, state, done, total):
        self.chapter_list.set(chapter_id, "state", state)
        self.chapter_list.see(chapter_id)
        self.progress.configure(value=done, maximum=total)
        self.status.set(f"{done} of {total} chapters processed")
        self.current = (chapter_id, done, total)

    def page_progress(self, page, pages):
        chapter_id, done, total = self.current
        self.chapter_list.set(chapter_id, "state", f"Page {page}/{pages}")
        self.progress.configure(value=done + (page - 1) / max(pages, 1))

    def finish(self, message):
        self.downloading = False
        for chapter_id in self.chapters:
            if self.chapter_list.set(chapter_id, "state") == "Queued":
                self.chapter_list.set(chapter_id, "state", "")
        self._update_buttons()
        self.status.set(message)
        self.write_log(message)

    def stop(self):
        self.cancel.set()
        self.status.set("Stopping after the current page...")

    def close(self):
        if self.downloading and not messagebox.askyesno(
            "Quit", "A download is running. Quit anyway?"
        ):
            return
        self.save_settings()
        self.cancel.set()
        self.root.after_cancel(self.poll_id)
        self.root.destroy()


def main():
    # There is no console when started as a Windows GUI script
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")

    backend.init()
    root = tk.Tk()
    App(root)
    root.mainloop()
