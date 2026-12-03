"""Overwrite Texts — editor for the [Hypnosis Text] dialogue section."""

from typing import TYPE_CHECKING

from PyQt6.QtWidgets import (  # type: ignore
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QPlainTextEdit, QSplitter, QInputDialog, QLineEdit,
    QDialog, QDialogButtonBox,
)
from PyQt6.QtCore import Qt  # type: ignore

from app_debug import dlog as _dlog

if TYPE_CHECKING:
    from modules.pack_manager import PackManager

_SECTION_HEADER = "[Hypnosis Text]"
_SECTION_KEY = _SECTION_HEADER.lower()

# Default speaker name for a key's paired `key.tag=` field, ported from the
# V2.8 browser prototype's hypnosisDefaultTextOverrides map (its only entry
# with a non-empty default tag).
_DEFAULT_SPEAKER_TAGS = {
    "hypno_start_mod.4": "Woman",
}

# Every known `[Hypnosis Text]` dialogue key, ported verbatim from the V3.0
# browser prototype's `hypnosisTextKeys` catalog (its scene/line identifiers
# only — not the explicit default narration, which stays out of source
# control). Lets users browse/discover valid keys instead of having to
# already know one to type into "Add…".
_KNOWN_KEY_CATALOG = """
hypno_start_mod.0
hypno_start_mod.1
hypno_start_mod.3.choice0
hypno_start_mod.3.choice1
hypno_start_mod.4
hypno_start_mod.5
hypno_alley_mod.1
hypno_alley_mod.2
hypno_alley_mod.3
hypno_alley_mod.4
hypno_alley_mod_bra.1
hypno_alley_mod_bra.2
hypno_alley_mod_bra.4
hypno_alley_mod_panty.3.choice0
hypno_alley_mod_panty.3.choice1
hypno_alley_mod_panty.3.choice2
hypno_alley_mod_panty.0
hypno_alley_mod_panty.1
hypno_alley_mod_panty.4
hypno_alley_mod_panty.6
hypno_alley_mod_boobsNormal1.0
hypno_alley_mod_boobsNormal1.1
hypno_alley_mod_boobsNormal1.2
hypno_alley_mod_boobsNormal1.8
hypno_alley_mod_boobsNormal1.3.choice0
hypno_alley_mod_boobsNormal1.4
hypno_alley_mod_boobsNormal1.3.choice1
hypno_alley_mod_boobsNormal1.5
hypno_alley_mod_boobsNormal1.6
hypno_alley_mod_boobsNormal1.7
hypno_alley_mod_boobsNormal2.0
hypno_alley_mod_boobsNormal2.1
hypno_alley_mod_boobsNormal2.2
hypno_alley_mod_boobsNormal2.8
hypno_alley_mod_boobsNormal2.3.choice0
hypno_alley_mod_boobsNormal2.4
hypno_alley_mod_boobsNormal2.3.choice1
hypno_alley_mod_boobsNormal2.5
hypno_alley_mod_boobsNormal2.6
hypno_alley_mod_boobsNormal2.7
hypno_alley_mod_boobsNormal3.0
hypno_alley_mod_boobsNormal3.1
hypno_alley_mod_boobsNormal3.2
hypno_alley_mod_boobsNormal3.8
hypno_alley_mod_boobsNormal3.3.choice0
hypno_alley_mod_boobsNormal3.4
hypno_alley_mod_boobsNormal3.3.choice1
hypno_alley_mod_boobsNormal3.5
hypno_alley_mod_boobsNormal3.6
hypno_alley_mod_boobsNormal3.7
hypno_alley_mod_pose.4.choice0
hypno_alley_mod_pose.4.choice1
hypno_alley_mod_pose.4.choice2
hypno_alley_mod_pose.4.choice3
hypno_alley_mod_pose.0
hypno_alley_mod_pose.1
hypno_alley_mod_pose.5
hypno_alley_mod_pose.6
hypno_alley_mod_pose.7
hypno_alley_mod_pose.10
hypno_alley_mod_pose.11
hypno_alley_mod_pussyNormalWet1.0
hypno_alley_mod_pussyNormalWet1.1
hypno_alley_mod_pussyNormalWet1.2
hypno_alley_mod_pussyNormalWet1.3.choice0
hypno_alley_mod_pussyNormalWet1.11
hypno_alley_mod_pussyNormalWet1.3.choice1
hypno_alley_mod_pussyNormalWet1.9
hypno_alley_mod_pussyNormalWet1.3.choice2
hypno_alley_mod_pussyNormalWet1.5
hypno_alley_mod_pussyNormalWet1.6
hypno_alley_mod_pussyNormalWet1.7
hypno_alley_mod_pussyNormalWet2.0
hypno_alley_mod_pussyNormalWet2.1
hypno_alley_mod_pussyNormalWet2.2
hypno_alley_mod_pussyNormalWet2.3.choice0
hypno_alley_mod_pussyNormalWet2.11
hypno_alley_mod_pussyNormalWet2.3.choice1
hypno_alley_mod_pussyNormalWet2.9
hypno_alley_mod_pussyNormalWet2.3.choice2
hypno_alley_mod_pussyNormalWet2.5
hypno_alley_mod_pussyNormalWet2.6
hypno_alley_mod_pussyNormalWet2.7
hypno_alley_mod_pussyNormalWet3.0
hypno_alley_mod_pussyNormalWet3.1
hypno_alley_mod_pussyNormalWet3.2
hypno_alley_mod_pussyNormalWet3.3.choice0
hypno_alley_mod_pussyNormalWet3.11
hypno_alley_mod_pussyNormalWet3.3.choice1
hypno_alley_mod_pussyNormalWet3.9
hypno_alley_mod_pussyNormalWet3.3.choice2
hypno_alley_mod_pussyNormalWet3.5
hypno_alley_mod_pussyNormalWet3.6
hypno_alley_mod_pussyNormalWet3.7
hypno_alley_mod_kneeling.4.choice0
hypno_alley_mod_kneeling.4.choice1
hypno_alley_mod_kneeling.29.choice0
hypno_alley_mod_kneeling.29.choice1
hypno_alley_mod_kneeling.0
hypno_alley_mod_kneeling.1
hypno_alley_mod_kneeling.2
hypno_alley_mod_kneeling.10
hypno_alley_mod_kneeling.11
hypno_alley_mod_kneeling.12
hypno_alley_mod_kneeling.8
hypno_alley_mod_kneeling.9
hypno_alley_mod_kneeling.13
hypno_alley_mod_kneeling.14
hypno_alley_mod_kneeling.15
hypno_alley_mod_kneeling.16
hypno_alley_mod_kneeling.18
hypno_alley_mod_kneeling.6
hypno_alley_mod_kneeling.19
hypno_alley_mod_kneeling.20
hypno_alley_mod_kneeling.21
hypno_alley_mod_kneeling.23
hypno_alley_mod_kneeling.24
hypno_alley_mod_kneeling.25
hypno_alley_mod_kneeling.27
hypno_alley_mod_kneeling.28
hypno_alley_mod_kneeling.30
hypno_alley_mod_kneeling.31
hypno_alley_mod_kneeling.32
hypno_alley_mod_kneeling.33
hypno_alley_mod_kneeling.34
hypno_alley_mod_kneeling.36
hypno_alley_mod_kneeling.37
hypno_alley_mod_kneeling.38
hypno_alley_mod_kneeling.39
hypno_alley_mod_kneeling.40
hypno_alley_mod_kneeling.41
hypno_alley_mod_kneeling.42
hypno_alley_mod_kneeling.43
hypno_alley_mod_kneeling.44
hypno_alley_mod_kneeling.3
hypno_alley_mod_kneeling.5
hypno_alley_mod_kneelingBJ.4.choice0
hypno_alley_mod_kneelingBJ.4.choice1
hypno_alley_mod_kneelingBJ.29.choice0
hypno_alley_mod_kneelingBJ.29.choice1
hypno_alley_mod_kneelingBJ.0
hypno_alley_mod_kneelingBJ.1
hypno_alley_mod_kneelingBJ.2
hypno_alley_mod_kneelingBJ.3
hypno_alley_mod_kneelingBJ.10
hypno_alley_mod_kneelingBJ.11
hypno_alley_mod_kneelingBJ.12
hypno_alley_mod_kneelingBJ.8
hypno_alley_mod_kneelingBJ.9
hypno_alley_mod_kneelingBJ.13
hypno_alley_mod_kneelingBJ.14
hypno_alley_mod_kneelingBJ.15
hypno_alley_mod_kneelingBJ.16
hypno_alley_mod_kneelingBJ.17
hypno_alley_mod_kneelingBJ.18
hypno_alley_mod_kneelingBJ.6
hypno_alley_mod_kneelingBJ.19
hypno_alley_mod_kneelingBJ.20
hypno_alley_mod_kneelingBJ.21
hypno_alley_mod_kneelingBJ.23
hypno_alley_mod_kneelingBJ.24
hypno_alley_mod_kneelingBJ.25
hypno_alley_mod_kneelingBJ.27
hypno_alley_mod_kneelingBJ.28
hypno_alley_mod_kneelingBJ.30
hypno_alley_mod_kneelingBJ.31
hypno_alley_mod_kneelingBJ.32
hypno_alley_mod_kneelingBJ.33
hypno_alley_mod_kneelingBJ.34
hypno_alley_mod_kneelingBJ.36
hypno_alley_mod_kneelingBJ.37
hypno_alley_mod_kneelingBJ.38
hypno_alley_mod_kneelingBJ.39
hypno_alley_mod_kneelingBJ.40
hypno_alley_mod_kneelingBJ.41
hypno_alley_mod_kneelingBJ.42
hypno_alley_mod_kneelingBJ.43
hypno_alley_mod_kneelingBJ.44
hypno_alley_mod_kneelingBJ.5
hypno_alley_mod_bent.4.choice0
hypno_alley_mod_bent.4.choice1
hypno_alley_mod_bent.4.choice2
hypno_alley_mod_bent.12.choice0
hypno_alley_mod_bent.12.choice1
hypno_alley_mod_bent.12.choice2
hypno_alley_mod_bent.0
hypno_alley_mod_bent.1
hypno_alley_mod_bent.2
hypno_alley_mod_bent.3
hypno_alley_mod_bent.6
hypno_alley_mod_bent.7
hypno_alley_mod_bent.13
hypno_alley_mod_bent.14
hypno_alley_mod_bent.15
hypno_alley_mod_bent.16
hypno_alley_mod_bent.17
hypno_alley_mod_bent.18
hypno_alley_mod_bent.19
hypno_alley_mod_bent.20
hypno_alley_mod_bent.23
hypno_alley_mod_bent.24
hypno_alley_mod_bent.25
hypno_alley_mod_bent.26
hypno_alley_mod_bent.5
hypno_alley_mod_bent.10
hypno_alley_mod_bent.8
hypno_alley_mod_bent_squeeze.79
hypno_alley_mod_bent_squeeze.10
hypno_alley_mod_bent_squeeze.11
hypno_alley_mod_bent_squeeze.7
hypno_alley_mod_bent_squeeze.8
hypno_alley_mod_bent_squeeze.9
hypno_alley_mod_bent_squeeze.12.choice0
hypno_alley_mod_bent_squeeze.12.choice1
hypno_alley_mod_bent_squeeze.12.choice2
hypno_alley_mod_bent_squeeze.0
hypno_alley_mod_bent_squeeze.26
hypno_alley_mod_bent_squeeze.13
hypno_alley_mod_bent_squeeze.14
hypno_alley_mod_bent_squeeze.15
hypno_alley_mod_bent_squeeze.16
hypno_alley_mod_bent_squeeze.17
hypno_alley_mod_bent_squeeze.18
hypno_alley_mod_bent_squeeze.19
hypno_alley_mod_bent_squeeze.20
hypno_alley_mod_bent_squeeze.22
hypno_alley_mod_bent_squeeze.23
hypno_alley_mod_bent_squeeze.24
hypno_alley_mod_bent_squeeze.25
hypno_alley_mod_bent_s.40.choice0
hypno_alley_mod_bent_s.40.choice1
hypno_alley_mod_bent_s.0
hypno_alley_mod_bent_s.23
hypno_alley_mod_bent_s.24
hypno_alley_mod_bent_s.25
hypno_alley_mod_bent_s.27
hypno_alley_mod_bent_s.29
hypno_alley_mod_bent_s.31
hypno_alley_mod_bent_s.32
hypno_alley_mod_bent_s.33
hypno_alley_mod_bent_s.35
hypno_alley_mod_bent_s.36
hypno_alley_mod_bent_s.37
hypno_alley_mod_bent_s.41
hypno_alley_mod_bent_s.42
hypno_alley_mod_bent_s.43
hypno_alley_mod_bent_s.45
hypno_alley_mod_bent_s.46
hypno_alley_mod_bent_s.52
hypno_alley_mod_bent_s.53
hypno_alley_mod_bent_s.55
hypno_alley_mod_bent_s.56
hypno_alley_mod_bent_s.57
hypno_alley_mod_bent_s.1
hypno_alley_mod_bent_s.2
hypno_alley_mod_bent_s.3
hypno_alley_mod_bent_as.0
hypno_alley_mod_bent_as.23
hypno_alley_mod_bent_as.24
hypno_alley_mod_bent_as.25
hypno_alley_mod_bent_as.55
hypno_alley_mod_bent_as.56
hypno_alley_mod_bent_as.57
hypno_alley_mod_bent_as.59
hypno_alley_mod_bent_as.60
hypno_alley_mod_bent_as.61
hypno_alley_mod_bent_as.62
hypno_alley_mod_bent_as.63
hypno_alley_mod_bent_as.64
hypno_alley_mod_bent_as.65
hypno_alley_mod_bent_as.67
hypno_alley_mod_bent_as.68
hypno_alley_mod_bent_as.69
hypno_alley_mod_bent_as.21
hypno_alley_mod_bent_as.71
hypno_alley_mod_bent_as.73
hypno_alley_mod_bent_as.74
hypno_alley_mod_bent_as.75
hypno_alley_mod_bent_as.76
hypno_alley_mod_bent_as.77
hypno_alley_mod_bent_as.78
hypno_alley_mod_bent_as.1
""".strip().splitlines()

