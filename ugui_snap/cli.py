"""Command line interface: ``ugui-snap render | diff | batch``."""
import argparse
import json
import os
import sys

from . import __version__
from .core import render
from .diff import diff


def _size(s):
    w, h = s.lower().split("x")
    return int(w), int(h)


def _color(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4)) + ((int(s[6:8], 16),) if len(s) == 8 else (255,))


def _load_fixture(path):
    if not path:
        return None
    data = json.load(open(path, encoding="utf-8"))
    return data["ops"] if isinstance(data, dict) else data


def _render_args(p):
    p.add_argument("--size", type=_size, default=(1080, 1920), help="canvas size, e.g. 1080x1920 (CanvasScaler reference resolution)")
    p.add_argument("--bg", type=_color, default=(0, 0, 0, 255), help="background color, e.g. #2E5242")
    p.add_argument("--project", help="Unity project root (default: first parent folder containing Assets/)")
    p.add_argument("--font", help="fallback TTF for built-in fonts such as Arial (or env UGUI_SNAP_FONT)")
    p.add_argument("--no-canvas-group-alpha", action="store_true", help="ignore CanvasGroup.alpha (useful for fade-in UIs)")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ugui-snap", description="Render Unity uGUI prefabs to PNG without Unity.")
    ap.add_argument("--version", action="version", version=f"ugui-snap {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("render", help="render one prefab to a PNG")
    r.add_argument("prefab")
    r.add_argument("out")
    r.add_argument("--fixture", help="JSON file with preview data ops (clone rows, set texts, ...)")
    _render_args(r)

    d = sub.add_parser("diff", help="pixel-diff two PNGs and write a side-by-side image")
    d.add_argument("a")
    d.add_argument("b")
    d.add_argument("--out", help="side-by-side output PNG")

    b = sub.add_parser("batch", help="render many prefabs from a JSON config and diff them against references")
    b.add_argument("config", help='{"cases": [{"name", "prefab", "reference"?, "fixture"?}], "size"?, "bg"?}')
    b.add_argument("out_dir")
    _render_args(b)

    a = ap.parse_args(argv)
    if a.cmd == "render":
        _, rep = render(a.prefab, a.out, size=a.size, background=a.bg, fixture=_load_fixture(a.fixture),
                        project_root=a.project, font=a.font, use_canvas_group_alpha=not a.no_canvas_group_alpha)
        print(f"{a.out}  ({rep['seconds']}s)")
        for note in rep["notes"]:
            print("  note:", note)
        return 0
    if a.cmd == "diff":
        print(json.dumps(diff(a.a, a.b, a.out)))
        return 0
    cfg = json.load(open(a.config, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(a.config))
    size = _size(cfg["size"]) if "size" in cfg else a.size
    bg = _color(cfg["bg"]) if "bg" in cfg else a.bg
    os.makedirs(a.out_dir, exist_ok=True)
    worst = 0.0
    for c in cfg["cases"]:
        rel = lambda p: p if os.path.isabs(p) else os.path.join(base, p)  # noqa: E731
        out = os.path.join(a.out_dir, c["name"] + ".png")
        _, rep = render(rel(c["prefab"]), out, size=size, background=bg,
                        fixture=_load_fixture(rel(c["fixture"])) if c.get("fixture") else None,
                        project_root=a.project, font=a.font, use_canvas_group_alpha=not a.no_canvas_group_alpha)
        line = f"{c['name']:<32} {rep['seconds']:>5}s"
        if c.get("reference"):
            st = diff(rel(c["reference"]), out, os.path.join(a.out_dir, c["name"] + "-diff.png"),
                      labels=("Unity", "ugui-snap", "Diff x4"))
            worst = max(worst, st["mean"])
            line += f"  mean diff {st['mean']:>5}/255  >40: {st['over40_pct']}%"
        print(line)
        for note in rep["notes"]:
            print("    note:", note)
    return 0


if __name__ == "__main__":
    sys.exit(main())
