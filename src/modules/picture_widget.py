"""Picture Widget — add, remove, preview, manage overlay and texture slots."""

import math
import os
import shutil
from typing import TYPE_CHECKING

from PyQt6.QtWidgets import ( #type: ignore
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QScrollArea, QListWidget, QListWidgetItem, QComboBox,
    QCheckBox, QFileDialog, QSplitter, QGroupBox, QFormLayout,
    QLineEdit, QSizePolicy,
)
from PyQt6.QtGui import QPixmap, QIcon #type: ignore
from PyQt6.QtGui import QPixmap, QIcon #type: ignore
from PyQt6.QtCore import Qt, QSize #type: ignore

from app_debug import dlog as _dlog
from modules.image_utils import ASSET_FILTER, load_pixmap
from modules.tooltips import set_tip
from ui.image_viewer import attach_viewer
from modules.ai_image_gen import open_ai_generate_dialog
from modules.position_rules import position_mismatch
from ui.dialogs import show_file_removal_choice, show_confirm

if TYPE_CHECKING:
    from modules.pack_manager import PackManager


def get_rare_photo_warning(pack_data: dict) -> str | None:
    """Return a warning message when more Snapshot photos are marked 'rare' than the
    game allows (limit = ceil(photoCount / 10)); excess ones are silently downgraded
    to 'none' by the game, so this is advisory only, not export-blocking."""
    photos = pack_data.get("photos", [])
    total = len(photos)
    if total == 0:
        return None
    limit = math.ceil(total / 10)
    rare_count = sum(1 for p in photos if p.get("color") == "rare")
    if rare_count <= limit:
        return None
    return (
        f"{rare_count} photo(s) are marked 'rare', but this pack only allows {limit} "
        f"(ceil({total} photos / 10)).\n"
        "Excess rare photos will be silently downgraded to 'none' by the game."
    )

# ── Value tables ─────────────────────────────────────────────────────────────

SNAPSHOT_POSITIONS = [
    ("upskirt", "Upskirt Shot"), 
    ("jogger", "Jogger Photo"), 
    ("xray", "X-Ray Upskirt"),
    ("xJogger", "X-Ray Jogger"), 
    ("xBench", "X-Ray Bench"),
    ("xBar", "X-Ray Bar Photo (X-Ray Barstool)"),
    ("bench", "Bench Photo"), 
    ("bar", "Bar Photo (Barstool)"),
    ("photoBooth", "Photo Booth"),
    ("flasher", "Flasher (Yoruko Task)"), 
    ("window", "Window (Yoruko Task)"),
    ("angry", "Busted Photo"), 
    ("police", "Police Upskirt"),
    ("xPolice", "Police X-ray Shot"), 
    ("remote", "Signal Hijacker Upskirt"),
    ("rPolice", "Signal Hijacker Police"), 
    ("rJogger", "Signal Hijacker Jogger"),
    ("rBench", "Signal Hijacker Bench"), 
    ("event", "City Event Photo"),
    ("hypno", "Love Lens Photo"),
]

_DISPLAY_SIZES = [("Standard", 48), ("Large", 80), ("Very Large", 120)]

LEWD_POSITIONS = [
    ("beachBack", "Beach Back"), ("beachFront", "Beach Front"),
    ("exposedBack", "Exposed Back"), ("exposedFront", "Exposed Front"),
    ("wc", "WC"), ("shower", "Shower"), ("yoga", "Yoga"),
    ("mermaid", "Mermaid"), ("police", "Lifeguard"), ("sPolice", "Sitting Lifeguard"),
    ("angry", "Busted"), ("booth", "Booth"), ("underwater", "Underwater"),
]

SNAPSHOT_TYPES = [
    "plain", "stripes", "dots", "frill", "kinky", "none", "plug", "piercing",
    "cum", "nude", "flashing", "sex", "topless", "dildo", "mastubrate",
    "front", "back", "goth",
]

LEWD_TYPES = [
    "butt view", "back view", "front view", "changing", "cameltoe", "flashing",
    "yoga", "mermaid", "booth", "none",
]

SNAPSHOT_COLORS = [
    "pink", "blue", "black", "white", "red", "green", "yellow", "orange",
    "purple", "gray", "brown", "cyan", "none", "wet", "rare", "police",
]

LEWD_SPECIALS = [
    "none", "side boob", "loose top", "topless", "nipple slip", "nipple view",
    "nipple exposed", "plug", "wet fabric", "kinky", "pussy exposed",
    "pussy view", "insert finger", "grabbing",
]

# Naughty Nightmares-specific suggested Position/Type/Color lists — a distinct,
# horror-themed vocabulary, not the base Snapshot! list with extras appended.
# Positions are the exact, 100%-confirmed `AllowedPositions` HashSet membership
# recovered by decompiling `ModPhotoLoader..cctor` in Ghidra (see
# docs/NaughtyNightmares_BonusPack_Analysis.md §8.2.2); types/colors are the same
# confirmed `AllowedTypes`/`AllowedColors` HashSet membership from that section.
# Combos stay editable either way.
NAUGHTY_NIGHTMARES_POSITIONS = [
    ("ghostHands", "Ghost Hands"), ("demon", "Demon"), ("psycho", "Psycho"),
    ("bench", "Bench Photo"), ("benchPsycho", "Bench Psycho"), ("boss", "Boss"),
]

