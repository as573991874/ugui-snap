"""Render Unity uGUI prefabs to PNG without running Unity.

The renderer reads the text-serialized ``.prefab`` (YAML) directly, expands nested
prefab instances, re-implements the uGUI layout rules (RectTransform anchors, layout
groups, ContentSizeFitter) and draws Images / Texts with Pillow using the PNG and TTF
files of the Unity project.
"""
import copy
import json
import math
import os
import re
import struct
import time
from functools import lru_cache

import yaml
from PIL import Image, ImageDraw, ImageFont

REF_PPU = 100.0  # Canvas.referencePixelsPerUnit default
_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

# Script GUIDs of the built-in uGUI components. They are identical in every Unity
# project (package com.unity.ugui), so projects without a Library folder still work.
BUILTIN_SCRIPTS = {
    "fe87c0e1cc204ed48ad3b37840f39efc": "Image",
    "1344c3c82d62a2a41a3576d8abb8e3ea": "RawImage",
    "5f7201a12d95ffc409449d95f23cf332": "Text",
    "e19747de3f5aca642ab2be37e372fb86": "Outline",
    "cfabb0440166ab443bba8876756fdfa9": "Shadow",
    "020ee4c1798a3d243a4b8cbfee6cac2d": "PositionAsUV1",
    "30649d3a9faa99c48a7b1166b86bf2a0": "HorizontalLayoutGroup",
    "59f8146938fff824cb5fd77236b75775": "VerticalLayoutGroup",
    "8a8695521f0d02e499659fee002a26c2": "GridLayoutGroup",
    "306cc8c2b49d7114eaa3623786fc2126": "LayoutElement",
    "3245ec927659c4140ac4f8d17403cc18": "ContentSizeFitter",
    "86710e43de46f6f4bac7c8e50813a599": "AspectRatioFitter",
    "31a19414c41e5ae4aae2af33fee712f6": "Mask",
    "3312d7739989d2b4e91e6319e9a96d76": "RectMask2D",
    "4e29b1a8efbd4b44bb3f3716e73f07ff": "Button",
    "9085046f02f69544eb97fd06b6048fe2": "Toggle",
    "67db9e8f0e2ae9c40bc1e2b64352a6b4": "Slider",
    "2a4db7a114972834c8e4117be1d82ba3": "Scrollbar",
    "1aa08ab6e0800fa44ae55d278d1423e3": "ScrollRect",
    "d199490a83bb2b844b9695cbf13b01ef": "InputField",
    "0d0b652f32a2cc243917e4028fa0f046": "Dropdown",
    "0cd44c1031e13a943bb63640046fad76": "CanvasScaler",
    "dc42784cf147c0c48a680349fa168899": "GraphicRaycaster",
    "2fafe2cfe61f6974895a912c3755e8f1": "ToggleGroup",
}

# Components that do not draw anything (or are handled elsewhere).
SILENT = {"Image", "Text", "Outline", "Shadow", "GraphicRaycaster", "LayoutElement", "Button", "Canvas", "CanvasGroup",
          "CanvasScaler", "ContentSizeFitter", "Mask", "RectMask2D", "ScrollRect", "Toggle", "ToggleGroup", "Scrollbar",
          "HorizontalLayoutGroup", "VerticalLayoutGroup", "GridLayoutGroup", "AspectRatioFitter", "Selectable"}
GROUPS = ("HorizontalLayoutGroup", "VerticalLayoutGroup", "GridLayoutGroup")


