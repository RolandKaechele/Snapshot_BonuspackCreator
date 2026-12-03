"""Event Widget — city-event backgrounds, overlays, and dialog editors."""

import json
import os
from typing import TYPE_CHECKING

from PyQt6.QtWidgets import (  # type: ignore
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QListWidget, QListWidgetItem, QFileDialog, QFormLayout,
    QComboBox, QTabWidget, QSplitter, QPlainTextEdit, QLineEdit, QDialog,
    QScrollArea, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QStyledItemDelegate, QStackedWidget,
    QSpinBox, QGroupBox, QCheckBox, QFrame, QInputDialog, QMenu,
)
from PyQt6.QtGui import QPalette, QIcon, QPixmap, QPainter, QFont  # type: ignore
from PyQt6.QtCore import Qt, pyqtSignal  # type: ignore

from app_debug import dlog as _dlog
from modules.event_creator import (
    EventBuilderDialog, build_event_dialog_data, suggest_photo_name,
)
from modules.dialog_graph import DialogGraphWidget, DialogGraphWindow
from modules.dialog_player import DialogPlayerWindow
from modules.image_utils import (
    ASSET_FILTER, SOUND_FILTER, load_pixmap, resolve_asset, resolve_audio_asset,
    list_game_assets, resolve_game_asset,
)
from modules.tooltips import set_tip, tip
from modules.video_widget import VideoPreviewWidget, AudioPreviewWidget, is_video_file
from modules.ai_image_gen import open_ai_generate_dialog, open_ai_video_gen_dialog
from modules import city_events_templates
from ui.dialogs import show_error, show_info, show_warning
from ui.image_viewer import attach_viewer

if TYPE_CHECKING:
    from modules.pack_manager import PackManager

_KNOWN_TAGS = [
    "", "SKIP", "You", "Aya", "Boy", "Girl", "Guy",
    "Old Man", "Punk Guy", "Store Owner",
    "Schoolgirl", "Teacher", "Trio",
]
_KNOWN_CMDS = [
    "",
    "showImage", "noImage",
    "mod_showImage", "hideUI", "showUI",
    "showEventPhoto", "noPhoto",
    "noOverlayImage", "mod_overlayImage1", "mod_overlayImage2", "mod_overlayImage3",
    "endEvent",
    "playSound", "playSoundDelayed", "stopLoopedSound", "pulseBackground",
    "alleyAmbience",
    "mascotMoan1", "mascotMoan2", "suckLoop",
    "mod_addEventSellablePhoto",
    "payCash",
]


# Commands whose Argument is an image/video asset name
_IMAGE_CMDS = {
    "showImage", "mod_showImage", "showEventPhoto",
    "mod_overlayImage1", "mod_overlayImage2", "mod_overlayImage3",
    "mod_addEventSellablePhoto",
}

# Split of _IMAGE_CMDS by which slot they populate at runtime (see dialog_player._show_node)
_BG_IMAGE_CMDS = {"showImage", "mod_showImage", "showEventPhoto", "mod_addEventSellablePhoto"}
# mod_overlayImage1/2 are independent layers shown together (Lewd Shores beach events,
# e.g. bottom+top overlays); mod_overlayImage3 is the single legacy Snapshot overlay slot.
_OV_IMAGE_CMDS = {"mod_overlayImage1", "mod_overlayImage2", "mod_overlayImage3"}

# Extensions checked when locating an image/video asset referenced by an imported scene
_ASSET_EXTS = (".png", ".jpg", ".jpeg", ".dat", ".jpa", ".pna", ".bytes", ".byte")

# Commands whose Argument is a sound asset name
_SOUND_CMDS = {"playSound", "playSoundDelayed", "stopLoopedSound"}

_ICON_CACHE: dict = {}


def _emoji_icon(char: str) -> QIcon:
    """Render a unicode glyph onto a small pixmap for use as a combo-box icon."""
    icon = _ICON_CACHE.get(char)
    if icon is not None:
        return icon
    px = QPixmap(16, 16)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    p.setFont(QFont("Segoe UI Emoji", 9))
    p.drawText(px.rect(), Qt.AlignmentFlag.AlignCenter, char)
    p.end()
    icon = QIcon(px)
    _ICON_CACHE[char] = icon
    return icon


def _paint_as_combo(delegate, painter, option, index):
    """Paint cell using QSS-styled colours, then overlay a ▾ arrow at the right edge."""
    QStyledItemDelegate.paint(delegate, painter, option, index)
    painter.save()
    painter.setPen(option.palette.color(QPalette.ColorRole.Text))
    r = option.rect
    painter.drawText(r.right() - 18, r.top(), 18, r.height(),
                     Qt.AlignmentFlag.AlignCenter, "\u25be")
    painter.restore()


class _NodeComboDelegate(QStyledItemDelegate):
    """Combo-box editor for nd_ index cells in the player-choice table."""

    def __init__(self, node_getter, parent=None):
        super().__init__(parent)
        self._get_nodes = node_getter

    def createEditor(self, parent, option, index):
        c = QComboBox(parent)
        c.addItem("-1  (none)", -1)
        for i, node in enumerate(self._get_nodes()):
            c.addItem(_node_label(i, node), i)
        return c

    def setEditorData(self, editor, index):
        try:
            val = int(index.data() or -1)
        except ValueError:
            val = -1
        i = editor.findData(val)
        editor.setCurrentIndex(max(i, 0))

    def setModelData(self, editor, model, index):
        model.setData(index, str(editor.currentData()))

    def displayText(self, value, locale):
        try:
            n = int(value)
        except (ValueError, TypeError):
            return str(value)
        if n < 0:
            return "(none)"
        nodes = self._get_nodes()
        if 0 <= n < len(nodes):
            node = nodes[n]
            tag  = node.get("tag", "")
            text = (node.get("text") or "")[:30]
            return f"#{n}  {('[' + tag + ']') if tag else ''}  {text}"
        return f"#{n}"

    def paint(self, painter, option, index):
        _paint_as_combo(self, painter, option, index)


class _ArgDelegate(QStyledItemDelegate):
    """Dropdown editor for the Argument column; options depend on the Command cell."""

    def __init__(self, parent, get_options):
        super().__init__(parent)
        self._get_options = get_options

    def createEditor(self, parent, option, index):
        cmd = index.sibling(index.row(), 0).data() or ""
        c = QComboBox(parent)
        c.setEditable(True)
        for icon, text in self._get_options(cmd):
            if icon is not None:
                c.addItem(icon, text)
            else:
                c.addItem(text)
        return c

    def setEditorData(self, editor, index):
        editor.setCurrentText(index.data() or "")

    def setModelData(self, editor, model, index):
        model.setData(index, editor.currentText())

    def paint(self, painter, option, index):
        _paint_as_combo(self, painter, option, index)


class _CmdDelegate(QStyledItemDelegate):
    """Dropdown editor for the Command column of the variables table."""

    def createEditor(self, parent, option, index):
        c = QComboBox(parent)
        c.setEditable(True)
        c.addItems(_KNOWN_CMDS)
        return c

    def setEditorData(self, editor, index):
        editor.setCurrentText(index.data() or "")

    def setModelData(self, editor, model, index):
        model.setData(index, editor.currentText())

    def paint(self, painter, option, index):
        _paint_as_combo(self, painter, option, index)


def _extract_pd_choices(data: dict) -> list:
    """Extract player-dialog choice containers from pd_* keys (full roundtrip)."""
    choices = []
    i = 0
    while f"pd_ID_{i}" in data:
        n_coms = data.get(f"pd_comSize_{i}", 0)
        coms = [
            {
                "text":   data.get(f"pd_{i}_com_{j}text", ""),
                "oAns":   data.get(f"pd_{i}_com_{j}oAns", -1),
                "oAct":   data.get(f"pd_{i}_com_{j}oAct", -1),
                "iSet":   data.get(f"pd_{i}_com_{j}iSet", i),
                "extraD": data.get(f"pd_{i}_com_{j}extraD", ""),
            }
            for j in range(n_coms)
        ]
        choices.append({
            "pd_id":  data.get(f"pd_ID_{i}", i),
            "pTag":   data.get(f"pd_pTag_{i}", ""),
            "rect":   data.get(f"pd_rect_{i}", [0, 0]),
            "expand": data.get(f"pd_expand_{i}", True),
            "vars":   data.get(f"pd_vars{i}", 0),
            "coms":   coms,
        })
        i += 1
    return choices


def _extract_nodes(data: dict) -> list:
    """Parse flat nd_* keys from a dialog JSON dict into a list of node dicts."""
    nodes = []
    i = 0
    while f"nd_ID_{i}" in data:
        n_vars = data.get(f"nd_vars{i}", 0)
        variables = [
            {"key": data.get(f"nd_varKey_{i}_{k}", ""), "val": data.get(f"nd_var_{i}_{k}", "")}
            for k in range(n_vars)
        ]
        nodes.append({
            "nd_id":     data.get(f"nd_ID_{i}", i),
            "tag":       data.get(f"nd_tag_{i}", ""),
            "text":      data.get(f"nd_text_{i}", ""),
            "extraData": data.get(f"nd_extraData_{i}", ""),
            "oNPC":      data.get(f"nd_oNPC_{i}", -1),
            "oSet":      data.get(f"nd_oSet_{i}", -1),
            "oAct":      data.get(f"nd_oAct_{i}", -1),
            "expand":    data.get(f"nd_expand_{i}", True),
            "rect":      data.get(f"nd_rect_{i}", [0, 0]),
            "vars":      variables,
        })
        i += 1
    return nodes


def _write_nodes(data: dict, nodes: list) -> None:
    """Replace all nd_* keys in *data* with a freshly serialised node list."""
    for k in [k for k in list(data.keys()) if k.startswith("nd_")]:
        del data[k]
    for i, node in enumerate(nodes):
        data[f"nd_ID_{i}"]        = node.get("nd_id", i)
        data[f"nd_tag_{i}"]       = node.get("tag", "")
        data[f"nd_text_{i}"]      = node.get("text", "")
        data[f"nd_extraData_{i}"] = node.get("extraData", "")
        data[f"nd_oNPC_{i}"]      = node.get("oNPC", -1)
        data[f"nd_oSet_{i}"]      = node.get("oSet", -1)
        data[f"nd_oAct_{i}"]      = node.get("oAct", -1)
        data[f"nd_expand_{i}"]    = node.get("expand", True)
        data[f"nd_rect_{i}"]      = node.get("rect", [0, 0])
        vs = node.get("vars", [])
        data[f"nd_vars{i}"] = len(vs)
        for k, v in enumerate(vs):
            data[f"nd_varKey_{i}_{k}"] = v.get("key", "")
            data[f"nd_var_{i}_{k}"]    = v.get("val", "")