NAUGHTY_NIGHTMARES_TYPES = [
    "plain", "stripes", "dots", "nude", "kinky", "cum", "doll", "grabButt",
    "cultists", "horrorgirl", "mummy", "geisha", "goblin", "goblinqueen",
    "nurse", "vampires", "werewolves", "zombies", "sleepwalker", "witch",
    "demon", "slimegirl", "tentacle", "elf", "succubi", "goth", "nakedPsycho",
    "sleepwalkerBench", "grabBoob", "grabCrutch", "penetrate", "shorts",
    "panty", "sex", "pussyview", "mastubrate", "dildo", "frill", "topless",
    "flashing", "piercing", "plug", "plugcosplayer", "kimono", "front",
    "back", "cumAnal", "cumButt", "cumVag", "cumFace", "cumMouth",
    "doubleShot", "none",
]

NAUGHTY_NIGHTMARES_COLORS = [
    "pink", "white", "turquoise", "green", "normal", "slim", "busty",
    "police", "wet", "blue", "black", "rare", "nipple", "brown", "none",
]

OVERLAY_SLOTS = [
    ("overlayStart", "Overlay – Start"),
    ("overlayBoob", "Overlay – Grabbing Breasts"),
    ("overlayPussy", "Overlay – Grabbing Vagina"),
    ("overlayButt", "Overlay – Grabbing Butt"),
    ("overlayVaginalStart", "Overlay – Starting vaginal penetration"),
    ("overlayVaginalPenetration", "Overlay – During vaginal penetration"),
    ("overlayVaginalCum", "Overlay – Cum during vaginal penetration"),
    ("overlayAnalStart", "Overlay – Starting anal penetration"),
    ("overlayAnalPenetration", "Overlay – During anal penetration"),
    ("overlayAnalCum", "Overlay – Cum during anal penetration"),
]

TEXTURE_SLOTS = [
    ("body", "Body / skin"),
    ("bodyVagCum", "Body with cum (vagina)"),
    ("bodyAnalCum", "Body with cum (anus)"),
    ("bodyButtCum", "Body with cum (butt)"),
    ("face", "Face"),
    ("faceCumOnFace", "Face with cum (on face)"),
    ("faceCumInMouth", "Face with cum (in mouth)"),
    ("droppedClothTexture", "Dropped Ground Clothes (optional)"),
    ("bodyBraTextures", "Body wearing bra (multi)"),
    ("droppedBraTextures", "Bra dropped on ground (multi)"),
    ("pantyTexture", "Panty (multi)"),
]


