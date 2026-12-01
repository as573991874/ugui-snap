<div align="center">

# ugui-snap

**Render Unity uGUI prefabs to PNG — without opening Unity.**

[![CI](https://github.com/as573991874/ugui-snap/actions/workflows/ci.yml/badge.svg)](https://github.com/as573991874/ugui-snap/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![Unity](https://img.shields.io/badge/Unity-uGUI%20prefab-black?logo=unity)

English | [简体中文](README.zh-CN.md)

<img src="docs/demo.png" width="360" alt="A uGUI prefab rendered by ugui-snap">

<sub>The prefab above was rendered by ugui-snap in ~1 s from <code>.prefab</code> YAML. Unity was never started.</sub>

</div>

---

Opening Unity just to look at a UI prefab costs minutes: start the editor, import, compile, enter a scene, take a screenshot.
**ugui-snap** reads the `.prefab` file directly, re-implements the uGUI layout rules in Python, and draws the result with your project's own PNGs and fonts — in about **1–3 seconds per screen**.

It was built for an AI-driven UI workflow (an agent edits a prefab, looks at the result, fixes it, repeats), and is just as useful for code review previews and visual regression tests in CI.

## Why

| | Unity batchmode screenshot | ugui-snap |
|---|---|---|
| Time per screen | 1–4 min (launch, import, compile, domain reload) | **1–3 s** |
| Needs a Unity install / license | yes | **no** — Python + Pillow |
| Locks the project (conflicts with an open editor) | yes | **no** — only reads `Assets/`; its cache lives in `Library/ugui-snap/` |
| Runs on a Linux CI box without GPU | painful | **yes** |
| Pixel-exact with Unity | exact | layout matches; glyph anti-aliasing differs slightly |

Accuracy, measured on 10 production screens of a shipped mobile game (Unity 2022.3, legacy `Text`, nested prefabs, layout groups, masks): **mean pixel difference 0.85 – 3.6 / 255**, element positions identical. The remaining difference is font anti-aliasing.

## Features

- **No Unity required** — parses text-serialized prefabs (`Asset Serialization: Force Text`, the default).
- **Nested prefabs** with property overrides and removed components.
- **RectTransform** — anchors, pivots, offsets, scale (including mirroring), Z rotation.
- **Auto layout ported from uGUI source** — `HorizontalLayoutGroup`, `VerticalLayoutGroup`, `GridLayoutGroup`, `LayoutElement`, `ContentSizeFitter`, child control / force expand / alignment / padding / spacing.
- **Image** — Simple, Sliced (9-slice from `.meta` `spriteBorder`), Tiled (drawn sliced), `preserveAspect`, color tint, sprite sheets.
- **Text (legacy uGUI)** — font size, color, alignment, wrapping, line spacing using Unity's line-height rule, vertical truncation, `<color>` rich text.
- **Effects** — `Outline`, `Shadow`, `CanvasGroup` alpha.
- **Clipping** — `RectMask2D` and `Mask` (`showMaskGraphic`).
- **Fixtures** — fill a prefab with preview data (clone list rows, set texts, swap sprites, toggle nodes) without writing editor scripts.
- **Diff tool** — side-by-side image plus heat map and numbers, ready for CI gates.
- Disk-cached GUID index, so repeated renders of a large project take ~1 s.

## Quick start

```bash
pip install git+https://github.com/as573991874/ugui-snap.git
```

Render a prefab (the Unity project root is found automatically by walking up to the folder that contains `Assets/`):

```bash
ugui-snap render Assets/UI/Prefabs/RewardPopup.prefab out.png --size 1080x1920
```

Try it on the demo project in this repository:

```bash
git clone https://github.com/as573991874/ugui-snap.git && cd ugui-snap
pip install -e .
ugui-snap render examples/demo-project/Assets/UI/Prefabs/RewardPopup.prefab out.png --size 750x1334 --bg "#3B5B7A"
```

> `--size` is the canvas size in canvas units. Use your `CanvasScaler` reference resolution.

## Preview data (fixtures)

Real screens are filled at runtime: a list has one template row, buttons switch state, red dots come and go.
A fixture describes that data as a list of operations applied before layout:

```json
{
  "ops": [
    {"op": "clone",  "path": "Panel/TaskView/Content/Task4", "names": ["Task5", "Task6"]},
    {"op": "text",   "path": "Panel/TaskView/Content/Task5/Label", "value": "Upgrade a hero"},
    {"op": "active", "path": "Panel/BtnClaim/RedDot", "value": false},
    {"op": "text",   "path": "Panel/BtnClaim/Text", "value": "Claimed"},
    {"op": "color",  "path": "Panel/BtnClaim", "value": "B8B8B8"},
    {"op": "sprite", "path": "Panel/Rewards/Card1/Icon", "value": "icon_gem"}
  ]
}
```

```bash
ugui-snap render RewardPopup.prefab claimed.png --size 750x1334 --fixture examples/fixtures/reward_popup_claimed.json
```

| op | effect |
|---|---|
| `clone` | duplicate a node next to itself, once per name in `names` |
| `remove` | delete a node |
| `active` | `SetActive(value)` |
| `text` | set `Text.text` |
| `sprite` | set `Image.sprite` by PNG file name |
| `color` | set `Text` / `Image` color, `RRGGBB` or `RRGGBBAA` |
| `rect` | set RectTransform fields, e.g. `{"m_AnchoredPosition": [0, -20]}` |

`path` is the child path under the prefab root, separated by `/`.

## Visual diff

```bash
ugui-snap diff unity.png ugui-snap.png --out compare.png
# {"mean": 0.94, "over16_pct": 1.54, "over40_pct": 0.3, "bbox_over40": [101, 252, 654, 1228]}
```

<img src="docs/diff.png" alt="before / after / diff heat map">

## Batch rendering and regression tests

```json
{
  "size": "750x1334",
  "bg": "#3B5B7A",
  "cases": [
    {"name": "RewardPopup", "prefab": "demo-project/Assets/UI/Prefabs/RewardPopup.prefab"},
    {"name": "RewardPopup-claimed", "prefab": "demo-project/Assets/UI/Prefabs/RewardPopup.prefab",
     "fixture": "fixtures/reward_popup_claimed.json", "reference": "../docs/demo.png"},
    {"name": "ItemCard", "prefab": "demo-project/Assets/UI/Prefabs/ItemCard.prefab"}
  ]
}
```

```bash
ugui-snap batch examples/batch.json out/
# RewardPopup                       1.08s
# RewardPopup-claimed               0.81s  mean diff  1.74/255  >40: 2.37%
# ItemCard                          0.17s
```

Paths in the config are relative to the config file. A case with `reference` also gets a `-diff.png`.

## Python API

```python
from ugui_snap import render, diff

img, report = render("Assets/UI/Prefabs/Shop.prefab", "shop.png",
                     size=(1080, 1920), background=(30, 30, 30, 255),
                     fixture=[{"op": "text", "path": "Title", "value": "Shop"}])
print(report["seconds"], report["notes"])   # notes list anything that was not drawn exactly
print(diff("golden/shop.png", "shop.png"))
```

## Using it with AI coding agents

ugui-snap gives an agent (Claude Code, Codex, Cursor, …) eyes on uGUI without a Unity round trip:

1. The agent edits the prefab YAML (positions, sizes, sprites, texts, colors).
2. It runs `ugui-snap render` and looks at the PNG — about a second later.
3. It runs `ugui-snap diff` against the design mock-up or a golden image and keeps iterating until the numbers are good.
4. One final Unity render confirms the result.

Tuning a screen this way took roughly 5 s per iteration instead of 1–4 minutes.

## How it works

```mermaid
flowchart LR
  A[".prefab YAML"] --> B["parse documents<br/>+ expand nested prefabs"]
  B --> C["node tree<br/>(RectTransform + components)"]
  F["fixture JSON"] -.-> C
  C --> D["anchor layout"]
  D --> E["auto layout<br/>(port of uGUI LayoutRebuilder)"]
  E --> G["draw: Image / Text /<br/>Outline / Mask"]
  P[".png + .meta<br/>.ttf"] --> G
  G --> H["PNG"]
```

- Script components are identified by GUID. The built-in uGUI GUIDs are bundled, so a project without a `Library/` folder works; custom components are looked up in your project.
- The asset index (GUID → path) is cached in `<project>/Library/ugui-snap/`. The first run on a large project takes ~20 s to build it.
- Drawing happens at 2× and is downsampled for smooth edges.

## Supported / not yet supported

| Supported | Not yet |
|---|---|
| Image (Simple, Sliced, preserveAspect, sprite sheets) | Image `Filled` partial fill (drawn full) |
| legacy Text, rich text `<color>` | **TextMeshPro**, `BestFit`, `<size>` / `<b>` tags |
| Outline, Shadow, CanvasGroup | custom materials / shaders, particles |
| Layout groups, LayoutElement, ContentSizeFitter | AspectRatioFitter |
| RectMask2D, Mask (rectangular) | Mask by sprite shape, soft masks |
| Nested prefabs (one level of overrides) | overrides on prefabs nested 2+ levels deep, prefab variants |
| RawImage, Slider, Toggle visuals are skipped and reported | Animator default poses |

Anything that is not drawn exactly is listed in the render report, so you know when to trust the image.

## Fonts

Texts that reference a font asset inside the project use that TTF/OTF. Texts using Unity's built-in font (Arial / LegacyRuntime) fall back to `--font path/to/font.ttf`, the `UGUI_SNAP_FONT` environment variable, or Pillow's bundled font. For CJK text, point `--font` at a CJK font.

## Contributing

Issues and pull requests are welcome — especially TextMeshPro support, prefab variants and more layout components.
Run the tests with `pip install -e . pytest && pytest`. The demo project is generated by `examples/make_demo.py`; all of its art is drawn by that script.

## License

[MIT](LICENSE)
