"""Tests for modules.image_utils — path helpers."""

import os

from modules.image_utils import assets_root, game_asset_dir, check_image_size, get_image_dimensions


def test_assets_root_points_to_src_assets():
    root = assets_root()
    assert os.path.basename(root) == "assets"
    assert os.path.isdir(root)


def test_game_asset_dir_is_under_assets_root():
    d = game_asset_dir("Texture2D", "snapshot")
    assert d.startswith(assets_root())


# ── get_image_dimensions / check_image_size ─────────────────────────────────

def _make_png(path: str, width: int, height: int) -> None:
    from PIL import Image  # type: ignore
    Image.new("RGB", (width, height), (255, 0, 0)).save(path, format="PNG")


def test_get_image_dimensions_reads_real_file(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "img.png")
    _make_png(path, 640, 480)
    assert get_image_dimensions(path) == (640, 480)


def test_get_image_dimensions_none_for_missing_file(qapp):  # noqa: ARG001
    assert get_image_dimensions("does-not-exist.png") is None


def test_check_image_size_none_when_no_rule_given(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "img.png")
    _make_png(path, 123, 456)
    assert check_image_size(path) is None


def test_check_image_size_none_for_undecodable_file(qapp, tmp_path):  # noqa: ARG001
    path_obj = tmp_path / "not_an_image.png"
    path_obj.write_bytes(b"not a real image")
    assert check_image_size(str(path_obj), exact=(1024, 1024)) is None


def test_check_image_size_exact_passes_when_matching(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "img.png")
    _make_png(path, 1024, 1024)
    assert check_image_size(path, exact=(1024, 1024)) is None


def test_check_image_size_exact_fails_when_mismatched(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "img.png")
    _make_png(path, 800, 600)
    msg = check_image_size(path, exact=(1024, 1024))
    assert msg is not None
    assert "exactly 1024\u00d71024" in msg
    assert "got 800\u00d7600" in msg


def test_check_image_size_max_passes_when_within_bounds(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "img.png")
    _make_png(path, 2048, 2048)
    assert check_image_size(path, max_size=(2048, 2048)) is None


def test_check_image_size_max_fails_when_too_wide(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "img.png")
    _make_png(path, 4096, 100)
    msg = check_image_size(path, max_size=(2048, 2048))
    assert msg is not None
    assert "at most 2048\u00d72048" in msg
    assert "got 4096\u00d7100" in msg


def test_check_image_size_max_fails_when_too_tall(qapp, tmp_path):  # noqa: ARG001
    path = str(tmp_path / "img.png")
    _make_png(path, 100, 4096)
    msg = check_image_size(path, max_size=(2048, 2048))
    assert msg is not None
    assert "got 100\u00d74096" in msg
