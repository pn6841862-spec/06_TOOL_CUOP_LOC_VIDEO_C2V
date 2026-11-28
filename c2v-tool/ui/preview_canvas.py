"""Interactive live preview canvas for Tab 1 (9:16 / 16:9 / 1:1) with drag controls."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from core.main_processor import MainToolConfig


class PreviewCanvas(QWidget):
    """Render live layout preview with draggable subtitle, video box, part, and logo."""

    positions_changed = Signal()

    def __init__(self, config: MainToolConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.cfg = config
        self.preview_pixmap: Optional[QPixmap] = None
        self._drag_target: Optional[str] = None
        self._drag_start = QPointF()
        self.setMinimumSize(210, 340)
        self.setMaximumWidth(250)

    def set_config(self, config: MainToolConfig) -> None:
        self.cfg = config
        self.update()

    def set_preview_image(self, path: Optional[str]) -> None:
        self.preview_pixmap = QPixmap(path) if path else None
        self.update()

    def _canvas_rect(self) -> QRectF:
        w, h = float(self.width()), float(self.height())
        if self.cfg.output_format == "16:9":
            aspect = 16.0 / 9.0
        elif self.cfg.output_format == "1:1":
            aspect = 1.0
        else:
            aspect = 9.0 / 16.0

        cw = w - 12.0
        ch = cw / aspect
        if ch > h - 12.0:
            ch = h - 12.0
            cw = ch * aspect
        return QRectF((w - cw) / 2.0, (h - ch) / 2.0, cw, ch)

    def _element_rects(self, canvas: QRectF) -> dict[str, QRectF]:
        mw = canvas.width() * self.cfg.main_size_w
        mh = canvas.height() * self.cfg.main_size_h
        mx = canvas.left() + canvas.width() * self.cfg.main_pos_x - mw / 2.0
        my = canvas.top() + canvas.height() * self.cfg.main_pos_y - mh / 2.0

        sw = canvas.width() * 0.78
        sh = max(24.0, canvas.height() * 0.08)
        sx = canvas.left() + (canvas.width() - sw) * self.cfg.sub_x
        sy = canvas.top() + (canvas.height() - sh) * self.cfg.sub_y

        pw = canvas.width() * 0.45
        ph = max(26.0, canvas.height() * 0.09)
        px = canvas.left() + (canvas.width() - pw) * self.cfg.part_x
        py = canvas.top() + (canvas.height() - ph) * self.cfg.part_y

        lw = canvas.width() * self.cfg.logo_size
        lx = canvas.left() + canvas.width() * self.cfg.logo_x
        ly = canvas.top() + canvas.height() * self.cfg.logo_y
        return {
            "main": QRectF(mx, my, mw, mh),
            "sub": QRectF(sx, sy, sw, sh),
            "part": QRectF(px, py, pw, ph),
            "logo": QRectF(lx, ly, lw, lw * 0.6),
        }

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Outer widget container (clean light studio card)
        w, h = float(self.width()), float(self.height())
        outer_rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        p.fillRect(outer_rect, QColor("#f8fafc"))
        p.setPen(QPen(QColor("#e2e8f0"), 1))
        p.drawRoundedRect(outer_rect, 8, 8)

        canvas = self._canvas_rect()

        # Modern device frame / bezel
        bezel = canvas.adjusted(-5, -5, 5, 5)
        p.fillRect(bezel, QColor("#1e293b"))
        p.setPen(QPen(QColor("#334155"), 1))
        p.drawRoundedRect(bezel, 8, 8)

        if self.preview_pixmap and not self.preview_pixmap.isNull():
            p.drawPixmap(canvas.toRect(), self.preview_pixmap)
            p.end()
            return

        # Background fill of the canvas video screen
        p.fillRect(canvas, QColor(self.cfg.bg_color or "#000000"))
        p.setPen(QPen(QColor("#0f172a"), 1))
        p.drawRect(canvas)

        rects = self._element_rects(canvas)

        # Main video box
        main_r = rects["main"]
        p.fillRect(main_r, QColor("#1e293b"))
        p.setPen(QPen(QColor("#3b82f6"), 2, Qt.PenStyle.DashLine))
        p.drawRect(main_r)
        p.setPen(QColor("#f8fafc"))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        p.drawText(main_r, Qt.AlignmentFlag.AlignCenter, "INPUT VIDEO\n(kéo để di chuyển)")

        # Subtitle
        if self.cfg.add_title and self.cfg.enable_subtitle:
            sr = rects["sub"]
            if self.cfg.sub_bg_on:
                p.fillRect(sr, QColor(self.cfg.sub_bg_color))
            p.setPen(QColor(self.cfg.sub_color))
            p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            p.drawText(sr, Qt.AlignmentFlag.AlignCenter, "SUBTITLE VIDEO NAME")

        # Part badge
        if self.cfg.add_part:
            pr = rects["part"]
            if self.cfg.part_bg_on:
                p.fillRect(pr, QColor(self.cfg.part_bg_color))
            p.setPen(QColor(self.cfg.part_color))
            p.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
            p.drawText(pr, Qt.AlignmentFlag.AlignCenter, "PART 1")

        # Logo
        if self.cfg.logo_enabled:
            lr = rects["logo"]
            p.fillRect(lr, QColor(59, 130, 246, int(180 * self.cfg.logo_opacity)))
            p.setPen(QColor("#ffffff"))
            p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            p.drawText(lr, Qt.AlignmentFlag.AlignCenter, "LOGO")

        p.end()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() != Qt.MouseButton.LeftButton:
            return
        canvas = self._canvas_rect()
        rects = self._element_rects(canvas)
        pt = event.position()
        for key in ("logo", "part", "sub", "main"):
            if key == "logo" and not self.cfg.logo_enabled:
                continue
            if rects[key].contains(pt):
                self._drag_target = key
                self._drag_start = pt
                self.preview_pixmap = None
                break

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if not self._drag_target:
            return
        canvas = self._canvas_rect()
        pt = event.position()
        dx = (pt.x() - self._drag_start.x()) / max(1.0, canvas.width())
        dy = (pt.y() - self._drag_start.y()) / max(1.0, canvas.height())
        self._drag_start = pt

        if self._drag_target == "main":
            self.cfg.main_pos_x = max(0.0, min(1.0, self.cfg.main_pos_x + dx))
            self.cfg.main_pos_y = max(0.0, min(1.0, self.cfg.main_pos_y + dy))
        elif self._drag_target == "sub":
            self.cfg.sub_x = max(0.0, min(1.0, self.cfg.sub_x + dx))
            self.cfg.sub_y = max(0.0, min(1.0, self.cfg.sub_y + dy))
        elif self._drag_target == "part":
            self.cfg.part_x = max(0.0, min(1.0, self.cfg.part_x + dx))
            self.cfg.part_y = max(0.0, min(1.0, self.cfg.part_y + dy))
        elif self._drag_target == "logo":
            self.cfg.logo_x = max(0.0, min(1.0, self.cfg.logo_x + dx))
            self.cfg.logo_y = max(0.0, min(1.0, self.cfg.logo_y + dy))

        self.positions_changed.emit()
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        self._drag_target = None

