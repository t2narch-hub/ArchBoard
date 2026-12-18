"""Multi-page PDF Thumbnail Page Picker dialog (similar to PDFOverlay)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from archboard.core.pdf_renderer import inspect_pdf_pages, render_pdf_page_qimage
from archboard.i18n import tr
from archboard.ui.material_widgets import MaterialDropdown


class PdfPagePickerDialog(QDialog):
    """Allows selecting 1 or many pages from a multi-page architectural PDF."""

    def __init__(self, pdf_path: Path, parent=None) -> None:
        super().__init__(parent)
        self.pdf_path = Path(pdf_path)
        self.setWindowTitle(f"{tr('pdf.picker_title')} — {self.pdf_path.name}")
        self.resize(780, 560)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        top_bar = QHBoxLayout()
        info_lbl = QLabel(f"<b>{self.pdf_path.name}</b>")
        top_bar.addWidget(info_lbl)
        top_bar.addStretch()

        btn_all = QPushButton(tr("pdf.select_all"))
        btn_all.setObjectName("SecondaryBtn")
        btn_all.clicked.connect(self._select_all)
        top_bar.addWidget(btn_all)

        btn_none = QPushButton(tr("pdf.select_none"))
        btn_none.setObjectName("SecondaryBtn")
        btn_none.clicked.connect(self._select_none)
        top_bar.addWidget(btn_none)
        layout.addLayout(top_bar)

        self.list_widget = QListWidget()
        self.list_widget.setViewMode(QListWidget.ViewMode.IconMode)
        self.list_widget.setIconSize(QSize(156, 156))
        self.list_widget.setGridSize(QSize(188, 210))
        self.list_widget.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list_widget.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.list_widget.setWordWrap(True)
        self.list_widget.setSpacing(8)
        layout.addWidget(self.list_widget, 1)

        options_row = QHBoxLayout()
        self.layout_combo = MaterialDropdown(pill_style=False)
        self.layout_combo.setMinimumWidth(180)
        self.layout_combo.addItem(tr("pdf.layout_row"), "row")
        self.layout_combo.addItem(tr("pdf.layout_grid"), "grid")
        options_row.addWidget(self.layout_combo)

        from archboard.ui.material_widgets import MaterialSwitch

        self.lock_cb = MaterialSwitch(checked=True)
        options_row.addWidget(self.lock_cb)
        options_row.addWidget(QLabel(tr("pdf.lock_after")))
        options_row.addStretch()

        btn_cancel = QPushButton(tr("common.cancel"))
        btn_cancel.setObjectName("SecondaryBtn")
        btn_cancel.setFixedHeight(38)
        btn_cancel.clicked.connect(self.reject)
        options_row.addWidget(btn_cancel)

        btn_insert = QPushButton(tr("pdf.insert_btn"))
        btn_insert.setObjectName("PrimaryBtn")
        btn_insert.setFixedHeight(38)
        btn_insert.clicked.connect(self.accept)
        options_row.addWidget(btn_insert)
        layout.addLayout(options_row)

        self._populate()

    def _populate(self) -> None:
        infos = inspect_pdf_pages(self.pdf_path)
        for info in infos:
            img = render_pdf_page_qimage(self.pdf_path, info.page_index, target_dpi=36.0, max_pixels_side=240)
            pm = QPixmap.fromImage(img).scaled(
                150, 150, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            label = f"{tr('pdf.page_label', n=info.page_index + 1)}\n{info.size_label}"
            item = QListWidgetItem(QIcon(pm), label)
            item.setData(Qt.ItemDataRole.UserRole, info.page_index)
            self.list_widget.addItem(item)
        if self.list_widget.count() > 0:
            self.list_widget.item(0).setSelected(True)

    def _select_all(self) -> None:
        self.list_widget.selectAll()

    def _select_none(self) -> None:
        self.list_widget.clearSelection()

    def selected_page_indices(self) -> list[int]:
        items = self.list_widget.selectedItems()
        indices = sorted(int(it.data(Qt.ItemDataRole.UserRole)) for it in items)
        return indices

    def selected_layout(self) -> str:
        return str(self.layout_combo.currentData() or "row")

    def lock_after_insert(self) -> bool:
        return self.lock_cb.isChecked()