KNOWN_TEXT_KEYS: tuple[str, ...] = tuple(_KNOWN_KEY_CATALOG)


class _BrowseKnownKeysDialog(QDialog):
    """Searchable picker over the known `[Hypnosis Text]` key catalog."""

    def __init__(self, parent, existing_keys: set[str]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Browse Known Keys")
        self.resize(420, 480)
        self.selected_key: str | None = None

        layout = QVBoxLayout(self)
        self._filter = QLineEdit()
        self._filter.setPlaceholderText("Filter by key name…")
        self._filter.setClearButtonEnabled(True)
        layout.addWidget(self._filter)

        self._list = QListWidget()
        for key in KNOWN_TEXT_KEYS:
            suffix = " (already added)" if key in existing_keys else ""
            self._list.addItem(f"{key}{suffix}")
        layout.addWidget(self._list, 1)

        self._filter.textChanged.connect(self._apply_filter)
        self._list.itemDoubleClicked.connect(self.accept)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _apply_filter(self, text: str) -> None:
        text = text.strip().lower()
        for i in range(self._list.count()):
            item = self._list.item(i)
            item.setHidden(bool(text) and text not in item.text().lower())

    def accept(self) -> None:
        row = self._list.currentRow()
        if row >= 0:
            self.selected_key = KNOWN_TEXT_KEYS[row]
        super().accept()


class OverwriteTextsWidget(QWidget):
    """Two-panel editor: key list left, value text + speaker tag right."""

    def __init__(self, pack_manager: "PackManager") -> None:
        super().__init__()
        self._pm = pack_manager
        self._entries: list[tuple[str, str]] = []
        self._loading = False
        self._build_ui()

    def _entry_index(self, key: str) -> int:
        return next((i for i, (k, _) in enumerate(self._entries) if k == key), -1)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(4)

        header = QLabel("Overwrite Texts")
        header.setObjectName("sectionLabel")
        root.addWidget(header)

        note = QLabel("Special Category is configured on the Pack Info tab.")
        note.setWordWrap(True)
        root.addWidget(note)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(4)
        self._btn_add = QPushButton("Add…")
        self._btn_add.setFixedWidth(70)
        self._btn_add.clicked.connect(self._on_add)
        self._btn_browse = QPushButton("Browse Known Keys…")
        self._btn_browse.setFixedWidth(140)
        self._btn_browse.setToolTip(
            "Pick from every known [Hypnosis Text] key, ported from the V3.0 prototype's catalog.")
        self._btn_browse.clicked.connect(self._on_browse_known)
        self._btn_remove = QPushButton("Remove")
        self._btn_remove.setFixedWidth(70)
        self._btn_remove.clicked.connect(self._on_remove)
        self._lbl_count = QLabel("0 entries")
        toolbar.addWidget(self._btn_add)
        toolbar.addWidget(self._btn_browse)
        toolbar.addWidget(self._btn_remove)
        toolbar.addStretch()
        toolbar.addWidget(self._lbl_count)
        root.addLayout(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(splitter, 1)

        self._key_list = QListWidget()
        self._key_list.setMinimumWidth(180)
        self._key_list.setMaximumWidth(380)
        self._key_list.currentRowChanged.connect(self._on_key_selected)
        splitter.addWidget(self._key_list)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(4, 0, 0, 0)

        speaker_row = QHBoxLayout()
        speaker_row.setContentsMargins(0, 0, 0, 0)
        speaker_row.addWidget(QLabel("Speaker:"))
        self._tag_edit = QLineEdit()
        self._tag_edit.setPlaceholderText("(empty for narration)")
        self._tag_edit.setEnabled(False)
        self._tag_edit.textChanged.connect(self._on_tag_changed)
        speaker_row.addWidget(self._tag_edit, 1)
        right_layout.addLayout(speaker_row)

        self._value_edit = QPlainTextEdit()
        self._value_edit.setPlaceholderText("Select a key to edit its text…")
        self._value_edit.setEnabled(False)
        self._value_edit.textChanged.connect(self._on_value_changed)
        right_layout.addWidget(self._value_edit)
        splitter.addWidget(right)

    def _on_add(self) -> None:
        key, ok = QInputDialog.getText(self, "Add Entry", "Key (e.g. hypno_start_mod.0):")
        if not ok or not key.strip():
            return
        self._add_key(key.strip())

    def _on_browse_known(self) -> None:
        existing = {k for k, _ in self._entries if not k.endswith(".tag")}
        dlg = _BrowseKnownKeysDialog(self, existing)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_key:
            self._add_key(dlg.selected_key)

    def _add_key(self, key: str) -> None:
        if self._entry_index(key) >= 0:
            idx = self._key_list.findItems(key, Qt.MatchFlag.MatchExactly)
            if idx:
                self._key_list.setCurrentItem(idx[0])
            return
        self._entries.append((key, ""))
        if not key.endswith(".tag"):
            default_tag = _DEFAULT_SPEAKER_TAGS.get(key)
            if default_tag and self._entry_index(f"{key}.tag") < 0:
                self._entries.append((f"{key}.tag", default_tag))
            self._key_list.addItem(key)
            self._key_list.setCurrentRow(self._key_list.count() - 1)
        self._lbl_count.setText(f"{len(self._entries)} entries")
        self._save()

    def _on_remove(self) -> None:
        row = self._key_list.currentRow()
        if row < 0:
            return
        key = self._key_list.item(row).text()
        for lookup in (key, f"{key}.tag"):
            idx = self._entry_index(lookup)
            if idx >= 0:
                self._entries.pop(idx)
        self._key_list.takeItem(row)
        self._lbl_count.setText(f"{len(self._entries)} entries")
        self._value_edit.clear()
        self._tag_edit.clear()
        self._save()

    def _on_key_selected(self, row: int) -> None:
        self._loading = True
        if row >= 0 and row < self._key_list.count():
            key = self._key_list.item(row).text()
            idx = self._entry_index(key)
            self._value_edit.setPlainText(self._entries[idx][1] if idx >= 0 else "")
            self._value_edit.setEnabled(True)
            tag_idx = self._entry_index(f"{key}.tag")
            self._tag_edit.setText(self._entries[tag_idx][1] if tag_idx >= 0 else "")
            self._tag_edit.setEnabled(True)
        else:
            self._value_edit.clear()
            self._value_edit.setEnabled(False)
            self._tag_edit.clear()
            self._tag_edit.setEnabled(False)
        self._loading = False

    def _on_value_changed(self) -> None:
        if self._loading:
            return
        row = self._key_list.currentRow()
        if row < 0:
            return
        key = self._key_list.item(row).text()
        idx = self._entry_index(key)
        if idx >= 0:
            self._entries[idx] = (key, self._value_edit.toPlainText())
            self._save()

    def _on_tag_changed(self, text: str) -> None:
        if self._loading:
            return
        row = self._key_list.currentRow()
        if row < 0:
            return
        key = self._key_list.item(row).text()
        tag_key = f"{key}.tag"
        idx = self._entry_index(tag_key)
        text = text.strip()
        if text:
            if idx >= 0:
                self._entries[idx] = (tag_key, text)
            else:
                self._entries.append((tag_key, text))
        elif idx >= 0:
            self._entries.pop(idx)
        self._lbl_count.setText(f"{len(self._entries)} entries")
        self._save()

    def _save(self) -> None:
        lines = [f"{k}={v}\n" for k, v in self._entries if k]
        pt: list = self._pm.data.setdefault("passthrough_sections", [])
        for i, (h, _) in enumerate(pt):
            if h.lower() == _SECTION_KEY:
                if lines:
                    pt[i] = (h, lines)
                else:
                    del pt[i]
                _dlog("OverwriteTextsWidget._save", f"{len(lines)} entries")
                return
        if lines:
            pt.append((_SECTION_HEADER, lines))

    def refresh(self) -> None:
        self._loading = True
        self._entries.clear()
        self._key_list.clear()
        self._value_edit.clear()
        self._value_edit.setEnabled(False)
        self._tag_edit.clear()
        self._tag_edit.setEnabled(False)

        pt = self._pm.data.get("passthrough_sections", [])
        for h, content_lines in pt:
            if h.lower() == _SECTION_KEY:
                for line in content_lines:
                    s = line.strip()
                    if not s or s.startswith((";", "#")):
                        continue
                    if "=" in s:
                        k, _, v = s.partition("=")
                        k = k.strip()
                        self._entries.append((k, v.strip()))
                        if not k.endswith(".tag"):
                            self._key_list.addItem(k)
                break

        self._lbl_count.setText(f"{len(self._entries)} entries")
        self._loading = False
