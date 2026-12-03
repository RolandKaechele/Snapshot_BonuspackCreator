"""Tests for modules.issue_report — id-range-too-small detection and report rendering."""

from modules.issue_report import (
    detect_id_range_too_small, detect_rare_photo_cap_exceeded, generate_issue_report_markdown,
    detect_image_size_issues,
)


def _pack(id_range: str, photo_count: int, extra: dict | None = None) -> dict:
    data = {
        "id": "mypack",
        "title": "My Pack",
        "game": "snapshot",
        "pack_type": "photos",
        "id_range": id_range,
        "photos": [{"name": f"mypack{i}"} for i in range(photo_count)],
    }
    if extra:
        data.update(extra)
    return data


def test_detect_id_range_too_small_flags_narrow_range():
    data = _pack("100-159", 69)  # width 60, 69 photos
    result = detect_id_range_too_small(data)
    assert result == {"id_range": "100-159", "range_width": 60, "photo_count": 69}


def test_detect_id_range_too_small_ok_when_wide_enough():
    data = _pack("100-199", 69)  # width 100, 69 photos
    assert detect_id_range_too_small(data) is None


def test_detect_id_range_too_small_ignored_without_photos():
    data = _pack("100-109", 0)
    assert detect_id_range_too_small(data) is None


def test_detect_id_range_too_small_ignored_with_invalid_range():
    data = _pack("not-a-range", 5)
    assert detect_id_range_too_small(data) is None


def test_detect_id_range_too_small_skipped_for_multipart_import():
    data = _pack("100-159", 69, extra={"special_types_parts": [[], []]})
    assert detect_id_range_too_small(data) is None


def test_issue_report_includes_id_range_too_small_section():
    data = _pack("100-159", 69)
    report = generate_issue_report_markdown(data)
    assert "## ID Range Too Small" in report
    assert "idrange=100-159" in report
    assert "60 ID(s)" in report
    assert "69 photo(s)" in report


def test_issue_report_no_issues_when_range_wide_enough():
    data = _pack("100-199", 69)
    report = generate_issue_report_markdown(data)
    assert "ID Range Too Small" not in report


# ── detect_rare_photo_cap_exceeded ───────────────────────────────────────────

def _pack_with_colors(colors: list[str], game: str = "snapshot") -> dict:
    return {
        "id": "mypack",
        "title": "My Pack",
        "game": game,
        "pack_type": "photos",
        "id_range": "100-199",
        "photos": [{"name": f"mypack{i}", "color": c} for i, c in enumerate(colors)],
    }


def test_detect_rare_photo_cap_exceeded_flags_over_limit():
    data = _pack_with_colors(["rare", "rare"] + ["white"] * 8)  # limit=1, 2 rare
    result = detect_rare_photo_cap_exceeded(data)
    assert result == {
        "rare_count": 2, "limit": 1, "photo_count": 10,
        "rare_photos": ["mypack0", "mypack1"],
    }


def test_detect_rare_photo_cap_exceeded_ok_within_limit():
    data = _pack_with_colors(["rare"] + ["white"] * 9)
    assert detect_rare_photo_cap_exceeded(data) is None


def test_detect_rare_photo_cap_exceeded_ignored_without_photos():
    data = _pack_with_colors([])
    assert detect_rare_photo_cap_exceeded(data) is None


def test_detect_rare_photo_cap_exceeded_ignored_for_lewdshores():
    data = _pack_with_colors(["rare", "rare"] + ["white"] * 8, game="lewdshores")
    assert detect_rare_photo_cap_exceeded(data) is None


def test_detect_rare_photo_cap_exceeded_ignored_for_non_photos_pack_type():
    data = _pack_with_colors(["rare", "rare"] + ["white"] * 8)
    data["pack_type"] = "events"
    assert detect_rare_photo_cap_exceeded(data) is None


def test_issue_report_includes_rare_photo_cap_section():
    data = _pack_with_colors(["rare", "rare"] + ["white"] * 8)
    report = generate_issue_report_markdown(data)
    assert "## Rare Photo Cap Exceeded" in report
    assert "2 photo(s)" in report
    assert "allows 1" in report
    assert "- mypack0" in report
    assert "- mypack1" in report