# ============================================================ project / asset index
def find_project_root(path):
    """Walk up from ``path`` until a folder that contains ``Assets/`` is found."""
    cur = os.path.abspath(os.path.dirname(path) if os.path.isfile(path) else path)
    while True:
        if os.path.isdir(os.path.join(cur, "Assets")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            raise FileNotFoundError(f"no Unity project (folder with Assets/) above {path}")
        cur = parent


class _Index:
    """Disk-cached index (GUID -> path, or file name -> path). Rebuilt once when a key is missing."""

    def __init__(self, project, name, tops, suffix, by_name=False):
        self.project = project
        self.file = os.path.join(project.cache_dir, name + ".json")
        self.tops, self.suffix, self.by_name = tops, suffix, by_name
        self.data, self.fresh, self._misses = None, False, None

    def _scan(self):
        idx = {}
        for top in self.tops:
            base = os.path.join(self.project.root, top)
            for d, _, fs in os.walk(base):
                for f in fs:
                    if not f.endswith(self.suffix):
                        continue
                    p = os.path.join(d, f)
                    if self.by_name:
                        idx.setdefault(f[:-len(self.suffix)], os.path.relpath(p, self.project.root))
                        continue
                    try:
                        with open(p, errors="ignore") as fh:
                            m = re.search(r"guid: (\w{32})", fh.read(400))
                    except OSError:
                        continue
                    if m:
                        idx[m.group(1)] = os.path.relpath(p[:-5], self.project.root)
        return idx

    def misses(self):
        if self._misses is None:
            try:
                self._misses = set(json.load(open(self.file + ".miss")))
            except (OSError, ValueError):
                self._misses = set()
        return self._misses

    def _rebuild(self):
        self.data = self._scan()
        self.fresh, self._misses = True, set()
        os.makedirs(self.project.cache_dir, exist_ok=True)
        json.dump(self.data, open(self.file, "w"))
        if os.path.exists(self.file + ".miss"):
            os.remove(self.file + ".miss")

    def get(self, key):
        if self.data is None:
            try:
                self.data = json.load(open(self.file))
            except (OSError, ValueError):
                self._rebuild()
        builtin = isinstance(key, str) and key.startswith("0000000000000000")  # Unity built-in resources
        if key not in self.data and not self.fresh and not builtin and key not in self.misses():
            self._rebuild()
            if key not in self.data:
                self.misses().add(key)
                json.dump(sorted(self._misses), open(self.file + ".miss", "w"))
        p = self.data.get(key)
        return os.path.join(self.project.root, p) if p else None


class Project:
    def __init__(self, root, cache_dir=None, font=None):
        self.root = os.path.abspath(root)
        self.cache_dir = cache_dir or os.path.join(self.root, "Library", "ugui-snap")
        self.fallback_font = font or os.environ.get("UGUI_SNAP_FONT")
        self.assets = _Index(self, "guid_assets", ("Assets", "Packages"), ".meta")
        self.scripts = _Index(self, "guid_scripts", ("Assets", "Library/PackageCache", "Packages"), ".cs.meta")
        self.pngs = _Index(self, "png_by_name", ("Assets",), ".png", by_name=True)
        self.report = set()
        self.unknown = {}  # custom components that were skipped: name -> count

    def script_name(self, guid):
        if guid in BUILTIN_SCRIPTS:
            return BUILTIN_SCRIPTS[guid]
        p = self.scripts.get(guid)
        return os.path.basename(p)[:-3] if p else "?"


# ============================================================ YAML / nested prefabs
DOC_RE = re.compile(r"^--- !u!(\d+) &(-?\d+)( stripped)?\s*$", re.M)


def parse_unity_yaml(path):
    text = open(path, encoding="utf-8", errors="ignore").read()
    objs, heads = {}, list(DOC_RE.finditer(text))
    for i, m in enumerate(heads):
        body = text[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        try:
            data = yaml.load(body, Loader=_YAML_LOADER) or {}
        except yaml.YAMLError:
            continue
        if isinstance(data, dict) and len(data) == 1:
            (tname, fields), = data.items()
        else:
            tname, fields = "?", data
        objs[int(m.group(2))] = {"cls": int(m.group(1)), "type": tname, "d": fields or {}, "stripped": bool(m.group(3))}
    return objs


def set_path(d, path, value):
    """Apply a prefab override ``propertyPath`` such as ``m_AnchoredPosition.x``."""
    cur, parts = d, path.split(".")
    for i, p in enumerate(parts):
        last = i == len(parts) - 1
        if p == "Array":
            continue
        am = re.match(r"data\[(\d+)\]", p)
        if am:
            idx = int(am.group(1))
            if not isinstance(cur, list):
                return
            while len(cur) <= idx:
                cur.append({})
            if last:
                cur[idx] = value
            else:
                cur = cur[idx]
            continue
        if p == "size" and isinstance(cur, list):
            return
        if last:
            cur[p] = value
        else:
            if not isinstance(cur.get(p), (dict, list)):
                cur[p] = {}
            cur = cur[p]


def _num(v):
    if isinstance(v, str) and re.fullmatch(r"-?\d+(\.\d+)?(e-?\d+)?", v):
        return float(v)
    return v


class Scene:
    """Flattened object table of a prefab and its nested prefabs. Key = (scope, fileID)."""

    def __init__(self, project):
        self.project, self.objs, self.alias = project, {}, {}

    def key(self, scope, fid):
        k = (scope, fid)
        while k in self.alias:
            k = self.alias[k]
        return k

    def load(self, path, scope):
        raw = parse_unity_yaml(path)
        for fid, o in raw.items():
            if o["stripped"]:
                src = (o["d"].get("m_CorrespondingSourceObject") or {}).get("fileID")
                inst = (o["d"].get("m_PrefabInstance") or {}).get("fileID")
                self.alias[(scope, fid)] = (f"{scope}/{inst}", src)
            elif o["cls"] != 1001:
                self.objs[(scope, fid)] = dict(o, scope=scope)
        for fid, o in raw.items():
            if o["cls"] != 1001:
                continue
            mod = o["d"].get("m_Modification") or {}
            src_guid = (o["d"].get("m_SourcePrefab") or {}).get("guid")
            src_path = self.project.assets.get(src_guid)
            sub = f"{scope}/{fid}"
            if not src_path:
                self.project.report.add(f"nested prefab {src_guid} not found")
                continue
            root_rt = self.load(src_path, sub)
            for m in mod.get("m_Modifications") or []:
                tgt = m.get("target") or {}
                if tgt.get("guid") != src_guid:
                    self.project.report.add("overrides on prefabs nested more than one level deep are ignored")
                    continue
                k = (sub, tgt.get("fileID"))
                if k in self.objs:
                    ref = m.get("objectReference") or {}
                    set_path(self.objs[k]["d"], m["propertyPath"], ref if ref.get("fileID") else _num(m.get("value")))
            for rc in mod.get("m_RemovedComponents") or []:
                self.objs.pop((sub, rc.get("fileID")), None)
            parent = (mod.get("m_TransformParent") or {}).get("fileID")
            if root_rt and parent:
                self.objs[root_rt]["parent_override"] = (scope, parent)
        for k, o in self.objs.items():
            if k[0] == scope and o["cls"] == 224 and not (o["d"].get("m_Father") or {}).get("fileID"):
                return k
        return None


class Node:
    def __init__(self, rt, go):
        self.rt, self.go = rt, go
        self.children, self.comps, self.parent = [], [], None
        self.rect = (0.0, 0.0, 0.0, 0.0)  # (x0, y0, x1, y1) in canvas units, y up

    @property
    def name(self):
        return self.go["d"].get("m_Name", "?") if self.go else "?"

    def comp(self, name):
        for n, d in self.comps:
            if n == name and int(d.get("m_Enabled", 1)):
                return d
        return None

    def active(self):
        return not self.go or int(self.go["d"].get("m_IsActive", 1)) == 1

    def path(self):
        names, cur = [], self
        while cur is not None:
            names.append(cur.name)
            cur = cur.parent
        return "/".join(reversed(names))

    def find(self, path):
        cur = self
        for part in path.split("/"):
            nxt = next((c for c in cur.children if c.name == part), None)
            if nxt is None:
                raise KeyError(f"'{part}' not found under {cur.path()}")
            cur = nxt
        return cur

    def clone(self, parent):
        n = Node(copy.deepcopy(self.rt), copy.deepcopy(self.go))
        n.comps = [[a, copy.deepcopy(b)] for a, b in self.comps]
        n.parent = parent
        n.children = [c.clone(n) for c in self.children]
        return n


def build_tree(scene, root_key):
    nodes = {}
    for k, o in scene.objs.items():
        if o["cls"] != 224:
            continue
        gkey = scene.key(k[0], (o["d"].get("m_GameObject") or {}).get("fileID"))
        go = scene.objs.get(gkey)
        n = Node(o, go)
        if go:
            for c in go["d"].get("m_Component") or []:
                co = scene.objs.get(scene.key(gkey[0], (c.get("component") or {}).get("fileID")))
                if not co:
                    continue
                if co["cls"] == 114:
                    n.comps.append([scene.project.script_name((co["d"].get("m_Script") or {}).get("guid")), co["d"]])
                elif co["cls"] == 223:
                    n.comps.append(["Canvas", co["d"]])
                elif co["cls"] == 225:
                    n.comps.append(["CanvasGroup", co["d"]])
        nodes[k] = n
    for k, n in nodes.items():
        for c in n.rt["d"].get("m_Children") or []:
            ck = scene.key(k[0], c.get("fileID"))
            if ck in nodes and nodes[ck] not in n.children:
                n.children.append(nodes[ck])
                nodes[ck].parent = n
    for n in nodes.values():
        po = n.rt.get("parent_override")
        if po:
            pk = scene.key(*po)
            if pk in nodes and n not in nodes[pk].children:
                nodes[pk].children.append(n)
                n.parent = nodes[pk]
    return nodes[root_key]


# ============================================================ RectTransform
def v2(d, k, dx=0.0, dy=0.0):
    v = d.get(k) or {}
    return [float(v.get("x", dx)), float(v.get("y", dy))]


def set_v2(d, k, xy):
    d[k] = {"x": xy[0], "y": xy[1]}


def anchor_layout(n, parent_rect):
    d = n.rt["d"]
    amin, amax = v2(d, "m_AnchorMin"), v2(d, "m_AnchorMax")
    pos, size, pivot = v2(d, "m_AnchoredPosition"), v2(d, "m_SizeDelta"), v2(d, "m_Pivot", 0.5, 0.5)
    px0, py0, px1, py1 = parent_rect
    pw, ph = px1 - px0, py1 - py0
    ax0, ay0, ax1, ay1 = px0 + amin[0] * pw, py0 + amin[1] * ph, px0 + amax[0] * pw, py0 + amax[1] * ph
    w, h = (ax1 - ax0) + size[0], (ay1 - ay0) + size[1]
    rx, ry = ax0 + (ax1 - ax0) * pivot[0] + pos[0], ay0 + (ay1 - ay0) * pivot[1] + pos[1]
    n.rect = (rx - w * pivot[0], ry - h * pivot[1], rx - w * pivot[0] + w, ry - h * pivot[1] + h)
    for c in n.children:
        anchor_layout(c, n.rect)


def rsize(n, axis):
    return (n.rect[2] - n.rect[0]) if axis == 0 else (n.rect[3] - n.rect[1])


def local_scale(n):
    sc = n.rt["d"].get("m_LocalScale") or {}
    return float(sc.get("x", 1)), float(sc.get("y", 1))


def set_along_axis(child, axis, pos, size, scale):
    """LayoutGroup.SetChildAlongAxisWithScale: anchor the child to the left / top edge."""
    d = child.rt["d"]
    amin, amax, ap, sd = v2(d, "m_AnchorMin"), v2(d, "m_AnchorMax"), v2(d, "m_AnchoredPosition"), v2(d, "m_SizeDelta")
    pivot = v2(d, "m_Pivot", 0.5, 0.5)
    if size is None:
        size = sd[axis]
    amin[axis] = amax[axis] = 0.0 if axis == 0 else 1.0
    sd[axis] = size
    ap[axis] = (pos + size * pivot[0] * scale) if axis == 0 else (-pos - size * (1 - pivot[1]) * scale)
    for k, v in (("m_AnchorMin", amin), ("m_AnchorMax", amax), ("m_AnchoredPosition", ap), ("m_SizeDelta", sd)):
        set_v2(d, k, v)


def set_size_with_anchors(n, axis, size):
    """RectTransform.SetSizeWithCurrentAnchors."""
    d = n.rt["d"]
    amin, amax, sd = v2(d, "m_AnchorMin"), v2(d, "m_AnchorMax"), v2(d, "m_SizeDelta")
    pr = n.parent.rect if n.parent else (0, 0, 0, 0)
    sd[axis] = size - ((pr[2] - pr[0]) if axis == 0 else (pr[3] - pr[1])) * (amax[axis] - amin[axis])
    set_v2(d, "m_SizeDelta", sd)


# ============================================================ sprites / fonts
@lru_cache(maxsize=None)
def _load_png(path):
    return Image.open(path).convert("RGBA")


def sprite_info(project, ref):
    if not ref or not ref.get("guid"):
        return None
    return _sprite_info(project.assets.get(ref.get("guid")), ref.get("fileID"))


@lru_cache(maxsize=None)
def _sprite_info(path, fid):
    if not path or not path.lower().endswith((".png", ".jpg", ".jpeg", ".tga")):
        return None
    meta = open(path + ".meta", errors="ignore").read() if os.path.exists(path + ".meta") else ""
    ppu = float((re.search(r"spritePixelsToUnits: ([\d.]+)", meta) or [0, 100])[1])
    tex = _load_png(path)
    mode = int((re.search(r"spriteMode: (\d)", meta) or [0, 1])[1])
    if mode == 2 and fid not in (21300000, None):  # sprite sheet: find the sub sprite by internalID
        for blk in re.split(r"\n    - serializedVersion: 2\n", meta)[1:]:
            idm = re.search(r"internalID: (-?\d+)", blk)
            if idm and int(idm.group(1)) == fid:
                r = {k: float(re.search(rf"\b{k}: ([\d.]+)", blk).group(1)) for k in ("x", "y", "width", "height")}
                bm = re.search(r"border: \{x: ([\d.]+), y: ([\d.]+), z: ([\d.]+), w: ([\d.]+)\}", blk)
                H = tex.height
                img = tex.crop((int(r["x"]), int(H - r["y"] - r["height"]), int(r["x"] + r["width"]), int(H - r["y"])))
                return {"img": img, "border": [float(v) for v in bm.groups()] if bm else [0] * 4, "ppu": ppu}
    bm = re.search(r"spriteBorder: \{x: ([\d.]+), y: ([\d.]+), z: ([\d.]+), w: ([\d.]+)\}", meta)
    return {"img": tex, "border": [float(v) for v in bm.groups()] if bm else [0] * 4, "ppu": ppu}


def sprite_ref_by_name(project, name):
    p = project.pngs.get(name)
    if not p:
        project.report.add(f"fixture sprite '{name}' not found")
        return None
    guid = re.search(r"guid: (\w{32})", open(p + ".meta").read()).group(1)
    return {"fileID": 21300000, "guid": guid, "type": 3}


def font_path(project, ref):
    p = project.assets.get((ref or {}).get("guid")) if ref else None
    if p and p.lower().endswith((".ttf", ".otf", ".ttc")):
        return p
    return project.fallback_font


@lru_cache(maxsize=None)
def _font(path, px):
    px = max(1, int(round(px)))
    if path:
        return ImageFont.truetype(path, px)
    return ImageFont.load_default(px)  # Pillow >= 10.1 ships a scalable default font


@lru_cache(maxsize=None)
def face_height(path):
    """(ascender - descender + lineGap) / unitsPerEm from the hhea table, or None."""
    if not path or not path.lower().endswith((".ttf", ".otf")):
        return None
    b = open(path, "rb").read()
    tabs = {}
    for i in range(struct.unpack(">H", b[4:6])[0]):
        tag, _, off, _ = struct.unpack(">4sIII", b[12 + 16 * i:28 + 16 * i])
        tabs[tag.decode("latin1")] = off
    if "head" not in tabs or "hhea" not in tabs:
        return None
    upem = struct.unpack(">H", b[tabs["head"] + 18:tabs["head"] + 20])[0]
    asc, desc, gap = struct.unpack(">hhh", b[tabs["hhea"] + 4:tabs["hhea"] + 10])
    return (asc - desc + gap) / upem


def col(c, default=(1, 1, 1, 1)):
    if not c:
        return default
    return (float(c.get("r", 1)), float(c.get("g", 1)), float(c.get("b", 1)), float(c.get("a", 1)))


# ============================================================ text layout
RICH = re.compile(r"<color=(#[0-9A-Fa-f]{6,8}|\w+)>(.*?)</color>|<[^>]+>|([^<]+)", re.S)


def rich_chars(text, base, rich):
    if not rich:
        return [(ch, base) for ch in text]
    out = []
    for m in RICH.finditer(text):
        if m.group(1):
            h, cc = m.group(1), base
            if h.startswith("#"):
                cc = tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)) + ((int(h[7:9], 16) / 255,) if len(h) == 9 else (1,))
            out += [(ch, cc) for ch in re.sub(r"<[^>]+>", "", m.group(2))]
        elif m.group(3):
            out += [(ch, base) for ch in m.group(3)]
    return out


