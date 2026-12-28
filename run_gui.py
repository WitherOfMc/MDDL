"""Entry point for the GUI, and for the packaged .exe"""

import sys


def selftest():
    """Check that the packaged app has everything it needs, without any network"""
    import tempfile
    import tkinter as tk
    from pathlib import Path

    from mangadex_downloader.gui import backend
    from mangadex_downloader.gui.app import App
    from mangadex_downloader.tracker import get_tracker

    backend.init()

    formats = backend.available_formats()
    assert formats == ["cbz", "raw", "pdf", "epub", "cb7"], formats

    root = tk.Tk()
    App(root)
    root.update()
    root.destroy()

    # Needs the bundled SQL files and migration modules
    folder = Path(tempfile.mkdtemp())
    for name in formats:
        get_tracker(name, folder)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        # A windowed .exe has no console, and an unhandled error would open a
        # dialog that nobody can close on a build server
        try:
            selftest()
        except BaseException:
            import traceback

            with open("selftest.log", "w") as log:
                traceback.print_exc(file=log)
            sys.exit(1)
    else:
        from mangadex_downloader.gui import main

        main()
