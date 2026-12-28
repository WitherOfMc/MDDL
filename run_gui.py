"""Entry point for the GUI, and for the packaged .exe"""

import sys


def selftest():
    """Check that the packaged app has everything it needs, without any network"""
    import os
    import tempfile
    import tkinter as tk
    from pathlib import Path

    from mangadex_downloader.gui import backend, settings
    from mangadex_downloader.gui.app import App
    from mangadex_downloader.tracker import get_tracker

    backend.init()

    formats = backend.available_formats()
    assert formats == ["cbz", "raw", "pdf", "epub", "cb7"], formats

    folder = Path(tempfile.mkdtemp())
    os.environ["MDDL_SETTINGS"] = str(folder / "settings.json")

    # Both themes, and the choice must survive a restart
    for dark in (True, False):
        root = tk.Tk()
        app = App(root)
        app.dark.set(not dark)
        app.toggle_dark()
        app.dark.set(dark)
        app.toggle_dark()
        root.update()
        app.close()
        assert settings.load()["dark"] is dark

    # Needs the bundled SQL files and migration modules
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
