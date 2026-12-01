#!/usr/bin/env python3
"""Generate the demo Unity project used in the README (sprites, .meta files and prefabs).

Everything here is drawn by this script, so the demo has no third-party art.
Run from the repository root:  python3 examples/make_demo.py
"""
import hashlib
import os

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo-project")
SPRITES = os.path.join(ROOT, "Assets", "UI", "Sprites")
PREFABS = os.path.join(ROOT, "Assets", "UI", "Prefabs")

G = {  # built-in uGUI script GUIDs
    "Image": "fe87c0e1cc204ed48ad3b37840f39efc", "Text": "5f7201a12d95ffc409449d95f23cf332",
    "Outline": "e19747de3f5aca642ab2be37e372fb86", "Shadow": "cfabb0440166ab443bba8876756fdfa9",
    "HorizontalLayoutGroup": "30649d3a9faa99c48a7b1166b86bf2a0", "VerticalLayoutGroup": "59f8146938fff824cb5fd77236b75775",
    "LayoutElement": "306cc8c2b49d7114eaa3623786fc2126", "ContentSizeFitter": "3245ec927659c4140ac4f8d17403cc18",
    "RectMask2D": "3312d7739989d2b4e91e6319e9a96d76",
}
ARIAL = "{fileID: 10102, guid: 0000000000000000e000000000000000, type: 0}"


def guid(name):
    return hashlib.md5(("ugui-snap-demo/" + name).encode()).hexdigest()


# ------------------------------------------------------------------ sprites
def ss_draw(w, h, fn, s=4):
    """Draw at 4x and downsample for smooth edges."""
    im = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    fn(ImageDraw.Draw(im), s, im)
    return im.resize((w, h), Image.LANCZOS)


def save_sprite(name, im, border=(0, 0, 0, 0)):
    os.makedirs(SPRITES, exist_ok=True)
    p = os.path.join(SPRITES, name + ".png")
    im.save(p)
    L, B, R, T = border
    open(p + ".meta", "w").write(f"""fileFormatVersion: 2
guid: {guid(name)}
TextureImporter:
  serializedVersion: 12
  mipmaps:
    enableMipMap: 0
  textureType: 8
  spriteMode: 1
  spriteBorder: {{x: {L}, y: {B}, z: {R}, w: {T}}}
  spritePixelsToUnits: 100
  spritePivot: {{x: 0.5, y: 0.5}}
  alphaIsTransparency: 1
  textureShape: 1
""")


