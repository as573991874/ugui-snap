import os

from ugui_snap import diff, render
from ugui_snap.core import Project, Scene, anchor_layout, auto_layout, build_tree

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PREFABS = os.path.join(REPO, "examples", "demo-project", "Assets", "UI", "Prefabs")
POPUP = os.path.join(PREFABS, "RewardPopup.prefab")


def _tree():
    project = Project(os.path.join(REPO, "examples", "demo-project"), cache_dir=os.path.join(HERE, ".cache"))
    scene = Scene(project)
    root = build_tree(scene, scene.load(POPUP, "root"))
    anchor_layout(root, (0, 0, 750, 1334))
    auto_layout(project, root)
    return root


def test_nested_prefab_overrides_are_applied():
    root = _tree()
    rewards = root.find("Panel/Rewards")
    names = [c.name for c in rewards.children]
    assert names == ["Card1", "Card2", "Card3"]
    assert rewards.find("Card2/Name").comp("Text")["m_Text"] == "Gems"


def test_horizontal_layout_group_positions_cards():
    cards = _tree().find("Panel/Rewards").children
    xs = [c.rect[0] for c in cards]
    widths = [c.rect[2] - c.rect[0] for c in cards]
    assert widths == [150, 150, 150]
    assert abs((xs[1] - xs[0]) - 174) < 1e-6  # 150 width + 24 spacing
    group = cards[0].parent
    left_gap = xs[0] - group.rect[0]
    right_gap = group.rect[2] - cards[-1].rect[2]
    assert abs(left_gap - right_gap) < 1e-6  # childAlignment = MiddleCenter


def test_content_size_fitter_grows_with_rows():
    content = _tree().find("Panel/TaskView/Content")
    assert abs((content.rect[3] - content.rect[1]) - (4 * 60 + 3 * 10)) < 1e-6


def test_render_matches_reference(tmp_path):
    out = tmp_path / "popup.png"
    img, rep = render(POPUP, str(out), size=(750, 1334), background=(59, 91, 122, 255))
    assert img.size == (750, 1334)
    stats = diff(os.path.join(REPO, "docs", "demo.png"), str(out))
    # Fonts may rasterize slightly differently across Pillow versions; layout must not move.
    assert stats["mean"] < 3.0, stats


def test_fixture_clones_rows(tmp_path):
    import json
    ops = json.load(open(os.path.join(REPO, "examples", "fixtures", "reward_popup_claimed.json")))["ops"]
    _, rep = render(POPUP, str(tmp_path / "claimed.png"), size=(750, 1334), fixture=ops)
    assert not [n for n in rep["notes"] if "not found" in n]
