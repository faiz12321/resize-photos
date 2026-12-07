import os
import json
import threading
import urllib.error
import urllib.request

import pytest
from PIL import Image

from resizephotos import server


@pytest.fixture
def app():
    a, url = server.start(open_browser=False)
    t = threading.Thread(target=a.server.serve_forever, daemon=True)
    t.start()
    yield a, url
    a.server.shutdown()


def post(url, path, body, key):
    base = url.split("/?")[0]
    req = urllib.request.Request(base + path, json.dumps(body).encode(), {"X-Key": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_page_needs_key(app):
    a, url = app
    base = url.split("/?")[0]
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(base + "/")
    assert e.value.code == 403
    html = urllib.request.urlopen(url).read().decode()
    assert a.key in html and "__KEY__" not in html and "Resize Photos" in html


def test_api_rejects_wrong_key(app):
    a, url = app
    assert post(url, "/api/scan", {"folder": "."}, "nope")[0] == 403


def test_full_flow_and_undo(app, tmp_path):
    a, url = app
    f = tmp_path / "p.jpg"
    Image.new("RGB", (3000, 2000), "blue").save(f)
    before = f.read_bytes()
    code, j = post(url, "/api/scan", {"folder": str(tmp_path)}, a.key)
    assert code == 200 and j["count"] == 1
    code, j = post(url, "/api/resize", {"folder": str(tmp_path), "preset": "email"}, a.key)
    assert code == 200 and j["converted"] == 1 and f.read_bytes() == before
    code, j = post(url, "/api/undo", {"folder": str(tmp_path)}, a.key)
    assert code == 200 and j["removed"] == 1 and f.exists()


def test_bad_inputs_are_clear_errors(app, tmp_path):
    a, url = app
    assert post(url, "/api/resize", {"folder": str(tmp_path)}, a.key)[0] == 400
    assert post(url, "/api/scan", {"folder": os.path.abspath(os.sep)}, a.key)[0] == 400
    assert post(url, "/api/undo", {"folder": str(tmp_path)}, a.key)[0] == 400
