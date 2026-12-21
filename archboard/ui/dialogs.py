"""Material Design 3 Dialogs: ExportDialog, ConflictResolutionDialog, SettingsDialog, and DriveFolderPickerDialog."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from archboard.config import AppSettings
from archboard.core.models import BoardDocument
from archboard.core.updater import (
    AppUpdateController,
    ReleaseInfo,
    current_version_label,
    is_frozen_exe,
)
from archboard.i18n import tr
from archboard.sync.drive_client import DriveClient, DriveEntry
from archboard.sync.oauth import GoogleOAuthManager, OAuthConfigurationError
from archboard.themes import CANVAS_BACKGROUNDS
from archboard.ui.icons import make_bg_chip_icon, make_tool_icon
from archboard.ui.material_widgets import MaterialDropdown, MaterialStepper


class ExportDialog(QDialog):
    """Export dialog supporting Vector PDF, Hi-Res PNG (1x-4x), .wboard ZIP, and 4 scopes."""

    def __init__(
        self,
        doc: BoardDocument,
        has_selection: bool,
        dark_mode: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.doc = doc
        self.setWindowTitle(tr("export.title"))
        self.resize(540, 520)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        fmt_box = QGroupBox(tr("export.format"))
        fmt_lay = QVBoxLayout(fmt_box)
        self.fmt_group = QButtonGroup(self)
        self.rb_pdf = QRadioButton(tr("export.fmt_pdf"))
        self.rb_png = QRadioButton(tr("export.fmt_png"))
        self.rb_wboard = QRadioButton(tr("export.fmt_wboard"))
        self.rb_pdf.setChecked(True)
        for rb in (self.rb_pdf, self.rb_png, self.rb_wboard):
            self.fmt_group.addButton(rb)
            fmt_lay.addWidget(rb)
            rb.toggled.connect(self._update_controls)
        layout.addWidget(fmt_box)

        self.scope_box = QGroupBox(tr("export.scope"))
        scope_lay = QVBoxLayout(self.scope_box)
        self.scope_group = QButtonGroup(self)
        self.rb_all = QRadioButton(tr("export.scope_all"))
        self.rb_viewport = QRadioButton(tr("export.scope_viewport"))
        self.rb_frames = QRadioButton(tr("export.scope_frames"))
        self.rb_selection = QRadioButton(tr("export.scope_selection"))
        self.rb_all.setChecked(True)

        frames = doc.frames()
        self.rb_frames.setEnabled(len(frames) > 0)
        self.rb_selection.setEnabled(has_selection)

        for rb in (self.rb_all, self.rb_viewport, self.rb_frames, self.rb_selection):
            self.scope_group.addButton(rb)
            scope_lay.addWidget(rb)
            rb.toggled.connect(self._update_controls)

        self.frame_list = QListWidget()
        self.frame_list.setMaximumHeight(120)
        for f in frames:
            it = QListWidgetItem(str(f.data.get("title", "Frame")))
            it.setData(Qt.ItemDataRole.UserRole, f.id)
            it.setCheckState(Qt.CheckState.Checked)
            self.frame_list.addItem(it)
        scope_lay.addWidget(self.frame_list)
        layout.addWidget(self.scope_box)

        opt_row = QHBoxLayout()
        self.scale_lbl = QLabel(tr("export.scale"))
        self.scale_combo = MaterialDropdown(pill_style=False, dark_mode=dark_mode)
        self.scale_combo.setMinimumWidth(140)
        for label, val in (("1x", 1.0), ("2x (HD)", 2.0), ("3x (Ultra)", 3.0), ("4x (Print)", 4.0)):
            self.scale_combo.addItem(label, val)
        self.scale_combo.setCurrentIndex(1)
        opt_row.addWidget(self.scale_lbl)
        opt_row.addWidget(self.scale_combo)
        opt_row.addStretch()
        from archboard.ui.material_widgets import MaterialSwitch

        self.bg_cb = MaterialSwitch(checked=True, dark_mode=dark_mode)
        self.bg_lbl = QLabel(tr("export.include_bg"))
        opt_row.addWidget(self.bg_cb)
        opt_row.addWidget(self.bg_lbl)
        layout.addLayout(opt_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton(tr("common.cancel"))
        btn_cancel.setObjectName("SecondaryBtn")
        btn_cancel.setFixedHeight(38)
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        btn_go = QPushButton(tr("export.export_btn"))
        btn_go.setObjectName("PrimaryBtn")
        btn_go.setFixedHeight(38)
        btn_go.clicked.connect(self.accept)
        btn_row.addWidget(btn_go)
        layout.addLayout(btn_row)

        self._update_controls()

    def _update_controls(self) -> None:
        is_wboard = self.rb_wboard.isChecked()
        is_png = self.rb_png.isChecked()
        self.scope_box.setEnabled(not is_wboard)
        self.frame_list.setVisible(not is_wboard and self.rb_frames.isChecked())
        self.scale_lbl.setVisible(is_png)
        self.scale_combo.setVisible(is_png)
        self.bg_cb.setVisible(not is_wboard)
        self.bg_lbl.setVisible(not is_wboard)

    def selected_format(self) -> str:
        if self.rb_png.isChecked():
            return "png"
        if self.rb_wboard.isChecked():
            return "wboard"
        return "pdf"

    def selected_scope(self) -> str:
        if self.rb_viewport.isChecked():
            return "viewport"
        if self.rb_frames.isChecked():
            return "frames"
        if self.rb_selection.isChecked():
            return "selection"
        return "all"

    def selected_frame_ids(self) -> list[str]:
        ids: list[str] = []
        for i in range(self.frame_list.count()):
            it = self.frame_list.item(i)
            if it.checkState() == Qt.CheckState.Checked:
                ids.append(str(it.data(Qt.ItemDataRole.UserRole)))
        return ids

    def png_scale(self) -> float:
        return float(self.scale_combo.currentData() or 2.0)

    def include_background(self) -> bool:
        return self.bg_cb.isChecked()


class ConflictResolutionDialog(QDialog):
    """Shows options to Smart Merge, Keep Local (+Conflict Copy), or Use Remote (+Conflict Copy)."""

    def __init__(self, local_doc: BoardDocument, remote_doc: BoardDocument, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("conflict.title"))
        self.resize(560, 320)
        self.choice: str = "cancel"

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        desc = QLabel(tr("conflict.desc"))
        desc.setWordWrap(True)
        layout.addWidget(desc)

        summary = QLabel(
            f"• Local: <b>{len(local_doc.active_items())}</b> items (rev {local_doc.revision}, {local_doc.updated_at[:19]})\n"
            f"• Google Drive: <b>{len(remote_doc.active_items())}</b> items (rev {remote_doc.revision}, {remote_doc.updated_at[:19]})"
        )
        summary.setObjectName("MutedLabel")
        layout.addWidget(summary)

        btn_merge = QPushButton(tr("conflict.merge"))
        btn_merge.setObjectName("PrimaryBtn")
        btn_merge.clicked.connect(lambda: self._pick("merge"))
        layout.addWidget(btn_merge)

        btn_local = QPushButton(tr("conflict.keep_local"))
        btn_local.setObjectName("SecondaryBtn")
        btn_local.clicked.connect(lambda: self._pick("keep_local"))
        layout.addWidget(btn_local)

        btn_remote = QPushButton(tr("conflict.keep_remote"))
        btn_remote.setObjectName("SecondaryBtn")
        btn_remote.clicked.connect(lambda: self._pick("keep_remote"))
        layout.addWidget(btn_remote)

        cancel_row = QHBoxLayout()
        cancel_row.addStretch()
        btn_cancel = QPushButton(tr("common.cancel"))
        btn_cancel.clicked.connect(self.reject)
        cancel_row.addWidget(btn_cancel)
        layout.addLayout(cancel_row)

    def _pick(self, choice: str) -> None:
        self.choice = choice
        self.accept()


class SettingsDialog(QDialog):
    """Material Design 3 Settings dialog with Segmented Pill Tabs, MaterialSwitch, MaterialDropdown, and MaterialStepper."""

    def __init__(
        self,
        settings: AppSettings,
        oauth: GoogleOAuthManager,
        parent=None,
        check_updates_callback=None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.oauth = oauth
        self._check_updates_callback = check_updates_callback
        self._dark = settings.theme == "dark"
        self.setWindowTitle(tr("settings.title"))
        self.resize(620, 560)

        from PySide6.QtWidgets import QStackedWidget
        from archboard.ui.material_widgets import MaterialSwitch

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(16)

        # Header title
        hdr_col = "#E8ECF2" if self._dark else "#1F242D"
        hdr = QLabel(tr("settings.title"))
        hdr.setStyleSheet(f"font-size: 18px; font-weight: 700; color: {hdr_col}; background: transparent;")
        layout.addWidget(hdr)

        # Material 3 Full-Width Segmented Pill Tab Bar (matches preview 100%)
        seg_bg = "#3A404B" if self._dark else "#E3E9F2"
        seg_bar = QFrame()
        seg_bar.setFixedHeight(44)
        seg_bar.setStyleSheet(f"QFrame {{ background-color: {seg_bg}; border-radius: 22px; }}")
        seg_lay = QHBoxLayout(seg_bar)
        seg_lay.setContentsMargins(4, 4, 4, 4)
        seg_lay.setSpacing(4)

        self.btn_tab_general = QPushButton(tr("settings.general").replace("&", "&&"))
        self.btn_tab_drive = QPushButton(tr("settings.drive").replace("&", "&&"))
        for b in (self.btn_tab_general, self.btn_tab_drive):
            b.setFixedHeight(36)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            seg_lay.addWidget(b, 1)
        layout.addWidget(seg_bar)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        # Page 1: Appearance & General
        gen_card = QFrame()
        gen_card.setObjectName("SettingsCard")
        form = QFormLayout(gen_card)
        form.setContentsMargins(20, 18, 20, 18)
        form.setVerticalSpacing(14)
        form.setHorizontalSpacing(18)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self.lang_combo = MaterialDropdown(pill_style=False, dark_mode=self._dark)
        self.lang_combo.setMinimumWidth(260)
        self.lang_combo.addItem("English (Default)", "en")
        self.lang_combo.addItem("Tiếng Việt", "vi")
        self.lang_combo.setCurrentIndex(0 if settings.language == "en" else 1)
        form.addRow(tr("settings.lang_label"), self.lang_combo)

        self.theme_combo = MaterialDropdown(pill_style=False, dark_mode=self._dark)
        self.theme_combo.setMinimumWidth(260)
        self.theme_combo.addItem("Light Mode (Soft Gray)", "light")
        self.theme_combo.addItem("Dark Mode (DarkGrey)", "dark")
        self.theme_combo.setCurrentIndex(0 if settings.theme == "light" else 1)
        form.addRow(tr("settings.theme_label"), self.theme_combo)

        self.bg_combo = MaterialDropdown(pill_style=False, dark_mode=self._dark)
        self.bg_combo.setMinimumWidth(260)
        for key in CANVAS_BACKGROUNDS:
            self.bg_combo.addItem(tr(f"bg.{key}"), key, icon=make_bg_chip_icon(key, size=18))
        idx = self.bg_combo.findData(settings.default_canvas_bg)
        if idx >= 0:
            self.bg_combo.setCurrentIndex(idx)
        form.addRow(tr("settings.bg_label"), self.bg_combo)

        sync_row = QHBoxLayout()
        sync_row.setSpacing(12)
        self.autosync_cb = MaterialSwitch(checked=settings.auto_sync_enabled, dark_mode=self._dark)
        self.debounce_stepper = MaterialStepper(
            minimum=2, maximum=60, step=1, value=settings.auto_sync_debounce_sec, suffix=" s", dark_mode=self._dark
        )
        sync_row.addWidget(self.autosync_cb)
        sync_row.addWidget(self.debounce_stepper)
        sync_row.addStretch()
        form.addRow(tr("settings.autosync"), sync_row)

        self.drive_root_edit = QLineEdit(settings.default_drive_root_name)
        self.drive_root_edit.setMinimumWidth(260)
        self.drive_root_edit.setFixedHeight(40)
        form.addRow(tr("settings.drive_root"), self.drive_root_edit)

        self.auto_update_cb = MaterialSwitch(checked=settings.auto_check_updates, dark_mode=self._dark)
        form.addRow(tr("settings.auto_update"), self.auto_update_cb)

        ver_row = QHBoxLayout()
        ver_row.setSpacing(12)
        muted_col = "#A6B0BF" if self._dark else "#555E6D"
        self.version_lbl = QLabel(f"ArchBoard {current_version_label()}")
        self.version_lbl.setStyleSheet(
            f"color: {muted_col}; font-size: 13px; font-weight: 600; background: transparent;"
        )
        ver_row.addWidget(self.version_lbl)
        ver_row.addStretch()
        self.btn_check_updates = QPushButton(tr("settings.check_updates"))
        self.btn_check_updates.setObjectName("SecondaryBtn")
        self.btn_check_updates.setFixedHeight(34)
        self.btn_check_updates.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_check_updates.setEnabled(self._check_updates_callback is not None)
        if self._check_updates_callback is not None:
            self.btn_check_updates.clicked.connect(self._on_check_updates_clicked)
        ver_row.addWidget(self.btn_check_updates)
        form.addRow(tr("settings.version_label"), ver_row)

        self.stack.addWidget(gen_card)

        # Page 2: Google Drive OAuth2
        drive_card = QFrame()
        drive_card.setObjectName("SettingsCard")
        dlay = QVBoxLayout(drive_card)
        dlay.setContentsMargins(20, 18, 20, 18)
        dlay.setSpacing(14)

        scope_row = QHBoxLayout()
        scope_row.setSpacing(12)
        scope_lbl = QLabel("Drive Scope:")
        scope_lbl.setStyleSheet(f"font-weight: 500; color: {hdr_col}; background: transparent;")
        scope_row.addWidget(scope_lbl)
        self.scope_combo = MaterialDropdown(pill_style=False, dark_mode=self._dark)
        self.scope_combo.setMinimumWidth(360)
        self.scope_combo.addItem("ArchBoard Folders — drive.file (Recommended)", "drive_file")
        self.scope_combo.addItem("Full Drive — drive (Advanced Protection OFF)", "drive_full")
        self.scope_combo.setCurrentIndex(1 if settings.drive_scope_mode == "drive_full" else 0)
        scope_row.addWidget(self.scope_combo, 1)
        dlay.addLayout(scope_row)

        # Clean Material 3 Status Card (never exposes raw Temp\_MEI PyInstaller paths!)
        self.oauth_status_card = QFrame()
        self.oauth_status_card.setObjectName("OAuthStatusCard")
        sc_lay = QVBoxLayout(self.oauth_status_card)
        sc_lay.setContentsMargins(16, 14, 16, 14)
        sc_lay.setSpacing(4)
        self.oauth_status_lbl = QLabel()
        self.oauth_status_lbl.setWordWrap(True)
        self.oauth_sub_lbl = QLabel()
        self.oauth_sub_lbl.setWordWrap(True)
        sc_lay.addWidget(self.oauth_status_lbl)
        sc_lay.addWidget(self.oauth_sub_lbl)
        dlay.addWidget(self.oauth_status_card)

        # Collapsible Advanced section (hidden by default when built-in OAuth is already ready)
        adv_row = QHBoxLayout()
        self.btn_toggle_adv = QPushButton("Advanced: Use custom client_secret.json...")
        self.btn_toggle_adv.setObjectName("SecondaryBtn")
        self.btn_toggle_adv.setFixedHeight(34)
        self.btn_toggle_adv.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_adv.clicked.connect(self._toggle_advanced_oauth)
        adv_row.addWidget(self.btn_toggle_adv)
        adv_row.addStretch()
        dlay.addLayout(adv_row)

        self.adv_oauth_box = QWidget()
        adv_lay = QVBoxLayout(self.adv_oauth_box)
        adv_lay.setContentsMargins(0, 4, 0, 0)
        adv_lay.setSpacing(10)

        import_row = QHBoxLayout()
        btn_import = QPushButton(tr("settings.import_secret"))
        btn_import.setObjectName("PrimaryBtn")
        btn_import.setFixedHeight(36)
        btn_import.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_import.clicked.connect(self._import_secret)
        import_row.addWidget(btn_import)
        import_row.addStretch()
        adv_lay.addLayout(import_row)

        guide = QTextEdit()
        guide.setReadOnly(True)
        guide.setPlainText(tr("settings.oauth_guide"))
        guide.setMaximumHeight(130)
        adv_lay.addWidget(guide)
        dlay.addWidget(self.adv_oauth_box)
        dlay.addStretch(1)

        self.stack.addWidget(drive_card)
        self._refresh_oauth_status()

        self.btn_tab_general.clicked.connect(lambda: self._switch_tab(0))
        self.btn_tab_drive.clicked.connect(lambda: self._switch_tab(1))
        self._switch_tab(0)

        # Footer pill buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()
        btn_cancel = QPushButton(tr("common.cancel"))
        btn_cancel.setObjectName("SecondaryBtn")
        btn_cancel.setFixedHeight(38)
        btn_cancel.setMinimumWidth(92)
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        btn_save = QPushButton(tr("common.save"))
        btn_save.setObjectName("PrimaryBtn")
        btn_save.setFixedHeight(38)
        btn_save.setMinimumWidth(96)
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.clicked.connect(self._save_and_accept)
        btn_row.addWidget(btn_save)
        layout.addLayout(btn_row)

    def _switch_tab(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        active_bg = "#2F343D" if self._dark else "#F6F8FB"
        active_fg = "#8AB4F8" if self._dark else "#1A73E8"
        idle_fg = "#A6B0BF" if self._dark else "#555E6D"
        active_qss = (
            f"QPushButton {{ background-color: {active_bg}; color: {active_fg}; border: none; "
            f"border-radius: 18px; font-weight: 600; font-size: 13px; }}"
        )
        idle_qss = (
            f"QPushButton {{ background-color: transparent; color: {idle_fg}; border: none; "
            f"border-radius: 18px; font-weight: 500; font-size: 13px; }}"
        )
        self.btn_tab_general.setStyleSheet(active_qss if index == 0 else idle_qss)
        self.btn_tab_drive.setStyleSheet(active_qss if index == 1 else idle_qss)

    def _toggle_advanced_oauth(self) -> None:
        vis = not self.adv_oauth_box.isVisible()
        self.adv_oauth_box.setVisible(vis)
        self.btn_toggle_adv.setText(
            "Hide Advanced OAuth Options" if vis else "Advanced: Use custom client_secret.json..."
        )

    def _refresh_oauth_status(self) -> None:
        secret = self.oauth.client_secret_path()
        muted_col = "#A6B0BF" if self._dark else "#555E6D"
        if secret:
            secret_str = str(secret)
            is_builtin = "_MEI" in secret_str or secret.parent.name == "assets"
            card_bg = "#1F362B" if self._dark else "#E6F4EA"
            card_bd = "#2E5B45" if self._dark else "#B7DFC3"
            fg = "#8BD8A4" if self._dark else "#137333"
            self.oauth_status_card.setStyleSheet(
                f"QFrame#OAuthStatusCard {{ background-color: {card_bg}; border: 1px solid {card_bd}; border-radius: 14px; }}"
            )
            if is_builtin:
                self.oauth_status_lbl.setText("✓  Built-in Google Drive Sync is ready")
                self.oauth_sub_lbl.setText(
                    "Sign in with any Google account directly from the Home tab — no manual JSON setup needed."
                )
            else:
                self.oauth_status_lbl.setText("✓  Custom Google Drive OAuth is configured")
                self.oauth_sub_lbl.setText(f"Using custom file: {secret.name}")
            self.oauth_status_lbl.setStyleSheet(
                f"color: {fg}; font-size: 14px; font-weight: 600; background: transparent; border: none;"
            )
            self.oauth_sub_lbl.setStyleSheet(
                f"color: {muted_col}; font-size: 12px; background: transparent; border: none;"
            )
            self.btn_toggle_adv.setVisible(True)
            self.adv_oauth_box.setVisible(False)
            self.btn_toggle_adv.setText("Advanced: Use custom client_secret.json...")
        else:
            card_bg = "#3F2E1A" if self._dark else "#FEF3C7"
            card_bd = "#6B4E23" if self._dark else "#FCD34D"
            fg = "#FDBA74" if self._dark else "#92400E"
            self.oauth_status_card.setStyleSheet(
                f"QFrame#OAuthStatusCard {{ background-color: {card_bg}; border: 1px solid {card_bd}; border-radius: 14px; }}"
            )
            self.oauth_status_lbl.setText("Google Drive OAuth JSON required (source mode)")
            self.oauth_sub_lbl.setText(
                "Import a Desktop OAuth client_secret.json below to connect your Google Drive."
            )
            self.oauth_status_lbl.setStyleSheet(
                f"color: {fg}; font-size: 14px; font-weight: 600; background: transparent; border: none;"
            )
            self.oauth_sub_lbl.setStyleSheet(
                f"color: {muted_col}; font-size: 12px; background: transparent; border: none;"
            )
            self.btn_toggle_adv.setVisible(False)
            self.adv_oauth_box.setVisible(True)

    def _import_secret(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self, tr("settings.import_secret"), "", "JSON Files (*.json)"
        )
        if not path_str:
            return
        try:
            self.oauth.import_client_secret(Path(path_str))
            self._refresh_oauth_status()
        except (OAuthConfigurationError, Exception) as exc:
            QMessageBox.warning(self, tr("common.error"), str(exc))

    def _on_check_updates_clicked(self) -> None:
        if self._check_updates_callback is not None:
            self._check_updates_callback()

    def _save_and_accept(self) -> None:
        old_scope = self.settings.drive_scope_mode
        new_scope = str(self.scope_combo.currentData() or "drive_file")
        self.settings.language = str(self.lang_combo.currentData())
        self.settings.theme = str(self.theme_combo.currentData())
        self.settings.default_canvas_bg = str(self.bg_combo.currentData())
        self.settings.auto_sync_enabled = self.autosync_cb.isChecked()
        self.settings.auto_sync_debounce_sec = self.debounce_stepper.value()
        self.settings.default_drive_root_name = self.drive_root_edit.text().strip() or "ArchBoard"
        self.settings.auto_check_updates = self.auto_update_cb.isChecked()
        self.settings.drive_scope_mode = new_scope
        self.settings.save()
        if old_scope != new_scope:
            self.oauth.sign_out()
        self.accept()


class DriveFolderPickerDialog(QDialog):
    """Browse Google Drive (defaulting into ArchBoard folder) to pick a destination for saving a board."""

    def __init__(
        self,
        drive_client: DriveClient,
        default_board_name: str,
        default_root_name: str = "ArchBoard",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.drive_client = drive_client
        self.default_root_name = default_root_name or "ArchBoard"
        self.setWindowTitle(tr("action.save_to_drive"))
        self.resize(580, 490)
        self._shared_mode = False
        self._archboard_folder_id = ""
        self._stack: list[tuple[str, str]] = [("root", tr("home.my_drive"))]

        try:
            root_entry = self.drive_client.ensure_default_root_folder(self.default_root_name)
            self._archboard_folder_id = root_entry.file_id
            self._stack = [("root", tr("home.my_drive")), (root_entry.file_id, root_entry.name)]
        except Exception:
            pass

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("Board Name:"))
        self.name_edit = QLineEdit(default_board_name)
        name_row.addWidget(self.name_edit, 1)
        layout.addLayout(name_row)

        nav_row = QHBoxLayout()
        btn_ab = QPushButton(self.default_root_name)
        btn_ab.setObjectName("SecondaryBtn")
        btn_ab.clicked.connect(self._go_archboard)
        nav_row.addWidget(btn_ab)

        btn_my = QPushButton(tr("home.my_drive"))
        btn_my.setObjectName("SecondaryBtn")
        btn_my.clicked.connect(self._go_my_drive)
        nav_row.addWidget(btn_my)

        btn_shared = QPushButton(tr("home.shared_with_me"))
        btn_shared.setObjectName("SecondaryBtn")
        btn_shared.clicked.connect(self._go_shared)
        nav_row.addWidget(btn_shared)

        btn_up = QPushButton("Up")
        btn_up.setObjectName("SecondaryBtn")
        btn_up.clicked.connect(self._go_up)
        nav_row.addWidget(btn_up)

        btn_new = QPushButton(tr("home.new_folder"))
        btn_new.setObjectName("SecondaryBtn")
        btn_new.clicked.connect(self._create_folder)
        nav_row.addWidget(btn_new)
        nav_row.addStretch()
        layout.addLayout(nav_row)

        self.path_lbl = QLabel()
        self.path_lbl.setObjectName("MutedLabel")
        layout.addWidget(self.path_lbl)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_double_click)
        layout.addWidget(self.list_widget, 1)

        footer = QHBoxLayout()
        footer.addStretch()
        btn_cancel = QPushButton(tr("common.cancel"))
        btn_cancel.setObjectName("SecondaryBtn")
        btn_cancel.clicked.connect(self.reject)
        footer.addWidget(btn_cancel)

        btn_ok = QPushButton(tr("common.save"))
        btn_ok.setObjectName("PrimaryBtn")
        btn_ok.clicked.connect(self.accept)
        footer.addWidget(btn_ok)
        layout.addLayout(footer)

        self._reload()

    def current_folder_id(self) -> str:
        return self._stack[-1][0]

    def current_folder_name(self) -> str:
        return self._stack[-1][1]

    def board_name(self) -> str:
        return self.name_edit.text().strip() or "Untitled Board"

    def _go_archboard(self) -> None:
        self._shared_mode = False
        if self._archboard_folder_id:
            self._stack = [("root", tr("home.my_drive")), (self._archboard_folder_id, self.default_root_name)]
        else:
            try:
                root_entry = self.drive_client.ensure_default_root_folder(self.default_root_name)
                self._archboard_folder_id = root_entry.file_id
                self._stack = [("root", tr("home.my_drive")), (root_entry.file_id, root_entry.name)]
            except Exception:
                self._stack = [("root", tr("home.my_drive"))]
        self._reload()

    def _go_my_drive(self) -> None:
        self._shared_mode = False
        self._stack = [("root", tr("home.my_drive"))]
        self._reload()

    def _go_shared(self) -> None:
        self._shared_mode = True
        self._stack = [("shared", tr("home.shared_with_me"))]
        self._reload()

    def _go_up(self) -> None:
        if len(self._stack) > 1:
            self._stack.pop()
            self._reload()

    def _create_folder(self) -> None:
        if self._shared_mode and len(self._stack) == 1:
            return
        name, ok = QInputDialog.getText(self, tr("home.new_folder"), "Folder name:")
        if ok and name.strip():
            try:
                self.drive_client.create_folder(name.strip(), parent_id=self.current_folder_id())
                self._reload()
            except Exception as exc:
                QMessageBox.warning(self, tr("common.error"), str(exc))

    def _on_double_click(self, item: QListWidgetItem) -> None:
        entry: DriveEntry = item.data(Qt.ItemDataRole.UserRole)
        if entry and entry.is_folder and not entry.is_board:
            self._stack.append((entry.file_id, entry.name))
            self._reload()

    def _reload(self) -> None:
        self.path_lbl.setText(" / ".join(name for _, name in self._stack))
        self.list_widget.clear()
        folder_icon = make_tool_icon("folder", dark_mode=False, size=18)
        try:
            is_shared_root = self._shared_mode and len(self._stack) == 1
            entries = self.drive_client.list_folder(
                folder_id=self.current_folder_id(), shared_with_me=is_shared_root
            )
            for e in entries:
                if e.is_board:
                    continue
                it = QListWidgetItem(folder_icon, e.name)
                it.setData(Qt.ItemDataRole.UserRole, e)
                self.list_widget.addItem(it)
        except Exception as exc:
            QMessageBox.warning(self, tr("common.error"), str(exc))


class NewBoardDialog(QDialog):
    """Material Design 3 dialog to create either a Local Board or a Google Drive synced Board."""

    def __init__(
        self,
        drive_client: DriveClient | None = None,
        default_drive_root: str = "ArchBoard",
        dark_mode: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.drive_client = drive_client
        self.default_drive_root = default_drive_root or "ArchBoard"
        self._dark = dark_mode
        self._chosen_folder_id: str = ""
        self._chosen_folder_name: str = self.default_drive_root

        self.setWindowTitle(tr("new_board.title"))
        self.setModal(True)
        self.setFixedWidth(512)

        from PySide6.QtCore import QSize
        from PySide6.QtWidgets import QFrame

        bg = "#252932" if dark_mode else "#ECEFF4"
        card_bg = "#2D333E" if dark_mode else "#F6F8FB"
        border = "#3F4756" if dark_mode else "#C5CFDE"
        fg = "#E8ECF2" if dark_mode else "#1F242D"
        muted = "#98A4B8" if dark_mode else "#5B6576"
        input_bg = "#1E222A" if dark_mode else "#FFFFFF"
        sel_bg = "#1F3654" if dark_mode else "#DBEAFE"
        sel_border = "#8AB4F8" if dark_mode else "#1A73E8"
        hover_bg = "#353C4A" if dark_mode else "#E2E8F0"

        self.setStyleSheet(f"""
            QDialog {{
                background-color: {bg};
                color: {fg};
            }}
            QLabel#DialogTitle {{
                color: {fg};
                font-size: 17px;
                font-weight: 700;
                background: transparent;
            }}
            QLabel#FieldLabel {{
                color: {muted};
                font-size: 12px;
                font-weight: 600;
                background: transparent;
            }}
            QLineEdit {{
                background-color: {input_bg};
                color: {fg};
                border: 1.5px solid {border};
                border-radius: 10px;
                padding: 8px 12px;
                font-size: 14px;
            }}
            QLineEdit:focus {{
                border: 1.5px solid {sel_border};
            }}
            QPushButton#OptionCard {{
                background-color: {card_bg};
                color: {fg};
                border: 1.5px solid {border};
                border-radius: 14px;
                padding: 0px;
            }}
            QPushButton#OptionCard:hover {{
                background-color: {hover_bg};
            }}
            QPushButton#OptionCard:checked {{
                background-color: {sel_bg};
                border: 2px solid {sel_border};
            }}
            QFrame#FolderPill {{
                background-color: {card_bg};
                border: 1px solid {border};
                border-radius: 10px;
            }}
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(14)

        title = QLabel(tr("new_board.title"))
        title.setObjectName("DialogTitle")
        root.addWidget(title)

        # Board Name input
        lbl_name = QLabel(tr("new_board.name_label"))
        lbl_name.setObjectName("FieldLabel")
        root.addWidget(lbl_name)

        self.name_edit = QLineEdit(tr("tab.untitled"))
        self.name_edit.setFixedHeight(40)
        self.name_edit.selectAll()
        self.name_edit.returnPressed.connect(self.accept)
        root.addWidget(self.name_edit)

        # Storage choice cards: Local vs Google Drive
        lbl_store = QLabel(tr("new_board.storage_label"))
        lbl_store.setObjectName("FieldLabel")
        root.addWidget(lbl_store)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(12)

        self._storage_group = QButtonGroup(self)
        self._storage_group.setExclusive(True)

        def _make_option_card(icon_name: str, card_title: str, card_sub: str) -> QPushButton:
            btn = QPushButton()
            btn.setObjectName("OptionCard")
            btn.setCheckable(True)
            btn.setFixedHeight(72)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            blay = QHBoxLayout(btn)
            blay.setContentsMargins(14, 10, 14, 10)
            blay.setSpacing(12)

            ico = QLabel()
            ico.setPixmap(make_tool_icon(icon_name, dark_mode=dark_mode, size=24).pixmap(24, 24))
            ico.setFixedSize(26, 26)
            ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ico.setStyleSheet("background: transparent;")
            ico.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            blay.addWidget(ico)

            txt_col = QVBoxLayout()
            txt_col.setContentsMargins(0, 0, 0, 0)
            txt_col.setSpacing(2)
            t_lbl = QLabel(card_title)
            t_lbl.setStyleSheet(f"color: {fg}; font-size: 13px; font-weight: 700; background: transparent;")
            t_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            s_lbl = QLabel(card_sub)
            s_lbl.setStyleSheet(f"color: {muted}; font-size: 11px; font-weight: 500; background: transparent;")
            s_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            txt_col.addWidget(t_lbl)
            txt_col.addWidget(s_lbl)
            blay.addLayout(txt_col, 1)
            return btn

        self.btn_local = _make_option_card("folder", tr("new_board.local_title"), tr("new_board.local_desc"))
        self._storage_group.addButton(self.btn_local)
        cards_row.addWidget(self.btn_local, 1)

        drive_sub = tr("new_board.drive_desc") if drive_client is not None else tr("new_board.drive_signin_desc")
        self.btn_drive = _make_option_card("cloud", tr("new_board.drive_title"), drive_sub)
        self._storage_group.addButton(self.btn_drive)
        cards_row.addWidget(self.btn_drive, 1)

        root.addLayout(cards_row)

        # Target Google Drive folder bar (visible when Google Drive option is selected)
        self.folder_bar = QFrame()
        self.folder_bar.setObjectName("FolderPill")
        fb_lay = QHBoxLayout(self.folder_bar)
        fb_lay.setContentsMargins(12, 8, 10, 8)
        fb_lay.setSpacing(8)

        self.lbl_folder_prefix = QLabel(tr("new_board.folder_label"))
        self.lbl_folder_prefix.setObjectName("FieldLabel")
        fb_lay.addWidget(self.lbl_folder_prefix)

        self.lbl_folder_path = QLabel(f"{self._chosen_folder_name} /")
        self.lbl_folder_path.setStyleSheet(f"color: {fg}; font-size: 13px; font-weight: 600; background: transparent;")
        fb_lay.addWidget(self.lbl_folder_path, 1)

        self.btn_choose_folder = QPushButton(tr("new_board.choose_folder"))
        self.btn_choose_folder.setObjectName("SecondaryBtn")
        self.btn_choose_folder.setFixedHeight(30)
        self.btn_choose_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_choose_folder.setVisible(drive_client is not None)
        self.btn_choose_folder.clicked.connect(self._pick_drive_folder)
        fb_lay.addWidget(self.btn_choose_folder)

        root.addWidget(self.folder_bar)

        # Default selection: Google Drive if already connected, otherwise Local Board
        if drive_client is not None:
            self.btn_drive.setChecked(True)
        else:
            self.btn_local.setChecked(True)

        self.btn_local.toggled.connect(self._sync_folder_visibility)
        self.btn_drive.toggled.connect(self._sync_folder_visibility)
        self._sync_folder_visibility()

        # Footer buttons
        footer = QHBoxLayout()
        footer.setSpacing(10)
        footer.addStretch()

        self.btn_cancel = QPushButton(tr("common.cancel"))
        self.btn_cancel.setObjectName("SecondaryBtn")
        self.btn_cancel.setFixedHeight(38)
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.clicked.connect(self.reject)
        footer.addWidget(self.btn_cancel)

        self.btn_create = QPushButton(tr("new_board.create_btn"))
        self.btn_create.setObjectName("PrimaryBtn")
        self.btn_create.setFixedHeight(38)
        self.btn_create.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_create.clicked.connect(self.accept)
        footer.addWidget(self.btn_create)
        root.addLayout(footer)

        self.name_edit.setFocus()

    def _sync_folder_visibility(self) -> None:
        self.folder_bar.setVisible(self.btn_drive.isChecked())
        self.adjustSize()

    def _pick_drive_folder(self) -> None:
        if self.drive_client is None:
            return
        dlg = DriveFolderPickerDialog(
            self.drive_client,
            initial_board_name=self.board_name(),
            default_root_name=self.default_drive_root,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._chosen_folder_id = dlg.current_folder_id()
            self._chosen_folder_name = dlg.current_folder_name()
            self.lbl_folder_path.setText(f"{self._chosen_folder_name} /")
            picked_name = dlg.board_name()
            if picked_name:
                self.name_edit.setText(picked_name)

    def board_name(self) -> str:
        return self.name_edit.text().strip() or tr("tab.untitled")

    def is_drive_selected(self) -> bool:
        return self.btn_drive.isChecked()

    def chosen_drive_folder_id(self) -> str:
        return self._chosen_folder_id

    def chosen_drive_folder_name(self) -> str:
        return self._chosen_folder_name


def _format_bytes(size: int) -> str:
    if size <= 0:
        return "—"
    mb = size / (1024.0 * 1024.0)
    if mb >= 1.0:
        return f"{mb:.1f} MB"
    kb = size / 1024.0
    return f"{kb:.0f} KB"


class UpdateDialog(QDialog):
    """Material Design 3 dialog to inspect release notes, stream-download, verify SHA-256, and self-update."""

    def __init__(
        self,
        release: ReleaseInfo,
        updater: AppUpdateController,
        on_apply_callback=None,
        dark_mode: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.release = release
        self.updater = updater
        self._on_apply_callback = on_apply_callback
        self._dark = dark_mode
        self._downloading = False
        self._signals_connected = False

        self.setWindowTitle(tr("update.title"))
        self.setModal(True)
        self.setFixedWidth(520)

        bg = "#252932" if dark_mode else "#ECEFF4"
        card_bg = "#2D333E" if dark_mode else "#F6F8FB"
        border = "#3F4756" if dark_mode else "#C5CFDE"
        fg = "#E8ECF2" if dark_mode else "#1F242D"
        muted = "#98A4B8" if dark_mode else "#5B6576"
        accent = "#8AB4F8" if dark_mode else "#1A73E8"
        badge_bg = "#1E3A5F" if dark_mode else "#D3E3FD"
        safe_bg = "#1F362B" if dark_mode else "#E6F4EA"
        safe_bd = "#2E5B45" if dark_mode else "#B7DFC3"
        safe_fg = "#8BD8A4" if dark_mode else "#137333"
        err_bg = "#432224" if dark_mode else "#FCE8E6"
        err_fg = "#F28B82" if dark_mode else "#C5221F"
        track_bg = "#3A414F" if dark_mode else "#DAE2EE"

        self.setStyleSheet(f"""
            QDialog {{
                background-color: {bg};
                color: {fg};
            }}
            QLabel#UpdateTitle {{
                color: {fg};
                font-size: 17px;
                font-weight: 700;
                background: transparent;
            }}
            QLabel#UpdateSubtitle {{
                color: {muted};
                font-size: 12px;
                background: transparent;
            }}
            QFrame#UpdateInfoCard {{
                background-color: {card_bg};
                border: 1px solid {border};
                border-radius: 14px;
            }}
            QLabel#MetaKey {{
                color: {muted};
                font-size: 12px;
                font-weight: 500;
                background: transparent;
            }}
            QLabel#MetaVal {{
                color: {fg};
                font-size: 13px;
                font-weight: 600;
                background: transparent;
            }}
            QLabel#MetaNewVal {{
                color: {accent};
                font-size: 13px;
                font-weight: 700;
                background: transparent;
            }}
            QTextEdit#ReleaseNotes {{
                background-color: {card_bg};
                color: {fg};
                border: 1px solid {border};
                border-radius: 12px;
                padding: 8px 10px;
                font-size: 12.5px;
            }}
            QFrame#SafeStrip {{
                background-color: {safe_bg};
                border: 1px solid {safe_bd};
                border-radius: 10px;
            }}
            QLabel#SafeLabel {{
                color: {safe_fg};
                font-size: 12px;
                font-weight: 500;
                background: transparent;
            }}
            QLabel#ProgressLabel {{
                color: {fg};
                font-size: 12px;
                font-weight: 600;
                background: transparent;
            }}
            QLabel#ErrorBanner {{
                background-color: {err_bg};
                color: {err_fg};
                border-radius: 10px;
                padding: 8px 12px;
                font-size: 12px;
                font-weight: 500;
            }}
            QProgressBar#UpdateProgress {{
                background-color: {track_bg};
                border: none;
                border-radius: 5px;
                min-height: 10px;
                max-height: 10px;
            }}
            QProgressBar#UpdateProgress::chunk {{
                background-color: {accent};
                border-radius: 5px;
            }}
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(14)

        # Header with circular tonal icon badge
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(12)
        badge = QLabel()
        badge.setFixedSize(44, 44)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"background-color: {badge_bg}; border-radius: 22px;"
        )
        badge.setPixmap(
            make_tool_icon("update", dark_mode=dark_mode, size=24, color_override=accent).pixmap(24, 24)
        )
        hdr_row.addWidget(badge)

        hdr_txt = QVBoxLayout()
        hdr_txt.setContentsMargins(0, 0, 0, 0)
        hdr_txt.setSpacing(2)
        lbl_title = QLabel(tr("update.title"))
        lbl_title.setObjectName("UpdateTitle")
        lbl_sub = QLabel(tr("update.subtitle"))
        lbl_sub.setObjectName("UpdateSubtitle")
        hdr_txt.addWidget(lbl_title)
        hdr_txt.addWidget(lbl_sub)
        hdr_row.addLayout(hdr_txt, 1)
        root.addLayout(hdr_row)

        # Version & Size info card
        info_card = QFrame()
        info_card.setObjectName("UpdateInfoCard")
        grid = QFormLayout(info_card)
        grid.setContentsMargins(16, 12, 16, 12)
        grid.setVerticalSpacing(6)
        grid.setHorizontalSpacing(14)

        k_cur = QLabel(tr("update.current"))
        k_cur.setObjectName("MetaKey")
        v_cur = QLabel(current_version_label())
        v_cur.setObjectName("MetaVal")
        grid.addRow(k_cur, v_cur)

        k_new = QLabel(tr("update.latest"))
        k_new.setObjectName("MetaKey")
        v_new = QLabel(release.display_label)
        v_new.setObjectName("MetaNewVal")
        grid.addRow(k_new, v_new)

        if release.size_bytes > 0:
            k_sz = QLabel(tr("update.size"))
            k_sz.setObjectName("MetaKey")
            v_sz = QLabel(_format_bytes(release.size_bytes))
            v_sz.setObjectName("MetaVal")
            grid.addRow(k_sz, v_sz)

        root.addWidget(info_card)

        # Release notes
        notes_hdr = QLabel(tr("update.notes_title"))
        notes_hdr.setObjectName("MetaKey")
        root.addWidget(notes_hdr)

        self.notes_box = QTextEdit()
        self.notes_box.setObjectName("ReleaseNotes")
        self.notes_box.setReadOnly(True)
        self.notes_box.setFixedHeight(92)
        self.notes_box.setPlainText(
            release.notes or f"ArchBoard {release.display_label} — stability and feature improvements."
        )
        root.addWidget(self.notes_box)

        # Data safety assurance strip
        safe_strip = QFrame()
        safe_strip.setObjectName("SafeStrip")
        s_lay = QHBoxLayout(safe_strip)
        s_lay.setContentsMargins(12, 8, 12, 8)
        s_lbl = QLabel(f"✓  {tr('update.data_safe')}")
        s_lbl.setObjectName("SafeLabel")
        s_lbl.setWordWrap(True)
        s_lay.addWidget(s_lbl)
        root.addWidget(safe_strip)

        # Dev-mode note if running from Python source rather than frozen .exe
        if not is_frozen_exe():
            dev_lbl = QLabel(tr("update.dev_mode_note"))
            dev_lbl.setObjectName("UpdateSubtitle")
            dev_lbl.setWordWrap(True)
            root.addWidget(dev_lbl)

        # Progress area (revealed once download starts)
        self.progress_wrap = QWidget()
        p_lay = QVBoxLayout(self.progress_wrap)
        p_lay.setContentsMargins(0, 2, 0, 2)
        p_lay.setSpacing(6)
        self.progress_lbl = QLabel("")
        self.progress_lbl.setObjectName("ProgressLabel")
        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("UpdateProgress")
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        p_lay.addWidget(self.progress_lbl)
        p_lay.addWidget(self.progress_bar)
        self.progress_wrap.setVisible(False)
        root.addWidget(self.progress_wrap)

        # Error banner (hidden unless download or SHA-256 verification fails)
        self.error_lbl = QLabel("")
        self.error_lbl.setObjectName("ErrorBanner")
        self.error_lbl.setWordWrap(True)
        self.error_lbl.setVisible(False)
        root.addWidget(self.error_lbl)

        # Footer action buttons
        footer = QHBoxLayout()
        footer.setSpacing(10)

        self.btn_github = QPushButton(tr("update.btn_open_release"))
        self.btn_github.setObjectName("SecondaryBtn")
        self.btn_github.setFixedHeight(38)
        self.btn_github.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_github.clicked.connect(self._open_release_page)
        footer.addWidget(self.btn_github)

        footer.addStretch()

        self.btn_later = QPushButton(tr("update.btn_later"))
        self.btn_later.setObjectName("SecondaryBtn")
        self.btn_later.setFixedHeight(38)
        self.btn_later.setMinimumWidth(86)
        self.btn_later.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_later.clicked.connect(self._on_later_or_cancel)
        footer.addWidget(self.btn_later)

        self.btn_install = QPushButton(tr("update.btn_install").replace("&", "&&"))
        self.btn_install.setObjectName("PrimaryBtn")
        self.btn_install.setFixedHeight(38)
        self.btn_install.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_install.clicked.connect(self._on_install_clicked)
        footer.addWidget(self.btn_install)
        root.addLayout(footer)

        self._connect_updater_signals()

    def _connect_updater_signals(self) -> None:
        if self._signals_connected:
            return
        self.updater.download_progress.connect(self._on_download_progress)
        self.updater.download_ready.connect(self._on_download_ready)
        self.updater.download_failed.connect(self._on_download_failed)
        self._signals_connected = True

    def _disconnect_updater_signals(self) -> None:
        if not self._signals_connected:
            return
        for sig, slot in (
            (self.updater.download_progress, self._on_download_progress),
            (self.updater.download_ready, self._on_download_ready),
            (self.updater.download_failed, self._on_download_failed),
        ):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        self._signals_connected = False

    def _open_release_page(self) -> None:
        QDesktopServices.openUrl(QUrl(self.release.release_page_url))

    def _on_install_clicked(self) -> None:
        if not is_frozen_exe():
            self._open_release_page()
            return
        self.start_download()

    def start_download(self, dest_dir: Path | None = None) -> None:
        self._downloading = True
        self.error_lbl.setVisible(False)
        self.progress_wrap.setVisible(True)
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_lbl.setText(
            tr("update.downloading", pct=0, rec="0 KB", tot=_format_bytes(self.release.size_bytes))
        )
        self.btn_install.setEnabled(False)
        self.btn_later.setText(tr("update.btn_cancel"))
        self.adjustSize()
        self.updater.download_update_async(self.release, dest_dir=dest_dir)

    def _on_later_or_cancel(self) -> None:
        if self._downloading:
            self.updater.cancel_download()
            self._downloading = False
            self.btn_install.setEnabled(True)
            self.btn_later.setText(tr("update.btn_later"))
            self.progress_wrap.setVisible(False)
            self.adjustSize()
            return
        self.reject()

    def _on_download_progress(self, received: int, total: int) -> None:
        if not self._downloading:
            return
        if total > 0:
            ratio = min(1.0, max(0.0, received / float(total)))
            pct = int(round(ratio * 100))
            self.progress_bar.setValue(int(round(ratio * 1000)))
            if received >= total:
                self.progress_lbl.setText(tr("update.verifying"))
            else:
                self.progress_lbl.setText(
                    tr("update.downloading", pct=pct, rec=_format_bytes(received), tot=_format_bytes(total))
                )
        else:
            self.progress_bar.setRange(0, 0)
            self.progress_lbl.setText(
                tr("update.downloading", pct=0, rec=_format_bytes(received), tot="...")
            )

    def _on_download_ready(self, staged_path: str, _info: object) -> None:
        self._downloading = False
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(1000)
        self.progress_lbl.setText(tr("update.restarting"))
        self.btn_later.setEnabled(False)
        if self._on_apply_callback is not None:
            self._on_apply_callback(staged_path)
        self.accept()

    def _on_download_failed(self, error_msg: str) -> None:
        self._downloading = False
        self.btn_install.setEnabled(True)
        self.btn_later.setText(tr("update.btn_later"))
        self.progress_wrap.setVisible(False)
        if "cancelled" not in error_msg.lower():
            self.error_lbl.setText(error_msg)
            self.error_lbl.setVisible(True)
        self.adjustSize()

    def done(self, result: int) -> None:
        if self._downloading:
            self.updater.cancel_download()
            self._downloading = False
        self._disconnect_updater_signals()
        super().done(result)


