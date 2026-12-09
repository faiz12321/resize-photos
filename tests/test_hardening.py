"""Fixes from the independent review: forged manifests, odd records, races, bigger copies."""
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

import pytest
from PIL import Image

from resizephotos import core


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@pytest.fixture
def folder():
    d = Path(tempfile.mkdtemp()) / "pics"
    d.mkdir()
    return d


def make_copies(folder, n=2):
    for i in range(n):
        Image.effect_noise((2400, 1600), 60).convert("RGB").save(folder / f"p{i}.jpg", quality=95)
    out = folder / core.OUTPUT_FOLDER_NAME
    st = core.convert(core.scan([folder]).files, out, "longest", 800)
    assert st.converted == n
    return out


def write_manifest(out, lines):
    (out / core.MANIFEST_NAME).write_text("\n".join(json.dumps(x) for x in lines) + "\n")


HEADER = dict(core.MANIFEST_HEADER)


def test_forged_record_in_a_folder_not_named_resized_copies_deletes_nothing(folder):
    victim = folder / "keep.jpg"
    Image.new("RGB", (50, 50)).save(victim)
    write_manifest(folder, [HEADER, {"tool": "resizephotos", "name": "keep.jpg", "dst_sha256": sha(victim)}])
    st = core.undo(folder)
    assert victim.exists() and st.removed == 0 and st.refused


def test_manifest_without_header_is_refused(folder):
    out = make_copies(folder)
    lines = [json.loads(l) for l in (out / core.MANIFEST_NAME).read_text().splitlines()][1:]
    write_manifest(out, lines)
    st = core.undo(out)
    assert st.refused and st.removed == 0 and len(list(out.glob("*.jpg"))) == 2


def test_records_with_wrong_types_do_not_crash_undo(folder):
    out = make_copies(folder)
    good = [json.loads(l) for l in (out / core.MANIFEST_NAME).read_text().splitlines()]
    with open(out / core.MANIFEST_NAME, "a") as fh:
        fh.write("[1,2,3]\n42\n\"str\"\nnull\n")
        fh.write(json.dumps({"tool": "resizephotos", "name": 5, "dst_sha256": "x"}) + "\n")
        fh.write(json.dumps({"tool": "resizephotos", "name": "a.jpg", "dst_sha256": None}) + "\n")
        fh.write(json.dumps({"tool": "resizephotos", "name": ["a"], "dst_sha256": "x"}) + "\n")
    st = core.undo(out)
    assert st.removed == 2 and st.kept_foreign == 3


@pytest.mark.parametrize("bad", ["../p0.jpg", "sub/x.jpg", "..\\x.jpg", "..", ".", "",
                                 core.MANIFEST_NAME])
def test_names_that_point_elsewhere_are_never_followed(folder, bad):
    out = make_copies(folder, 1)
    outside = folder / "p0.jpg"
    keep = folder / "keep.txt"
    keep.write_text("x")
    write_manifest(out, [HEADER, {"tool": "resizephotos", "name": bad, "dst_sha256": sha(outside)},
                         {"tool": "resizephotos", "name": bad, "dst_sha256": sha(keep)}])
    st = core.undo(out)
    assert outside.exists() and keep.exists() and st.removed == 0


def test_undo_still_works_after_the_project_folder_is_moved(folder):
    out = make_copies(folder)
    moved = folder.parent / "moved"
    shutil.move(str(folder), str(moved))
    st = core.undo(moved / core.OUTPUT_FOLDER_NAME)
    assert st.removed == 2


def test_undo_with_relative_path(folder):
    out = make_copies(folder)
    cwd = os.getcwd()
    os.chdir(folder)
    try:
        st = core.undo(Path(core.OUTPUT_FOLDER_NAME))
    finally:
        os.chdir(cwd)
    assert st.removed == 2


def test_copy_replaced_by_symlink_is_not_followed(folder):
    out = make_copies(folder, 1)
    target = folder / "precious.jpg"
    shutil.copy(next(out.glob("*.jpg")), target)
    cp = next(out.glob("*.jpg"))
    cp.unlink()
    try:
        os.symlink(target, cp)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not allowed here")
    st = core.undo(out)
    assert target.exists() and st.removed == 0