def text_lines(project, cd, width, ss=1.0, wrap=None):
    """Line-break a legacy Text. Returns (lines, font, line_pitch, ascent, descent) in output pixels."""
    fd = cd.get("m_FontData") or {}
    size = float(fd.get("m_FontSize", 14))
    fpath = font_path(project, fd.get("m_Font"))
    font = _font(fpath, size * ss)
    if wrap is None:
        wrap = int(fd.get("m_HorizontalOverflow", 0)) == 0
    chars = rich_chars(str(cd.get("m_Text", "") or ""), col(cd.get("m_Color")), int(fd.get("m_RichText", 1)) == 1)
    lines, cur, cw = [], [], 0.0
    limit = None if (width is None or not wrap) else width * ss + 0.5
    for ch, cc in chars:
        if ch == "\n":
            lines.append(cur)
            cur, cw = [], 0.0
            continue
        adv = font.getlength(ch)
        if limit is not None and cur and cw + adv > limit:
            brk = len(cur)
            if re.match(r"[A-Za-z0-9]", ch):  # keep latin words together
                k = len(cur)
                while k > 0 and re.match(r"[A-Za-z0-9]", cur[k - 1][0]):
                    k -= 1
                if 0 < k < len(cur):
                    brk = k
            lines.append(cur[:brk])
            cur = [c for c in cur[brk:] if not (c is cur[brk] and c[0] == " ")] if brk < len(cur) else []
            cw = sum(a for _, _, a in cur)
        cur.append((ch, cc, adv))
        cw += adv
    lines.append(cur)
    asc, desc = font.getmetrics()
    spacing = float(fd.get("m_LineSpacing", 1))
    fh = face_height(fpath)
    # Unity legacy Text: lineHeight = ceil(size * faceHeight); pitch = round(lineHeight * lineSpacing)
    pitch = round(math.ceil(size * fh - 1e-6) * spacing) * ss if fh else (asc + desc) * spacing
    return lines, font, pitch, asc, desc