def test_issue_report_no_issues_when_rare_within_limit():
    data = _pack_with_colors(["rare"] + ["white"] * 9)
    report = generate_issue_report_markdown(data)
    assert "Rare Photo Cap Exceeded" not in report


# ── detect_image_size_issues ─────────────────────────────────────────────────

def _make_png(path: str, width: int, height: int) -> None:
    from PIL import Image  # type: ignore
    Image.new("RGB", (width, height), (0, 0, 255)).save(path, format="PNG")


def test_detect_image_size_issues_flags_wrong_photo_size(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "photo.png")
    _make_png(path, 800, 600)
    data = {
        "pack_type": "photos",
        "photos": [{"name": "mypack1", "source": path}],
    }
    issues = detect_image_size_issues(data)
    assert len(issues) == 1
    assert issues[0]["label"] == "Wrong image size: mypack1"
    assert "must be exactly 1024\u00d71024" in issues[0]["message"]


def test_detect_image_size_issues_ok_for_correct_photo_size(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "photo.png")
    _make_png(path, 1024, 1024)
    data = {"pack_type": "photos", "photos": [{"name": "mypack1", "source": path}]}
    assert detect_image_size_issues(data) == []


def test_detect_image_size_issues_ignored_for_non_photos_pack_type(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "photo.png")
    _make_png(path, 800, 600)
    data = {"pack_type": "love_lens", "photos": [{"name": "mypack1", "source": path}]}
    assert detect_image_size_issues(data) == []


def test_detect_image_size_issues_flags_wrong_love_lens_photo_size(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "result.png")
    _make_png(path, 512, 512)
    data = {"love_lens_photos": {"standing_topless": [path]}}
    issues = detect_image_size_issues(data)
    assert len(issues) == 1
    assert "Love Lens photo (standing_topless)" in issues[0]["label"]
    assert "must be exactly 1024\u00d71024" in issues[0]["message"]


def test_detect_image_size_issues_flags_oversized_overlay(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "overlay.png")
    _make_png(path, 3000, 3000)
    data = {"overlays": {"overlayStart": [path]}}
    issues = detect_image_size_issues(data)
    assert len(issues) == 1
    assert "Love Lens overlay (overlayStart)" in issues[0]["label"]
    assert "must be at most 2048\u00d72048" in issues[0]["message"]


def test_detect_image_size_issues_flags_oversized_texture(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "texture.png")
    _make_png(path, 4000, 100)
    data = {"textures": {"body": [path]}}
    issues = detect_image_size_issues(data)
    assert len(issues) == 1
    assert "Love Lens texture (body)" in issues[0]["label"]


def test_detect_image_size_issues_ok_for_texture_within_max(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "texture.png")
    _make_png(path, 2048, 2048)
    data = {"textures": {"body": [path]}}
    assert detect_image_size_issues(data) == []


def test_detect_image_size_issues_flags_oversized_event_background(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "bg.png")
    _make_png(path, 3000, 2000)
    data = {"events": [{"type": "background", "name": "bg1", "source": path}]}
    issues = detect_image_size_issues(data)
    assert len(issues) == 1
    assert "event background (bg1)" in issues[0]["label"]
    assert "must be at most 2024\u00d71152" in issues[0]["message"]


def test_detect_image_size_issues_ignores_non_background_events(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "ov.png")
    _make_png(path, 3000, 3000)
    data = {"events": [{"type": "overlay", "name": "ov1", "source": path}]}
    assert detect_image_size_issues(data) == []


def test_detect_image_size_issues_empty_for_empty_pack(qapp):  # noqa: ARG001
    assert detect_image_size_issues({}) == []


def test_issue_report_includes_image_size_issues_section(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "photo.png")
    _make_png(path, 800, 600)
    data = _pack("100-199", 0)
    data["photos"] = [{"name": "mypack1", "source": path}]
    report = generate_issue_report_markdown(data)
    assert "## Wrong/Oversized Image Dimensions" in report
    assert "mypack1" in report

