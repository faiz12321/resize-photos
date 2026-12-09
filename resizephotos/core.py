"""Core of Resize Photos: scan, convert, undo.

Safety rules (hard, tested):
- Originals are only ever read, never written.
- Copies go to one output folder; existing files there are never overwritten
  (a name clash gets " (2)" appended; files are created exclusively, so even
  two programs running at once cannot overwrite each other).
- A copy that would not be smaller than its original is not kept.
- Every copy is recorded in a JSONL manifest the moment it is finished, so a
  crash mid-run still leaves a clean record.
- Undo works only on a folder named "Resized copies" that holds a manifest with
  our header. It deletes only files listed there, directly inside that folder,
  whose sha256 still matches. Anything edited or unexpected is left alone.
- OneDrive / Dropbox folders are skipped unless the caller opts in.
- Symlinks / junctions are never followed.
- A few system locations (the Windows folder, Program Files, Program Files (x86),
  drive roots) are refused.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

APP_NAME = "Resize Photos"
OUTPUT_FOLDER_NAME = "Resized copies"
MANIFEST_NAME = "resize-photos-manifest.jsonl"
MANIFEST_HEADER = {"tool": "resizephotos", "manifest_version": 1}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}

# Presets the UI offers. Values are (label, mode, amount).
# mode "longest": longest side in px; mode "percent": scale factor.
PRESETS = {
    "email": ("Smaller - good for email (1600 px)", "longest", 1600),
    "web": ("Medium - good for web (2560 px)", "longest", 2560),
    "half": ("Half size (50%)", "percent", 50),
}

CLOUD_MARKERS = ("onedrive", "dropbox")

_isjunction = getattr(os.path, "isjunction", lambda p: False)  # py3.12+; 3.10 lacks it

if sys.platform == "win32":
    _REFUSE_EXACT = {
        os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows")),
        os.path.normcase(os.environ.get("ProgramFiles", r"C:\Program Files")),
        os.path.normcase(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
    }
else:  # tests run on Linux too
    _REFUSE_EXACT = {"/etc", "/usr", "/bin", "/sbin", "/proc", "/sys"}


class UnsafePathError(ValueError):
    """Raised when a folder is one we refuse to work on."""


def _normcase(p: Path) -> str:
    return os.path.normcase(str(p))


def check_folder_safe(folder: Path) -> None:
    """Refuse risky locations. Raises UnsafePathError."""
    folder = Path(folder)
    try:
        resolved = folder.resolve(strict=False)
    except OSError as exc:
        raise UnsafePathError(f"cannot read folder: {exc}") from exc
    if _normcase(resolved) in _REFUSE_EXACT:
        raise UnsafePathError(f"{APP_NAME} refuses to work in {resolved}")
    # Drive root (e.g. C:\ or /) is too broad.
    if resolved.parent == resolved:
        raise UnsafePathError(f"{APP_NAME} refuses to work on a whole drive root")
    if folder.is_symlink():
        raise UnsafePathError("folder is a link; links are not followed")


def is_cloud_path(p: Path) -> bool:
    """Heuristic: path contains a OneDrive or Dropbox component."""
    parts = [part.lower() for part in Path(p).parts]
    return any(any(m in part for m in CLOUD_MARKERS) for part in parts)


@dataclass
class ScanResult:
    files: list[Path] = field(default_factory=list)
    total_bytes: int = 0
    skipped_cloud: int = 0
    skipped_links: int = 0
    skipped_unreadable: int = 0


def scan(folders, include_cloud: bool = False) -> ScanResult:
    """Enumerate images in the given folders and all their subfolders."""
    result = ScanResult()
    seen: set[str] = set()
    for raw in folders:
        root = Path(raw)
        check_folder_safe(root)
        if not root.is_dir():
            continue
        if is_cloud_path(root) and not include_cloud:
            result.skipped_cloud += 1
            continue
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirpath_p = Path(dirpath)
            # Prune link dirs and (unless opted in) cloud dirs from the walk.
            keep = []
            for d in dirnames:
                full = dirpath_p / d
                if full.is_symlink() or _isjunction(full):
                    result.skipped_links += 1
                    continue
                # Never re-process our own output (copies of copies).
                if d.lower() == OUTPUT_FOLDER_NAME.lower() or (full / MANIFEST_NAME).exists():
                    continue
                if is_cloud_path(full) and not include_cloud:
                    result.skipped_cloud += 1
                    continue
                keep.append(d)
            dirnames[:] = keep
            for name in filenames:
                f = dirpath_p / name
                if f.suffix.lower() not in IMAGE_EXTS:
                    continue
                if f.is_symlink():
                    result.skipped_links += 1
                    continue
                key = _normcase(f)
                if key in seen:
                    continue
                try:
                    size = f.stat().st_size
                except OSError:
                    result.skipped_unreadable += 1
                    continue
                seen.add(key)
                result.files.append(f)
                result.total_bytes += size
    result.files.sort(key=lambda p: _normcase(p))
    return result


def target_size(orig_wh, mode: str, amount: int):
    """New (w, h) or None when the image is already small enough."""
    w, h = orig_wh
    if w <= 0 or h <= 0:
        return None
    longest = max(w, h)
    if mode == "percent":
        if amount >= 100:
            return None
        scale = amount / 100.0
    elif mode == "longest":
        if longest <= amount:
            return None
        scale = amount / float(longest)
    else:
        raise ValueError(f"unknown mode: {mode}")
    nw = max(1, round(w * scale))
    nh = max(1, round(h * scale))
    if nw >= w and nh >= h:
        return None
    return (nw, nh)


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


_FORMATS = {".jpg": "JPEG", ".png": "PNG", ".webp": "WEBP", ".bmp": "BMP", ".tif": "TIFF", ".tiff": "TIFF"}


def _create_exclusive(out_dir: Path, base: str, suffix: str):
    """Create a brand-new file in out_dir. Never opens an existing one.

    Returns (path, open binary file). A name clash gets " (2)", " (3)" ...
    """
    n = 1
    while True:
        name = f"{base}{suffix}" if n == 1 else f"{base} ({n}){suffix}"
        dest = out_dir / name
        try:
            return dest, open(dest, "xb")
        except FileExistsError:
            n += 1


def _append_manifest(manifest_path: Path, record: dict) -> None:
    line = json.dumps(record, ensure_ascii=False)
    with open(manifest_path, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def init_manifest(out_dir: Path) -> Path:
    """Create the manifest with a header line if it does not exist yet."""
    mp = out_dir / MANIFEST_NAME
    if not mp.exists():
        header = dict(MANIFEST_HEADER)
        header["created"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        _append_manifest(mp, header)
    return mp


@dataclass
class ConvertStats:
    converted: int = 0
    already_small: int = 0
    failed: int = 0
    not_smaller: int = 0
    failed_names: list = field(default_factory=list)
    out_dir: Path | None = None


def convert(files, out_dir: Path, mode: str, amount: int, progress=None) -> ConvertStats:
    """Resize each image into out_dir. Never overwrites; manifests every copy."""
    out_dir = Path(out_dir)
    if out_dir.is_symlink() or _isjunction(out_dir):
        raise UnsafePathError(f"'{out_dir.name}' is a link; refusing to write through it")
    out_dir.mkdir(parents=True, exist_ok=True)
    if out_dir.is_symlink() or _isjunction(out_dir):
        raise UnsafePathError(f"'{out_dir.name}' is a link; refusing to write through it")
    manifest_path = init_manifest(out_dir)
    stats = ConvertStats(out_dir=out_dir)
    total = len(files)
    for i, src in enumerate(files):
        src = Path(src)
        if progress:
            progress(i, total, src)
        dest = None
        try:
            with Image.open(src) as img:
                img.load()
                new_wh = target_size(img.size, mode, amount)
                if new_wh is None:
                    stats.already_small += 1
                    continue
                orig_size = list(img.size)
                resized = img.resize(new_wh, Image.LANCZOS)
                suffix = src.suffix.lower()
                if suffix == ".jpeg":
                    suffix = ".jpg"
                save_kwargs = {}
                if suffix == ".jpg":
                    if img.mode not in ("RGB", "L"):
                        resized = resized.convert("RGB")
                    save_kwargs.update(quality=92, optimize=True)
                elif suffix == ".png":
                    save_kwargs.update(optimize=True)
                elif suffix == ".webp":
                    save_kwargs.update(quality=90)
                if suffix in (".jpg", ".webp") and "exif" in img.info:
                    save_kwargs["exif"] = img.info["exif"]
                if suffix in (".jpg", ".png", ".webp") and "icc_profile" in img.info:
                    save_kwargs["icc_profile"] = img.info["icc_profile"]
                orig_bytes = src.stat().st_size
                dest, fh = _create_exclusive(out_dir, src.stem, suffix)
                with fh:
                    resized.save(fh, format=_FORMATS.get(suffix, img.format), **save_kwargs)
            new_bytes = dest.stat().st_size
            if new_bytes >= orig_bytes:
                # A "smaller copy" that is not smaller is no use: do not keep it.
                dest.unlink()
                dest = None
                stats.not_smaller += 1
                continue
            record = {
                "tool": "resizephotos",
                "src": str(src),
                "dst": str(dest),
                "name": dest.name,
                "dst_sha256": _sha256(dest),
                "dst_bytes": new_bytes,
                "orig_size": orig_size,
                "new_size": list(new_wh),
                "mode": mode,
                "amount": amount,
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            }
            _append_manifest(manifest_path, record)
            stats.converted += 1
        except Exception:
            stats.failed += 1
            stats.failed_names.append(src.name)
            if dest is not None:
                # The half-written copy is ours (created exclusively above); remove it.
                try:
                    dest.unlink()
                except OSError:
                    pass
    if progress:
        progress(total, total, None)
    return stats


@dataclass
class UndoStats:
    removed: int = 0
    kept_changed: int = 0
    kept_missing: int = 0
    kept_foreign: int = 0
    refused: str = ""


def _read_manifest(manifest_path: Path):
    """Return (header_ok, records). Skips lines that are not valid records."""
    header_ok = False
    records = []
    with open(manifest_path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(rec, dict) or rec.get("tool") != "resizephotos":
                continue
            if "manifest_version" in rec and "name" not in rec and "dst" not in rec:
                header_ok = rec.get("manifest_version") == MANIFEST_HEADER["manifest_version"]
                continue
            records.append(rec)
    return header_ok, records


def undo(out_dir: Path) -> UndoStats:
    """Remove only this tool's own verified copies. Everything else stays."""
    out_dir = Path(out_dir)
    manifest_path = out_dir / MANIFEST_NAME
    stats = UndoStats()
    if not manifest_path.exists():
        return stats
    if out_dir.name.lower() != OUTPUT_FOLDER_NAME.lower():
        stats.refused = f"Undo only works inside a folder named '{OUTPUT_FOLDER_NAME}'."
        return stats
    if out_dir.is_symlink() or _isjunction(out_dir):
        stats.refused = f"'{OUTPUT_FOLDER_NAME}' is a link; nothing was deleted."
        return stats
    try:
        header_ok, records = _read_manifest(manifest_path)
    except (OSError, UnicodeDecodeError):
        stats.refused = "The manifest could not be read; nothing was deleted."
        return stats
    if not header_ok:
        stats.refused = "This folder's manifest is not one this tool wrote; nothing was deleted."
        return stats
    for rec in records:
        name = rec.get("name")
        sha = rec.get("dst_sha256")
        if (not isinstance(name, str) or not isinstance(sha, str)
                or not name or name in (".", "..") or name != Path(name).name
                or "/" in name or "\\" in name or name == MANIFEST_NAME):
            stats.kept_foreign += 1
            continue
        dst = out_dir / name  # always directly inside the output folder
        try:
            if dst.is_symlink() or not dst.is_file():
                if dst.is_symlink():
                    stats.kept_foreign += 1
                else:
                    stats.kept_missing += 1
                continue
            if _sha256(dst) != sha:
                stats.kept_changed += 1
                continue
            dst.unlink()
            stats.removed += 1
        except OSError:
            stats.kept_missing += 1
    # Tidy: remove the manifest and the output folder if nothing else remains.
    try:
        manifest_path.unlink(missing_ok=True)
        out_dir.rmdir()  # only succeeds when empty
    except OSError:
        pass
    return stats