def text_pref(project, cd, axis, width):
    lines, _, pitch, asc, desc = text_lines(project, cd, None if axis == 0 else width, wrap=None if axis == 1 else False)
    if axis == 0:
        return max((sum(a for _, _, a in ln) for ln in lines), default=0)
    return pitch * (len(lines) - 1) + asc + desc


# ============================================================ auto layout (ported from uGUI)
def layout_children(n):
    out = []
    for c in n.children:
        if not c.active():
            continue
        le = c.comp("LayoutElement")
        if le and int(le.get("m_IgnoreLayout", 0)):
            continue
        out.append(c)
    return out


def padding(cd):
    p = cd.get("m_Padding") or {}
    return [float(p.get(k, 0)) for k in ("m_Left", "m_Right", "m_Top", "m_Bottom")]


def element_props(project, n, axis, cache):
    """LayoutUtility: (min, preferred, flexible) merged over ILayoutElements by priority."""
    key = (id(n), axis)
    if key in cache:
        return cache[key]
    cands = []  # (priority, min, preferred, flexible)
    img = n.comp("Image")
    if img is not None:
        info = sprite_info(project, img.get("m_Sprite"))
        pref = 0.0
        if info:
            k = REF_PPU / info["ppu"]
            if int(img.get("m_Type", 0)) in (1, 2):
                b = info["border"]
                pref = ((b[0] + b[2]) if axis == 0 else (b[1] + b[3])) * k / float(img.get("m_PixelsPerUnitMultiplier", 1) or 1)
            else:
                pref = (info["img"].width if axis == 0 else info["img"].height) * k
        cands.append((0, 0.0, pref, -1.0))
    txt = n.comp("Text")
    if txt is not None:
        cands.append((0, 0.0, text_pref(project, txt, axis, rsize(n, 0)), -1.0))
    for g in GROUPS:
        gd = n.comp(g)
        if gd is not None:
            cands.append((0,) + group_input(project, n, gd, g, axis, cache))
    le = n.comp("LayoutElement")
    if le is not None:
        ks = ("m_MinWidth", "m_PreferredWidth", "m_FlexibleWidth") if axis == 0 else ("m_MinHeight", "m_PreferredHeight", "m_FlexibleHeight")
        cands.append((int(le.get("m_LayoutPriority", 1)),) + tuple(float(le.get(x, -1)) for x in ks))

    def prop(i, default):
        best, pri = default, -1e9
        for c in cands:
            if c[i] < 0:
                continue
            if c[0] > pri:
                pri, best = c[0], c[i]
            elif c[0] == pri and c[i] > best:
                best = c[i]
        return best

    mn = prop(1, 0.0)
    cache[key] = res = (mn, max(mn, prop(2, 0.0)), prop(3, 0.0))
    return res


