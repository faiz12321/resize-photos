"""Command line for Resize Photos: resize copies into 'Resized copies', or undo."""
import argparse
from pathlib import Path

from . import core


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="resizephotos", description="Make smaller copies of photos. Originals are never changed.")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("resize", help="make resized copies")
    r.add_argument("folder", type=Path)
    r.add_argument("--preset", choices=sorted(core.PRESETS), default="email")
    r.add_argument("--include-cloud", action="store_true")
    u = sub.add_parser("undo", help="delete only the copies this tool made (verified by checksum)")
    u.add_argument("out_dir", type=Path)
    w = sub.add_parser("ui", help="open the window (default)")
    w.add_argument("--no-browser", action="store_true")
    a = p.parse_args(argv or ["ui"])
    if a.cmd == "ui":
        from . import server
        app, url = server.start(open_browser=not a.no_browser)
        print("Resize Photos is running. Keep this window open. Close it to quit.", flush=True)
        print(url, flush=True)
        try:
            app.server.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0
    if a.cmd == "resize":
        try:
            core.check_folder_safe(a.folder)
        except core.UnsafePathError as exc:
            print(exc)
            return 2
        res = core.scan([a.folder], include_cloud=a.include_cloud)
        _, mode, amount = core.PRESETS[a.preset]
        out = a.folder / core.OUTPUT_FOLDER_NAME
        try:
            s = core.convert(res.files, out, mode, amount)
        except core.UnsafePathError as exc:
            print(exc)
            return 2
        print(f"Resized {s.converted}, already small {s.already_small}, not smaller (skipped) {s.not_smaller}, failed {s.failed}. Copies in: {out}")
        for name in s.failed_names[:20]:
            print(f"  could not read: {name}")
        return 1 if s.failed else 0
    s = core.undo(a.out_dir)
    if s.refused:
        print(s.refused)
        return 1
    print(f"Removed {s.removed}; kept (changed {s.kept_changed}, missing {s.kept_missing}, foreign {s.kept_foreign}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

