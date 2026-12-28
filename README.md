# MDDL

A desktop app for downloading manga chapters from [MangaDex](https://mangadex.org/).
It is a GUI built on [mansuf/mangadex-downloader](https://github.com/mansuf/mangadex-downloader) (MIT licence).

## Get the Windows app

Download `MDDL.exe` from the [latest release](https://github.com/WitherOfMc/MDDL/releases/latest) and run it. No Python needed.

The exe is not code-signed, so Windows SmartScreen may warn about it the first time.

Every push to `main` publishes a new release.

## Use

1. Search a title or paste a MangaDex link.
2. Tick chapters, or choose a preferred group and press **Tick preferred group**.
3. Pick a folder and format, then press **Download selected**.

**Group after chapter** and **Leave out volume** change how files are named.

**Dark mode**, the file name options and the save folder are remembered, in `%APPDATA%\MDDL\settings.json` on Windows.

## Run from source

Python 3.10 or newer:

```shell
python -m venv .venv
.venv\Scripts\python -m pip install ".[optional]"
.venv\Scripts\python run_gui.py
```

On Mac or Linux, use `.venv/bin/python` instead.