def make_sprites():
    def panel(d, s, im):
        d.rounded_rectangle([2 * s, 6 * s, 126 * s, 126 * s], 22 * s, fill=(60, 36, 20, 255))
        d.rounded_rectangle([0, 0, 124 * s, 120 * s], 22 * s, fill=(122, 74, 40, 255))
        d.rounded_rectangle([8 * s, 8 * s, 116 * s, 112 * s], 16 * s, fill=(250, 238, 214, 255))
        d.rounded_rectangle([14 * s, 14 * s, 110 * s, 106 * s], 12 * s, outline=(214, 186, 140, 255), width=2 * s)
    save_sprite("panel", ss_draw(128, 128, panel), (34, 34, 34, 34))

    def ribbon(d, s, im):
        d.polygon([(0, 8 * s), (40 * s, 8 * s), (40 * s, 52 * s), (0, 52 * s), (14 * s, 30 * s)], fill=(150, 40, 40, 255))
        d.polygon([(160 * s, 8 * s), (120 * s, 8 * s), (120 * s, 52 * s), (160 * s, 52 * s), (146 * s, 30 * s)], fill=(150, 40, 40, 255))
        d.rounded_rectangle([20 * s, 0, 140 * s, 48 * s], 8 * s, fill=(214, 64, 56, 255))
        d.rectangle([20 * s, 40 * s, 140 * s, 48 * s], fill=(180, 48, 44, 255))
    save_sprite("ribbon", ss_draw(160, 60, ribbon), (44, 0, 44, 0))

    def button(color, dark):
        def f(d, s, im):
            d.rounded_rectangle([0, 6 * s, 120 * s, 64 * s], 18 * s, fill=dark)
            d.rounded_rectangle([0, 0, 120 * s, 58 * s], 18 * s, fill=color)
            d.rounded_rectangle([10 * s, 6 * s, 110 * s, 16 * s], 5 * s, fill=tuple(min(255, c + 50) for c in color[:3]) + (70,))
        return f
    save_sprite("btn_primary", ss_draw(120, 64, button((255, 184, 48, 255), (196, 120, 20, 255))), (26, 26, 26, 26))
    save_sprite("btn_secondary", ss_draw(120, 64, button((120, 160, 190, 255), (64, 96, 124, 255))), (26, 26, 26, 26))

    def card(d, s, im):
        d.rounded_rectangle([0, 0, 96 * s, 120 * s], 14 * s, fill=(255, 255, 255, 255))
        d.rounded_rectangle([4 * s, 4 * s, 92 * s, 116 * s], 11 * s, fill=(70, 58, 110, 255))
        d.rounded_rectangle([4 * s, 70 * s, 92 * s, 116 * s], 11 * s, fill=(52, 42, 84, 255))
    save_sprite("card", ss_draw(96, 120, card), (20, 20, 20, 20))

    def coin(d, s, im):
        d.ellipse([4 * s, 6 * s, 92 * s, 94 * s], fill=(176, 112, 16, 255))
        d.ellipse([4 * s, 2 * s, 92 * s, 90 * s], fill=(255, 196, 40, 255))
        d.ellipse([18 * s, 16 * s, 78 * s, 76 * s], outline=(214, 140, 20, 255), width=5 * s)
        d.rectangle([44 * s, 28 * s, 52 * s, 64 * s], fill=(214, 140, 20, 255))
    save_sprite("icon_coin", ss_draw(96, 96, coin))

    def gem(d, s, im):
        pts = [(48, 6), (86, 34), (48, 92), (10, 34)]
        d.polygon([(x * s, y * s) for x, y in pts], fill=(40, 170, 230, 255))
        d.polygon([(48 * s, 6 * s), (86 * s, 34 * s), (48 * s, 34 * s)], fill=(120, 214, 255, 255))
        d.polygon([(10 * s, 34 * s), (48 * s, 34 * s), (48 * s, 92 * s)], fill=(24, 120, 190, 255))
    save_sprite("icon_gem", ss_draw(96, 96, gem))

    def potion(d, s, im):
        d.rectangle([38 * s, 6 * s, 58 * s, 30 * s], fill=(200, 200, 210, 255))
        d.rectangle([34 * s, 2 * s, 62 * s, 10 * s], fill=(140, 90, 60, 255))
        d.ellipse([12 * s, 24 * s, 84 * s, 94 * s], fill=(220, 220, 235, 255))
        d.ellipse([18 * s, 40 * s, 78 * s, 90 * s], fill=(220, 60, 110, 255))
        d.ellipse([28 * s, 46 * s, 42 * s, 60 * s], fill=(255, 170, 200, 255))
    save_sprite("icon_potion", ss_draw(96, 96, potion))

    def badge(d, s, im):
        d.ellipse([0, 0, 40 * s, 40 * s], fill=(255, 255, 255, 255))
        d.ellipse([4 * s, 4 * s, 36 * s, 36 * s], fill=(230, 52, 52, 255))
    save_sprite("badge_red", ss_draw(40, 40, badge))

    def tag(d, s, im):
        d.rounded_rectangle([0, 0, 96 * s, 40 * s], 10 * s, fill=(40, 180, 110, 255))
    save_sprite("tag", ss_draw(96, 40, tag), (14, 14, 14, 14))

    def row(d, s, im):
        d.rounded_rectangle([0, 0, 64 * s, 48 * s], 10 * s, fill=(255, 255, 255, 255))
    save_sprite("row", ss_draw(64, 48, row), (14, 14, 14, 14))

    def check(d, s, im):
        d.ellipse([0, 0, 40 * s, 40 * s], fill=(70, 190, 110, 255))
        d.line([(10 * s, 21 * s), (17 * s, 28 * s), (30 * s, 13 * s)], fill=(255, 255, 255, 255), width=5 * s)
    save_sprite("icon_check", ss_draw(40, 40, check))

    line = Image.new("RGBA", (300, 4), (0, 0, 0, 0))
    for x in range(300):
        a = int(255 * max(0.0, 1 - abs(x - 150) / 150) ** 0.7)
        for y in range(4):
            line.putpixel((x, y), (160, 110, 60, a))
    save_sprite("divider", line)

    glow = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([48, 48, 208, 208], fill=(255, 220, 120, 200))
    save_sprite("glow", glow.filter(ImageFilter.GaussianBlur(28)))


