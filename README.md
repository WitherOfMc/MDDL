# MDDL

A desktop app for downloading manga chapters from [MangaDex](https://mangadex.org/).
It is a GUI built on [mansuf/mangadex-downloader](https://github.com/mansuf/mangadex-downloader) (MIT licence).

## Get the Windows app

Open the **Actions** tab, pick the latest successful **Build Windows exe** run and download
**MDDL-windows** under *Artifacts*. Unzip it and run `MDDL.exe`. No Python needed.

The exe is not code-signed, so Windows SmartScreen may warn about it the first time.

Pushing a tag such as `v1.0.0` also publishes the exe on the **Releases** page.

## Use

1. Search a title or paste a MangaDex link.
2. Tick chapters, or choose a preferred group and press **Tick preferred group**.
3. Pick a folder and format, then press **Download selected**.

## Run from source

Python 3.10 or newer:

```shell
python -m venv .venv
.venv\Scripts\python -m pip install ".[optional]"
.venv\Scripts\python run_gui.py
```

On Mac or Linux, use `.venv/bin/python` instead.