def child_sizes(project, c, axis, control, force, cache):
    if not control:
        mn = v2(c.rt["d"], "m_SizeDelta")[axis]
        pref, flex = mn, 0.0
    else:
        mn, pref, flex = element_props(project, c, axis, cache)
    if force:
        flex = max(flex, 1.0)
    return mn, pref, flex


def hv_flags(cd, axis):
    w = axis == 0
    return (int(cd.get("m_ChildControlWidth" if w else "m_ChildControlHeight", 1)),
            int(cd.get("m_ChildForceExpandWidth" if w else "m_ChildForceExpandHeight", 1)),
            int(cd.get("m_ChildScaleWidth" if w else "m_ChildScaleHeight", 0)))


def _grid_shape(n, cd, count):
    cell, sp = v2(cd, "m_CellSize", 100, 100), v2(cd, "m_Spacing")
    pl, pr, pt, pb = padding(cd)
    cons, cnt = int(cd.get("m_Constraint", 0)), max(1, int(cd.get("m_ConstraintCount", 2)))
    if cons == 1:
        return cnt, math.ceil(count / cnt - 0.001)
    if cons == 2:
        return math.ceil(count / cnt - 0.001), cnt
    cols = max(1, int((rsize(n, 0) - pl - pr + sp[0] + 0.001) / (cell[0] + sp[0]))) if cell[0] + sp[0] > 0 else 1
    return cols, math.ceil(count / cols) if cols else 1


def group_input(project, n, cd, gname, axis, cache):
    """CalculateLayoutInputHorizontal / Vertical -> (min, preferred, flexible)."""
    pl, pr, pt, pb = padding(cd)
    pad = (pl + pr) if axis == 0 else (pt + pb)
    kids = layout_children(n)
    if gname == "GridLayoutGroup":
        cell, sp = v2(cd, "m_CellSize", 100, 100), v2(cd, "m_Spacing")
        cons, cnt = int(cd.get("m_Constraint", 0)), max(1, int(cd.get("m_ConstraintCount", 2)))
        if axis == 0:
            if cons == 1:
                mc = pc = cnt
            elif cons == 2:
                mc = pc = math.ceil(len(kids) / cnt - 0.001)
            else:
                mc, pc = 1, math.ceil(math.sqrt(len(kids)))
            return (pad + (cell[0] + sp[0]) * mc - sp[0], pad + (cell[0] + sp[0]) * pc - sp[0], -1.0)
        _, rows = _grid_shape(n, cd, len(kids))
        v = pad + (cell[1] + sp[1]) * rows - sp[1]
        return (v, v, -1.0)
    vertical = gname == "VerticalLayoutGroup"
    ctrl, force, use_scale = hv_flags(cd, axis)
    spacing = float(cd.get("m_Spacing", 0))
    along_other = vertical != (axis == 1)
    tmin = tpref = pad
    tflex = 0.0
    for c in kids:
        mn, pref, flex = child_sizes(project, c, axis, ctrl, force, cache)
        s = local_scale(c)[axis] if use_scale else 1.0
        if along_other:
            tmin, tpref, tflex = max(mn * s + pad, tmin), max(pref * s + pad, tpref), max(flex * s, tflex)
        else:
            tmin += mn * s + spacing
            tpref += pref * s + spacing
            tflex += flex * s
    if not along_other and kids:
        tmin -= spacing
        tpref -= spacing
    return (tmin, max(tmin, tpref), tflex)