# ------------------------------------------------------------------ prefab writer
class Prefab:
    """Tiny writer for text-serialized Unity prefabs (Unity 2020+ format)."""

    def __init__(self, name):
        self.name, self.docs, self.next = name, [], 1000
        self.root = None

    def fid(self):
        self.next += 1
        return int(hashlib.md5(f"{self.name}/{self.next}".encode()).hexdigest()[:15], 16)

    def node(self, name, parent=None, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, 100), pivot=(0.5, 0.5),
             rot_z=0.0, scale=(1, 1), active=True):
        import math
        go, rt = self.fid(), self.fid()
        n = {"go": go, "rt": rt, "name": name, "comps": [rt], "children": [], "parent": parent, "active": active,
             "amin": amin, "amax": amax, "pos": pos, "size": size, "pivot": pivot, "scale": scale,
             "rot": (0, 0, math.sin(math.radians(rot_z) / 2), math.cos(math.radians(rot_z) / 2)), "rot_z": rot_z}
        if parent:
            parent["children"].append(rt)
        else:
            self.root = n
        self.docs.append(n)
        return n

    def mono(self, n, script, body):
        cid = self.fid()
        n["comps"].append(cid)
        self.docs.append({"mono": cid, "go": n["go"], "script": G[script], "body": body})
        return cid

    def graphic(self, n):
        cid = self.fid()
        n["comps"].append(cid)
        self.docs.append({"cr": cid, "go": n["go"]})

    def image(self, n, sprite=None, color=(1, 1, 1, 1), sliced=False, preserve=False):
        self.graphic(n)
        spr = f"{{fileID: 21300000, guid: {guid(sprite)}, type: 3}}" if sprite else "{fileID: 0}"
        self.mono(n, "Image", f"""  m_Material: {{fileID: 0}}
  m_Color: {{r: {color[0]}, g: {color[1]}, b: {color[2]}, a: {color[3]}}}
  m_RaycastTarget: 1
  m_RaycastPadding: {{x: 0, y: 0, z: 0, w: 0}}
  m_Maskable: 1
  m_Sprite: {spr}
  m_Type: {1 if sliced else 0}
  m_PreserveAspect: {1 if preserve else 0}
  m_FillCenter: 1
  m_FillMethod: 4
  m_FillAmount: 1
  m_FillClockwise: 1
  m_FillOrigin: 0
  m_UseSpriteMesh: 0
  m_PixelsPerUnitMultiplier: 1
""")

    def text(self, n, text, size=28, color=(1, 1, 1, 1), align=4, wrap=True, spacing=1.0):
        self.graphic(n)
        esc = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        self.mono(n, "Text", f"""  m_Material: {{fileID: 0}}
  m_Color: {{r: {color[0]}, g: {color[1]}, b: {color[2]}, a: {color[3]}}}
  m_RaycastTarget: 0
  m_RaycastPadding: {{x: 0, y: 0, z: 0, w: 0}}
  m_Maskable: 1
  m_FontData:
    m_Font: {ARIAL}
    m_FontSize: {size}
    m_FontStyle: 1
    m_BestFit: 0
    m_MinSize: 2
    m_MaxSize: 60
    m_Alignment: {align}
    m_AlignByGeometry: 0
    m_RichText: 1
    m_HorizontalOverflow: {0 if wrap else 1}
    m_VerticalOverflow: 0
    m_LineSpacing: {spacing}
  m_Text: "{esc}"
""")

    def outline(self, n, color=(0, 0, 0, 0.6), dist=(2, -2), shadow=False):
        self.mono(n, "Shadow" if shadow else "Outline", f"""  m_EffectColor: {{r: {color[0]}, g: {color[1]}, b: {color[2]}, a: {color[3]}}}
  m_EffectDistance: {{x: {dist[0]}, y: {dist[1]}}}
  m_UseGraphicAlpha: 1
""")

    def hlayout(self, n, kind="HorizontalLayoutGroup", spacing=0, align=4, pad=(0, 0, 0, 0), control=(0, 0), expand=(0, 0)):
        self.mono(n, kind, f"""  m_Padding:
    m_Left: {pad[0]}
    m_Right: {pad[1]}
    m_Top: {pad[2]}
    m_Bottom: {pad[3]}
  m_ChildAlignment: {align}
  m_Spacing: {spacing}
  m_ChildForceExpandWidth: {expand[0]}
  m_ChildForceExpandHeight: {expand[1]}
  m_ChildControlWidth: {control[0]}
  m_ChildControlHeight: {control[1]}
  m_ChildScaleWidth: 0
  m_ChildScaleHeight: 0
  m_ReverseArrangement: 0
""")

    def instance(self, src, parent, overrides, name):
        """Nested prefab instance with property overrides: [(targetFileID, propertyPath, value)]."""
        inst, stripped = self.fid(), self.fid()
        mods = "".join(f"""    - target: {{fileID: {t}, guid: {src.guid}, type: 3}}
      propertyPath: {p}
      value: {v}
      objectReference: {{fileID: 0}}
""" if not str(v).startswith("{") else f"""    - target: {{fileID: {t}, guid: {src.guid}, type: 3}}
      propertyPath: {p}
      value:
      objectReference: {v}
""" for t, p, v in overrides + [(src.root["go"], "m_Name", name)])
        self.docs.append({"inst": inst, "parent": parent["rt"], "mods": mods, "src": src.guid,
                          "stripped": stripped, "src_rt": src.root["rt"]})
        parent["children"].append(stripped)

    @property
    def guid(self):
        return guid("prefab/" + self.name)

    def write(self):
        os.makedirs(PREFABS, exist_ok=True)
        out = ["%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n"]
        by_rt = {d["rt"]: d for d in self.docs if "rt" in d}
        for d in self.docs:
            if "rt" in d:
                comps = "".join(f"  - component: {{fileID: {c}}}\n" for c in d["comps"])
                out.append(f"""--- !u!1 &{d['go']}
GameObject:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {{fileID: 0}}
  m_PrefabInstance: {{fileID: 0}}
  m_PrefabAsset: {{fileID: 0}}
  serializedVersion: 6
  m_Component:
{comps}  m_Layer: 5
  m_Name: {d['name']}
  m_TagString: Untagged
  m_Icon: {{fileID: 0}}
  m_NavMeshLayer: 0
  m_StaticEditorFlags: 0
  m_IsActive: {1 if d['active'] else 0}
""")
                ch = "".join(f"  - {{fileID: {c}}}\n" for c in d["children"]) or ""
                father = d["parent"]["rt"] if d["parent"] else 0
                r = d["rot"]
                out.append(f"""--- !u!224 &{d['rt']}
RectTransform:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {{fileID: 0}}
  m_PrefabInstance: {{fileID: 0}}
  m_PrefabAsset: {{fileID: 0}}
  m_GameObject: {{fileID: {d['go']}}}
  m_LocalRotation: {{x: {r[0]}, y: {r[1]}, z: {r[2]:.7f}, w: {r[3]:.7f}}}
  m_LocalPosition: {{x: 0, y: 0, z: 0}}
  m_LocalScale: {{x: {d['scale'][0]}, y: {d['scale'][1]}, z: 1}}
  m_ConstrainProportionsScale: 0
  m_Children:{(chr(10) + ch) if ch else ' []' + chr(10)}  m_Father: {{fileID: {father}}}
  m_LocalEulerAnglesHint: {{x: 0, y: 0, z: {d['rot_z']}}}
  m_AnchorMin: {{x: {d['amin'][0]}, y: {d['amin'][1]}}}
  m_AnchorMax: {{x: {d['amax'][0]}, y: {d['amax'][1]}}}
  m_AnchoredPosition: {{x: {d['pos'][0]}, y: {d['pos'][1]}}}
  m_SizeDelta: {{x: {d['size'][0]}, y: {d['size'][1]}}}
  m_Pivot: {{x: {d['pivot'][0]}, y: {d['pivot'][1]}}}
""")
            elif "cr" in d:
                out.append(f"""--- !u!222 &{d['cr']}
CanvasRenderer:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {{fileID: 0}}
  m_PrefabInstance: {{fileID: 0}}
  m_PrefabAsset: {{fileID: 0}}
  m_GameObject: {{fileID: {d['go']}}}
  m_CullTransparentMesh: 1
""")
            elif "mono" in d:
                out.append(f"""--- !u!114 &{d['mono']}
MonoBehaviour:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {{fileID: 0}}
  m_PrefabInstance: {{fileID: 0}}
  m_PrefabAsset: {{fileID: 0}}
  m_GameObject: {{fileID: {d['go']}}}
  m_Enabled: 1
  m_EditorHideFlags: 0
  m_Script: {{fileID: 11500000, guid: {d['script']}, type: 3}}
  m_Name:
  m_EditorClassIdentifier:
{d['body']}""")
            elif "inst" in d:
                out.append(f"""--- !u!1001 &{d['inst']}
PrefabInstance:
  m_ObjectHideFlags: 0
  serializedVersion: 2
  m_Modification:
    serializedVersion: 3
    m_TransformParent: {{fileID: {d['parent']}}}
    m_Modifications:
{d['mods']}    m_RemovedComponents: []
    m_RemovedGameObjects: []
    m_AddedGameObjects: []
    m_AddedComponents: []
  m_SourcePrefab: {{fileID: 100100000, guid: {d['src']}, type: 3}}
--- !u!224 &{d['stripped']} stripped
RectTransform:
  m_CorrespondingSourceObject: {{fileID: {d['src_rt']}, guid: {d['src']}, type: 3}}
  m_PrefabInstance: {{fileID: {d['inst']}}}
  m_PrefabAsset: {{fileID: 0}}
""")
        p = os.path.join(PREFABS, self.name + ".prefab")
        open(p, "w").write("".join(out))
        open(p + ".meta", "w").write(f"fileFormatVersion: 2\nguid: {self.guid}\nPrefabImporter:\n  externalObjects: {{}}\n")
        return p


