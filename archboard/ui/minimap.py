"""Collapsible Minimap preview and Presentation Frames Navigator drawer."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from archboard.canvas.scene import BoardScene
from archboard.canvas.view import InfiniteCanvasView
from archboard.core.models import BoardItem
from archboard.i18n import tr
from archboard.themes import CANVAS_BACKGROUNDS


class MinimapWidget(QWidget):
    """Interactive bird's-eye minimap showing all items + current viewport rectangle."""

    navigate_requested = Signal(QPointF)

    def __init__(self, scene: BoardScene, view: InfiniteCanvasView, parent=None) -> None:
        super().__init__(parent)
        self.board_scene = scene
        self.canvas_view = view
        self.setMinimumHeight(150)
        self.setMaximumHeight(180)
        self._world_rect = QRectF(-800, -600, 1600, 1200)

    def _compute_world_rect(self) -> QRectF:
        vp = self.canvas_view.visible_scene_rect()
        bounds = self.board_scene.document.content_bounds()
        if bounds is None:
            r = vp.adjusted(-300, -200, 300, 200)
        else:
            content = QRectF(bounds[0], bounds[1], max(100.0, bounds[2] - bounds[0]), max(100.0, bounds[3] - bounds[1]))
            r = content.united(vp).adjusted(-160, -160, 160, 160)
        self._world_rect = r
        return r

    def _scene_to_widget(self, pt: QPointF, wr: QRectF) -> QPointF:
        pad = 8.0
        avail_w = max(1.0, self.width() - pad * 2)
        avail_h = max(1.0, self.height() - pad * 2)
        scale = min(avail_w / max(wr.width(), 1.0), avail_h / max(wr.height(), 1.0))
        ox = pad + (avail_w - wr.width() * scale) * 0.5
        oy = pad + (avail_h - wr.height() * scale) * 0.5
        return QPointF(ox + (pt.x() - wr.left()) * scale, oy + (pt.y() - wr.top()) * scale)

    def _widget_to_scene(self, pt: QPointF) -> QPointF:
        wr = self._world_rect
        pad = 8.0
        avail_w = max(1.0, self.width() - pad * 2)
        avail_h = max(1.0, self.height() - pad * 2)
        scale = min(avail_w / max(wr.width(), 1.0), avail_h / max(wr.height(), 1.0))
        ox = pad + (avail_w - wr.width() * scale) * 0.5
        oy = pad + (avail_h - wr.height() * scale) * 0.5
        return QPointF(wr.left() + (pt.x() - ox) / max(scale, 1e-6), wr.top() + (pt.y() - oy) / max(scale, 1e-6))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.navigate_requested.emit(self._widget_to_scene(event.position()))
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.navigate_requested.emit(self._widget_to_scene(event.position()))
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bg = CANVAS_BACKGROUNDS.get(self.board_scene.document.background, CANVAS_BACKGROUNDS["dot_grid"])
        p.setBrush(QBrush(QColor(bg.bg_hex)))
        p.setPen(QPen(QColor("#CBD5E1"), 1.0))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)

        wr = self._compute_world_rect()

        for item in self.board_scene.document.active_items():
            b = item.bounding_rect()
            tl = self._scene_to_widget(QPointF(b[0], b[1]), wr)
            br = self._scene_to_widget(QPointF(b[2], b[3]), wr)
            r = QRectF(tl, br)
            if item.kind == "frame":
                p.setBrush(QBrush(QColor(59, 130, 246, 35)))
                p.setPen(QPen(QColor("#3B82F6"), 1.2))
            elif item.kind in ("pdf_page", "image"):
                p.setBrush(QBrush(QColor(148, 163, 184, 150)))
                p.setPen(QPen(QColor("#64748B"), 0.8))
            elif item.kind == "sticky":
                p.setBrush(QBrush(QColor(item.data.get("bg_color", "#FEF08A"))))
                p.setPen(Qt.PenStyle.NoPen)
            else:
                p.setBrush(QBrush(QColor(37, 99, 235, 130)))
                p.setPen(Qt.PenStyle.NoPen)
            p.drawRect(r)

        # Draw viewport frame
        vp = self.canvas_view.visible_scene_rect()
        vtl = self._scene_to_widget(vp.topLeft(), wr)
        vbr = self._scene_to_widget(vp.bottomRight(), wr)
        p.setBrush(QBrush(QColor(37, 99, 235, 25)))
        p.setPen(QPen(QColor("#2563EB"), 1.8))
        p.drawRect(QRectF(vtl, vbr))
        p.end()


class MinimapFrameDrawer(QFrame):
    """Side drawer housing the interactive Minimap and ordered Presentation Frames list."""

    frame_selected = Signal(str)  # frame item_id
    add_preset_frame = Signal(str, float, float)  # preset_name, width, height

    def __init__(self, scene: BoardScene, view: InfiniteCanvasView, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("SideDrawer")
        self.board_scene = scene
        self.canvas_view = view
        self.setFixedWidth(248)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.lbl_minimap = QLabel(f"<b>{tr('panel.minimap')}</b>")
        layout.addWidget(self.lbl_minimap)

        self.minimap = MinimapWidget(scene, view, self)
        self.minimap.navigate_requested.connect(self.canvas_view.centerOn)
        layout.addWidget(self.minimap)

        self.lbl_frames = QLabel(f"<b>{tr('panel.frames')}</b>")
        layout.addWidget(self.lbl_frames)

        btn_row = QHBoxLayout()
        btn_16_9 = QPushButton(tr("panel.add_frame_16_9"))
        btn_16_9.setObjectName("SecondaryBtn")
        btn_16_9.clicked.connect(lambda: self.add_preset_frame.emit("16:9", 1280.0, 720.0))
        btn_row.addWidget(btn_16_9)

        btn_a3 = QPushButton(tr("panel.add_frame_a3"))
        btn_a3.setObjectName("SecondaryBtn")
        btn_a3.clicked.connect(lambda: self.add_preset_frame.emit("A3", 1190.0, 842.0))
        btn_row.addWidget(btn_a3)
        layout.addLayout(btn_row)

        self.frame_list = QListWidget()
        self.frame_list.itemClicked.connect(self._on_frame_clicked)
        layout.addWidget(self.frame_list, 1)

        self.empty_lbl = QLabel(tr("panel.no_frames"))
        self.empty_lbl.setWordWrap(True)
        self.empty_lbl.setObjectName("MutedLabel")
        layout.addWidget(self.empty_lbl)

        self.refresh()

    def _on_frame_clicked(self, item: QListWidgetItem) -> None:
        fid = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if fid:
            self.frame_selected.emit(fid)

    def refresh(self) -> None:
        self.minimap.update()
        self.frame_list.clear()
        frames = self.board_scene.document.frames()
        self.empty_lbl.setVisible(len(frames) == 0)
        for idx, f in enumerate(frames, start=1):
            title = str(f.data.get("title", f"Frame {idx}"))
            it = QListWidgetItem(f"{idx}.  {title}  ({int(f.width)}×{int(f.height)})")
            it.setData(Qt.ItemDataRole.UserRole, f.id)
            self.frame_list.addItem(it)

    def retranslate(self) -> None:
        self.lbl_minimap.setText(f"<b>{tr('panel.minimap')}</b>")
        self.lbl_frames.setText(f"<b>{tr('panel.frames')}</b>")
        self.empty_lbl.setText(tr("panel.no_frames"))
