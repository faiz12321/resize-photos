"""Safety and correctness tests for Resize Photos core."""
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image

from resizephotos import core


def make_image(path: Path, size=(4000, 3000), fmt=None, color=(200, 30, 30)):
    img = Image.new("RGB", size, color)
    img.save(path, format=fmt)
    return path


class TempDirsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="resizephotos-test-"))
        self.src = self.tmp / "photos"
        self.src.mkdir()
        self.out = self.src / core.OUTPUT_FOLDER_NAME

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestScan(TempDirsTest):
    def test_finds_images_only(self):
        make_image(self.src / "a.jpg")
        make_image(self.src / "b.png")
        (self.src / "note.txt").write_text("hi")
        res = core.scan([self.src])
        self.assertEqual(len(res.files), 2)
        self.assertGreater(res.total_bytes, 0)

    def test_missing_folder_is_empty_not_crash(self):
        res = core.scan([self.tmp / "nope"])
        self.assertEqual(res.files, [])

    def test_refuses_drive_root(self):
        import os
        import sys
        root = Path(os.path.abspath(os.sep))
        with self.assertRaises(core.UnsafePathError):
            core.scan([root])
        system = Path(os.environ.get("SystemRoot", r"C:\Windows")) if sys.platform == "win32" else Path("/etc")
        with self.assertRaises(core.UnsafePathError):
            core.scan([system])

    def test_skips_symlinked_dirs(self):
        real = self.tmp / "real"
        real.mkdir()
        make_image(real / "inside.jpg")
        link = self.src / "linked"
        try:
            link.symlink_to(real, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        res = core.scan([self.src])
        self.assertEqual(res.files, [])
        self.assertEqual(res.skipped_links, 1)

    def test_cloud_folder_skipped_unless_opted_in(self):
        cloud = self.tmp / "OneDrive" / "pics"
        cloud.mkdir(parents=True)
        make_image(cloud / "c.jpg")
        res = core.scan([self.tmp / "OneDrive"])
        self.assertEqual(res.files, [])
        self.assertEqual(res.skipped_cloud, 1)
        res2 = core.scan([self.tmp / "OneDrive"], include_cloud=True)
        self.assertEqual(len(res2.files), 1)

    def test_cloud_subfolder_pruned_midwalk(self):
        deep = self.src / "Dropbox" / "nested"
        deep.mkdir(parents=True)
        make_image(deep / "d.jpg")
        make_image(self.src / "plain.jpg")
        res = core.scan([self.src])
        self.assertEqual([f.name for f in res.files], ["plain.jpg"])

    def test_duplicate_listings_deduped(self):
        make_image(self.src / "once.jpg")
        res = core.scan([self.src, self.src])
        self.assertEqual(len(res.files), 1)


class TestTargetSize(unittest.TestCase):
    def test_longest_side(self):
        self.assertEqual(core.target_size((4000, 3000), "longest", 1600), (1600, 1200))
        self.assertEqual(core.target_size((1000, 4000), "longest", 2000), (500, 2000))

    def test_never_upscales(self):
        self.assertIsNone(core.target_size((800, 600), "longest", 1600))
        self.assertIsNone(core.target_size((1600, 1200), "longest", 1600))

    def test_percent(self):
        self.assertEqual(core.target_size((4000, 2000), "percent", 50), (2000, 1000))
        self.assertIsNone(core.target_size((4000, 2000), "percent", 100))

    def test_bad_mode(self):
        with self.assertRaises(ValueError):
            core.target_size((100, 100), "weird", 10)


class TestConvert(TempDirsTest):
    def test_convert_writes_copy_and_manifest(self):
        src = make_image(self.src / "big.jpg")
        stats = core.convert([src], self.out, "longest", 1600)
        self.assertEqual(stats.converted, 1)
        dest = self.out / "big.jpg"
        self.assertTrue(dest.exists())
        with Image.open(dest) as img:
            self.assertEqual(img.size, (1600, 1200))
        # Original untouched
        with Image.open(src) as img:
            self.assertEqual(img.size, (4000, 3000))
        lines = (self.out / core.MANIFEST_NAME).read_text().strip().splitlines()
        self.assertEqual(len(lines), 2)  # header + 1 record
        rec = json.loads(lines[1])
        self.assertEqual(rec["tool"], "resizephotos")
        self.assertEqual(rec["dst"], str(dest))
        self.assertTrue(rec["dst_sha256"])

    def test_already_small_skipped(self):
        src = make_image(self.src / "tiny.jpg", size=(800, 600))
        stats = core.convert([src], self.out, "longest", 1600)
        self.assertEqual(stats.already_small, 1)
        self.assertFalse((self.out / "tiny.jpg").exists())

    def test_never_overwrites_existing(self):
        self.out.mkdir(parents=True)
        precious = self.out / "photo.jpg"
        make_image(precious, size=(10, 10), color=(1, 2, 3))
        before = precious.read_bytes()
        src = make_image(self.src / "photo.jpg")
        stats = core.convert([src], self.out, "longest", 1600)
        self.assertEqual(stats.converted, 1)
        self.assertEqual(precious.read_bytes(), before)
        self.assertTrue((self.out / "photo (2).jpg").exists())

    def test_percent_preset(self):
        src = make_image(self.src / "half.png")
        core.convert([src], self.out, "percent", 50)
        with Image.open(self.out / "half.png") as img:
            self.assertEqual(img.size, (2000, 1500))

    def test_jpeg_quality_and_exif_kept(self):
        buf = io.BytesIO()
        img = Image.new("RGB", (3000, 2000), (10, 20, 30))
        exif = Image.Exif()
        exif[0x0110] = "TestCam"  # Model
        img.save(buf, format="JPEG", exif=exif)
        src = self.src / "exif.jpg"
        src.write_bytes(buf.getvalue())
        core.convert([src], self.out, "longest", 1500)
        with Image.open(self.out / "exif.jpg") as out:
            self.assertEqual(out.getexif().get(0x0110), "TestCam")

    def test_corrupt_file_counts_failed(self):
        bad = self.src / "broken.jpg"
        bad.write_bytes(b"not an image at all")
        stats = core.convert([bad], self.out, "longest", 100)
        self.assertEqual(stats.failed, 1)
        self.assertEqual(stats.converted, 0)

    def test_manifest_appended_per_file(self):
        files = [make_image(self.src / f"p{i}.jpg") for i in range(3)]
        core.convert(files, self.out, "longest", 1600)
        lines = (self.out / core.MANIFEST_NAME).read_text().strip().splitlines()
        self.assertEqual(len(lines), 4)  # header + 3
        for line in lines[1:]:
            rec = json.loads(line)
            self.assertTrue(Path(rec["dst"]).exists())


class TestUndo(TempDirsTest):
    def _convert_one(self, name="big.jpg"):
        src = make_image(self.src / name)
        core.convert([src], self.out, "longest", 1600)
        return self.out / name

    def test_undo_removes_own_copy(self):
        dest = self._convert_one()
        stats = core.undo(self.out)
        self.assertEqual(stats.removed, 1)
        self.assertFalse(dest.exists())
        # Manifest and empty folder tidied away
        self.assertFalse(self.out.exists())

    def test_undo_leaves_edited_copy(self):
        dest = self._convert_one()
        dest.write_bytes(b"user edited this")  # no longer matches fingerprint
        stats = core.undo(self.out)
        self.assertEqual(stats.kept_changed, 1)
        self.assertEqual(stats.removed, 0)
        self.assertTrue(dest.exists())
        # Folder stays because the edited file is still in it
        self.assertTrue(self.out.exists())

    def test_undo_without_manifest_is_noop(self):
        self.out.mkdir(parents=True)
        stranger = self.out / "not-ours.jpg"
        make_image(stranger, size=(5, 5))
        stats = core.undo(self.out)
        self.assertEqual(stats.removed, 0)
        self.assertTrue(stranger.exists())

    def test_undo_ignores_paths_outside_outdir(self):
        dest = self._convert_one()
        # Forged record pointing outside the output folder
        outside = self.tmp / "victim.jpg"
        make_image(outside, size=(9, 9))
        rec = {"tool": "resizephotos", "dst": str(outside),
               "dst_sha256": core._sha256(outside)}
        with open(self.out / core.MANIFEST_NAME, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        stats = core.undo(self.out)
        self.assertTrue(outside.exists())
        self.assertEqual(stats.kept_foreign, 1)

    def test_undo_tolerates_garbage_manifest_lines(self):
        self._convert_one()
        with open(self.out / core.MANIFEST_NAME, "a", encoding="utf-8") as fh:
            fh.write("this is not json\n")
            fh.write('{"tool": "othertool", "dst": "/x"}\n')
        stats = core.undo(self.out)
        self.assertEqual(stats.removed, 1)


if __name__ == "__main__":
    unittest.main()



class TestOwnOutputIgnored(unittest.TestCase):
    def test_rerun_does_not_resize_its_own_copies(self):
        import tempfile
        d = Path(tempfile.mkdtemp())
        Image.new("RGB", (4000, 3000), "red").save(d / "a.jpg")
        for _ in range(2):
            res = core.scan([d])
            assert [p.name for p in res.files] == ["a.jpg"]
            core.convert(res.files, d / core.OUTPUT_FOLDER_NAME, "percent", 50)
        names = sorted(p.name for p in (d / core.OUTPUT_FOLDER_NAME).glob("*.jpg"))
        assert names == ["a (2).jpg", "a.jpg"], names

    def test_any_folder_with_our_manifest_is_skipped(self):
        import tempfile
        d = Path(tempfile.mkdtemp())
        sub = d / "renamed output"
        sub.mkdir()
        Image.new("RGB", (100, 100), "blue").save(sub / "x.jpg")
        (sub / core.MANIFEST_NAME).write_text("{}\n")
        assert core.scan([d]).files == []