WHITE, DARK = (1, 1, 1, 1), (0.36, 0.22, 0.12, 1)


def make_reward_popup(card, parts):
    p = Prefab("RewardPopup")
    root = p.node("RewardPopup", amin=(0, 0), amax=(1, 1), size=(0, 0))
    dim = p.node("Dim", root, amin=(0, 0), amax=(1, 1), size=(0, 0))
    p.image(dim, None, color=(0.05, 0.04, 0.1, 0.72))

    panel = p.node("Panel", root, pos=(0, -10), size=(660, 980))
    p.image(panel, "panel", sliced=True)

    ribbon = p.node("Ribbon", panel, amin=(0.5, 1), amax=(0.5, 1), pos=(0, -6), size=(560, 104))
    p.image(ribbon, "ribbon", sliced=True)
    title = p.node("Title", ribbon, amin=(0, 0), amax=(1, 1), pos=(0, 8), size=(-80, -20))
    p.text(title, "DAILY REWARD", 46, WHITE, wrap=False)
    p.outline(title, (0.45, 0.08, 0.06, 1), (3, -3))

    tag = p.node("NewTag", panel, amin=(1, 1), amax=(1, 1), pos=(-40, -96), size=(118, 46), rot_z=-18)
    p.image(tag, "tag", sliced=True)
    tagt = p.node("Text", tag, amin=(0, 0), amax=(1, 1), size=(0, 0))
    p.text(tagt, "NEW", 26, WHITE, wrap=False)

    sub = p.node("Subtitle", panel, amin=(0.5, 1), amax=(0.5, 1), pivot=(0.5, 1), pos=(0, -130), size=(560, 90))
    p.text(sub, "Log in every day to claim your rewards. Keep a <color=#E8743B>7 day streak</color> for a bonus chest!", 26, DARK, spacing=1.1)

    rewards = p.node("Rewards", panel, amin=(0.5, 1), amax=(0.5, 1), pivot=(0.5, 1), pos=(0, -236), size=(600, 200))
    p.hlayout(rewards, spacing=24, align=4)
    for i, (nm, icon, cnt) in enumerate((("Gold", "icon_coin", "x500"), ("Gems", "icon_gem", "x20"), ("Potion", "icon_potion", "x3"))):
        p.instance(card, rewards, [
            (parts["name"]["mono_text"], "m_Text", nm),
            (parts["icon"]["mono_image"], "m_Sprite", f"{{fileID: 21300000, guid: {guid(icon)}, type: 3}}"),
            (parts["count"]["mono_text"], "m_Text", cnt),
        ], f"Card{i + 1}")

    div = p.node("Divider", panel, amin=(0.5, 1), amax=(0.5, 1), pos=(0, -466), size=(560, 4))
    p.image(div, "divider")

    tasks_title = p.node("TasksTitle", panel, amin=(0, 1), amax=(0, 1), pivot=(0, 1), pos=(52, -484), size=(400, 40))
    p.text(tasks_title, "Today's tasks", 28, DARK, align=3, wrap=False)

    view = p.node("TaskView", panel, amin=(0.5, 1), amax=(0.5, 1), pivot=(0.5, 1), pos=(0, -530), size=(560, 245))
    p.mono(view, "RectMask2D", "  m_Padding: {x: 0, y: 0, z: 0, w: 0}\n  m_Softness: {x: 0, y: 0}\n")
    content = p.node("Content", view, amin=(0, 1), amax=(1, 1), pivot=(0.5, 1), size=(0, 0))
    p.hlayout(content, "VerticalLayoutGroup", spacing=10, align=1, pad=(0, 0, 0, 0), control=(1, 1), expand=(1, 0))
    p.mono(content, "ContentSizeFitter", "  m_HorizontalFit: 0\n  m_VerticalFit: 2\n")
    for i, (label, done) in enumerate((("Log in", True), ("Win 3 battles", True), ("Open a chest", False), ("Invite a friend", False))):
        row = p.node(f"Task{i + 1}" if i else "Task", content, size=(560, 60))
        p.image(row, "row", color=(0.93, 0.86, 0.74, 1), sliced=True)
        p.mono(row, "LayoutElement", "  m_IgnoreLayout: 0\n  m_MinWidth: -1\n  m_MinHeight: -1\n  m_PreferredWidth: -1\n  m_PreferredHeight: 60\n  m_FlexibleWidth: -1\n  m_FlexibleHeight: -1\n  m_LayoutPriority: 1\n")
        chk = p.node("Check", row, amin=(0, 0.5), amax=(0, 0.5), pos=(34, 0), size=(36, 36), active=done)
        p.image(chk, "icon_check")
        lab = p.node("Label", row, amin=(0, 0), amax=(1, 1), pivot=(0, 0.5), pos=(66, 0), size=(-80, 0))
        p.text(lab, label, 26, DARK, align=3, wrap=False)

    later = p.node("BtnLater", panel, amin=(0.5, 0), amax=(0.5, 0), pos=(-150, 96), size=(240, 92))
    p.image(later, "btn_secondary", sliced=True)
    lt = p.node("Text", later, amin=(0, 0), amax=(1, 1), pos=(0, 4), size=(0, 0))
    p.text(lt, "Later", 34, WHITE, wrap=False)
    p.outline(lt, (0.2, 0.3, 0.42, 1), (2, -2))

    claim = p.node("BtnClaim", panel, amin=(0.5, 0), amax=(0.5, 0), pos=(150, 96), size=(240, 92))
    p.image(claim, "btn_primary", sliced=True)
    ct = p.node("Text", claim, amin=(0, 0), amax=(1, 1), pos=(0, 4), size=(0, 0))
    p.text(ct, "Claim", 34, WHITE, wrap=False)
    p.outline(ct, (0.62, 0.36, 0.05, 1), (2, -2))
    dot = p.node("RedDot", claim, amin=(1, 1), amax=(1, 1), pos=(-8, -8), size=(34, 34))
    p.image(dot, "badge_red")
    p.write()