def _write_pd_choices(data: dict, choices: list) -> None:
    """Replace all pd_* keys in *data* with the serialised choice containers."""
    for k in [k for k in list(data.keys()) if k.startswith("pd_")]:
        del data[k]
    for i, c in enumerate(choices):
        data[f"pd_ID_{i}"]      = c.get("pd_id", i)
        data[f"pd_pTag_{i}"]    = c.get("pTag", "")
        data[f"pd_rect_{i}"]    = c.get("rect", [0, 0])
        data[f"pd_expand_{i}"]  = c.get("expand", True)
        data[f"pd_vars{i}"]     = 0
        coms = c.get("coms", [])
        data[f"pd_comSize_{i}"] = len(coms)
        for j, com in enumerate(coms):
            data[f"pd_{i}_com_{j}iSet"]   = com.get("iSet", i)
            data[f"pd_{i}_com_{j}oAns"]   = com.get("oAns", -1)
            data[f"pd_{i}_com_{j}oAct"]   = com.get("oAct", -1)
            data[f"pd_{i}_com_{j}text"]   = com.get("text", "")
            data[f"pd_{i}_com_{j}extraD"] = com.get("extraD", "")


def _extract_dlg_meta(data: dict) -> dict:
    """Read top-level dialog metadata fields."""
    return {
        "dID":            data.get("dID", 0),
        "startPoint":     data.get("startPoint", 0),
        "loadTag":        data.get("loadTag", ""),
        "previewPanning": data.get("previewPanning", False),
        "showSettings":   data.get("showSettings", True),
    }


def _write_dlg_meta(data: dict, meta: dict) -> None:
    """Write top-level dialog metadata back without touching nd_* or pd_* keys."""
    for k in ("dID", "startPoint", "loadTag", "previewPanning", "showSettings"):
        if k in meta:
            data[k] = meta[k]


def _remap_refs(nodes: list, remap: dict) -> None:
    """Apply an old→new index mapping to all oNPC/oSet/oAct flow references."""
    for node in nodes:
        for field in ("oNPC", "oSet", "oAct"):
            ref = node.get(field, -1)
            if ref in remap:
                node[field] = remap[ref]


def _find_asset_near(stem: str, json_path: str) -> str:
    """Look for an image/video file named *stem* beside an imported scene JSON file."""
    if not stem or not json_path:
        return ""
    base_dir = os.path.dirname(json_path)
    for d in (base_dir, os.path.join(base_dir, "Data"), os.path.dirname(base_dir)):
        for ext in _ASSET_EXTS:
            p = os.path.join(d, stem + ext)
            if os.path.isfile(p):
                return p
    return ""


def _collect_scene_image_refs(content: str) -> tuple[set, set]:
    """Return (background_stems, overlay_stems) referenced by a dialog scene's node commands."""
    bg_stems: set = set()
    ov_stems: set = set()
    try:
        data = json.loads(content) if content.strip() else {}
    except json.JSONDecodeError:
        return bg_stems, ov_stems
    for node in _extract_nodes(data):
        for v in node.get("vars", []):
            key, val = v.get("key", ""), v.get("val", "")
            if not val:
                continue
            if key in _BG_IMAGE_CMDS:
                bg_stems.add(val)
            elif key in _OV_IMAGE_CMDS:
                ov_stems.add(val)
    return bg_stems, ov_stems


def _node_label(idx: int, node: dict) -> str:
    tag  = node.get("tag", "")
    text = node.get("text", "")
    preview = text[:48].replace("\n", " ") + ("…" if len(text) > 48 else "")
    label = f"#{idx}"
    if tag:
        label += f" [{tag}]"
    if preview:
        label += f"  {preview}"
    return label


def _cmd_arg_broken(key: str, val: str, folder: str, game: str,
                    sound_names: frozenset = frozenset()) -> bool:
    """Return True when an overlay/sound command's Argument resolves to neither a
    pack asset nor a builtin game asset (mirrors warnings_tab._collect_broken_scene_assets).

    *sound_names* are pack-level custom sound names (see EventWidget._pack_sound_names)
    which always count as resolved, even before they are exported to a Data/ folder.
    """
    if not val:
        return False
    if key in _OV_IMAGE_CMDS:
        in_pack = os.path.isfile(resolve_asset(val, folder)) if folder else False
        in_game = bool(resolve_game_asset(val, "Texture2D", game))
        return not in_pack and not in_game
    if key in _SOUND_CMDS:
        if val in sound_names:
            return False
        in_pack = bool(resolve_audio_asset(val, folder)) if folder else False
        in_game = bool(resolve_game_asset(val, "AudioClip", game))
        return not in_pack and not in_game
    return False


def _node_has_broken_ref(node: dict, folder: str, game: str,
                        sound_names: frozenset = frozenset()) -> bool:
    """Return True when any command in *node* has a broken/missing asset reference."""
    return any(_cmd_arg_broken(v.get("key", ""), v.get("val", ""), folder, game, sound_names)
               for v in node.get("vars", []))


def validate_events(events: list) -> list:
    """Return [(severity, scene_name, node_idx_or_None, message), ...] for all dialog scenes."""
    import json as _json
    issues = []
    for ev in events:
        if ev.get("type") != "dialog":
            continue
        name = ev.get("name", "?")
        content = ev.get("content", "")
        if not content or not content.strip():
            continue
        try:
            data = _json.loads(content)
        except (_json.JSONDecodeError, ValueError):
            issues.append(("error", name, None, "Invalid JSON content"))
            continue
        nodes = _extract_nodes(data)
        count = len(nodes)
        if count == 0:
            continue
        # Last node must trigger endEvent
        if not any(v.get("key") == "endEvent" for v in nodes[-1].get("vars", [])):
            issues.append(("warning", name, count - 1,
                           "Last node has no endEvent command — the event will not close"))
        for i, node in enumerate(nodes):
            # Flow refs must be -1 or within [0, count-1]
            for field in ("oNPC", "oSet", "oAct"):
                ref = node.get(field, -1)
                if ref != -1 and not (0 <= ref < count):
                    issues.append(("error", name, i,
                                   f"{field}={ref} is out of range (valid: 0–{count - 1})"))

    return issues