def test_convert_refuses_a_linked_output_folder(folder):
    Image.effect_noise((2400, 1600), 60).convert("RGB").save(folder / "a.jpg", quality=95)
    elsewhere = folder.parent / "elsewhere"
    elsewhere.mkdir()
    link = folder / core.OUTPUT_FOLDER_NAME
    try:
        os.symlink(elsewhere, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not allowed here")
    with pytest.raises(core.UnsafePathError):
        core.convert([folder / "a.jpg"], link, "longest", 800)
    assert list(elsewhere.iterdir()) == []


def test_existing_file_is_never_overwritten(folder):
    out = folder / core.OUTPUT_FOLDER_NAME
    out.mkdir()
    mine = out / "a.jpg"
    mine.write_bytes(b"precious")
    Image.effect_noise((2400, 1600), 60).convert("RGB").save(folder / "a.jpg", quality=95)
    st = core.convert([folder / "a.jpg"], out, "longest", 800)
    assert st.converted == 1 and mine.read_bytes() == b"precious" and (out / "a (2).jpg").exists()


def test_create_exclusive_skips_a_name_taken_at_the_last_moment(folder):
    (folder / "x.jpg").write_bytes(b"1")
    (folder / "x (2).jpg").write_bytes(b"2")
    dest, fh = core._create_exclusive(folder, "x", ".jpg")
    fh.close()
    assert dest.name == "x (3).jpg" and (folder / "x.jpg").read_bytes() == b"1"


def test_a_copy_that_is_not_smaller_is_not_kept(folder):
    # Tiny, already heavily compressed original: a q92 re-save of it would be bigger.
    p = folder / "tiny.jpg"
    Image.effect_noise((1700, 1700), 90).convert("RGB").save(p, quality=20)
    out = folder / core.OUTPUT_FOLDER_NAME
    st = core.convert([p], out, "percent", 99)
    assert st.converted == 0 and st.not_smaller + st.already_small == 1
    assert [f.name for f in out.iterdir()] == [core.MANIFEST_NAME]


def test_failed_files_are_named_and_leave_no_leftovers(folder):
    (folder / "bad.jpg").write_bytes(b"not a picture")
    out = folder / core.OUTPUT_FOLDER_NAME
    st = core.convert([folder / "bad.jpg"], out, "longest", 800)
    assert st.failed == 1 and st.failed_names == ["bad.jpg"]
    assert [f.name for f in out.iterdir()] == [core.MANIFEST_NAME]


def test_manifest_write_failure_removes_the_copy(folder, monkeypatch):
    Image.effect_noise((2400, 1600), 60).convert("RGB").save(folder / "a.jpg", quality=95)
    out = folder / core.OUTPUT_FOLDER_NAME

    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(core, "_append_manifest", lambda mp, rec: boom() if "name" in rec else None)
    st = core.convert([folder / "a.jpg"], out, "longest", 800)
    assert st.failed == 1 and not list(out.glob("*.jpg"))


def test_webp_keeps_exif(folder):
    ex = Image.Exif()
    ex[271] = "TestCam"
    Image.effect_noise((2400, 1600), 60).convert("RGB").save(folder / "w.webp", exif=ex, quality=95)
    out = folder / core.OUTPUT_FOLDER_NAME
    st = core.convert([folder / "w.webp"], out, "longest", 800)
    assert st.converted == 1
    with Image.open(out / "w.webp") as im:
        assert im.getexif().get(271) == "TestCam"


def _serve():
    import threading
    from resizephotos import server
    app, url = server.start(open_browser=False)
    threading.Thread(target=app.server.serve_forever, daemon=True).start()
    return app, app.server.server_address[1]


def test_server_page_key_must_match_exactly_and_big_posts_are_refused():
    import http.client
    app, port = _serve()
    try:
        c = http.client.HTTPConnection("127.0.0.1", port)
        c.request("GET", "/?x=k=" + app.key)
        assert c.getresponse().status == 403
        c = http.client.HTTPConnection("127.0.0.1", port)
        c.request("GET", "/?k=" + app.key + "extra")
        assert c.getresponse().status == 403
        c = http.client.HTTPConnection("127.0.0.1", port)
        c.request("GET", "/?k=" + app.key)
        assert c.getresponse().status == 200
        c = http.client.HTTPConnection("127.0.0.1", port)
        c.putrequest("POST", "/api/scan")
        c.putheader("X-Key", app.key)
        c.putheader("Content-Length", "99999999")
        c.endheaders()
        assert c.getresponse().status == 413
    finally:
        app.server.shutdown()


def test_server_undo_reports_refusal_for_a_foreign_manifest(folder):
    import http.client
    out = folder / core.OUTPUT_FOLDER_NAME
    out.mkdir()
    write_manifest(out, [{"tool": "resizephotos", "name": "a.jpg", "dst_sha256": "0"}])
    (out / "a.jpg").write_text("x")
    app, port = _serve()
    try:
        c = http.client.HTTPConnection("127.0.0.1", port)
        body = json.dumps({"folder": str(folder)})
        c.request("POST", "/api/undo", body, {"X-Key": app.key, "Content-Length": str(len(body))})
        r = c.getresponse()
        assert r.status == 400 and (out / "a.jpg").exists()
    finally:
        app.server.shutdown()
