"""Wider real-world checks: many formats, odd names, metadata, tampering."""
import hashlib
import json
import os
import tempfile
from pathlib import Path

import pytest
from PIL import Image

from resizephotos import core


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@pytest.fixture
def folder():
    d = Path(tempfile.mkdtemp()) / "Pics \u00dcn\u00efcode \u65e5\u672c"
    d.mkdir()
    return d


FORMATS = [("rgb.jpg", "RGB"), ("gray.jpg", "L"), ("cmyk.jpg", "CMYK"), ("alpha.png", "RGBA"),
           ("pal.png", "P"), ("la.png", "LA"), ("w.webp", "RGB"), ("a.webp", "RGBA"),
           ("b.bmp", "RGB"), ("t.tif", "RGB"), ("x.jpeg", "RGB"), ("UP.JPG", "RGB"),
           ("\u65e5\u672c.jpg", "RGB")]


@pytest.mark.parametrize("preset", sorted(core.PRESETS))
def test_every_format_resizes_and_originals_stay_identical(folder, preset):
    for name, mode in FORMATS:
        Image.new(mode, (3000, 2000)).save(folder / name)
    (folder / "tall.jpg").parent.mkdir(exist_ok=True)
    Image.new("RGB", (500, 6000)).save(folder / "tall.jpg")
    before = {p.name: (sha(p), p.stat().st_mtime) for p in folder.iterdir()}
    res = core.scan([folder])
    _, mode, amt = core.PRESETS[preset]
    out = folder / core.OUTPUT_FOLDER_NAME
    st = core.convert(res.files, out, mode, amt)
    assert st.failed == 0 and st.converted == len(FORMATS) + 1
    for f in out.iterdir():
        if f.name == core.MANIFEST_NAME:
            continue
        with Image.open(f) as im:
            im.load()
            if mode == "longest":
                assert max(im.size) <= amt + 1
    after = {p.name: (sha(p), p.stat().st_mtime) for p in folder.iterdir() if p.is_file()}
    assert before == after
    u = core.undo(out)
    assert u.removed == st.converted and not out.exists()


def test_bad_files_are_counted_not_fatal_and_good_ones_still_done(folder):
    Image.new("RGB", (3000, 2000)).save(folder / "ok.jpg")
    (folder / "corrupt.jpg").write_bytes(b"\xff\xd8\xff garbage")
    (folder / "zero.png").write_bytes(b"")
    (folder / "text.jpg").write_text("hello")
    st = core.convert(core.scan([folder]).files, folder / core.OUTPUT_FOLDER_NAME, "longest", 1600)
    assert (st.converted, st.failed) == (1, 3)


def test_exif_orientation_and_camera_tags_kept(folder):
    ex = Image.Exif()
    ex[274] = 6
    ex[271] = "TestCam"
    Image.new("RGB", (3000, 2000), "green").save(folder / "o.jpg", exif=ex)
    out = folder / core.OUTPUT_FOLDER_NAME
    core.convert([folder / "o.jpg"], out, "longest", 1600)
    with Image.open(out / "o.jpg") as im:
        assert im.getexif().get(274) == 6 and im.getexif().get(271) == "TestCam"


def test_readonly_original_is_fine(folder):
    p = folder / "ro.jpg"
    Image.new("RGB", (3000, 2000)).save(p)
    os.chmod(p, 0o444)
    st = core.convert([p], folder / core.OUTPUT_FOLDER_NAME, "longest", 1600)
    assert st.converted == 1


def test_same_names_in_subfolders_all_kept(folder):
    (folder / "sub").mkdir()
    Image.new("RGB", (3000, 2000), "red").save(folder / "a.jpg")
    Image.new("RGB", (3000, 2000), "blue").save(folder / "sub" / "a.jpg")
    out = folder / core.OUTPUT_FOLDER_NAME
    core.convert(core.scan([folder]).files, out, "longest", 1600)
    assert sorted(p.name for p in out.glob("*.jpg")) == ["a (2).jpg", "a.jpg"]


def test_edited_copy_survives_undo(folder):
    Image.new("RGB", (3000, 2000)).save(folder / "a.jpg")
    out = folder / core.OUTPUT_FOLDER_NAME
    core.convert([folder / "a.jpg"], out, "longest", 1600)
    cp = out / "a.jpg"
    cp.write_bytes(cp.read_bytes() + b"x")
    u = core.undo(out)
    assert u.kept_changed == 1 and cp.exists()


def test_crafted_manifest_cannot_delete_files_outside_output(folder):
    secret = folder / "secret.txt"
    secret.write_text("secret")
    out = folder / core.OUTPUT_FOLDER_NAME
    out.mkdir()
    lines = [{"tool": "resizephotos", "manifest_version": 1},
             {"tool": "resizephotos", "dst": str(secret), "dst_sha256": sha(secret)},
             {"tool": "resizephotos", "dst": str(out / ".." / "secret.txt"), "dst_sha256": sha(secret)}]
    (out / core.MANIFEST_NAME).write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    u = core.undo(out)
    assert secret.exists() and u.removed == 0


def test_mixed_case_duplicates_scanned_once_on_case_insensitive_fs(folder):
    Image.new("RGB", (3000, 2000)).save(folder / "UP.JPG")
    names = [p.name for p in core.scan([folder]).files]
    assert names.count("UP.JPG") == 1
