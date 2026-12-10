# Resize Photos

Make a whole folder of photos smaller in one go. Safely.

Free, open source, and it works only on your own computer. Nothing is uploaded anywhere, and your original photos are never changed.

## How to use it (Windows)

This software is provided 'as is', without warranty, to the extent permitted by applicable law. See the included LICENSE for the disclaimer of warranty and limitation of liability. This notice does not limit any rights that cannot be waived under applicable law.

1. Download `ResizePhotos-windows.zip` from the Releases page and unzip it.
2. Double-click `ResizePhotos.exe`. A black console window opens and a page opens in your web browser (served only to your own computer). **Keep the console window open** while you use the page. Close it to quit.
3. Paste the folder path, pick a size, press **Engage**. To undo, press **Revert**.
4. Your smaller copies appear in a new folder called `Resized copies` inside that folder.

Sizes: **Smaller** (longest side 1600 px, good for email), **Medium** (2560 px, good for web), **Half size** (50%).

## What it does

- Reads JPG, PNG, WebP, BMP and TIFF photos in the folder you pick **and in all its subfolders**. All copies go into the single `Resized copies` folder next to the one you picked, so two photos with the same name become `name.jpg` and `name (2).jpg`.
- Writes smaller COPIES. Originals are only ever read.
- Never overwrites a file; a name clash gets " (2)" added.
- Photos already smaller than the target are left as they are and counted.
- A copy that would not come out smaller than its original (for example a heavily compressed JPG) is not kept, and is counted as skipped.
- Photos it cannot read (damaged files, or files that only look like photos) are listed as "could not read". The other photos are still done.
- **Undo** deletes only copies Resize Photos itself made, each checked against the fingerprint (SHA-256) recorded when it was made. Undo only works on a folder named `Resized copies` that holds the program's own record file (`resize-photos-manifest.jsonl`). A copy you edited is kept. A file you added is kept, unless someone forged a record for it (see Limits).
- OneDrive and Dropbox folders are skipped unless you tick the box. Shortcuts, links and junctions are not followed.
- It refuses to work directly in the Windows folder, Program Files, Program Files (x86) or a whole drive (like `C:\`). Other system folders are not blocked, so pick your photo folder, not a system one.
- If you run it on a folder that is itself named `Resized copies`, it treats those files as ordinary photos and makes copies of them.

## Limits (please read)

- The app is **not code-signed**. Windows SmartScreen may warn the first time: choose "More info", then "Run anyway", only if you downloaded it from this page. Compare the file's SHA-256 with the one in the release notes (the copy inside the zip only detects a damaged download).
- Local folders only. The OneDrive/Dropbox check is a simple folder-name check, not a guarantee.
- JPG and WebP copies keep camera (EXIF) data and colour profile; PNG copies keep the colour profile. Other formats may lose extra metadata. Animated or multi-page files are saved as their first frame. Originals always keep theirs.
- Undo is deliberate deletion of its own verified copies. It trusts the record file in `Resized copies`: anyone who can write files on your computer can forge records, and Undo cannot protect against other programs changing files at the same time.
- If you rename or move the `Resized copies` folder, Undo still works as long as the folder is called `Resized copies`.
- One folder at a time, no custom size yet. HEIC photos are not supported (the Photos to JPG app, https://github.com/faiz12321/photos-to-jpg, converts those).

## Build and test from source

    python -m pip install -r requirements.txt pytest
    python -m pytest
    python run.py

## License

MIT (see `LICENSE`). Third-party notices for what the exe bundles are in `THIRD-PARTY-NOTICES.txt` in the release zip.
