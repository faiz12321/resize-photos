# Resize Photos

Make a whole folder of photos smaller in one go - safely.

Free, open source, and it works only on your own computer. Nothing is
uploaded anywhere, and your original photos are never changed.

**Status: work in progress, not yet released.** Core engine and tests are
done; the window app and Windows build are next.

## What it will do

- Reads JPG, PNG, WebP, BMP and TIFF photos in the folders you pick.
- Writes smaller COPIES into a new "Resized copies" folder. Originals are
  only ever read.
- Plain-word size presets (email, web, half) or a custom size.
- Never overwrites an existing file; a name clash gets " (2)" added.
- Undo removes only the copies Resize Photos itself made, each checked
  against its recorded fingerprint first.
- OneDrive / Dropbox folders are skipped unless you opt in.

## Development

Tests: `python -m unittest discover -s tests -v`

## License

MIT (see `LICENSE`).
