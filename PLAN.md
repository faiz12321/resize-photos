# Project 4 (working name: "Resize Photos") — batch photo resize for Windows

## Gate 1: demand evidence (checked 2026-12-01)
Real help requests (all fetch-verified unless noted):
1. r/Windows10 (2018): "How to batch resize images in Windows 10 without any third-party software" - https://www.reddit.com/r/Windows10/comments/9g17fq/how_to_batch_resize_images_in_windows_10_without/
2. r/Windows11 (Jan 2025): "Resize image from context menu" - https://www.reddit.com/r/Windows11/comments/1i2k78r/resize_image_from_context_menu/
3. r/TechnicalTutorials (Dec 2025): "How to quickly resize multiple images at once using free tools" - https://www.reddit.com/r/TechnicalTutorials/comments/1piwyzg/how_to_quickly_resize_multiple_images_at_once/
4. r/AskPhotography (Oct 2025): "How do I Batch Resize Images without Distortion?" - https://www.reddit.com/r/AskPhotography/comments/1oef80k/ (title-verified via search)
5. r/software (2022): "Looking for batch photo resizing software" - https://www.reddit.com/r/software/comments/ulvnoa/looking_for_batch_photo_resizing_software/ (title-verified via search)
6. r/photography: "Best program for batch resizing photos? (preferably free)" - https://www.reddit.com/r/photography/comments/kccq2/ (title-verified via search)
7. superuser.com/questions/315885 "fast batch image resizer", /251545 "recursively resize images from one directory tree to another" (search-verified)
Gap: no built-in Windows batch resize; PowerToys Image Resizer needs a PowerToys install; IrfanView etc. are power-user tools.

## Spec (same safety mold as TwinPic / Photos to JPG)
- Pick folders -> finds JPG/PNG/WebP/BMP/TIFF -> writes resized COPIES to a "Resized copies" folder.
- Never touches originals, never overwrites existing files (name clash -> " (2)").
- Size presets in plain words (email/small, web/medium, custom longest-side px or percent).
- Manifest records every copy as it's made; Undo removes only its own verified copies.
- Skips OneDrive/Dropbox unless opted in; skips shortcuts/links.
- Local-only window UI (127.0.0.1 + per-start random key), dark futuristic theme.
- Python + Pillow only (no HEIC codecs) -> MIT license viable. PyInstaller onefile exe, CI windows+ubuntu, smoke test.

## State
- 2026-12-01: started (private groundwork). Name/repo-name collision check pending before repo creation.

## Next steps (as of 2026-12-01 checkpoint)
- Window UI (local 127.0.0.1 server + random key, dark theme) modeled on Photos to JPG / TwinPic.
- CLI (scan / convert / undo), run.py entry, smoke test for the exe.
- CI (windows+ubuntu tests, PyInstaller exe build + smoke), release workflow, README limits.
- Independent review, screenshots, preview File, then ask for his explicit publish yes.
- Checkpoint: core.py + 23 tests (all pass on Linux, py3.10). Private repo: github.com/faiz12321/resize-photos
