<div align="center">

# ugui-snap

**不打开 Unity，把 uGUI prefab 渲染成 PNG。**

[![CI](https://github.com/as573991874/ugui-snap/actions/workflows/ci.yml/badge.svg)](https://github.com/as573991874/ugui-snap/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![Unity](https://img.shields.io/badge/Unity-uGUI%20prefab-black?logo=unity)

[English](README.md) | 简体中文

<img src="docs/demo.png" width="360" alt="ugui-snap 渲染的 uGUI prefab">

<sub>上图由 ugui-snap 直接读 <code>.prefab</code> 文件约 1 秒渲染而成，全程没有启动 Unity。</sub>

</div>

---

想看一眼 UI prefab 长什么样，用 Unity 要几分钟：启动编辑器、导入资源、编译脚本、进场景、截图。
**ugui-snap** 直接读 `.prefab` 文件，用 Python 重新实现 uGUI 的布局规则，再用工程里的 PNG 和字体画出来，**每个界面 1～3 秒**。

它最早是为 AI 拼 UI 的工作流做的：AI 改 prefab、看效果、再改，反复迭代。用在代码评审预览、CI 视觉回归测试上也一样合适。

## 为什么用它

| | Unity batchmode 截图 | ugui-snap |
|---|---|---|
| 每个界面耗时 | 1～4 分钟（启动、导入、编译、程序域重载） | **1～3 秒** |
| 需要安装 Unity / 许可证 | 需要 | **不需要**，Python + Pillow 即可 |
| 占用工程（和打开的编辑器冲突） | 会 | **不会**：只读 `Assets/`，缓存写在 `Library/ugui-snap/` |
| 能在没有 GPU 的 Linux CI 上跑 | 很麻烦 | **能** |
| 和 Unity 像素级一致 | 一致 | 布局一致，字形抗锯齿略有差别 |

精度数据：在一款已上线手游的 10 个正式界面上实测（Unity 2022.3，legacy `Text`、嵌套 prefab、布局组、Mask 都有），**平均像素差 0.85～3.6 / 255，元素位置完全一致**。剩下的差异来自字体抗锯齿。

## 功能

- **不需要 Unity**：直接解析文本序列化的 prefab（Unity 默认的 `Force Text`）。
- **嵌套 prefab**：属性覆盖、移除组件。
- **RectTransform**：锚点、轴心、偏移、缩放（含镜像）、绕 Z 旋转。
- **自动布局，照 uGUI 源码移植**：`HorizontalLayoutGroup`、`VerticalLayoutGroup`、`GridLayoutGroup`、`LayoutElement`、`ContentSizeFitter`，支持控制子物体尺寸、强制扩展、对齐、内边距、间距。
- **Image**：Simple、Sliced（九宫格边距读自 `.meta` 的 `spriteBorder`）、Tiled（按九宫格画）、`preserveAspect`、颜色、图集子图。
- **Text（uGUI 旧版文字）**：字号、颜色、对齐、换行、按 Unity 规则算行距、垂直截断、`<color>` 富文本。
- **效果**：`Outline`、`Shadow`、`CanvasGroup` 透明度。
- **裁切**：`RectMask2D`、`Mask`（含 `showMaskGraphic`）。
- **示例数据（fixture）**：不写编辑器脚本，就能给 prefab 填预览数据：复制列表行、改文字、换图、开关节点。
- **对比工具**：输出并排图、差异热力图和数值，可以直接当 CI 门禁。
- GUID 索引缓存在磁盘上，大工程反复渲染每次约 1 秒。

## 快速开始

```bash
pip install git+https://github.com/as573991874/ugui-snap.git
```

渲染一个 prefab（会自动向上找到包含 `Assets/` 的目录，作为 Unity 工程根目录）：

```bash
ugui-snap render Assets/UI/Prefabs/RewardPopup.prefab out.png --size 1080x1920
```

用仓库自带的演示工程试试：

```bash
git clone https://github.com/as573991874/ugui-snap.git && cd ugui-snap
pip install -e .
ugui-snap render examples/demo-project/Assets/UI/Prefabs/RewardPopup.prefab out.png --size 750x1334 --bg "#3B5B7A"
```

> `--size` 是画布尺寸（画布单位），填 `CanvasScaler` 的参考分辨率。

## 示例数据（fixture）

真实界面的内容是运行时填进去的：列表只有一行模板，按钮会切换状态，红点时有时无。
fixture 用一串操作描述这些数据，在布局计算之前执行：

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

| 操作 | 作用 |
|---|---|
| `clone` | 在原节点旁复制，`names` 里每个名字复制一份 |
| `remove` | 删除节点 |
| `active` | 相当于 `SetActive(value)` |
| `text` | 设置 `Text.text` |
| `sprite` | 按 PNG 文件名设置 `Image.sprite` |
| `color` | 设置 `Text` / `Image` 颜色，格式 `RRGGBB` 或 `RRGGBBAA` |
| `rect` | 设置 RectTransform 字段，如 `{"m_AnchoredPosition": [0, -20]}` |

`path` 是从 prefab 根节点往下的子节点路径，用 `/` 分隔。

## 图像对比

```bash
ugui-snap diff unity.png ugui-snap.png --out compare.png
# {"mean": 0.94, "over16_pct": 1.54, "over40_pct": 0.3, "bbox_over40": [101, 252, 654, 1228]}
```

<img src="docs/diff.png" alt="修改前 / 修改后 / 差异热力图">

字段含义：`mean` 是平均像素差（满分 255）；`over16_pct`、`over40_pct` 是差值超过 16、40 的像素占比；`bbox_over40` 是差值超过 40 的区域外框。

## 批量渲染与回归测试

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

配置里的路径相对于配置文件。带 `reference` 的用例会额外输出一张 `-diff.png`。

## Python API

```python
from ugui_snap import render, diff

img, report = render("Assets/UI/Prefabs/Shop.prefab", "shop.png",
                     size=(1080, 1920), background=(30, 30, 30, 255),
                     fixture=[{"op": "text", "path": "Title", "value": "Shop"}])
print(report["seconds"], report["notes"])   # notes 列出没能精确绘制的内容
print(diff("golden/shop.png", "shop.png"))
```

## 配合 AI 编程助手使用

ugui-snap 让 AI 助手（Claude Code、Codex、Cursor 等）不用每次都跑一遍 Unity，就能看到 uGUI 的效果：

1. AI 改 prefab 文件里的位置、尺寸、图、文字、颜色。
2. 运行 `ugui-snap render`，约 1 秒后就能看图。
3. 运行 `ugui-snap diff` 和效果图或标准图对比，按数值继续调，直到达标。
4. 最后用 Unity 渲染一次确认。

我们用这个流程调界面，每轮从 1～4 分钟降到 5 秒左右。

## 原理

```mermaid
flowchart LR
  A[".prefab YAML"] --> B["解析文档<br/>+ 展开嵌套 prefab"]
  B --> C["节点树<br/>（RectTransform + 组件）"]
  F["fixture JSON"] -.-> C
  C --> D["锚点布局"]
  D --> E["自动布局<br/>（移植 uGUI LayoutRebuilder）"]
  E --> G["绘制 Image / Text /<br/>Outline / Mask"]
  P[".png + .meta<br/>.ttf"] --> G
  G --> H["PNG"]
```

- 组件按脚本 GUID 识别。uGUI 内置组件的 GUID 已经内置，所以没有 `Library/` 目录的工程也能用；自定义组件会去工程里查。
- 资源索引（GUID → 路径）缓存在 `<工程>/Library/ugui-snap/`。大工程第一次运行建索引约 20 秒。
- 按 2 倍分辨率绘制再缩小，边缘更平滑。

## 支持情况

| 已支持 | 暂不支持 |
|---|---|
| Image（Simple、Sliced、preserveAspect、图集子图） | Image `Filled` 的部分填充（按填满画） |
| legacy Text、富文本 `<color>` | **TextMeshPro**、`BestFit`、`<size>` / `<b>` 标签 |
| Outline、Shadow、CanvasGroup | 自定义材质 / Shader、粒子 |
| 布局组、LayoutElement、ContentSizeFitter | AspectRatioFitter |
| RectMask2D、Mask（矩形） | 按图形形状裁切的 Mask、软遮罩 |
| 嵌套 prefab（一层属性覆盖） | 两层以上嵌套的覆盖、prefab 变体 |
| RawImage、Slider、Toggle 跳过并在报告中列出 | Animator 的默认姿态 |

没能精确绘制的内容都会列在渲染报告里，方便判断这张图能不能信。

## 字体

文字引用了工程里的字体资源时，直接用对应的 TTF / OTF。引用 Unity 内置字体（Arial / LegacyRuntime）的文字，依次使用 `--font 字体路径`、环境变量 `UGUI_SNAP_FONT`、Pillow 自带字体。中文文字请用 `--font` 指定一个中文字体。

## 参与贡献

欢迎提 Issue 和 PR，尤其是 TextMeshPro 支持、prefab 变体和更多布局组件。
跑测试：`pip install -e . pytest && pytest`。演示工程由 `examples/make_demo.py` 生成，所有美术素材都是这个脚本画的。

## 许可证

[MIT](LICENSE)
