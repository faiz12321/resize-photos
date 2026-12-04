from PIL import Image
from resizephotos import cli


def test_resize_then_undo(tmp_path):
    f = tmp_path / "a.jpg"
    Image.new("RGB", (3200, 2000), "red").save(f)
    before = f.read_bytes()
    assert cli.main(["resize", str(tmp_path)]) == 0
    out = tmp_path / "Resized copies"
    copies = [p for p in out.glob("*.jpg")]
    assert len(copies) == 1 and max(Image.open(copies[0]).size) == 1600
    assert f.read_bytes() == before
    assert cli.main(["undo", str(out)]) == 0
    assert not list(out.glob("*.jpg")) and f.exists()