def group_set(project, n, cd, gname, axis, cache):
    """SetLayoutHorizontal / Vertical."""
    kids = layout_children(n)
    pl, pr, pt, pb = padding(cd)
    align = int(cd.get("m_ChildAlignment", 0))
    al = (align % 3) * 0.5 if axis == 0 else (align // 3) * 0.5
    size = rsize(n, axis)
    padd, start_pad = ((pl + pr), pl) if axis == 0 else ((pt + pb), pt)

    def start_offset(required_no_pad):
        return start_pad + (size - (required_no_pad + padd)) * al

    if gname == "GridLayoutGroup":
        _grid_set(n, cd, kids, axis)
        return
    vertical = gname == "VerticalLayoutGroup"
    ctrl, force, use_scale = hv_flags(cd, axis)
    spacing = float(cd.get("m_Spacing", 0))
    if vertical != (axis == 1):  # along the other axis
        for c in kids:
            mn, pref, flex = child_sizes(project, c, axis, ctrl, force, cache)
            s = local_scale(c)[axis] if use_scale else 1.0
            req = min(max(size - padd, mn), size if flex > 0 else pref)
            off = start_offset(req * s)
            if ctrl:
                set_along_axis(c, axis, off, req, s)
            else:
                set_along_axis(c, axis, off + (req - v2(c.rt["d"], "m_SizeDelta")[axis]) * al, None, s)
        return
    tmin, tpref, tflex = group_input(project, n, cd, gname, axis, cache)
    pos, mult = start_pad, 0.0
    surplus = size - tpref
    if surplus > 0:
        if tflex == 0:
            pos = start_offset(tpref - padd)
        elif tflex > 0:
            mult = surplus / tflex
    lerp = min(1.0, max(0.0, (size - tmin) / (tpref - tmin))) if tmin != tpref else 0.0
    for c in kids if not int(cd.get("m_ReverseArrangement", 0)) else kids[::-1]:
        mn, pref, flex = child_sizes(project, c, axis, ctrl, force, cache)
        s = local_scale(c)[axis] if use_scale else 1.0
        cs = mn + (pref - mn) * lerp + flex * mult
        if ctrl:
            set_along_axis(c, axis, pos, cs, s)
        else:
            set_along_axis(c, axis, pos + (cs - v2(c.rt["d"], "m_SizeDelta")[axis]) * al, None, s)
        pos += cs * s + spacing


def _grid_set(n, cd, kids, axis):
    cell, sp = v2(cd, "m_CellSize", 100, 100), v2(cd, "m_Spacing")
    pl, pr, pt, pb = padding(cd)
    w, h = rsize(n, 0), rsize(n, 1)
    cons, cnt = int(cd.get("m_Constraint", 0)), max(1, int(cd.get("m_ConstraintCount", 2)))
    corner, start_axis = int(cd.get("m_StartCorner", 0)), int(cd.get("m_StartAxis", 0))
    if cons == 1:
        cols, rows = cnt, math.ceil(len(kids) / cnt - 0.001)
    elif cons == 2:
        rows, cols = cnt, math.ceil(len(kids) / cnt - 0.001)
    else:
        cols = max(1, int((w - pl - pr + sp[0] + 0.001) / (cell[0] + sp[0]))) if cell[0] + sp[0] > 0 else 1
        rows = max(1, int((h - pt - pb + sp[1] + 0.001) / (cell[1] + sp[1]))) if cell[1] + sp[1] > 0 else 1
    per_first = cols if start_axis == 0 else rows
    if start_axis == 0:
        ac_x, ac_y = max(1, min(cols, len(kids))), max(1, min(rows, math.ceil(len(kids) / per_first)))
    else:
        ac_y, ac_x = max(1, min(rows, len(kids))), max(1, min(cols, math.ceil(len(kids) / per_first)))
    req = (ac_x * cell[0] + (ac_x - 1) * sp[0], ac_y * cell[1] + (ac_y - 1) * sp[1])
    align = int(cd.get("m_ChildAlignment", 0))
    start = (pl + (w - (req[0] + pl + pr)) * (align % 3) * 0.5, pt + (h - (req[1] + pt + pb)) * (align // 3) * 0.5)
    for i, c in enumerate(kids):
        px, py = (i % per_first, i // per_first) if start_axis == 0 else (i // per_first, i % per_first)
        if corner % 2 == 1:
            px = ac_x - 1 - px
        if corner // 2 == 1:
            py = ac_y - 1 - py
        if axis == 0:
            set_along_axis(c, 0, start[0] + (cell[0] + sp[0]) * px, cell[0], 1.0)
        else:
            set_along_axis(c, 1, start[1] + (cell[1] + sp[1]) * py, cell[1], 1.0)


def auto_layout(project, root):
    """LayoutRebuilder order: horizontal (inputs bottom-up, set top-down), then vertical."""
    for axis in (0, 1):
        cache = {}

        def calc(n):
            for c in n.children:
                if c.active():
                    calc(c)
            element_props(project, n, axis, cache)

        calc(root)

        def apply(n):
            if not n.active():
                return
            changed = False
            csf = n.comp("ContentSizeFitter")
            if csf is not None and n.parent is not None:
                fit = int(csf.get("m_HorizontalFit" if axis == 0 else "m_VerticalFit", 0))
                if fit:
                    mn, pref, _ = element_props(project, n, axis, cache)
                    set_size_with_anchors(n, axis, mn if fit == 1 else pref)
                    anchor_layout(n, n.parent.rect)
                    changed = True
            for g in GROUPS:
                gd = n.comp(g)
                if gd is not None:
                    group_set(project, n, gd, g, axis, cache)
                    changed = True
            if changed:
                for c in n.children:
                    anchor_layout(c, n.rect)
            for c in n.children:
                apply(c)

        apply(root)


# ============================================================ fixtures (preview data)
def apply_fixture(project, root, ops):
    """Mutate the instantiated tree before layout, like an editor preview script would.

    ops: [{"op": "clone"|"remove"|"active"|"text"|"sprite"|"color"|"rect", "path": "Child/Path", ...}]
    """
    for op in ops:
        kind = op["op"]
        n = root.find(op["path"])
        if kind == "clone":
            for nm in op["names"]:
                c = n.clone(n.parent)
                c.go["d"]["m_Name"] = nm
                n.parent.children.append(c)
        elif kind == "remove":
            n.parent.children.remove(n)
        elif kind == "active":
            n.go["d"]["m_IsActive"] = 1 if op["value"] else 0
        elif kind == "text":
            n.comp("Text")["m_Text"] = op["value"]
        elif kind == "sprite":
            n.comp("Image")["m_Sprite"] = sprite_ref_by_name(project, op["value"])
        elif kind == "color":
            h = op["value"].lstrip("#")
            (n.comp("Text") or n.comp("Image"))["m_Color"] = {
                "r": int(h[0:2], 16) / 255, "g": int(h[2:4], 16) / 255, "b": int(h[4:6], 16) / 255,
                "a": int(h[6:8], 16) / 255 if len(h) == 8 else 1}
        elif kind == "rect":
            for k, v in op["value"].items():
                set_v2(n.rt["d"], k, v)
        else:
            raise ValueError(f"unknown fixture op '{kind}'")


# ============================================================ drawing
def _tint(img, c, alpha_mul=1.0):
    r, g, b, a = c
    if (r, g, b, a, alpha_mul) == (1, 1, 1, 1, 1.0):
        return img
    ch = img.split()
    return Image.merge("RGBA", [ch[0].point(lambda v: v * r), ch[1].point(lambda v: v * g),
                                ch[2].point(lambda v: v * b), ch[3].point(lambda v: v * a * alpha_mul)])


def _solid_like(layer, c, alpha):
    out = Image.new("RGBA", layer.size, tuple(int(v * 255) for v in c[:3]) + (0,))
    out.putalpha(layer.getchannel("A").point(lambda v: v * c[3] * alpha))
    return out


def _sliced(img, border, w, h, k):
    """9-slice. border is in texture pixels, k converts texture pixels to output pixels."""
    L, B, R, T = border
    dl, db, dr, dt = L * k, B * k, R * k, T * k
    if dl + dr > w and dl + dr > 0:
        s = w / (dl + dr)
        dl, dr = dl * s, dr * s
    if db + dt > h and db + dt > 0:
        s = h / (db + dt)
        db, dt = db * s, dt * s
    iw, ih = img.size
    xs, ys, xd, yd = [0, L, iw - R, iw], [0, T, ih - B, ih], [0, dl, w - dr, w], [0, dt, h - db, h]
    out = Image.new("RGBA", (max(1, int(round(w))), max(1, int(round(h)))), (0, 0, 0, 0))
    for i in range(3):
        for j in range(3):
            if min(xs[i + 1] - xs[i], ys[j + 1] - ys[j], xd[i + 1] - xd[i], yd[j + 1] - yd[j]) < 0.5:
                continue
            piece = img.crop((int(xs[i]), int(ys[j]), int(xs[i + 1]), int(ys[j + 1])))
            dw = max(1, int(round(xd[i + 1])) - int(round(xd[i])))
            dh = max(1, int(round(yd[j + 1])) - int(round(yd[j])))
            out.alpha_composite(piece.resize((dw, dh), Image.BILINEAR), (int(round(xd[i])), int(round(yd[j]))))
    return out


class Painter:
    def __init__(self, W, H, bg, ss):
        self.W, self.H, self.ss = W, H, ss
        self.canvas = Image.new("RGBA", (W * ss, H * ss), bg)

    def paste(self, layer, n, alpha=1.0, offset=(0.0, 0.0), clip=None):
        sx, sy = n.acc_scale
        if sx < 0:
            layer = layer.transpose(Image.FLIP_LEFT_RIGHT)
        if sy < 0:
            layer = layer.transpose(Image.FLIP_TOP_BOTTOM)
        w, h = rsize(n, 0) * abs(sx), rsize(n, 1) * abs(sy)
        if w < 0.5 or h < 0.5:
            return
        layer = layer.resize((max(1, int(round(w * self.ss))), max(1, int(round(h * self.ss)))), Image.BILINEAR)
        if alpha < 1:
            layer = _tint(layer, (1, 1, 1, 1), alpha)
        pv = v2(n.rt["d"], "m_Pivot", 0.5, 0.5)
        if sx < 0:
            pv[0] = 1 - pv[0]
        px, py = n.world_pivot[0] + offset[0], n.world_pivot[1] + offset[1]
        if abs(n.acc_rot) > 0.01:
            cx, cy = w * pv[0] * self.ss, h * (1 - pv[1]) * self.ss
            big = int(max(layer.size) * 2 + 4)
            tmp = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            tmp.alpha_composite(layer, (int(big / 2 - cx), int(big / 2 - cy)))
            layer = tmp.rotate(n.acc_rot, resample=Image.BICUBIC, center=(big / 2, big / 2))
            X, Y = px * self.ss - big / 2, (self.H - py) * self.ss - big / 2
        else:
            X, Y = (px - w * pv[0]) * self.ss, (self.H - (py + h * (1 - pv[1]))) * self.ss
        X, Y = int(round(X)), int(round(Y))
        if clip is not None:
            cx0, cy0 = int(round(clip[0] * self.ss)), int(round((self.H - clip[3]) * self.ss))
            cx1, cy1 = int(round(clip[2] * self.ss)), int(round((self.H - clip[1]) * self.ss))
            ix0, iy0, ix1, iy1 = max(X, cx0), max(Y, cy0), min(X + layer.width, cx1), min(Y + layer.height, cy1)
            if ix1 <= ix0 or iy1 <= iy0:
                return
            layer = layer.crop((ix0 - X, iy0 - Y, ix1 - X, iy1 - Y))
            X, Y = ix0, iy0
        self.canvas.alpha_composite(layer, (X, Y))


def _effects(n):
    out = []
    for name in ("Outline", "Shadow"):
        cd = n.comp(name)
        if cd is None:
            continue
        dx, dy = v2(cd, "m_EffectDistance", 1, -1)
        c = col(cd.get("m_EffectColor"), (0, 0, 0, 0.5))
        offs = [(dx, dy), (dx, -dy), (-dx, dy), (-dx, -dy)] if name == "Outline" else [(dx, dy)]
        out.append((offs, c, bool(int(cd.get("m_UseGraphicAlpha", 1)))))
    return out


def draw_image(project, p, n, cd, alpha, clip):
    c = col(cd.get("m_Color"))
    w, h = rsize(n, 0), rsize(n, 1)
    if w <= 0 or h <= 0 or c[3] * alpha <= 0.001:
        return
    info, ss = sprite_info(project, cd.get("m_Sprite")), p.ss
    W, H = max(1, int(round(w * ss))), max(1, int(round(h * ss)))
    if info is None:
        layer = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    else:
        typ, img = int(cd.get("m_Type", 0)), info["img"]
        if typ in (1, 2) and any(info["border"]):
            k = (REF_PPU / info["ppu"]) / float(cd.get("m_PixelsPerUnitMultiplier", 1) or 1) * ss
            layer = _sliced(img, info["border"], W, H, k)
            if typ == 2:
                project.report.add(f"{n.path()}: Tiled image drawn as Sliced")
        elif int(cd.get("m_PreserveAspect", 0)) and typ in (0, 3):
            iw, ih = img.size
            s = min(w / iw, h / ih)
            fw, fh = iw * s, ih * s
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            pv = v2(n.rt["d"], "m_Pivot", 0.5, 0.5)
            layer.alpha_composite(img.resize((max(1, int(round(fw * ss))), max(1, int(round(fh * ss)))), Image.BILINEAR),
                                  (int(round((w - fw) * pv[0] * ss)), int(round((h - fh) * (1 - pv[1]) * ss))))
        else:
            layer = img.resize((W, H), Image.BILINEAR)
        if typ == 3 and float(cd.get("m_FillAmount", 1)) < 0.999:
            project.report.add(f"{n.path()}: Filled image drawn full (fillAmount ignored)")
    for offs, ec, use_a in _effects(n):
        sh = _solid_like(layer, ec, alpha * (c[3] if use_a else 1))
        for dx, dy in offs:
            p.paste(sh, n, offset=(dx * abs(n.acc_scale[0]), dy * abs(n.acc_scale[1])), clip=clip)
    p.paste(_tint(layer, c), n, alpha, clip=clip)


def draw_text(project, p, n, cd, alpha, clip):
    if not str(cd.get("m_Text", "") or ""):
        return
    fd = cd.get("m_FontData") or {}
    if int(fd.get("m_BestFit", 0)):
        project.report.add(f"{n.path()}: BestFit not supported, drawn at m_FontSize")
    ss = p.ss
    w, h = rsize(n, 0) * ss, rsize(n, 1) * ss
    lines, font, pitch, asc, desc = text_lines(project, cd, rsize(n, 0), ss)
    align = int(fd.get("m_Alignment", 0))
    hz, vt = align % 3, align // 3
    if int(fd.get("m_VerticalOverflow", 0)) == 0:  # Truncate: drop lines that do not fit
        keep = len(lines)
        while keep > 1 and pitch * (keep - 1) + asc + desc > h + 0.5:
            keep -= 1
        lines = lines[:keep]
    block_h = pitch * (len(lines) - 1) + asc + desc
    top = {0: 0, 1: (h - block_h) / 2, 2: h - block_h}[vt]
    base = col(cd.get("m_Color"))
    layer = Image.new("RGBA", (max(1, int(round(w))), max(1, int(round(h)))), (0, 0, 0, 0))

    def render(dst, override=None, ox=0.0, oy=0.0):
        d = ImageDraw.Draw(dst)
        for li, ln in enumerate(lines):
            lw = sum(a for _, _, a in ln)
            x = {0: 0, 1: (w - lw) / 2, 2: w - lw}[hz] + ox
            y = top + li * pitch + oy
            for ch, cc, adv in ln:
                c2 = override or cc
                d.text((x, y), ch, font=font, fill=tuple(int(round(v * 255)) for v in c2[:3]) + (int(round(c2[3] * 255)),))
                x += adv

    for offs, ec, use_a in _effects(n):
        for dx, dy in offs:
            render(layer, (ec[0], ec[1], ec[2], ec[3] * (base[3] if use_a else 1)), dx * ss, -dy * ss)
    render(layer)
    p.paste(layer, n, alpha, clip=clip)


def _world_rect(n):
    sx, sy = abs(n.acc_scale[0]), abs(n.acc_scale[1])
    w, h = rsize(n, 0) * sx, rsize(n, 1) * sy
    pv = v2(n.rt["d"], "m_Pivot", 0.5, 0.5)
    px, py = n.world_pivot
    return (px - w * pv[0], py - h * pv[1], px - w * pv[0] + w, py - h * pv[1] + h)


def _intersect(a, b):
    if a is None:
        return b
    r = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
    return r if r[2] > r[0] and r[3] > r[1] else (0, 0, 0, 0)


def _walk(project, p, n, alpha, parent, clip, use_group_alpha):
    if not n.active():
        return
    cg = n.comp("CanvasGroup")
    if cg is not None and use_group_alpha:
        alpha *= float(cg.get("m_Alpha", 1))
    ls = local_scale(n)
    q = n.rt["d"].get("m_LocalRotation") or {}
    rot = math.degrees(2 * math.atan2(float(q.get("z", 0)), float(q.get("w", 1))))
    pivot = v2(n.rt["d"], "m_Pivot", 0.5, 0.5)
    local_pivot = (n.rect[0] + rsize(n, 0) * pivot[0], n.rect[1] + rsize(n, 1) * pivot[1])
    if parent is None:
        n.acc_scale, n.acc_rot, n.world_pivot = ls, rot, local_pivot
    else:
        psx, psy = parent.acc_scale
        ppv = v2(parent.rt["d"], "m_Pivot", 0.5, 0.5)
        parent_pivot = (parent.rect[0] + rsize(parent, 0) * ppv[0], parent.rect[1] + rsize(parent, 1) * ppv[1])
        lx, ly = (local_pivot[0] - parent_pivot[0]) * psx, (local_pivot[1] - parent_pivot[1]) * psy
        r = math.radians(parent.acc_rot)
        wx, wy = parent.world_pivot
        n.world_pivot = (wx + lx * math.cos(r) - ly * math.sin(r), wy + lx * math.sin(r) + ly * math.cos(r))
        n.acc_scale = (psx * ls[0], psy * ls[1])
        n.acc_rot = parent.acc_rot + rot
    mask = n.comp("Mask")
    for name, cd in n.comps:
        if not int(cd.get("m_Enabled", 1)):
            continue
        if name == "Image":
            if mask is not None and not int(mask.get("m_ShowMaskGraphic", 1)):
                continue
            draw_image(project, p, n, cd, alpha, clip)
        elif name == "Text":
            draw_text(project, p, n, cd, alpha, clip)
        elif name not in SILENT:
            project.unknown[name] = project.unknown.get(name, 0) + 1
    child_clip = clip
    if mask is not None or n.comp("RectMask2D") is not None:
        child_clip = _intersect(clip, _world_rect(n))
    for c in n.children:
        _walk(project, p, c, alpha, n, child_clip, use_group_alpha)


# ============================================================ public API
def render(prefab, out=None, size=(1080, 1920), background=(0, 0, 0, 255), fixture=None, project_root=None,
           supersample=2, use_canvas_group_alpha=True, font=None):
    """Render ``prefab`` and return ``(PIL.Image, report)``. Writes a PNG when ``out`` is given.

    size        canvas size in canvas units (use the CanvasScaler reference resolution)
    background  RGBA tuple drawn behind the UI
    fixture     list of fixture ops (see ``apply_fixture``) applied before layout
    font        fallback TTF for Texts whose font is not a project asset (e.g. built-in Arial)
    """
    t0 = time.time()
    project = Project(project_root or find_project_root(prefab), font=font)
    scene = Scene(project)
    root = build_tree(scene, scene.load(prefab, "root"))
    if root.comp("Canvas") is not None:
        # A root Canvas drives its own RectTransform to fill the screen; the serialized values are ignored.
        d = root.rt["d"]
        for k, v in (("m_AnchorMin", [0, 0]), ("m_AnchorMax", [1, 1]), ("m_AnchoredPosition", [0, 0]),
                     ("m_SizeDelta", [0, 0]), ("m_Pivot", [0.5, 0.5])):
            set_v2(d, k, v)
        d["m_LocalScale"] = {"x": 1, "y": 1, "z": 1}
    if fixture:
        apply_fixture(project, root, fixture)
    W, H = size
    anchor_layout(root, (0, 0, W, H))
    auto_layout(project, root)
    painter = Painter(W, H, tuple(background), supersample)
    _walk(project, painter, root, 1.0, None, None, use_canvas_group_alpha)
    if project.unknown:
        project.report.add("components not drawn (custom scripts are assumed to be non-visual): " +
                           ", ".join(f"{k} x{v}" for k, v in sorted(project.unknown.items())))
    img = painter.canvas.resize((W, H), Image.LANCZOS).convert("RGBA")
    if out:
        img.convert("RGB").save(out)
    return img, {"seconds": round(time.time() - t0, 2), "notes": sorted(project.report)}