def main():
    make_sprites()
    card, parts = make_item_card_with_ids()
    make_reward_popup(card, parts)
    print("demo project written to", ROOT)


def make_item_card_with_ids():
    """Build ItemCard and remember the fileIDs of the components the popup overrides."""
    p = Prefab("ItemCard")
    p.write_ids = {}
    orig_mono = p.mono

    def mono(n, script, body):
        cid = orig_mono(n, script, body)
        n.setdefault("ids", {})[script] = cid
        return cid

    p.mono = mono
    root = p.node("ItemCard", size=(150, 190))
    p.image(root, "card", sliced=True)
    glow = p.node("Glow", root, pos=(0, 22), size=(150, 150))
    p.image(glow, "glow", color=(1, 1, 1, 0.55))
    icon = p.node("Icon", root, pos=(0, 24), size=(96, 96))
    p.image(icon, "icon_coin", preserve=True)
    count = p.node("Count", root, amin=(1, 0), amax=(1, 0), pivot=(1, 0), pos=(-12, 50), size=(120, 36))
    p.text(count, "x100", 26, WHITE, align=5, wrap=False)
    p.outline(count, (0, 0, 0, 0.8), (2, -2))
    nm = p.node("Name", root, amin=(0, 0), amax=(1, 0), pivot=(0.5, 0), pos=(0, 8), size=(-12, 40))
    p.text(nm, "Gold", 24, (1, 0.9, 0.6, 1))
    p.write()
    parts = {"icon": {"mono_image": icon["ids"]["Image"]}, "count": {"mono_text": count["ids"]["Text"]},
             "name": {"mono_text": nm["ids"]["Text"]}}
    return p, parts


if __name__ == "__main__":
    main()
