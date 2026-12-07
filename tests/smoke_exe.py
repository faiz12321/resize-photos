"""Smoke test: python tests/smoke_exe.py <path-to-exe-or-'python run.py'>"""
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

cmd = shlex.split(sys.argv[1], posix=(os.name != "nt"))
base = os.path.realpath(tempfile.mkdtemp(prefix="smoke", dir=os.environ.get("RESIZEPHOTOS_TEST_TMP")))
proc = None
try:
    from PIL import Image
    pics = os.path.join(base, "pics")
    os.makedirs(pics)
    orig = os.path.join(pics, "one.jpg")
    Image.new("RGB", (3200, 2000), (200, 120, 40)).save(orig)
    before = open(orig, "rb").read()

    out = subprocess.run(cmd + ["resize", pics], capture_output=True, text=True, timeout=120)
    print(out.stdout, out.stderr)
    copy = os.path.join(pics, "Resized copies", "one.jpg")
    assert out.returncode == 0 and os.path.exists(copy), "resize failed"
    with Image.open(copy) as j:
        assert max(j.size) == 1600, "wrong size"
    assert open(orig, "rb").read() == before, "original was touched"

    out = subprocess.run(cmd + ["undo", os.path.join(pics, "Resized copies")], capture_output=True, text=True, timeout=120)
    print(out.stdout, out.stderr)
    assert out.returncode == 0 and not os.path.exists(copy), "undo failed"
    assert open(orig, "rb").read() == before, "original was touched by undo"

    proc = subprocess.Popen(cmd + ["ui", "--no-browser"], stdout=subprocess.PIPE, text=True)
    url = None
    end = time.time() + 60
    while time.time() < end:
        line = proc.stdout.readline()
        if line.startswith("http://127.0.0.1:"):
            url = line.strip()
            break
    assert url, "ui did not print its link"
    html = urllib.request.urlopen(url, timeout=15).read().decode()
    assert "Resize Photos" in html and "__KEY__" not in html
    print("SMOKE OK")
finally:
    if proc:
        proc.kill()
    shutil.rmtree(base, ignore_errors=True)
