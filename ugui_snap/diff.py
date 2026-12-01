"""Pixel diff between two renders (e.g. Unity screenshot vs ugui-snap output)."""
from PIL import Image, ImageChops, ImageDraw, ImageFont


def diff(a_path, b_path, out=None, labels=("A", "B", "Diff x4")):
    """Compare two images of the same size. Returns a stats dict; writes a side-by-side image when ``out`` is set."""
    a = Image.open(a_path).convert("RGB")
    b = Image.open(b_path).convert("RGB").resize(a.size)
    g = ImageChops.difference(a, b).convert("L")
    hist = g.histogram()
    n = a.size[0] * a.size[1]
    stats = {
        "mean": round(sum(i * c for i, c in enumerate(hist)) / n, 2),
        "over16_pct": round(sum(hist[16:]) / n * 100, 2),
        "over40_pct": round(sum(hist[40:]) / n * 100, 2),
        "bbox_over40": g.point(lambda v: 255 if v > 40 else 0).getbbox(),
    }
    if out:
        heat = g.point(lambda v: min(255, v * 4))
        base = Image.blend(a.convert("L").convert("RGB"), Image.new("RGB", a.size), 0.6)
        heat_rgb = ImageChops.add(base, Image.merge("RGB", (heat, Image.new("L", a.size), Image.new("L", a.size))))
        W, H = a.size
        pad = max(40, H // 30)
        canvas = Image.new("RGB", (W * 3 + 40, H + pad), (255, 255, 255))
        font = ImageFont.load_default(int(pad * 0.6))
        d = ImageDraw.Draw(canvas)
        for i, (im, t) in enumerate(zip((a, b, heat_rgb), labels)):
            canvas.paste(im, (i * (W + 20), pad))
            d.text((i * (W + 20) + 8, pad * 0.15), t, fill=(0, 0, 0), font=font)
        canvas.save(out)
    return stats
