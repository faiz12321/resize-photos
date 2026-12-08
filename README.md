# Resize Photos

Make a whole folder of photos smaller in one go. Safely.

Free, open source, and it works only on your own computer. Nothing is uploaded anywhere, and your original photos are never changed.

## How to use it (Windows)

1. Download `ResizePhotos-windows.zip` from the Releases page and unzip it.
2. Double-click `ResizePhotos.exe`. A window opens in your web browser (the page is served only to your own computer).
3. Paste the folder path, pick a size, press **Make smaller copies**.
4. Your smaller copies appear in a new folder called `Resized copies` inside that folder.

Sizes: **Smaller** (longest side 1600 px, good for email), **Medium** (2560 px, good for web), **Half size** (50%).

## What it does

- Reads JPG, PNG, WebP, BMP and TIFF photos in the folder you pick.
- Writes smaller COPIES into `Resized copies`. Originals are only ever read.
- Never overwrites a file; a name clash gets " (2)" added.
- Photos already smaller than the target are left as they are and counted.
- **Undo** deletes only the copies Resize Photos itself made, each checked against the fingerprint (SHA-256) recorded when it was made. A copy you edited, or a file you added to that folder, is kept.
- OneDrive and Dropbox folders are skipped unless you tick the box. Shortcuts, links and junctions are not followed. Drive roots and Windows system folders are refused.

## Limits (please read)

- The app is **not code-signed**. Windows SmartScreen may warn the first time: choose "More info", then "Run anyway", only if you downloaded it from this page. You can compare the file's SHA-256 with `ResizePhotos.exe.sha256.txt`.
- Local folders only. The OneDrive/Dropbox check is a simple folder-name check, not a guarantee.
- JPG copies keep their camera (EXIF) data and colour profile; PNG copies keep the colour profile. Other formats may lose extra metadata. Originals always keep theirs.
- Undo is deliberate deletion of its own verified copies. It cannot protect against other programs on your computer changing files at the same time.
- One folder at a time, no custom size yet, no HEIC (see Photos to JPG for that).

## Build and test from source

    python -m pip install -r requirements.txt pytest
    python -m pytest
    python run.py

## License

MIT (see `LICENSE`).
