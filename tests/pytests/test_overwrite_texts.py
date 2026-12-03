"""Tests for modules.overwrite_texts — known-key catalog and the editor widget."""

import pytest


@pytest.fixture(scope="module")
def ot_module(qapp):  # noqa: ARG001
    from modules import overwrite_texts as ot
    return ot


# ── KNOWN_TEXT_KEYS catalog ──────────────────────────────────────────────────

def test_known_text_keys_non_empty(ot_module):
    assert len(ot_module.KNOWN_TEXT_KEYS) > 200


def test_known_text_keys_has_no_duplicates(ot_module):
    assert len(ot_module.KNOWN_TEXT_KEYS) == len(set(ot_module.KNOWN_TEXT_KEYS))


def test_known_text_keys_contains_well_known_entry(ot_module):
    assert "hypno_start_mod.0" in ot_module.KNOWN_TEXT_KEYS


def test_known_text_keys_none_are_tag_variants(ot_module):
    # .tag speaker-name fields are a separate, optional per-key field — not
    # part of the base catalog itself.
    assert not any(k.endswith(".tag") for k in ot_module.KNOWN_TEXT_KEYS)


def test_default_speaker_tags_key_is_in_catalog(ot_module):
    assert "hypno_start_mod.4" in ot_module.KNOWN_TEXT_KEYS


# ── _BrowseKnownKeysDialog ───────────────────────────────────────────────────

@pytest.fixture()
def browse_dialog(qtbot, ot_module):
    dlg = ot_module._BrowseKnownKeysDialog(None, existing_keys=set())
    qtbot.addWidget(dlg)
    return dlg


def test_browse_dialog_lists_every_known_key(browse_dialog, ot_module):
    assert browse_dialog._list.count() == len(ot_module.KNOWN_TEXT_KEYS)


def test_browse_dialog_marks_existing_keys(qtbot, ot_module):
    dlg = ot_module._BrowseKnownKeysDialog(None, existing_keys={"hypno_start_mod.0"})
    qtbot.addWidget(dlg)
    first_text = dlg._list.item(0).text()
    assert first_text == "hypno_start_mod.0 (already added)"


def test_browse_dialog_filter_hides_non_matching_rows(browse_dialog):
    browse_dialog._filter.setText("hypno_start_mod")
    visible = [
        browse_dialog._list.item(i).text()
        for i in range(browse_dialog._list.count())
        if not browse_dialog._list.item(i).isHidden()
    ]
    assert visible
    assert all("hypno_start_mod" in t for t in visible)


def test_browse_dialog_filter_cleared_shows_all_rows(browse_dialog):
    browse_dialog._filter.setText("hypno_start_mod")
    browse_dialog._filter.setText("")
    hidden = [
        browse_dialog._list.item(i)
        for i in range(browse_dialog._list.count())
        if browse_dialog._list.item(i).isHidden()
    ]
    assert hidden == []


def test_browse_dialog_accept_without_selection_leaves_key_none(browse_dialog):
    browse_dialog._list.setCurrentRow(-1)
    browse_dialog.accept()
    assert browse_dialog.selected_key is None


def test_browse_dialog_accept_with_selection_sets_key(browse_dialog, ot_module):
    browse_dialog._list.setCurrentRow(0)
    browse_dialog.accept()
    assert browse_dialog.selected_key == ot_module.KNOWN_TEXT_KEYS[0]


# ── OverwriteTextsWidget ─────────────────────────────────────────────────────

@pytest.fixture()
def widget(qtbot):
    from modules.pack_manager import PackManager
    from modules.overwrite_texts import OverwriteTextsWidget
    pm = PackManager()
    pm.new_pack()
    w = OverwriteTextsWidget(pm)
    qtbot.addWidget(w)
    return w


def test_widget_starts_empty(widget):
    assert widget._key_list.count() == 0
    assert widget._entries == []


def test_add_key_appends_entry_and_list_item(widget):
    widget._add_key("hypno_start_mod.0")
    assert widget._key_list.count() == 1
    assert widget._key_list.item(0).text() == "hypno_start_mod.0"
    assert ("hypno_start_mod.0", "") in widget._entries


def test_add_key_auto_adds_default_speaker_tag(widget):
    widget._add_key("hypno_start_mod.4")
    assert ("hypno_start_mod.4.tag", "Woman") in widget._entries
    # Only the base key gets its own list row — .tag is edited via the Speaker field.
    assert widget._key_list.count() == 1


def test_add_key_is_idempotent_and_selects_existing_row(widget):
    widget._add_key("hypno_alley_mod.1")
    widget._add_key("hypno_alley_mod.2")
    widget._key_list.setCurrentRow(0)
    widget._add_key("hypno_alley_mod.2")
    assert widget._key_list.count() == 2
    assert widget._key_list.currentRow() == 1


def test_on_browse_known_adds_selected_key(widget, monkeypatch):
    class _FakeDialog:
        def __init__(self, *a, **kw):
            self.selected_key = "hypno_alley_mod.3"

        def exec(self):
            from PyQt6.QtWidgets import QDialog
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr("modules.overwrite_texts._BrowseKnownKeysDialog", _FakeDialog)
    widget._on_browse_known()
    assert ("hypno_alley_mod.3", "") in widget._entries


def test_remove_deletes_entry_and_tag(widget):
    widget._add_key("hypno_start_mod.4")
    widget._key_list.setCurrentRow(0)
    widget._on_remove()
    assert widget._entries == []
    assert widget._key_list.count() == 0


def test_value_edit_updates_entry(widget):
    widget._add_key("hypno_start_mod.0")
    widget._key_list.setCurrentRow(0)
    widget._value_edit.setPlainText("Custom override text")
    idx = widget._entry_index("hypno_start_mod.0")
    assert widget._entries[idx] == ("hypno_start_mod.0", "Custom override text")


def test_tag_edit_adds_and_clears_speaker_entry(widget):
    widget._add_key("hypno_alley_mod.1")
    widget._key_list.setCurrentRow(0)
    widget._tag_edit.setText("Narrator")
    assert ("hypno_alley_mod.1.tag", "Narrator") in widget._entries
    widget._tag_edit.setText("")
    assert widget._entry_index("hypno_alley_mod.1.tag") == -1


def test_save_writes_passthrough_section(widget):
    widget._add_key("hypno_start_mod.0")
    widget._key_list.setCurrentRow(0)
    widget._value_edit.setPlainText("Hi there")
    pt = widget._pm.data.get("passthrough_sections", [])
    matching = [lines for h, lines in pt if h.lower() == "[hypnosis text]"]
    assert matching
    assert "hypno_start_mod.0=Hi there\n" in matching[0]


def test_refresh_reloads_entries_from_passthrough_section(widget):
    widget._pm.data["passthrough_sections"] = [
        ("[Hypnosis Text]", ["hypno_start_mod.0=Hello\n", "hypno_start_mod.0.tag=Woman\n"]),
    ]
    widget.refresh()
    assert widget._key_list.count() == 1
    assert ("hypno_start_mod.0", "Hello") in widget._entries
    assert ("hypno_start_mod.0.tag", "Woman") in widget._entries