class PictureWidget(QWidget):
    """Main photos tab — list of images with per-image trait assignment."""

    def __init__(self, pack_manager: "PackManager") -> None:
        super().__init__()
        self._pm = pack_manager
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        # Compact toolbar — buttons sit left, size selector and count sit right
        toolbar = QHBoxLayout()
        toolbar.setSpacing(4)
        self._btn_add = QPushButton("Add…")
        self._btn_add.setFixedWidth(80)
        self._btn_add.clicked.connect(self._on_add_images)
        set_tip(self._btn_add, "photo_add")
        self._btn_remove = QPushButton("Remove")
        self._btn_remove.setFixedWidth(70)
        self._btn_remove.clicked.connect(self._on_remove_selected)
        set_tip(self._btn_remove, "photo_remove")
        self._btn_ai = QPushButton("AI Generate…")
        self._btn_ai.setFixedWidth(100)
        self._btn_ai.clicked.connect(self._on_ai_generate)
        self._btn_naming_help = QPushButton("Naming Conventions…")
        self._btn_naming_help.setFixedWidth(150)
        self._btn_naming_help.clicked.connect(self._on_show_naming_conventions)
        self._btn_preprocess = QPushButton("Preprocess…")
        self._btn_preprocess.setFixedWidth(100)
        self._btn_preprocess.setToolTip(
            "Resize/compress selected photos (or all photos, if none selected) on disk.")
        self._btn_preprocess.clicked.connect(self._on_preprocess_images)
        self._btn_flag_wrong = QPushButton("Flag as Wrong…")
        self._btn_flag_wrong.setFixedWidth(110)
        self._btn_flag_wrong.setToolTip(
            "Mark the selected photo as wrongly defined with corrected values, for the issue report.")
        self._btn_flag_wrong.clicked.connect(self._on_flag_wrong)
        self._btn_flag_wrong.setEnabled(False)
        self._lbl_count = QLabel("0 images")
        self._cmb_display_size = QComboBox()
        for label, _ in _DISPLAY_SIZES:
            self._cmb_display_size.addItem(label)
        self._cmb_display_size.currentIndexChanged.connect(self._on_display_size_changed)
        toolbar.addWidget(self._btn_add)
        toolbar.addWidget(self._btn_remove)
        toolbar.addWidget(self._btn_ai)
        toolbar.addWidget(self._btn_naming_help)
        toolbar.addWidget(self._btn_preprocess)
        toolbar.addWidget(self._btn_flag_wrong)
        toolbar.addStretch()
        toolbar.addWidget(QLabel("Size:"))
        toolbar.addWidget(self._cmb_display_size)
        toolbar.addSpacing(8)
        toolbar.addWidget(self._lbl_count)
        root.addLayout(toolbar)

        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(4)
        filter_bar.addWidget(QLabel("Filter:"))
        self._edit_filter = QLineEdit()
        self._edit_filter.setPlaceholderText("Filter by filename, position, type or color…")
        self._edit_filter.setClearButtonEnabled(True)
        self._edit_filter.textChanged.connect(self._rebuild_list)
        filter_bar.addWidget(self._edit_filter, 1)
        root.addLayout(filter_bar)

        # Splitter: list left, detail + preview right
        splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(splitter, 1)

        # Photo list — narrow column; supports multi-selection
        self._list = QListWidget()
        self._list.setMinimumWidth(160)
        self._list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self._list.itemSelectionChanged.connect(self._on_selection_changed)
        splitter.addWidget(self._list)
        # Maps visible list rows -> indices into pm.data["photos"] when a filter is active.
        self._row_to_index: list[int] = []

        # Right panel
        right = QWidget()
        right_layout = QHBoxLayout(right)
        right_layout.setContentsMargins(4, 0, 0, 0)
        right_layout.setSpacing(6)

        # Detail form
        detail_group = QGroupBox("Image Properties")
        form = QFormLayout(detail_group)

        self._cmb_position = QComboBox()
        self._cmb_position.setEditable(True)
        self._cmb_position.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        set_tip(self._cmb_position, "photo_position")
        self._cmb_type = QComboBox()
        self._cmb_type.setEditable(True)
        self._cmb_type.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        set_tip(self._cmb_type, "photo_type")
        self._cmb_color_special = QComboBox()
        self._cmb_color_special.setEditable(True)
        self._cmb_color_special.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        set_tip(self._cmb_color_special, "photo_color")

        self._chk_overwrite_type = QCheckBox("Overwrite Type")
        self._edit_overwrite_type = QLineEdit()
        self._edit_overwrite_type.setPlaceholderText("Custom label…")
        self._chk_overwrite_color = QCheckBox("Overwrite Color/Special")
        self._edit_overwrite_color = QLineEdit()
        self._edit_overwrite_color.setPlaceholderText("Custom label…")
        self._chk_thumbnail = QCheckBox("Use as Thumbnail")

        # hypnoType — only meaningful when position=hypno
        self._lbl_hypno_type = QLabel("Love Lens Type:")
        self._cmb_hypno_type = QComboBox()
        self._cmb_hypno_type.addItems([
            "", "topless", "nude", "cumMouth", "cumFace", "cumButt", "cumVag", "cumAnal",
        ])
        set_tip(self._cmb_hypno_type, "photo_hypno_type")
        set_tip(self._lbl_hypno_type, "photo_hypno_type")

        # Which declared Pack Part (multi-ini) this photo belongs to — hidden unless
        # the pack has at least one declared part (see Pack Info > Identity > Parts).
        self._lbl_part = QLabel("Belongs to Part:")
        self._cmb_part = QComboBox()
        set_tip(self._cmb_part, "photo_part")
        set_tip(self._lbl_part, "photo_part")

        form.addRow("Position:", self._cmb_position)
        form.addRow("Type:", self._cmb_type)
        form.addRow(self._chk_overwrite_type, self._edit_overwrite_type)
        form.addRow("Color / Special:", self._cmb_color_special)
        form.addRow(self._chk_overwrite_color, self._edit_overwrite_color)
        form.addRow(self._lbl_hypno_type, self._cmb_hypno_type)
        form.addRow(self._lbl_part, self._cmb_part)
        form.addRow("", self._chk_thumbnail)

        self._lbl_multi = QLabel("Thumbnail cannot be set for multiple images.")
        self._lbl_multi.setVisible(False)
        form.addRow("", self._lbl_multi)

        # currentTextChanged (not currentIndexChanged) so typed custom tokens
        # (not in the predefined list, e.g. a Naughty Nightmares alias like
        # "ghostHands") also persist, not just dropdown picks.
        self._cmb_position.currentTextChanged.connect(self._on_position_changed)
        self._cmb_position.currentTextChanged.connect(self._on_trait_changed)
        self._cmb_type.currentTextChanged.connect(self._on_trait_changed)
        self._cmb_color_special.currentTextChanged.connect(self._on_trait_changed)
        self._cmb_hypno_type.currentIndexChanged.connect(self._on_trait_changed)
        self._chk_overwrite_type.toggled.connect(self._on_trait_changed)
        self._edit_overwrite_type.textChanged.connect(self._on_trait_changed)
        self._chk_overwrite_color.toggled.connect(self._on_trait_changed)
        self._edit_overwrite_color.textChanged.connect(self._on_trait_changed)
        self._chk_thumbnail.toggled.connect(self._on_trait_changed)
        self._cmb_part.currentIndexChanged.connect(self._on_part_changed)

        right_layout.addWidget(detail_group, 1)

        # Preview
        preview_group = QGroupBox("Preview")
        preview_layout = QVBoxLayout(preview_group)
        self._preview_label = QLabel()
        self._preview_label.setObjectName("imagePlaceholder")
        self._preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_label.setMinimumSize(256, 256)
        self._preview_label.setText("No image selected")
        preview_layout.addWidget(self._preview_label)
        self._preview_path: str = ""
        attach_viewer(self._preview_label, lambda: self._preview_path)
        right_layout.addWidget(preview_group, 1)

        splitter.addWidget(right)
        splitter.setSizes([200, 800])

        self._set_detail_enabled(False)

    # ── Slots ─────────────────────────────────────────────────────────────

    def _on_add_images(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select Images", "", ASSET_FILTER
        )
        if not paths:
            return
        self._edit_filter.clear()
        self._add_image_paths(paths, auto_detect_position=True)

    def _on_show_naming_conventions(self) -> None:
        from ui.dialogs import show_info
        lines = [
            f"{val}_...  ->  {label}"
            for val, label in self._current_positions()
        ]
        show_info(
            self, "Position Filename Naming Conventions",
            "Name a photo file starting with one of these prefixes (case-insensitive, "
            "followed by an underscore) to auto-preselect its Position when added:\n\n"
            + "\n".join(lines),
            tag="PictureWidget._on_show_naming_conventions",
        )

    def _on_ai_generate(self) -> None:
        game = self._pm.get("game")
        if game == "lewdshores":
            wtype = "photos_lewdshores"
        elif game == "naughtynightmares":
            wtype = "photos_naughtynightmares"
        else:
            wtype = "photos"
        open_ai_generate_dialog(self, wtype, self._on_ai_accepted, output_dir=None)

    def _on_preprocess_images(self) -> None:
        from PyQt6.QtWidgets import QInputDialog, QMessageBox #type: ignore
        from ui.dialogs import show_info

        selected_rows = [
            self._row_to_index[self._list.row(item)]
            for item in self._list.selectedItems()
            if 0 <= self._list.row(item) < len(self._row_to_index)
        ]
        photos: list = self._pm.data.get("photos", [])
        targets = [photos[r] for r in selected_rows] if selected_rows else list(photos)
        if not targets:
            show_info(self, "Preprocess Images", "No photos in this pack.",
                      tag="PictureWidget._on_preprocess_images")
            return

        max_width, ok = QInputDialog.getInt(
            self, "Preprocess Images", "Max width in pixels (0 = no limit):",
            0, 0, 8192, 1)
        if not ok:
            return
        max_height, ok = QInputDialog.getInt(
            self, "Preprocess Images", "Max height in pixels (0 = no limit):",
            0, 0, 8192, 1)
        if not ok:
            return
        quality, ok = QInputDialog.getInt(
            self, "Preprocess Images", "JPEG/PNG quality (1-100, 100 = no recompression):",
            85, 1, 100, 1)
        if not ok:
            return

        if not show_confirm(
            self, "Preprocess Images",
            f"This will resize/compress {len(targets)} image file(s) on disk in place.\n"
            "This cannot be undone. Continue?",
            tag="PictureWidget._on_preprocess_images"):
            return

        from modules.image_preprocess import preprocess_image_file
        changed = 0
        for photo in targets:
            src = photo.get("source")
            if src and preprocess_image_file(
                src, max_width or None, max_height or None, quality):
                changed += 1
        self._rebuild_list()
        show_info(self, "Preprocess Images", f"{changed} of {len(targets)} image(s) updated.",
                  tag="PictureWidget._on_preprocess_images")

    def update_ai_availability(self) -> None:
        """Hide the AI Generate button when no diffusion plugin is available."""
        from modules.ai_image_gen import has_any_backend
        self._btn_ai.setVisible(has_any_backend())

    def _on_ai_accepted(self, type_map: dict) -> None:
        default_type = "none" if self._pm.get("game") == "lewdshores" else "plain"
        self._edit_filter.clear()
        # Move selected images from temp into the pack folder right away.
        pack_path = self._pm.current_path
        pack_dir = os.path.dirname(pack_path) if pack_path else None
        if pack_dir:
            relocated: dict[str, tuple[str, str]] = {}
            for src, tags in type_map.items():
                dest = os.path.join(pack_dir, os.path.basename(src))
                if os.path.exists(src) and not os.path.exists(dest):
                    import shutil
                    shutil.move(src, dest)
                relocated[dest if os.path.exists(dest) else src] = tags
            type_map = relocated
        by_type: dict[tuple[str, str], list[str]] = {}
        for path, (pos_key, mod_key) in type_map.items():
            by_type.setdefault((pos_key or "upskirt", mod_key or default_type), []).append(path)
        first_new = len(self._pm.data.get("photos", []))
        for (pos, mod), paths in by_type.items():
            self._add_image_paths(paths, pos, mod)
        # Auto-select the newly added items so Image Properties fills immediately
        new_count = len(self._pm.data.get("photos", []))
        if new_count > first_new:
            self._list.clearSelection()
            for i in range(first_new, new_count):
                item = self._list.item(i)
                if item:
                    item.setSelected(True)
            self._list.setCurrentRow(first_new)

    def _detect_position_from_filename(self, path: str) -> str | None:
        """Match a `<position_value>_` filename prefix (case-insensitive) against
        the current game's position list, e.g. `upskirt_00010.png` -> "upskirt"."""
        name = os.path.basename(path).lower()
        for val, _label in self._current_positions():
            if name.startswith(f"{val.lower()}_"):
                return val
        return None

    def _add_image_paths(self, paths: list, position: str = "upskirt",
                         photo_type: str = "plain",
                         auto_detect_position: bool = False) -> None:
        existing_sources = {p.get("source") for p in self._pm.data.get("photos", [])}
        for path in paths:
            if path in existing_sources:
                continue
            photos: list = self._pm.data.setdefault("photos", [])
            pack_id = self._pm.get("id") or "photo"
            name = f"{pack_id}{len(photos) + 1}"
            pos = position
            if auto_detect_position:
                pos = self._detect_position_from_filename(path) or position
            photos.append({
                "name": name,
                "source": path,
                "position": pos,
                "type": photo_type,
                "color": "white",
                "overwrite_type": "",
                "overwrite_color": "",
                "thumbnail": False,
            })
        self._rebuild_list()
        _dlog("PictureWidget._add_image_paths", f"Added {len(paths)} images")

    def _on_remove_selected(self) -> None:
        rows = sorted(
            [self._list.row(item) for item in self._list.selectedItems()],
            reverse=True,
        )
        if not rows:
            return
        photos: list = self._pm.data.get("photos", [])
        for row in rows:
            if not (0 <= row < len(self._row_to_index)):
                continue
            row = self._row_to_index[row]
            if not (0 <= row < len(photos)):
                continue
            source = photos[row].get("source")
            if source and os.path.isfile(source):
                choice = show_file_removal_choice(
                    self, "Remove Image",
                    f"Remove '{os.path.basename(source)}' from the pack.\n\n"
                    "What should happen to the image file on disk?",
                    tag="PictureWidget._on_remove_selected",
                )
                if choice == "cancel":
                    continue
                if choice == "delete":
                    try:
                        os.remove(source)
                    except OSError as exc:
                        _dlog("PictureWidget._on_remove_selected", f"delete failed: {exc}")
                elif choice == "move":
                    pack_path = self._pm.current_path
                    start_dir = os.path.dirname(pack_path) if pack_path else ""
                    dest_dir = QFileDialog.getExistingDirectory(
                        self, "Move Image To Folder Inside Pack", start_dir
                    )
                    if dest_dir:
                        try:
                            shutil.move(source, os.path.join(dest_dir, os.path.basename(source)))
                        except OSError as exc:
                            _dlog("PictureWidget._on_remove_selected", f"move failed: {exc}")
            self._pm.remove_photo(row)
        self._rebuild_list()

    def _on_selection_changed(self) -> None:
        selected = self._list.selectedItems()
        photos: list = self._pm.data.get("photos", [])
        if not selected:
            self._set_detail_enabled(False)
            self._btn_flag_wrong.setEnabled(False)
            self._preview_label.setText("No image selected")
            self._preview_label.setPixmap(QPixmap())
            return
        row = self._list.row(selected[0])
        if not (0 <= row < len(self._row_to_index)):
            self._set_detail_enabled(False)
            self._btn_flag_wrong.setEnabled(False)
            return
        row = self._row_to_index[row]
        if row < 0 or row >= len(photos):
            self._set_detail_enabled(False)
            self._btn_flag_wrong.setEnabled(False)
            return
        multi = len(selected) > 1
        self._set_detail_enabled(True, multi)
        self._btn_flag_wrong.setEnabled(not multi)
        self._load_detail(photos[row])
        self._load_preview(photos[row].get("source") if not multi else None)

    def _on_position_changed(self) -> None:
        """Show/hide hypnoType row based on whether position==hypno."""
        positions = self._current_positions()
        is_hypno = self._resolve_position_value(positions) == "hypno"
        self._lbl_hypno_type.setVisible(is_hypno)
        self._cmb_hypno_type.setVisible(is_hypno)

    def _resolve_position_value(self, positions) -> str | None:
        """Map the Position combo's current display text back to its internal
        value, matching against the known (value, label) list. Falls back to
        the raw typed text when it's a custom token not in the list — looking
        this up by text (not currentIndex()) because setCurrentText()/typed
        edits on an editable combo don't reliably update currentIndex()."""
        cur_text = self._cmb_position.currentText().strip()
        match = next((v for v, label in positions if label == cur_text), None)
        return match if match is not None else (cur_text or None)

    def _on_trait_changed(self) -> None:
        selected_rows = [
            self._row_to_index[self._list.row(item)]
            for item in self._list.selectedItems()
            if 0 <= self._list.row(item) < len(self._row_to_index)
        ]
        photos: list = self._pm.data.get("photos", [])
        if not selected_rows:
            return

        positions = self._current_positions()
        new_pos = self._resolve_position_value(positions)

        new_type = self._cmb_type.currentText().strip() or None
        new_special = self._cmb_color_special.currentText().strip() or None

        if new_special == "rare" and not self._confirm_rare_cap(selected_rows, photos):
            new_special = None
            self._revert_color_combo(photos[selected_rows[0]].get("color", ""))

        ht = self._cmb_hypno_type.currentText()
        ow_type = self._edit_overwrite_type.text() if self._chk_overwrite_type.isChecked() else ""
        ow_color = self._edit_overwrite_color.text() if self._chk_overwrite_color.isChecked() else ""

        for row in selected_rows:
            if row < 0 or row >= len(photos):
                continue
            photo = photos[row]
            if new_pos is not None:
                photo["position"] = new_pos
            if new_type is not None:
                photo["type"] = new_type
            if new_special is not None:
                photo["color"] = new_special
            if ht:
                photo["hypnoType"] = ht
            elif "hypnoType" in photo:
                del photo["hypnoType"]
            photo["overwrite_type"] = ow_type
            photo["overwrite_color"] = ow_color

        # Thumbnail only applies when exactly one photo is selected
        if len(selected_rows) == 1:
            photos[selected_rows[0]]["thumbnail"] = self._chk_thumbnail.isChecked()

    def _confirm_rare_cap(self, selected_rows: list, photos: list) -> bool:
        """Ask for confirmation when setting color='rare' on *selected_rows* would
        push the pack over the rare-photo cap (ceil(photo_count / 10)), Snapshot!
        and Naughty Nightmares Photos packs only. Returns True to proceed."""
        game = self._pm.get("game", "snapshot")
        pack_type = self._pm.get("pack_type", "photos")
        total = len(photos)
        if game not in ("snapshot", "naughtynightmares") or pack_type != "photos" or not total:
            return True
        limit = math.ceil(total / 10)
        selected_set = set(selected_rows)
        rare_outside_selection = sum(
            1 for i, p in enumerate(photos) if p.get("color") == "rare" and i not in selected_set
        )
        projected = rare_outside_selection + len(selected_rows)
        if projected <= limit:
            return True
        return show_confirm(
            self, "Rare Photo Cap",
            f"Setting color to 'rare' here would bring the total to {projected} rare photo(s), "
            f"but this pack only allows {limit} (ceil({total} photos / 10)).\n"
            "Excess rare photos will be silently downgraded to 'none' by the game.\n\n"
            "Set to 'rare' anyway?",
            tag="PictureWidget._on_trait_changed",
        )

    def _revert_color_combo(self, color: str) -> None:
        """Reset the Color/Special combo back to *color* without re-triggering
        _on_trait_changed, used when the user cancels a rare-cap confirmation."""
        self._cmb_color_special.blockSignals(True)
        idx = self._cmb_color_special.findText(color)
        if idx >= 0:
            self._cmb_color_special.setCurrentIndex(idx)
        else:
            self._cmb_color_special.setEditText(color)
        self._cmb_color_special.blockSignals(False)

    # ── Helpers ───────────────────────────────────────────────────────────

    def _current_positions(self):
        game = self._pm.get("game")
        if game == "lewdshores":
            positions = LEWD_POSITIONS
        elif game == "naughtynightmares":
            positions = NAUGHTY_NIGHTMARES_POSITIONS
        else:
            positions = SNAPSHOT_POSITIONS
        # Positions reserved for another Pack Type (e.g. "City Event Photo",
        # "Love Lens Photo") aren't offered unless that Pack Type is active.
        pack_type = self._pm.get("pack_type", "photos")
        return [(v, l) for v, l in positions if position_mismatch(v, pack_type) is None]

    def _current_types(self):
        game = self._pm.get("game")
        if game == "lewdshores":
            return LEWD_TYPES
        if game == "naughtynightmares":
            return NAUGHTY_NIGHTMARES_TYPES
        return SNAPSHOT_TYPES

    def _current_specials(self):
        game = self._pm.get("game")
        if game == "lewdshores":
            return LEWD_SPECIALS
        if game == "naughtynightmares":
            return NAUGHTY_NIGHTMARES_COLORS
        return SNAPSHOT_COLORS

    def _load_detail(self, photo: dict) -> None:
        positions = self._current_positions()
        types = self._current_types()
        specials = self._current_specials()

        self._cmb_position.blockSignals(True)
        self._cmb_type.blockSignals(True)
        self._cmb_color_special.blockSignals(True)

        self._cmb_position.clear()
        for val, label in positions:
            self._cmb_position.addItem(label, val)
        cur_pos = photo.get("position", "upskirt")
        idx = next((i for i, (v, _) in enumerate(positions) if v == cur_pos), -1)
        if idx >= 0:
            self._cmb_position.setCurrentIndex(idx)
        else:
            # Custom token not in the predefined list — show it verbatim via the
            # editable line-edit instead of silently falling back to index 0.
            self._cmb_position.setCurrentIndex(-1)
            self._cmb_position.setEditText(cur_pos)

        self._cmb_type.clear()
        for t in types:
            self._cmb_type.addItem(t)
        cur_type = photo.get("type", "plain")
        t_idx = types.index(cur_type) if cur_type in types else -1
        if t_idx >= 0:
            self._cmb_type.setCurrentIndex(t_idx)
        else:
            self._cmb_type.setCurrentIndex(-1)
            self._cmb_type.setEditText(cur_type)

        self._cmb_color_special.clear()
        for s in specials:
            self._cmb_color_special.addItem(s)
        cur_special = photo.get("color", specials[0])
        s_idx = specials.index(cur_special) if cur_special in specials else -1
        if s_idx >= 0:
            self._cmb_color_special.setCurrentIndex(s_idx)
        else:
            self._cmb_color_special.setCurrentIndex(-1)
            self._cmb_color_special.setEditText(cur_special)

        ow_type = photo.get("overwrite_type", "")
        self._chk_overwrite_type.setChecked(bool(ow_type))
        self._edit_overwrite_type.setText(ow_type)

        ow_color = photo.get("overwrite_color", "")
        self._chk_overwrite_color.setChecked(bool(ow_color))
        self._edit_overwrite_color.setText(ow_color)

        self._chk_thumbnail.setChecked(bool(photo.get("thumbnail", False)))

        self._cmb_hypno_type.blockSignals(True)
        cur_ht = photo.get("hypnoType", "")
        ht_idx = self._cmb_hypno_type.findText(cur_ht)
        self._cmb_hypno_type.setCurrentIndex(ht_idx if ht_idx >= 0 else 0)
        self._cmb_hypno_type.blockSignals(False)

        self._populate_part_combo(photo.get("part_title", ""))

        self._cmb_position.blockSignals(False)
        self._cmb_type.blockSignals(False)
        self._cmb_color_special.blockSignals(False)

        self._on_position_changed()

    def _populate_part_combo(self, current_part_title: str) -> None:
        """Fill the "Belongs to Part" combo with the pack's declared part titles
        (plus a leading "(Auto-assign)" option), hiding it entirely for single-ini
        packs with no declared parts."""
        from modules import pack_parts
        titles = pack_parts.get_part_titles(self._pm.data)
        has_parts = bool(titles)
        self._lbl_part.setVisible(has_parts)
        self._cmb_part.setVisible(has_parts)
        if not has_parts:
            return
        self._cmb_part.blockSignals(True)
        self._cmb_part.clear()
        self._cmb_part.addItem("(Auto-assign)", "")
        for title in titles:
            self._cmb_part.addItem(title, title)
        idx = self._cmb_part.findData(current_part_title) if current_part_title else 0
        self._cmb_part.setCurrentIndex(idx if idx >= 0 else 0)
        self._cmb_part.blockSignals(False)

    def refresh_parts(self) -> None:
        """Re-populate the "Belongs to Part" combo after the Identity tab's Parts
        list changed, without disturbing the current photo list selection."""
        selected = self._list.selectedItems()
        if len(selected) == 1:
            row = self._list.row(selected[0])
            photos: list = self._pm.data.get("photos", [])
            if 0 <= row < len(self._row_to_index) and self._row_to_index[row] < len(photos):
                self._populate_part_combo(photos[self._row_to_index[row]].get("part_title", ""))
                return
        self._populate_part_combo("")

    def _on_part_changed(self) -> None:
        selected_rows = [
            self._row_to_index[self._list.row(item)]
            for item in self._list.selectedItems()
            if 0 <= self._list.row(item) < len(self._row_to_index)
        ]
        photos: list = self._pm.data.get("photos", [])
        part_title = self._cmb_part.currentData()
        for row in selected_rows:
            if row < 0 or row >= len(photos):
                continue
            if part_title:
                photos[row]["part_title"] = part_title
            else:
                photos[row].pop("part_title", None)

    def _load_preview(self, path: str | None) -> None:
        self._preview_path = path or ""
        pix = load_pixmap(path) if path else QPixmap()
        if not pix.isNull():
            self._preview_label.setPixmap(
                pix.scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
            )
        else:
            self._preview_label.setPixmap(QPixmap())
            self._preview_label.setText(
                f"Cannot preview:\n{os.path.basename(path)}" if path else "No preview"
            )

    def _on_display_size_changed(self) -> None:
        self._rebuild_list()

    def _on_flag_wrong(self) -> None:
        selected = self._list.selectedItems()
        if len(selected) != 1:
            return
        row = self._list.row(selected[0])
        if not (0 <= row < len(self._row_to_index)):
            return
        row = self._row_to_index[row]
        photos: list = self._pm.data.get("photos", [])
        if not (0 <= row < len(photos)):
            return
        from modules.issue_report import FlagWrongDialog
        photo = photos[row]
        dlg = FlagWrongDialog(self, photo, self._current_positions(),
                              self._current_types(), self._current_specials())
        if dlg.exec() == dlg.DialogCode.Accepted:
            dlg.apply_to_photo()
            self._rebuild_list()

    def _rebuild_list(self) -> None:
        size_idx = self._cmb_display_size.currentIndex()
        _, icon_px = _DISPLAY_SIZES[size_idx]
        icon_size = QSize(icon_px, icon_px)
        self._list.setIconSize(icon_size)
        if size_idx > 0:
            self._list.setViewMode(QListWidget.ViewMode.IconMode)
            self._list.setResizeMode(QListWidget.ResizeMode.Adjust)
            self._list.setWrapping(True)
            self._list.setWordWrap(True)
            self._list.setSpacing(4)
        else:
            self._list.setViewMode(QListWidget.ViewMode.ListMode)
            self._list.setWrapping(False)
        photos: list = self._pm.data.get("photos", [])
        self._list.clear()
        filter_text = self._edit_filter.text().strip().lower() if hasattr(self, "_edit_filter") else ""
        pack_type = self._pm.get("pack_type", "photos")
        rare_exceeded = (
            self._pm.get("game", "snapshot") in ("snapshot", "naughtynightmares")
            and pack_type == "photos"
            and get_rare_photo_warning(self._pm.data) is not None
        )
        self._row_to_index = []
        for idx, photo in enumerate(photos):
            label = os.path.splitext(
                os.path.basename(photo.get("source") or photo.get("name", "")))[0]
            if filter_text:
                haystack = " ".join(str(photo.get(f, "")) for f in (
                    "name", "position", "type", "color", "overwrite_type", "overwrite_color",
                )) + " " + label
                if filter_text not in haystack.lower():
                    continue
            mismatch = position_mismatch(photo.get("position", ""), pack_type)
            is_excess_rare = rare_exceeded and photo.get("color") == "rare"
            pix = load_pixmap(photo.get("source")) if photo.get("source") else QPixmap()
            wrong_size = (
                not pix.isNull() and (pix.width(), pix.height()) != (1024, 1024)
                and pack_type == "photos"
            )
            final_name = photo.get("name", "")
            if final_name:
                src = photo.get("source") or ""
                ext = os.path.splitext(src)[1] or ".dat"
                label = f"{label}  \u2192 {final_name}{ext}"
            item = QListWidgetItem()
            if photo.get("issue_flag") or mismatch or is_excess_rare or wrong_size:
                item.setText(f"\u26a0 {label}")
                tooltips = []
                if photo.get("issue_flag"):
                    note = photo.get("issue_note", "").strip()
                    tooltips.append(
                        f"Flagged as wrong: {note}" if note else "Flagged as wrong.")
                if mismatch:
                    tooltips.append(
                        f"Position '{photo.get('position')}' is reserved for Pack Type "
                        f"'{mismatch}', not the current pack's Pack Type.")
                if is_excess_rare:
                    tooltips.append(
                        "More photos are marked 'rare' than this pack allows; excess ones "
                        "will be silently downgraded to 'none' by the game.")
                if wrong_size:
                    tooltips.append(
                        f"Image is {pix.width()}\u00d7{pix.height()}, but regular photos "
                        "must be exactly 1024\u00d71024.")
                if tooltips:
                    item.setToolTip("\n".join(tooltips))
            else:
                item.setText(label)
            if not pix.isNull():
                item.setIcon(QIcon(pix.scaled(
                    icon_size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )))
            self._list.addItem(item)
            self._row_to_index.append(idx)
        self._lbl_count.setText(f"{len(self._row_to_index)} of {len(photos)} images")

    def _set_detail_enabled(self, enabled: bool, multi: bool = False) -> None:
        for w in (self._cmb_position, self._cmb_type, self._cmb_color_special,
                  self._chk_overwrite_type, self._edit_overwrite_type,
                  self._chk_overwrite_color, self._edit_overwrite_color,
                  self._cmb_hypno_type, self._cmb_part):
            w.setEnabled(enabled)
        if not enabled:
            self._lbl_hypno_type.setVisible(False)
            self._cmb_hypno_type.setVisible(False)
        self._chk_thumbnail.setEnabled(enabled and not multi)
        self._lbl_multi.setVisible(enabled and multi)

    def refresh(self) -> None:
        self._rebuild_list()
        self._set_detail_enabled(False)
        self._preview_label.setText("No image selected")
        self._preview_label.setPixmap(QPixmap())
        self.refresh_parts()