class EventWidget(QWidget):
    """Manages city-event backgrounds, overlays, and dialog trees."""

    photos_changed = pyqtSignal()

    def __init__(self, pack_manager: "PackManager") -> None:
        super().__init__()
        self._pm = pack_manager
        self._loading = False
        self._current_nodes: list = []
        self._current_pd_choices: list = []
        self._current_dlg_meta: dict = {}
        self._current_dlg_row: int = -1
        self._ai_buttons: list = []
        self._ai_video_buttons: list = []
        self._build_ui()

    def update_ai_availability(self) -> None:
        """Hide AI Generate buttons when no diffusion/video plugin is available."""
        from modules.ai_image_gen import has_any_backend, has_any_video_backend
        visible = has_any_backend()
        for btn in self._ai_buttons:
            btn.setVisible(visible)
        video_visible = has_any_video_backend()
        for btn in self._ai_video_buttons:
            btn.setVisible(video_visible)

    # ── Layout ────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        top_row = QHBoxLayout()
        lbl_type = QLabel("Event Type:")
        set_tip(lbl_type, "event_type")
        self._cmb_event_type = QComboBox()
        self._cmb_event_type.addItems(["normal", "explosion"])
        set_tip(self._cmb_event_type, "event_type")
        self._cmb_event_type.currentIndexChanged.connect(self._save_event_type)
        top_row.addWidget(lbl_type)
        top_row.addWidget(self._cmb_event_type)
        self._btn_build_event = QPushButton("Build Event…")
        self._btn_build_event.setToolTip(
            "Create a branched city-event scene, optionally with an event-photo reward.")
        self._btn_build_event.clicked.connect(self._on_build_event)
        top_row.addWidget(self._btn_build_event)
        top_row.addStretch()
        root.addLayout(top_row)

        self._tabs = QTabWidget()
        self._tabs.addTab(self._build_image_tab("background"), "Backgrounds")
        self._tabs.addTab(self._build_image_tab("overlay"), "Overlays")
        self._snd_tab_index = self._tabs.count()
        self._tabs.addTab(self._build_sound_tab(), "Sounds")
        self._tabs.addTab(self._build_dlg_tab(), "Dialogs")
        root.addWidget(self._tabs)

    def _build_image_tab(self, ev_type: str) -> QWidget:
        """Shared layout for backgrounds/overlays: toolbar + list + preview."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(4)
        btn_add = QPushButton("Add…")
        btn_add.setFixedWidth(70)
        btn_rem = QPushButton("Remove")
        btn_rem.setFixedWidth(70)
        btn_up = QPushButton("▲")
        btn_up.setFixedWidth(32)
        btn_dn = QPushButton("▼")
        btn_dn.setFixedWidth(32)
        toolbar.addWidget(btn_add)
        toolbar.addWidget(btn_rem)
        toolbar.addSpacing(8)
        toolbar.addWidget(btn_up)
        toolbar.addWidget(btn_dn)
        if ev_type != "background":
            btn_ai = QPushButton("AI Generate…")
            btn_ai.setFixedWidth(100)
            toolbar.addSpacing(8)
            toolbar.addWidget(btn_ai)
            self._ai_buttons.append(btn_ai)
            btn_ai_video = QPushButton("AI Generate Video…")
            btn_ai_video.setFixedWidth(130)
            toolbar.addWidget(btn_ai_video)
            self._ai_video_buttons.append(btn_ai_video)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter, 1)

        ev_list = QListWidget()
        ev_list.setMinimumWidth(160)
        ev_list.setMaximumWidth(320)
        splitter.addWidget(ev_list)

        # Stacked widget: index 0 = image label, index 1 = video info panel
        preview_stack = QStackedWidget()
        preview_stack.setStyleSheet("background:#1a1a1a;")

        preview = QLabel()
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview.setText("No preview")
        preview_stack.addWidget(preview)   # index 0

        video_preview = VideoPreviewWidget()
        preview_stack.addWidget(video_preview)  # index 1

        splitter.addWidget(preview_stack)
        splitter.setSizes([220, 300])

        cur_path: list = [""]

        attach_viewer(preview, lambda: cur_path[0])

        def _load_preview(path: str) -> None:
            cur_path[0] = path
            if path and is_video_file(path):
                video_preview.set_path(path)
                preview_stack.setCurrentIndex(1)
                return
            preview_stack.setCurrentIndex(0)
            if not path:
                preview.clear()
                preview.setText("No preview")
                return
            px = load_pixmap(path)
            if px.isNull():
                preview.clear()
                preview.setText(
                    f"Cannot preview:\n{os.path.basename(path)}"
                    if os.path.exists(path) else "No preview"
                )
                return
            w = max(preview.width(), 240)
            h = max(preview.height(), 240)
            preview.setText("")
            preview.setPixmap(px.scaled(
                w, h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))

        _orig_resize = preview.resizeEvent

        def _on_resize(ev):
            _orig_resize(ev)
            if cur_path[0] and preview_stack.currentIndex() == 0:
                _load_preview(cur_path[0])

        preview.resizeEvent = _on_resize

        def _on_select(row: int) -> None:
            if row < 0 or row >= ev_list.count():
                preview.clear()
                preview.setText("No preview")
                preview_stack.setCurrentIndex(0)
                return
            _load_preview(ev_list.item(row).data(Qt.ItemDataRole.UserRole) or "")

        def _on_add() -> None:
            paths, _ = QFileDialog.getOpenFileNames(page, "Select Files", "", ASSET_FILTER)
            events: list = self._pm.data.setdefault("events", [])
            for path in paths:
                if not any(e.get("type") == ev_type and e.get("source") == path for e in events):
                    name = os.path.splitext(os.path.basename(path))[0]
                    events.append({
                        "type": ev_type,
                        "source": path,
                        "name": name,
                    })
                    item = QListWidgetItem(name)
                    item.setData(Qt.ItemDataRole.UserRole, path)
                    ev_list.addItem(item)
            if ev_list.count():
                ev_list.setCurrentRow(ev_list.count() - 1)

        def _on_rem() -> None:
            row = ev_list.currentRow()
            if row < 0:
                return
            evs = [e for e in self._pm.data.get("events", []) if e.get("type") == ev_type]
            if row < len(evs):
                self._pm.data["events"].remove(evs[row])
            ev_list.takeItem(row)

        def _move(delta: int) -> None:
            row = ev_list.currentRow()
            target = row + delta
            if row < 0 or target < 0 or target >= ev_list.count():
                return
            evs = self._pm.data.get("events", [])
            indices = [i for i, e in enumerate(evs) if e.get("type") == ev_type]
            if row < len(indices) and target < len(indices):
                ia, ib = indices[row], indices[target]
                evs[ia], evs[ib] = evs[ib], evs[ia]
            item = ev_list.takeItem(row)
            ev_list.insertItem(target, item)
            ev_list.setCurrentRow(target)

        ev_list.currentRowChanged.connect(_on_select)
        btn_add.clicked.connect(_on_add)
        btn_rem.clicked.connect(_on_rem)
        btn_up.clicked.connect(lambda: _move(-1))
        btn_dn.clicked.connect(lambda: _move(1))

        if ev_type != "background":
            def _on_ai_add(type_map: dict) -> None:
                events: list = self._pm.data.setdefault("events", [])
                for path in type_map:
                    if not any(e.get("type") == ev_type and e.get("source") == path for e in events):
                        name = os.path.splitext(os.path.basename(path))[0]
                        events.append({
                            "type": ev_type,
                            "source": path,
                            "name": name,
                        })
                        item = QListWidgetItem(name)
                        item.setData(Qt.ItemDataRole.UserRole, path)
                        ev_list.addItem(item)
                if ev_list.count():
                    ev_list.setCurrentRow(ev_list.count() - 1)

            btn_ai.clicked.connect(
                lambda: open_ai_generate_dialog(
                    page, "events", _on_ai_add,
                )
            )
            btn_ai_video.clicked.connect(
                lambda: open_ai_video_gen_dialog(
                    page, "events", _on_ai_add,
                )
            )

        if ev_type == "background":
            self._bg_list = ev_list
        else:
            self._ov_list = ev_list

        return page

    def _sound_is_used(self, name: str) -> bool:
        """Return True if *name* is referenced by a playSound/playSoundDelayed/
        stopLoopedSound command in any dialog scene of the current pack."""
        for ev in self._pm.data.get("events", []):
            if ev.get("type") != "dialog":
                continue
            try:
                data = json.loads(ev.get("content", "") or "{}")
            except json.JSONDecodeError:
                continue
            for node in _extract_nodes(data):
                for v in node.get("vars", []):
                    if v.get("key") in _SOUND_CMDS and v.get("val") == name:
                        return True
        return False

    def _build_sound_tab(self) -> QWidget:
        """Pack-level custom WAV/MP3 sounds — usable from any step's sound dropdowns."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        hint = QLabel(
            "Upload WAV/MP3 files here to make them available in every step's "
            "\u201cPlay sound\u201d / \u201cPlay sound after 0.5 seconds\u201d dropdowns.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#888; font-size:11px;")
        layout.addWidget(hint)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(4)
        btn_add = QPushButton("Add…")
        btn_add.setFixedWidth(70)
        btn_rem = QPushButton("Remove")
        btn_rem.setFixedWidth(70)
        toolbar.addWidget(btn_add)
        toolbar.addWidget(btn_rem)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter, 1)

        snd_list = QListWidget()
        snd_list.setMinimumWidth(160)
        snd_list.setMaximumWidth(320)
        splitter.addWidget(snd_list)

        preview = AudioPreviewWidget()
        splitter.addWidget(preview)
        splitter.setSizes([220, 300])

        def _on_select(row: int) -> None:
            if row < 0 or row >= snd_list.count():
                preview.clear()
                return
            preview.set_path(snd_list.item(row).data(Qt.ItemDataRole.UserRole) or "")

        def _on_add() -> None:
            paths, _ = QFileDialog.getOpenFileNames(page, "Select Sound Files", "", SOUND_FILTER)
            events: list = self._pm.data.setdefault("events", [])
            existing_names = {e.get("name", "") for e in events if e.get("type") == "sound"}
            for path in paths:
                if any(e.get("type") == "sound" and e.get("source") == path for e in events):
                    continue
                name = os.path.splitext(os.path.basename(path))[0]
                base, suffix = name, 2
                while name in existing_names:
                    name = f"{base}_{suffix}"
                    suffix += 1
                existing_names.add(name)
                events.append({"type": "sound", "source": path, "name": name})
                item = QListWidgetItem(name)
                item.setData(Qt.ItemDataRole.UserRole, path)
                snd_list.addItem(item)
            if snd_list.count():
                snd_list.setCurrentRow(snd_list.count() - 1)

        def _on_rem() -> None:
            row = snd_list.currentRow()
            if row < 0:
                return
            snds = [e for e in self._pm.data.get("events", []) if e.get("type") == "sound"]
            if row >= len(snds):
                return
            name = snds[row].get("name", "")
            if self._sound_is_used(name):
                show_warning(
                    page, "Remove Sound",
                    f"\u201c{name}\u201d is still used by a Play sound action in a dialog "
                    "scene. Change that action before removing this sound.",
                    tag="EventWidget._build_sound_tab._on_rem")
                return
            self._pm.data["events"].remove(snds[row])
            snd_list.takeItem(row)
            if self._current_dlg_row >= 0:
                self._refresh_var_table_icons()
                self._rebuild_node_list(keep_row=self._node_list.currentRow())

        snd_list.currentRowChanged.connect(_on_select)
        btn_add.clicked.connect(_on_add)
        btn_rem.clicked.connect(_on_rem)

        self._snd_list = snd_list
        return page

    def _reload_scene_templates(self) -> None:
        """(Re)populate the scene-template combo from city_events_templates.json.

        Templates tagged with a "game" key only show up for that game; untagged
        templates are generic and show up for every game.
        """
        game = self._pm.data.get("game", "snapshot")
        self._cmb_scene_template.clear()
        for template in city_events_templates.load_templates():
            template_game = template.get("game")
            if template_game and template_game != game:
                continue
            label = template.get("name", "Untitled")
            description = template.get("description", "")
            self._cmb_scene_template.addItem(label, template)
            if description:
                self._cmb_scene_template.setItemData(
                    self._cmb_scene_template.count() - 1, description, Qt.ItemDataRole.ToolTipRole)

    def _build_dlg_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        # Scene-list toolbar
        scene_toolbar = QHBoxLayout()
        scene_toolbar.setSpacing(4)
        btn_scene_new = QPushButton("New Scene…")
        btn_scene_new.setMinimumWidth(90)
        btn_scene_new.setToolTip(
            "Create a blank scene by name — no file needed, it's written out on save/export.")
        btn_scene_add = QPushButton("Import Scene…")
        btn_scene_add.setMinimumWidth(100)
        btn_scene_add.setToolTip("Import one or more existing dialog JSON files from disk.")
        btn_scene_rem = QPushButton("Remove")
        btn_scene_rem.setFixedWidth(70)
        self._btn_graph_toggle = QPushButton("Graph View")
        self._btn_graph_toggle.setFixedWidth(88)
        self._btn_graph_toggle.setCheckable(True)
        self._btn_graph_toggle.setToolTip(
            "Switch between linear list view and visual node graph canvas")
        btn_test = QPushButton("Test…")
        btn_test.setFixedWidth(60)
        self._btn_test = btn_test
        btn_test.setToolTip(
            "Open interactive playback window — step through dialog nodes")
        scene_toolbar.addWidget(btn_scene_new)
        scene_toolbar.addWidget(btn_scene_add)
        scene_toolbar.addWidget(btn_scene_rem)
        scene_toolbar.addSpacing(12)
        scene_toolbar.addWidget(self._btn_graph_toggle)
        scene_toolbar.addWidget(btn_test)
        scene_toolbar.addStretch()
        layout.addLayout(scene_toolbar)

        # Template row — pick a bundled starter scene instead of importing a file
        template_toolbar = QHBoxLayout()
        template_toolbar.setSpacing(4)
        template_toolbar.addWidget(QLabel("Template:"))
        self._cmb_scene_template = QComboBox()
        self._cmb_scene_template.setMinimumWidth(180)
        self._reload_scene_templates()
        template_toolbar.addWidget(self._cmb_scene_template, 1)
        btn_scene_from_template = QPushButton("Add From Template")
        btn_scene_from_template.setToolTip(
            "Create a new dialog scene pre-filled from the selected starter template.")
        template_toolbar.addWidget(btn_scene_from_template)
        layout.addLayout(template_toolbar)

        outer_split = QSplitter(Qt.Orientation.Horizontal)
        outer_split.setChildrenCollapsible(False)
        layout.addWidget(outer_split, 1)

        # Left: dialog scene list
        self._dlg_list = QListWidget()
        self._dlg_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        outer_split.addWidget(self._dlg_list)

        # Middle: QStackedWidget — index 0 = node list  (graph lives in its own window)
        self._dlg_middle_stack = QStackedWidget()
        outer_split.addWidget(self._dlg_middle_stack)

        # ── index 0: node list + toolbar ─────────────────────────────────
        node_panel = QWidget()
        node_layout = QVBoxLayout(node_panel)
        node_layout.setContentsMargins(0, 0, 0, 0)
        node_layout.setSpacing(2)

        node_toolbar = QHBoxLayout()
        node_toolbar.setSpacing(4)
        btn_nd_add = QPushButton("Add Node")
        btn_nd_add.setFixedWidth(80)
        btn_nd_rem = QPushButton("Remove")
        btn_nd_rem.setFixedWidth(70)
        btn_nd_up = QPushButton("▲")
        btn_nd_up.setFixedWidth(32)
        btn_nd_dn = QPushButton("▼")
        btn_nd_dn.setFixedWidth(32)
        btn_nd_add.setToolTip("Append a blank dialog node to the end of this scene.")
        btn_nd_rem.setToolTip("Delete the selected node. Flow references to it are reset to -1.")
        btn_nd_up.setToolTip("Move node up. Flow references (Next/Branch/Action) are remapped automatically.")
        btn_nd_dn.setToolTip("Move node down. Flow references (Next/Branch/Action) are remapped automatically.")
        node_toolbar.addWidget(btn_nd_add)
        node_toolbar.addWidget(btn_nd_rem)
        node_toolbar.addSpacing(8)
        node_toolbar.addWidget(btn_nd_up)
        node_toolbar.addWidget(btn_nd_dn)
        node_toolbar.addStretch()
        node_layout.addLayout(node_toolbar)

        self._node_list = QListWidget()
        self._node_list.setMinimumWidth(120)
        node_layout.addWidget(self._node_list, 1)
        self._dlg_middle_stack.addWidget(node_panel)  # index 0

        # Graph lives in a separate window; no index 1 needed here

        # Right: node property form
        form_scroll = QScrollArea()
        form_scroll.setWidgetResizable(True)
        form_inner = QWidget()
        form_layout = QFormLayout(form_inner)
        form_layout.setContentsMargins(8, 8, 8, 8)
        form_layout.setSpacing(6)

        # Scene-level settings (node-independent); shown/hidden by _on_dialog_selected
        self._meta_box = QGroupBox("Scene Settings")
        self._meta_box.setStyleSheet(
            "QGroupBox { font-size:10px; border:1px solid #444; margin-top:6px; }"
            "QGroupBox::title { subcontrol-origin:margin; left:8px; }")
        meta_form = QFormLayout(self._meta_box)
        meta_form.setContentsMargins(6, 12, 6, 4)
        meta_form.setSpacing(4)
        self._spin_start = QSpinBox()
        self._spin_start.setRange(0, 9999)
        self._spin_start.setToolTip("startPoint — nd_ array index shown first when the event starts")
        meta_form.addRow("Start Node:", self._spin_start)
        self._edit_loadtag = QLineEdit()
        self._edit_loadtag.setToolTip("loadTag — internal identifier used when loading this dialog")
        meta_form.addRow("Load Tag:", self._edit_loadtag)
        _meta_flags = QHBoxLayout()
        self._chk_panning = QCheckBox("Preview Panning")
        self._chk_panning.setToolTip("previewPanning")
        self._chk_settings = QCheckBox("Show Settings")
        self._chk_settings.setToolTip("showSettings")
        _meta_flags.addWidget(self._chk_panning)
        _meta_flags.addWidget(self._chk_settings)
        _meta_flags.addStretch()
        meta_form.addRow(_meta_flags)
        form_layout.addRow(self._meta_box)
        self._meta_box.hide()
        self._spin_start.valueChanged.connect(self._save_meta_form)
        self._edit_loadtag.textChanged.connect(self._save_meta_form)
        self._chk_panning.toggled.connect(self._save_meta_form)
        self._chk_settings.toggled.connect(self._save_meta_form)

        self._cmb_tag = QComboBox()
        self._cmb_tag.setEditable(True)
        self._cmb_tag.addItems(_KNOWN_TAGS)
        self._cmb_tag.setToolTip(tip("nd_tag"))
        form_layout.addRow("Speaker:", self._cmb_tag)

        self._edit_text = QPlainTextEdit()
        self._edit_text.setPlaceholderText("Dialogue text…")
        self._edit_text.setMinimumHeight(80)
        self._edit_text.setToolTip(tip("nd_text"))
        form_layout.addRow("Text:", self._edit_text)

        self._edit_extra = QLineEdit()
        self._edit_extra.setToolTip(tip("nd_extraData"))
        form_layout.addRow("Extra Data:", self._edit_extra)

        self._flow_combos: dict = {}
        for field, label, tt_key in [
            ("oNPC", "Next Node:",   "nd_oNPC"),
            ("oSet", "Branch To:",   "nd_oSet"),
            ("oAct", "Action Node:", "nd_oAct"),
        ]:
            cmb = QComboBox()
            cmb.addItem("-1  (none)", -1)
            cmb.setToolTip(tip(tt_key))
            form_layout.addRow(label, cmb)
            self._flow_combos[field] = cmb

        # Player Choice Sets (pd_) — shown when current node has oSet >= 0
        self._pd_box = QGroupBox("Player Choice Sets  (pd_)")
        self._pd_box.setStyleSheet(
            "QGroupBox { font-size:10px; border:1px solid #444; margin-top:6px; }"
            "QGroupBox::title { subcontrol-origin:margin; left:8px; }")
        _pd_layout = QVBoxLayout(self._pd_box)
        _pd_layout.setContentsMargins(6, 12, 6, 4)
        _pd_layout.setSpacing(4)

        _pd_set_row = QHBoxLayout()
        _pd_set_row.addWidget(QLabel("Set:"))
        self._cmb_pd_set = QComboBox()
        self._cmb_pd_set.setMinimumWidth(120)
        _pd_set_row.addWidget(self._cmb_pd_set, 1)
        _btn_pd_add_set = QPushButton("+")
        _btn_pd_add_set.setFixedSize(26, 26)
        _btn_pd_add_set.setToolTip("Add a new player-choice container (pd_ set)")
        _btn_pd_rem_set = QPushButton("−")
        _btn_pd_rem_set.setFixedSize(26, 26)
        _btn_pd_rem_set.setToolTip("Remove the selected pd_ container")
        _pd_set_row.addWidget(_btn_pd_add_set)
        _pd_set_row.addWidget(_btn_pd_rem_set)
        _pd_layout.addLayout(_pd_set_row)

        _pd_tag_row = QHBoxLayout()
        _pd_tag_lbl = QLabel("Player Tag:")
        _pd_tag_lbl.setFixedWidth(72)
        self._edit_pd_ptag = QLineEdit()
        self._edit_pd_ptag.setPlaceholderText("(empty)")
        self._edit_pd_ptag.setToolTip("pd_pTag — speaker tag for player choices in this set")
        _pd_tag_row.addWidget(_pd_tag_lbl)
        _pd_tag_row.addWidget(self._edit_pd_ptag, 1)
        _pd_layout.addLayout(_pd_tag_row)

        self._pd_table = QTableWidget(0, 3)
        self._pd_table.setHorizontalHeaderLabels(["Choice Text", "→ Node (oAns)", "→ Action (oAct)"])
        self._pd_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._pd_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents)
        self._pd_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents)
        self._pd_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._pd_table.setMinimumHeight(80)
        _nd_delegate = _NodeComboDelegate(lambda: self._current_nodes, self._pd_table)
        self._pd_table.setItemDelegateForColumn(1, _nd_delegate)
        self._pd_table.setItemDelegateForColumn(2, _nd_delegate)
        _pd_layout.addWidget(self._pd_table)

        _pd_choice_row = QHBoxLayout()
        _btn_pd_add_choice = QPushButton("Add Choice")
        _btn_pd_add_choice.setFixedWidth(88)
        _btn_pd_rem_choice = QPushButton("Remove Choice")
        _btn_pd_rem_choice.setFixedWidth(102)
        _pd_choice_row.addWidget(_btn_pd_add_choice)
        _pd_choice_row.addWidget(_btn_pd_rem_choice)
        _pd_choice_row.addStretch()
        _pd_layout.addLayout(_pd_choice_row)

        form_layout.addRow(self._pd_box)
        self._pd_box.hide()

        self._btn_attach_pd = QPushButton("+ Attach Player Choice Set")
        self._btn_attach_pd.setToolTip(
            "Create a new pd_ container and link this node to it via oSet.")
        self._btn_attach_pd.hide()
        self._btn_attach_pd.clicked.connect(self._on_attach_pd_set)
        form_layout.addRow(self._btn_attach_pd)

        self._cmb_pd_set.currentIndexChanged.connect(self._on_pd_set_selected)
        self._edit_pd_ptag.textChanged.connect(self._save_pd_form)
        self._pd_table.cellChanged.connect(self._save_pd_form)
        _btn_pd_add_set.clicked.connect(self._on_pd_set_add)
        _btn_pd_rem_set.clicked.connect(self._on_pd_set_rem)
        _btn_pd_add_choice.clicked.connect(self._on_pd_choice_add)
        _btn_pd_rem_choice.clicked.connect(self._on_pd_choice_rem)

        # Variables (command/argument pairs)
        var_hdr = QHBoxLayout()
        var_lbl = QLabel("Commands:")
        var_lbl.setToolTip(tip("nd_vars"))
        btn_var_add = QPushButton("Add")
        btn_var_add.setFixedWidth(50)
        btn_var_rem = QPushButton("Remove")
        btn_var_rem.setFixedWidth(60)
        self._btn_cmd_browse = QPushButton("Browse…")
        self._btn_cmd_browse.setFixedWidth(65)
        self._btn_cmd_browse.setEnabled(False)
        self._btn_cmd_browse.setToolTip(
            "Pick an image file for the selected image command.\n"
            "Stores the asset stem name (no path, no extension) as the game expects."
        )
        btn_var_add.setToolTip("Add a command row to this node.")
        btn_var_rem.setToolTip("Remove the selected command row.")
        var_hdr.addWidget(var_lbl)
        var_hdr.addSpacing(6)
        var_hdr.addWidget(btn_var_add)
        var_hdr.addWidget(btn_var_rem)
        var_hdr.addWidget(self._btn_cmd_browse)
        var_hdr.addStretch()
        form_layout.addRow(var_hdr)

        self._var_table = QTableWidget(0, 2)
        self._var_table.setHorizontalHeaderLabels(["Command", "Argument"])
        self._var_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch)
        self._var_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch)
        self._var_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._var_table.setItemDelegateForColumn(0, _CmdDelegate(self._var_table))
        self._var_table.setItemDelegateForColumn(1, _ArgDelegate(self._var_table, self._get_arg_options))
        self._var_table.setMinimumHeight(80)
        self._var_table.setToolTip(tip("nd_vars"))
        form_layout.addRow(self._var_table)

        self._cmd_preview_stack = QStackedWidget()
        self._cmd_preview_stack.setMinimumHeight(80)
        self._cmd_preview_stack.setMaximumHeight(160)
        self._cmd_preview_stack.setStyleSheet("background:#1a1a1a;")

        self._cmd_preview = QLabel()
        self._cmd_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._cmd_preview_path: str = ""
        attach_viewer(self._cmd_preview, lambda: self._cmd_preview_path)
        self._cmd_preview_stack.addWidget(self._cmd_preview)   # index 0

        self._cmd_video_preview = VideoPreviewWidget()
        self._cmd_preview_stack.addWidget(self._cmd_video_preview)  # index 1

        self._cmd_audio_preview = AudioPreviewWidget()
        self._cmd_preview_stack.addWidget(self._cmd_audio_preview)  # index 2

        form_layout.addRow(self._cmd_preview_stack)

        form_scroll.setWidget(form_inner)
        outer_split.addWidget(form_scroll)
        outer_split.setSizes([130, 320, 550])

        self._dlg_graph_win: DialogGraphWindow | None = None
        self._dlg_player_win: DialogPlayerWindow | None = None

        self._btn_graph_toggle.setEnabled(False)
        self._btn_test.setEnabled(False)

        # Wire signals
        self._dlg_list.currentRowChanged.connect(self._on_dialog_selected)
        self._node_list.currentRowChanged.connect(self._on_node_selected)
        self._cmb_tag.currentTextChanged.connect(self._save_node_form)
        self._edit_text.textChanged.connect(self._save_node_form)
        self._edit_extra.textChanged.connect(self._save_node_form)
        for cmb in self._flow_combos.values():
            cmb.currentIndexChanged.connect(self._save_node_form)
        self._var_table.cellChanged.connect(self._save_node_form)
        self._var_table.currentCellChanged.connect(self._on_var_row_selected)

        # Graph view toggle — opens / raises the floating window
        def _on_graph_toggle(checked: bool) -> None:
            if checked:
                if self._dlg_graph_win is None:
                    self._dlg_graph_win = DialogGraphWindow(self.window())
                    self._dlg_graph_win.node_selected.connect(
                        self._on_graph_node_selected)
                    self._dlg_graph_win.nodes_changed.connect(
                        self._on_graph_nodes_changed)
                    # uncheck button when window is closed by the user
                    self._dlg_graph_win.finished.connect(
                        lambda: self._btn_graph_toggle.setChecked(False))
                dlg_name = ""
                dlgs = [e for e in self._pm.data.get("events", [])
                        if e.get("type") == "dialog"]
                if 0 <= self._current_dlg_row < len(dlgs):
                    dlg_name = dlgs[self._current_dlg_row].get("name", "")
                self._dlg_graph_win.load(self._current_nodes, dlg_name)
                sel = self._node_list.currentRow()
                if sel >= 0:
                    self._dlg_graph_win.highlight_node(sel)
                self._dlg_graph_win.show()
                self._dlg_graph_win.raise_()
                self._dlg_graph_win.activateWindow()
            else:
                if self._dlg_graph_win:
                    self._dlg_graph_win.hide()

        self._btn_graph_toggle.toggled.connect(_on_graph_toggle)

        def _on_test() -> None:
            if not self._current_nodes:
                return
            if self._dlg_player_win is None:
                self._dlg_player_win = DialogPlayerWindow(self.window())
                self._dlg_player_win.edit_node_requested.connect(self._on_player_edit_node)
            dlgs = [e for e in self._pm.data.get("events", [])
                    if e.get("type") == "dialog"]
            dlg_name = ""
            if 0 <= self._current_dlg_row < len(dlgs):
                dlg_name = dlgs[self._current_dlg_row].get("name", "")
            start = max(self._node_list.currentRow(), 0)
            self._dlg_player_win.load(
                self._current_nodes, dlg_name, start,
                self._resolve_pack_folder(), self._current_pd_choices,
                self._pm.data.get("game", "snapshot"))
            self._dlg_player_win.show()
            self._dlg_player_win.raise_()
            self._dlg_player_win.activateWindow()

        btn_test.clicked.connect(_on_test)

        def _on_scene_add() -> None:
            paths, _ = QFileDialog.getOpenFileNames(
                page, "Select Dialog JSON Files", "", "JSON Files (*.json)")
            events: list = self._pm.data.setdefault("events", [])
            added_assets = 0
            missing_assets: list = []
            for path in paths:
                if any(e.get("type") == "dialog" and e.get("source") == path
                       for e in events):
                    continue
                try:
                    content = open(path, encoding="utf-8").read()
                except OSError:
                    content = ""
                name = os.path.splitext(os.path.basename(path))[0]
                events.append({
                    "type": "dialog",
                    "source": path,
                    "name": name,
                    "content": content,
                })
                self._dlg_list.addItem(name)

                # Auto-register any background/overlay images the scene's own
                # nodes reference, so the export doesn't silently miss them.
                bg_stems, ov_stems = _collect_scene_image_refs(content)
                for stem, ev_type, ev_list in (
                    *((s, "background", self._bg_list) for s in bg_stems),
                    *((s, "overlay", self._ov_list) for s in ov_stems),
                ):
                    if any(e.get("type") == ev_type and e.get("name") == stem for e in events):
                        continue
                    asset_path = _find_asset_near(stem, path)
                    if not asset_path:
                        missing_assets.append(stem)
                        continue
                    events.append({"type": ev_type, "source": asset_path, "name": stem})
                    item = QListWidgetItem(stem)
                    item.setData(Qt.ItemDataRole.UserRole, asset_path)
                    ev_list.addItem(item)
                    added_assets += 1
            if self._dlg_list.count():
                self._dlg_list.setCurrentRow(self._dlg_list.count() - 1)
            if added_assets or missing_assets:
                msg = []
                if added_assets:
                    msg.append(f"Added {added_assets} background/overlay file(s) referenced by the imported scene(s).")
                if missing_assets:
                    msg.append("Could not locate: " + ", ".join(sorted(set(missing_assets))))
                show_info(page, "Import Scene", "\n".join(msg), tag="EventWidget._on_scene_add")

        def _on_scene_rem() -> None:
            row = self._dlg_list.currentRow()
            if row < 0:
                return
            dlgs = [e for e in self._pm.data.get("events", [])
                    if e.get("type") == "dialog"]
            if row < len(dlgs):
                self._pm.data["events"].remove(dlgs[row])
            self._dlg_list.takeItem(row)
            self._current_nodes = []
            self._current_dlg_row = -1
            self._node_list.clear()

        def _on_scene_rename() -> None:
            row = self._dlg_list.currentRow()
            if row < 0:
                return
            dlgs = [e for e in self._pm.data.get("events", []) if e.get("type") == "dialog"]
            if row >= len(dlgs):
                return
            current_name = dlgs[row].get("name", "")
            name, ok = QInputDialog.getText(
                page, "Rename Scene", "New name for the scene:", text=current_name)
            if not ok or not name.strip() or name.strip() == current_name:
                return
            dlgs[row]["name"] = name.strip()
            self._dlg_list.item(row).setText(name.strip())

        def _on_scene_save_as_template() -> None:
            row = self._dlg_list.currentRow()
            if row < 0:
                return
            dlgs = [e for e in self._pm.data.get("events", []) if e.get("type") == "dialog"]
            if row >= len(dlgs):
                return
            ev = dlgs[row]
            try:
                dialog = json.loads(ev.get("content", "{}"))
            except json.JSONDecodeError:
                show_error(self, "Save As Template", "This scene's JSON is invalid and cannot be saved as a template.",
                           tag="EventWidget._on_scene_save_as_template")
                return
            name, ok = QInputDialog.getText(
                page, "Save As Template", "Template name:", text=ev.get("name", "Scene"))
            if not ok or not name.strip():
                return
            description, ok = QInputDialog.getText(page, "Save As Template", "Template description (optional):")
            if not ok:
                return
            game = self._pm.data.get("game", "snapshot")
            city_events_templates.add_template(
                name.strip(), dialog, description.strip(),
                game=game if game == "lewdshores" else None)
            self._reload_scene_templates()

        def _on_scene_context_menu(pos) -> None:
            item = self._dlg_list.itemAt(pos)
            if item is not None:
                self._dlg_list.setCurrentItem(item)
            menu = QMenu(self._dlg_list)
            act_new = menu.addAction("New Scene…")
            act_import = menu.addAction("Import Scene…")
            act_rename = act_delete = act_save_template = None
            if self._dlg_list.count():
                menu.addSeparator()
                act_rename = menu.addAction("Rename…")
                act_delete = menu.addAction("Delete")
                act_save_template = menu.addAction("Save As Template…")
                act_rename.setEnabled(item is not None)
                act_delete.setEnabled(item is not None)
                act_save_template.setEnabled(item is not None)
            chosen = menu.exec(self._dlg_list.mapToGlobal(pos))
            if chosen is act_new:
                _on_scene_new()
            elif chosen is act_import:
                _on_scene_add()
            elif chosen is act_rename:
                _on_scene_rename()
            elif chosen is act_delete:
                _on_scene_rem()
            elif chosen is act_save_template:
                _on_scene_save_as_template()

        self._dlg_list.customContextMenuRequested.connect(_on_scene_context_menu)

        def _on_node_add() -> None:
            if self._current_dlg_row < 0:
                return
            new_idx = len(self._current_nodes)
            self._current_nodes.append({
                "tag": "", "text": "", "extraData": "",
                "oNPC": -1, "oSet": -1, "oAct": -1,
                "expand": True, "rect": [0, 0], "vars": [],
            })
            self._serialize_dialog()
            item = QListWidgetItem(_node_label(new_idx, self._current_nodes[-1]))
            item.setData(Qt.ItemDataRole.UserRole, new_idx)
            self._node_list.addItem(item)
            self._node_list.setCurrentRow(self._node_list.count() - 1)

        def _on_node_rem() -> None:
            row = self._node_list.currentRow()
            if row < 0 or row >= len(self._current_nodes) or self._current_dlg_row < 0:
                return
            self._current_nodes.pop(row)
            # refs == removed index → -1; refs > removed → decremented
            remap = {i: i - 1 for i in range(row + 1, len(self._current_nodes) + 1)}
            remap[row] = -1
            _remap_refs(self._current_nodes, remap)
            self._serialize_dialog()
            self._rebuild_node_list(keep_row=min(row, len(self._current_nodes) - 1))

        def _on_node_move(delta: int) -> None:
            row = self._node_list.currentRow()
            target = row + delta
            if row < 0 or target < 0 or target >= len(self._current_nodes):
                return
            self._current_nodes[row], self._current_nodes[target] = (
                self._current_nodes[target], self._current_nodes[row])
            _remap_refs(self._current_nodes, {row: target, target: row})
            self._serialize_dialog()
            self._rebuild_node_list(keep_row=target)

        def _on_scene_from_template() -> None:
            idx = self._cmb_scene_template.currentIndex()
            template = self._cmb_scene_template.itemData(idx)
            if not template:
                return
            default_name = template.get("name", "Scene")
            name, ok = QInputDialog.getText(
                page, "Scene Name", "Name for the new scene:", text=default_name)
            if not ok or not name.strip():
                return
            events: list = self._pm.data.setdefault("events", [])
            events.append({
                "type": "dialog",
                "source": "",
                "name": name.strip(),
                "content": json.dumps(template.get("dialog", {}), ensure_ascii=False, indent=2),
            })
            self._dlg_list.addItem(name.strip())
            self._dlg_list.setCurrentRow(self._dlg_list.count() - 1)

        def _on_scene_new() -> None:
            name, ok = QInputDialog.getText(page, "Scene Name", "Name for the new scene:")
            if not ok or not name.strip():
                return
            blank_dialog = {
                "dID": 0, "startPoint": 0, "loadTag": "",
                "previewPanning": False, "showSettings": True,
                "npcDiags": 0, "playerDiags": 0, "actionNodes": 0,
            }
            events: list = self._pm.data.setdefault("events", [])
            events.append({
                "type": "dialog",
                "source": "",
                "name": name.strip(),
                "content": json.dumps(blank_dialog, ensure_ascii=False, indent=2),
            })
            self._dlg_list.addItem(name.strip())
            self._dlg_list.setCurrentRow(self._dlg_list.count() - 1)

        btn_scene_new.clicked.connect(_on_scene_new)
        btn_scene_add.clicked.connect(_on_scene_add)
        btn_scene_rem.clicked.connect(_on_scene_rem)
        btn_scene_from_template.clicked.connect(_on_scene_from_template)
        btn_nd_add.clicked.connect(_on_node_add)
        btn_nd_rem.clicked.connect(_on_node_rem)
        btn_nd_up.clicked.connect(lambda: _on_node_move(-1))
        btn_nd_dn.clicked.connect(lambda: _on_node_move(1))
        btn_var_add.clicked.connect(self._on_var_add)
        btn_var_rem.clicked.connect(self._on_var_rem)
        self._btn_cmd_browse.clicked.connect(lambda: self._on_cmd_browse(page))

        return page

    # ── Variable table helpers ────────────────────────────────────────────

    def _get_arg_options(self, cmd: str) -> list:
        """Return candidate (icon, text) argument options for the given command.

        Game-builtin assets from src/assets/<type>/<game>/ are appended after
        the project's own assets, marked with an icon; free text is still allowed.
        """
        events = self._pm.data.get("events", [])
        game = self._pm.data.get("game", "snapshot")
        opts: list = [(None, "")]
        seen: set = {""}

        def _add(icon, names) -> None:
            for n in names:
                if n and n not in seen:
                    seen.add(n)
                    opts.append((icon, n))

        if cmd in ("showImage", "mod_showImage"):
            _add(None, [e.get("name", "") for e in events
                        if e.get("type") == "background" and e.get("name")])
            _add(_emoji_icon("\U0001F5BC"), list_game_assets("Texture2D", game))
            return opts
        if cmd in ("showEventPhoto", "mod_addEventSellablePhoto"):
            _add(None, [e.get("name", "") for e in events
                        if e.get("type") == "dialog" and e.get("name")])
            return opts
        if cmd in ("mod_overlayImage1", "mod_overlayImage2", "mod_overlayImage3"):
            names = []
            data_dir = os.path.join(self._resolve_pack_folder(), "Data")
            if os.path.isdir(data_dir):
                _video_exts = (".dat", ".jpa", ".pna", ".png", ".byte", ".bytes")
                for f in sorted(os.listdir(data_dir)):
                    stem, ext = os.path.splitext(f)
                    if "overlay" in stem.lower() and ext.lower() in _video_exts:
                        names.append(stem)
            if not names:
                names = [e.get("name", "") for e in events
                         if e.get("type") == "overlay" and e.get("name")]
            _add(None, names)
            _add(_emoji_icon("\U0001F5BC"), list_game_assets("Texture2D", game))
            return opts
        if cmd in _SOUND_CMDS:
            used = {"camera"}
            for node in self._current_nodes:
                for v in node.get("vars", []):
                    if v.get("key") in _SOUND_CMDS and v.get("val"):
                        used.add(v["val"])
            _add(None, sorted(used))
            _add(_emoji_icon("\U0001F3B5"), [e.get("name", "") for e in events
                                            if e.get("type") == "sound" and e.get("name")])
            _add(_emoji_icon("\U0001F50A"), list_game_assets("AudioClip", game))
            return opts
        return opts

    def _populate_flow_combos(self) -> None:
        """Rebuild Next/Branch/Action dropdowns from the live node list."""
        for field, cmb in self._flow_combos.items():
            saved = cmb.currentData()
            cmb.blockSignals(True)
            cmb.clear()
            cmb.addItem("-1  (none)", -1)
            for i, node in enumerate(self._current_nodes):
                cmb.addItem(_node_label(i, node), i)
            idx = cmb.findData(saved)
            cmb.setCurrentIndex(max(idx, 0))
            cmb.blockSignals(False)

    def _pack_sound_names(self) -> frozenset:
        """Return the names of pack-level custom sound events (type == "sound")."""
        return frozenset(
            e.get("name", "") for e in self._pm.data.get("events", [])
            if e.get("type") == "sound" and e.get("name")
        )

    def _refresh_var_table_icons(self, folder: str | None = None, game: str | None = None) -> None:
        """Set/clear the warning icon on each command row whose Argument is broken."""
        if folder is None:
            folder = self._resolve_pack_folder()
        if game is None:
            game = self._pm.data.get("game", "snapshot")
        sound_names = self._pack_sound_names()
        for r in range(self._var_table.rowCount()):
            cmd_item = self._var_table.item(r, 0)
            arg_item = self._var_table.item(r, 1)
            if arg_item is None:
                continue
            key = cmd_item.text() if cmd_item else ""
            val = arg_item.text()
            arg_item.setIcon(_emoji_icon("\u26a0") if _cmd_arg_broken(key, val, folder, game, sound_names) else QIcon())

    def _on_var_row_selected(self, row: int, _col: int, _prev: int, _prev_col: int) -> None:
        if row < 0:
            self._btn_cmd_browse.setEnabled(False)
            self._clear_cmd_preview()
            return
        cmd_item = self._var_table.item(row, 0)
        cmd = cmd_item.text() if cmd_item else ""
        is_img = cmd in _IMAGE_CMDS
        self._btn_cmd_browse.setEnabled(is_img)
        if is_img or cmd in _SOUND_CMDS:
            arg_item = self._var_table.item(row, 1)
            self._refresh_cmd_preview(cmd, arg_item.text() if arg_item else "")
        else:
            self._clear_cmd_preview()

    def _clear_cmd_preview(self) -> None:
        self._cmd_preview.clear()
        self._cmd_video_preview.clear()
        self._cmd_audio_preview.clear()
        self._cmd_preview_stack.setCurrentIndex(0)

    def _refresh_cmd_preview(self, cmd: str, name: str) -> None:
        pack_folder = self._resolve_pack_folder()
        game = self._pm.data.get("game", "snapshot")
        if cmd in _SOUND_CMDS:
            path = ""
            for e in self._pm.data.get("events", []):
                if e.get("type") == "sound" and e.get("name") == name:
                    path = e.get("source") or ""
                    break
            if not path:
                path = resolve_audio_asset(name, pack_folder) if name and pack_folder else ""
            if not path and name:
                path = resolve_game_asset(name, "AudioClip", game)
            if not path and name and os.path.isfile(name):
                path = name
            self._cmd_preview_path = path
            self._cmd_preview.clear()
            self._cmd_video_preview.clear()
            self._cmd_audio_preview.set_path(path)
            self._cmd_preview_stack.setCurrentIndex(2)
            return
        path = resolve_asset(name, pack_folder) if name and pack_folder else ""
        if not (path and os.path.isfile(path)) and name:
            path = resolve_game_asset(name, "Texture2D", game)
        if not path and name and os.path.isfile(name):
            path = name
        self._cmd_preview_path = path
        self._cmd_audio_preview.clear()
        if path and is_video_file(path):
            self._cmd_video_preview.set_path(path)
            self._cmd_preview_stack.setCurrentIndex(1)
            return
        self._cmd_preview_stack.setCurrentIndex(0)
        self._cmd_video_preview.clear()
        if not path:
            self._cmd_preview.setText(f"No preview: {name}" if name else "")
            return
        px = load_pixmap(path)
        if px.isNull():
            self._cmd_preview.setText(f"No preview: {name}")
            return
        w = max(self._cmd_preview.width(), 160)
        h = self._cmd_preview_stack.maximumHeight()
        self._cmd_preview.setText("")
        self._cmd_preview.setPixmap(px.scaled(
            w, h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))

    def _resolve_pack_folder(self) -> str:
        """Return the pack's root folder, trying multiple sources."""
        # 0. Folder the pack was imported from (always set on import, even
        #    when no background/overlay names are declared)
        src_folder = self._pm.data.get("source_folder") or ""
        if src_folder and os.path.isdir(src_folder):
            return src_folder
        # 1. Dialog source path (set when user adds a JSON manually)
        if self._current_dlg_row >= 0:
            dlgs = [e for e in self._pm.data.get("events", []) if e.get("type") == "dialog"]
            if self._current_dlg_row < len(dlgs):
                src = dlgs[self._current_dlg_row].get("source") or ""
                if src:
                    return os.path.dirname(os.path.dirname(src))
        # 2. Any background/overlay with a resolved source (always set on import)
        for ev in self._pm.data.get("events", []):
            src = ev.get("source") or ""
            if src and ev.get("type") in ("background", "overlay"):
                return os.path.dirname(os.path.dirname(src))
        # 3. Saved pack JSON location
        if self._pm.current_path:
            return os.path.dirname(self._pm.current_path)
        return ""

    def _on_cmd_browse(self, parent: QWidget) -> None:
        row = self._var_table.currentRow()
        if row < 0:
            return
        path, _ = QFileDialog.getOpenFileName(parent, "Select Image", "", ASSET_FILTER)
        if not path:
            return
        # Store only the stem — the game references assets by name without extension
        name = os.path.splitext(os.path.basename(path))[0]
        self._var_table.blockSignals(True)
        self._var_table.setItem(row, 1, QTableWidgetItem(name))
        self._var_table.blockSignals(False)
        self._save_node_form()
        self._refresh_cmd_preview("showImage", name)

    def _on_var_add(self) -> None:
        row = self._var_table.rowCount()
        self._var_table.blockSignals(True)
        self._var_table.insertRow(row)
        self._var_table.setItem(row, 0, QTableWidgetItem(""))
        self._var_table.setItem(row, 1, QTableWidgetItem(""))
        self._var_table.blockSignals(False)
        self._save_node_form()

    def _on_var_rem(self) -> None:
        row = self._var_table.currentRow()
        if row < 0:
            return
        self._var_table.removeRow(row)
        self._save_node_form()

    # ── Dialog / node slots ───────────────────────────────────────────────

    def _on_dialog_selected(self, row: int) -> None:
        self._current_nodes = []
        self._current_pd_choices = []
        self._current_dlg_meta = {}
        self._current_dlg_row = row
        self._node_list.clear()
        self._meta_box.hide()
        self._pd_box.hide()
        dlgs = [e for e in self._pm.data.get("events", []) if e.get("type") == "dialog"]
        has_selection = 0 <= row < len(dlgs)
        self._btn_graph_toggle.setEnabled(has_selection)
        self._btn_test.setEnabled(has_selection)
        if not has_selection:
            if self._dlg_graph_win:
                self._dlg_graph_win.load([], "")
            return
        content = dlgs[row].get("content", "")
        try:
            data = json.loads(content) if content.strip() else {}
        except json.JSONDecodeError:
            self._node_list.addItem("(invalid JSON)")
            if self._dlg_graph_win:
                self._dlg_graph_win.load([], "")
            return
        self._current_nodes      = _extract_nodes(data)
        self._current_pd_choices = _extract_pd_choices(data)
        self._current_dlg_meta   = _extract_dlg_meta(data)
        self._loading = True
        self._spin_start.setValue(self._current_dlg_meta.get("startPoint", 0))
        self._spin_start.setMaximum(max(len(self._current_nodes) - 1, 0))
        self._edit_loadtag.setText(self._current_dlg_meta.get("loadTag", ""))
        self._chk_panning.setChecked(self._current_dlg_meta.get("previewPanning", False))
        self._chk_settings.setChecked(self._current_dlg_meta.get("showSettings", True))
        self._loading = False
        self._meta_box.show()
        self._rebuild_node_list()
        self._rebuild_pd_ui()
        if self._dlg_graph_win and self._dlg_graph_win.isVisible():
            dlg_name = dlgs[row].get("name", "") if row < len(dlgs) else ""
            self._dlg_graph_win.load(self._current_nodes, dlg_name)

    def _rebuild_node_list(self, keep_row: int = -1) -> None:
        self._node_list.clear()
        folder = self._resolve_pack_folder()
        game = self._pm.data.get("game", "snapshot")
        sound_names = self._pack_sound_names()
        for i, node in enumerate(self._current_nodes):
            item = QListWidgetItem(_node_label(i, node))
            item.setData(Qt.ItemDataRole.UserRole, i)
            if _node_has_broken_ref(node, folder, game, sound_names):
                item.setIcon(_emoji_icon("\u26a0"))
            self._node_list.addItem(item)
        # Populate combos before setCurrentRow triggers _on_node_selected
        self._populate_flow_combos()
        if keep_row >= 0 and keep_row < self._node_list.count():
            self._node_list.setCurrentRow(keep_row)

    def _on_graph_node_selected(self, idx: int) -> None:
        """Called when user clicks a node in the graph canvas."""
        self._loading = True
        self._node_list.blockSignals(True)
        self._node_list.setCurrentRow(idx)
        self._node_list.blockSignals(False)
        self._loading = False
        self._on_node_selected(idx)

    def _on_player_edit_node(self, idx: int) -> None:
        """Called from the Test window's "Edit this node…" button."""
        if self._dlg_player_win:
            self._dlg_player_win.hide()
        self._tabs.setCurrentIndex(self._snd_tab_index + 1)  # Dialogs tab
        if 0 <= idx < self._node_list.count():
            self._node_list.setCurrentRow(idx)

    def _on_graph_nodes_changed(self) -> None:
        """Called after a copy/paste in the graph canvas adds new nodes."""
        self._serialize_dialog()
        self._rebuild_node_list(keep_row=len(self._current_nodes) - 1)
        if self._dlg_graph_win:
            self._dlg_graph_win.refresh_edges()

    def _on_node_selected(self, row: int) -> None:
        if row < 0 or row >= len(self._current_nodes):
            self._pd_box.hide()
            self._btn_attach_pd.hide()
            return
        node = self._current_nodes[row]
        self._loading = True
        self._cmb_tag.setCurrentText(node.get("tag", ""))
        self._edit_text.setPlainText(node.get("text", ""))
        self._edit_extra.setText(str(node.get("extraData", "")))
        for field, cmb in self._flow_combos.items():
            val = node.get(field, -1)
            idx = cmb.findData(val)
            cmb.setCurrentIndex(max(idx, 0))
        self._var_table.setRowCount(0)
        folder = self._resolve_pack_folder()
        game = self._pm.data.get("game", "snapshot")
        sound_names = self._pack_sound_names()
        for v in node.get("vars", []):
            r = self._var_table.rowCount()
            self._var_table.insertRow(r)
            key = v.get("key", "")
            val = str(v.get("val", ""))
            self._var_table.setItem(r, 0, QTableWidgetItem(key))
            arg_item = QTableWidgetItem(val)
            if _cmd_arg_broken(key, val, folder, game, sound_names):
                arg_item.setIcon(_emoji_icon("\u26a0"))
            self._var_table.setItem(r, 1, arg_item)
        # Show pd_ container only when this node triggers a player choice
        oSet = node.get("oSet", -1)
        if 0 <= oSet < len(self._current_pd_choices):
            combo_idx = self._cmb_pd_set.findData(oSet)
            if combo_idx >= 0:
                self._cmb_pd_set.blockSignals(True)
                self._cmb_pd_set.setCurrentIndex(combo_idx)
                self._cmb_pd_set.blockSignals(False)
                self._on_pd_set_selected(combo_idx)
            self._pd_box.show()
            self._btn_attach_pd.hide()
        else:
            self._pd_box.hide()
            self._btn_attach_pd.setVisible(self._current_dlg_row >= 0)
        self._loading = False

    def _save_node_form(self) -> None:
        if self._loading:
            return
        row = self._node_list.currentRow()
        if row < 0 or row >= len(self._current_nodes) or self._current_dlg_row < 0:
            return
        node = self._current_nodes[row]
        node["tag"]       = self._cmb_tag.currentText()
        node["text"]      = self._edit_text.toPlainText()
        node["extraData"] = self._edit_extra.text()
        for field, cmb in self._flow_combos.items():
            data = cmb.currentData()
            node[field] = data if data is not None else -1
        node["vars"] = [
            {
                "key": (self._var_table.item(r, 0).text() if self._var_table.item(r, 0) else ""),
                "val": (self._var_table.item(r, 1).text() if self._var_table.item(r, 1) else ""),
            }
            for r in range(self._var_table.rowCount())
        ]
        self._serialize_dialog()
        folder = self._resolve_pack_folder()
        game = self._pm.data.get("game", "snapshot")
        list_item = self._node_list.item(row)
        list_item.setText(_node_label(row, node))
        list_item.setIcon(_emoji_icon("\u26a0") if _node_has_broken_ref(node, folder, game, self._pack_sound_names()) else QIcon())
        self._refresh_var_table_icons(folder, game)
        # Refresh edges and highlight in graph window if open
        if self._dlg_graph_win and self._dlg_graph_win.isVisible():
            self._dlg_graph_win.refresh_edges()
            self._dlg_graph_win.highlight_node(row)

    def _serialize_dialog(self) -> None:
        """Flush all dialog state back into the selected dialog event's JSON content."""
        if self._current_dlg_row < 0:
            return
        dlgs = [e for e in self._pm.data.get("events", []) if e.get("type") == "dialog"]
        if self._current_dlg_row >= len(dlgs):
            return
        ev = dlgs[self._current_dlg_row]
        try:
            data = json.loads(ev.get("content", "{}"))
        except json.JSONDecodeError:
            data = {}
        _write_dlg_meta(data, self._current_dlg_meta)
        _write_pd_choices(data, self._current_pd_choices)
        _write_nodes(data, self._current_nodes)
        data["npcDiags"]    = len(self._current_nodes)
        data["playerDiags"] = len(self._current_pd_choices)
        data["actionNodes"] = 0
        ev["content"] = json.dumps(data, ensure_ascii=False, indent=2)

    # ── Metadata and pd_ form helpers ─────────────────────────────────────

    def _save_meta_form(self) -> None:
        if self._loading or self._current_dlg_row < 0:
            return
        self._current_dlg_meta["startPoint"]     = self._spin_start.value()
        self._current_dlg_meta["loadTag"]         = self._edit_loadtag.text()
        self._current_dlg_meta["previewPanning"]  = self._chk_panning.isChecked()
        self._current_dlg_meta["showSettings"]    = self._chk_settings.isChecked()
        self._serialize_dialog()

    def _rebuild_pd_ui(self) -> None:
        """Repopulate the pd_ container selector from _current_pd_choices."""
        self._cmb_pd_set.blockSignals(True)
        self._cmb_pd_set.clear()
        for i, c in enumerate(self._current_pd_choices):
            self._cmb_pd_set.addItem(f"Set {i}  (pd_id={c.get('pd_id', i)})", i)
        self._cmb_pd_set.blockSignals(False)
        if self._current_pd_choices:
            self._cmb_pd_set.setCurrentIndex(0)
            self._on_pd_set_selected(0)
        else:
            self._pd_table.setRowCount(0)
            self._edit_pd_ptag.blockSignals(True)
            self._edit_pd_ptag.setText("")
            self._edit_pd_ptag.blockSignals(False)
        # pd_box visibility is controlled per-node in _on_node_selected

    def _on_pd_set_selected(self, combo_idx: int) -> None:
        if combo_idx < 0 or combo_idx >= len(self._current_pd_choices):
            self._pd_table.setRowCount(0)
            return
        c = self._current_pd_choices[combo_idx]
        self._loading = True
        self._edit_pd_ptag.setText(c.get("pTag", ""))
        self._pd_table.setRowCount(0)
        for com in c.get("coms", []):
            r = self._pd_table.rowCount()
            self._pd_table.insertRow(r)
            self._pd_table.setItem(r, 0, QTableWidgetItem(com.get("text", "")))
            self._pd_table.setItem(r, 1, QTableWidgetItem(str(com.get("oAns", -1))))
            self._pd_table.setItem(r, 2, QTableWidgetItem(str(com.get("oAct", -1))))
        self._loading = False

    def _save_pd_form(self) -> None:
        if self._loading or self._current_dlg_row < 0:
            return
        idx = self._cmb_pd_set.currentData()
        if idx is None or idx < 0 or idx >= len(self._current_pd_choices):
            return
        c = self._current_pd_choices[idx]
        c["pTag"] = self._edit_pd_ptag.text()
        coms = []
        for r in range(self._pd_table.rowCount()):
            txt = (self._pd_table.item(r, 0).text() if self._pd_table.item(r, 0) else "")
            try:
                oAns = int(self._pd_table.item(r, 1).text() if self._pd_table.item(r, 1) else "-1")
            except ValueError:
                oAns = -1
            try:
                oAct = int(self._pd_table.item(r, 2).text() if self._pd_table.item(r, 2) else "-1")
            except ValueError:
                oAct = -1
            coms.append({"text": txt, "oAns": oAns, "oAct": oAct, "iSet": idx, "extraD": ""})
        c["coms"] = coms
        self._serialize_dialog()

    def _on_attach_pd_set(self) -> None:
        """Create a new pd_ container and point the current node's oSet at it."""
        row = self._node_list.currentRow()
        if row < 0 or row >= len(self._current_nodes) or self._current_dlg_row < 0:
            return
        self._on_pd_set_add()          # appends container, updates combo
        new_idx = len(self._current_pd_choices) - 1
        self._current_nodes[row]["oSet"] = new_idx
        oset_cmb = self._flow_combos["oSet"]
        oset_cmb.addItem(f"{new_idx}  (pd_set)", new_idx)
        oset_cmb.setCurrentIndex(oset_cmb.findData(new_idx))
        self._serialize_dialog()
        self._pd_box.show()
        self._btn_attach_pd.hide()

    def _on_pd_set_add(self) -> None:
        if self._current_dlg_row < 0:
            return
        new_idx = len(self._current_pd_choices)
        self._current_pd_choices.append({
            "pd_id": new_idx, "pTag": "", "rect": [0, 0],
            "expand": True, "vars": 0, "coms": [],
        })
        self._serialize_dialog()
        self._cmb_pd_set.blockSignals(True)
        self._cmb_pd_set.addItem(f"Set {new_idx}  (pd_id={new_idx})", new_idx)
        self._cmb_pd_set.blockSignals(False)
        self._cmb_pd_set.setCurrentIndex(new_idx)

    def _on_pd_set_rem(self) -> None:
        idx = self._cmb_pd_set.currentData()
        if idx is None or idx < 0 or idx >= len(self._current_pd_choices):
            return
        # Remap nd_ oSet refs: refs == idx become -1; refs > idx are decremented
        for node in self._current_nodes:
            ref = node.get("oSet", -1)
            if ref == idx:
                node["oSet"] = -1
            elif ref > idx:
                node["oSet"] = ref - 1
        self._current_pd_choices.pop(idx)
        self._serialize_dialog()
        self._rebuild_pd_ui()
        self._rebuild_node_list(keep_row=self._node_list.currentRow())

    def _on_pd_choice_add(self) -> None:
        idx = self._cmb_pd_set.currentData()
        if idx is None or idx < 0 or idx >= len(self._current_pd_choices):
            return
        r = self._pd_table.rowCount()
        self._pd_table.insertRow(r)
        self._pd_table.setItem(r, 0, QTableWidgetItem(""))
        self._pd_table.setItem(r, 1, QTableWidgetItem("-1"))
        self._pd_table.setItem(r, 2, QTableWidgetItem("-1"))
        self._save_pd_form()

    def _on_pd_choice_rem(self) -> None:
        row = self._pd_table.currentRow()
        if row < 0:
            return
        self._pd_table.removeRow(row)
        self._save_pd_form()

    # ── Other slots ───────────────────────────────────────────────────────

    def _save_event_type(self) -> None:
        self._pm.set("event_type", self._cmb_event_type.currentText())

    def _on_build_event(self) -> None:
        dialog = EventBuilderDialog(self._pm.data, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        config = dialog.event_data()

        events = list(self._pm.data.get("events", []))
        photo_name = ""
        photos = list(self._pm.data.get("photos", []))
        photo_added = False
        photo_path = config["photo_path"]
        if photo_path:
            normalized_path = os.path.normcase(os.path.abspath(photo_path))
            existing_photo = next(
                (
                    photo for photo in photos
                    if photo.get("source")
                    and os.path.normcase(os.path.abspath(photo["source"])) == normalized_path
                ),
                None,
            )
            if existing_photo:
                photo_name = existing_photo.get("name", "")
                if not photo_name:
                    photo_name = suggest_photo_name(self._pm.get("id") or "event", photos)
                    existing_photo["name"] = photo_name
                    photo_added = True
            else:
                photo_name = suggest_photo_name(self._pm.get("id") or "event", photos)
                photos.append({
                    "name": photo_name,
                    "source": photo_path,
                    "position": "event",
                    "type": config["photo_type"],
                    "color": config["photo_color"],
                    "overwrite_type": "",
                    "overwrite_color": "",
                    "thumbnail": False,
                })
                photo_added = True

        dialog_data = build_event_dialog_data(
            config["dialog_id"],
            config["speaker"],
            config["prompt"],
            config["first_choice"],
            config["second_choice"],
            config["closing_line"],
            event_type=config["event_type"],
            photo_name=photo_name,
            sound_name=config["sound_name"],
        )
        events.append({
            "type": "dialog",
            "name": config["name"],
            "source": None,
            "content": json.dumps(dialog_data, ensure_ascii=False, indent=2),
        })

        if photo_added:
            self._pm.data["photos"] = photos
        self._pm.data["events"] = events
        self._pm.set("event_type", config["event_type"])
        self.refresh()
        dialog_row = sum(1 for event in events if event.get("type") == "dialog") - 1
        self._dlg_list.setCurrentRow(dialog_row)
        if photo_added:
            self.photos_changed.emit()
        _dlog(
            "EventWidget._on_build_event",
            f"Created {config['name']} (dialog ID {config['dialog_id']})",
        )
        show_info(
            self, "Event Created",
            f"Created dialog scene '{config['name']}'."
            + ("\nThe selected photo was registered and assigned to its reward choice."
               if photo_added else ""),
            tag="EventWidget._on_build_event",
        )

    # ── Refresh ───────────────────────────────────────────────────────────

    def _rebuild_lists(self) -> None:
        events: list = self._pm.data.get("events", [])
        bgs  = [e for e in events if e.get("type") == "background"]
        ovs  = [e for e in events if e.get("type") == "overlay"]
        snds = [e for e in events if e.get("type") == "sound"]
        dlgs = [e for e in events if e.get("type") == "dialog"]

        self._bg_list.clear()
        for e in bgs:
            item = QListWidgetItem(e.get("name", ""))
            item.setData(Qt.ItemDataRole.UserRole, e.get("source", ""))
            src = e.get("source", "")
            if src:
                from modules.image_utils import check_image_size
                msg = check_image_size(src, max_size=(2024, 1152))
                if msg:
                    item.setText(f"\u26a0 {e.get('name', '')}")
                    item.setToolTip(f"{os.path.basename(src)} {msg}.")
            self._bg_list.addItem(item)

        self._ov_list.clear()
        for e in ovs:
            item = QListWidgetItem(e.get("name", ""))
            item.setData(Qt.ItemDataRole.UserRole, e.get("source", ""))
            self._ov_list.addItem(item)

        self._snd_list.clear()
        for e in snds:
            item = QListWidgetItem(e.get("name", ""))
            item.setData(Qt.ItemDataRole.UserRole, e.get("source", ""))
            self._snd_list.addItem(item)

        self._dlg_list.clear()
        self._node_list.clear()
        self._current_nodes = []
        self._current_pd_choices = []
        self._current_dlg_meta = {}
        self._current_dlg_row = -1
        self._btn_graph_toggle.setEnabled(False)
        self._btn_test.setEnabled(False)
        self._meta_box.hide()
        self._pd_box.hide()
        for e in dlgs:
            self._dlg_list.addItem(e.get("name", ""))
        # Clear stale node detail panel so previous pack's data doesn't linger
        self._cmb_tag.blockSignals(True)
        self._cmb_tag.setCurrentIndex(0)
        self._cmb_tag.blockSignals(False)
        self._edit_text.blockSignals(True)
        self._edit_text.setPlainText("")
        self._edit_text.blockSignals(False)
        self._edit_extra.blockSignals(True)
        self._edit_extra.setText("")
        self._edit_extra.blockSignals(False)
        for cmb in self._flow_combos.values():
            cmb.blockSignals(True)
            cmb.clear()
            cmb.addItem("-1  (none)", -1)
            cmb.blockSignals(False)
        self._var_table.blockSignals(True)
        self._var_table.setRowCount(0)
        self._var_table.blockSignals(False)
        self._clear_cmd_preview()

    def refresh(self) -> None:
        et = self._pm.get("event_type", "normal")
        idx = self._cmb_event_type.findText(et)
        self._cmb_event_type.blockSignals(True)
        self._cmb_event_type.setCurrentIndex(idx if idx >= 0 else 0)
        self._cmb_event_type.blockSignals(False)
        self._reload_scene_templates()
        self._rebuild_lists()
        # Pack-level custom sounds are a Snapshot/Naughty Nightmares feature only
        game = self._pm.data.get("game", "snapshot")
        self._tabs.setTabVisible(self._snd_tab_index, game != "lewdshores")
        # Switch to first populated sub-tab
        events: list = self._pm.data.get("events", [])
        has_bg  = any(e.get("type") == "background" for e in events)
        has_ov  = any(e.get("type") == "overlay"    for e in events)
        has_dlg = any(e.get("type") == "dialog"     for e in events)
        if has_bg:
            self._tabs.setCurrentIndex(0)
        elif has_ov:
            self._tabs.setCurrentIndex(1)
        elif has_dlg:
            self._tabs.setCurrentIndex(self._snd_tab_index + 1)
