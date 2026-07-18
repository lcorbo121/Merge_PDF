"""
Unir PDF  -  Aplicacion de escritorio para fusionar archivos PDF en uno solo.

Replica la funcionalidad de https://www.ilovepdf.com/es/unir_pdf
  - Anadir PDFs con un boton o arrastrando y soltando sobre la ventana
  - Tablero de tarjetas animadas (una por PDF) con miniatura
  - Reordenar arrastrando: las demas tarjetas se reacomodan con animaciones suaves
  - Rotar paginas y elegir rango por archivo
  - Previsualizar cualquier PDF
  - Unir todo en un unico PDF respetando el orden

Tecnologia: Python + PySide6 (Qt) + PyMuPDF (miniaturas) + pypdf (fusion).
"""

import sys
import os
import io
import math
import itertools

import fitz  # PyMuPDF -> para renderizar miniaturas
from pypdf import PdfReader, PdfWriter

from PySide6.QtCore import (
    Qt, QSize, QPoint, QPointF, QRectF, QObject, QRunnable, QThreadPool,
    Signal, Slot, QPropertyAnimation, QEasingCurve, QUrl,
)
from PySide6.QtGui import (
    QImage, QPixmap, QIcon, QColor, QPainter, QFont, QTransform, QFontMetrics,
    QPen, QPainterPath, QDesktopServices,
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QMessageBox, QFrame, QInputDialog, QDialog, QScrollArea,
    QStackedWidget, QGraphicsDropShadowEffect, QGraphicsOpacityEffect,
    QRadioButton, QLineEdit, QSpinBox,
)

def resource_path(name: str) -> str:
    """Ruta a un recurso, valida en desarrollo y dentro del .exe (PyInstaller)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


# ----------------------------------------------------------------------------
# Tema visual: si existe theme.json (empaquetado junto a la app) se usa para
# personalizar colores y marca (ediciones corporativas). Sin el, tema verde.
# ----------------------------------------------------------------------------
def _load_theme() -> dict:
    path = resource_path("theme.json")
    if os.path.exists(path):
        try:
            import json
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            pass
    return {}


_T = _load_theme()

ACCENT = _T.get("accent", "#0f5f43")            # color principal
ACCENT_DARK = _T.get("accent_dark", "#0a4732")  # hover
ACCENT_PRESSED = _T.get("accent_pressed", "#083a29")
TITLE_COLOR = _T.get("title_color", "#23282e")  # color del titulo de la app
SELECTED_BG = _T.get("selected_bg", "#f4faf7")  # fondo de tarjeta seleccionada
PILL_BG = _T.get("pill_bg", "#f2f8f5")          # pastilla de credito
PILL_BORDER = _T.get("pill_border", "#dce9e2")
RANGE_BG = _T.get("range_bg", "#f1ecfa")        # boton rango de paginas
RANGE_FG = _T.get("range_fg", "#6d4fa1")
RANGE_BORDER = _T.get("range_border", "#ddd1f0")
RANGE_HOVER = _T.get("range_hover", "#e6ddf5")
WINDOW_TITLE = _T.get("window_title", "CONTROL PDF")
APP_ICON = _T.get("icon", "icon.ico")           # icono de ventana/barra de tareas
CREDIT_TEXT = _T.get("credit_text", "LUCAS CORBO")
CREDIT_SMALL = bool(_T.get("credit_small", False))
CREDIT_URL = _T.get("credit_url", "https://www.linkedin.com/in/lcorbo-garateguy/")
HEADER_LOGO = _T.get("header_logo")             # imagen de marca en el header
WATERMARK = _T.get("watermark")                 # logo de fondo en el tablero
WATERMARK_OPACITY = float(_T.get("watermark_opacity", 0.07))

THUMB_W = 150             # ancho de la miniatura en px
THUMB_H = 186             # alto de la miniatura en px
CARD_W = 188              # ancho de la tarjeta
CARD_H = 258              # alto de la tarjeta
GAP = 18                  # separacion entre tarjetas
ANIM_MS = 220             # duracion de las animaciones de reordenamiento

# contador global para asignar un id estable a cada tarjeta
_id_counter = itertools.count(1)

# formatos de imagen que se convierten automaticamente a PDF
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff", ".gif")
SUPPORTED_EXTS = (".pdf",) + IMAGE_EXTS


def is_image(path: str) -> bool:
    return path.lower().endswith(IMAGE_EXTS)


_WM_CACHE = "?"           # cache perezosa del pixmap de marca de agua


def _watermark_pixmap():
    """Logo de marca de agua (cacheado), o None si el tema no define uno."""
    global _WM_CACHE
    if _WM_CACHE == "?":
        if WATERMARK:
            path = resource_path(WATERMARK)
            _WM_CACHE = QPixmap(path) if os.path.exists(path) else None
        else:
            _WM_CACHE = None
    return _WM_CACHE


def paint_watermark(widget):
    """Dibuja el logo del tema centrado y translucido sobre el widget."""
    pm = _watermark_pixmap()
    if pm is None or pm.isNull():
        return
    p = QPainter(widget)
    p.setOpacity(WATERMARK_OPACITY)
    w = min(int(widget.width() * 0.5), 460)
    if w < 40:
        p.end()
        return
    scaled = pm.scaledToWidth(w, Qt.SmoothTransformation)
    x = (widget.width() - scaled.width()) // 2
    y = (widget.height() - scaled.height()) // 2
    p.drawPixmap(x, y, scaled)
    p.end()


# ----------------------------------------------------------------------------
# Workers: miniatura + conteo de paginas (en segundo plano)
# ----------------------------------------------------------------------------
class ThumbSignals(QObject):
    done = Signal(int, QImage, int)     # item_id, imagen, num_paginas
    failed = Signal(int, str)


class ThumbWorker(QRunnable):
    def __init__(self, item_id: int, path: str):
        super().__init__()
        self.item_id = item_id
        self.path = path
        self.signals = ThumbSignals()

    @Slot()
    def run(self):
        try:
            doc = fitz.open(self.path)
            n_pages = doc.page_count
            page = doc.load_page(0)
            rect = page.rect
            scale = min(THUMB_W / rect.width, THUMB_H / rect.height)
            matrix = fitz.Matrix(scale, scale)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            img = QImage(
                pix.samples, pix.width, pix.height, pix.stride,
                QImage.Format_RGB888,
            ).copy()
            doc.close()
            self.signals.done.emit(self.item_id, img, n_pages)
        except Exception as exc:
            self.signals.failed.emit(self.item_id, str(exc))


# ----------------------------------------------------------------------------
# Worker: fusiona los PDFs (aplica rotacion y rango por archivo)
# ----------------------------------------------------------------------------
class MergeSignals(QObject):
    done = Signal(str)
    failed = Signal(str)


class MergeWorker(QRunnable):
    def __init__(self, specs: list[dict], output: str):
        super().__init__()
        self.specs = specs
        self.output = output
        self.signals = MergeSignals()

    @Slot()
    def run(self):
        writer = PdfWriter()
        try:
            for spec in self.specs:
                path = spec["path"]
                if is_image(path):
                    # convertir la imagen a un PDF de una pagina (en memoria)
                    img_doc = fitz.open(path)
                    pdf_bytes = img_doc.convert_to_pdf()
                    img_doc.close()
                    reader = PdfReader(io.BytesIO(pdf_bytes))
                else:
                    reader = PdfReader(path)
                if reader.is_encrypted:
                    reader.decrypt("")
                total = len(reader.pages)
                indices = parse_ranges(spec.get("ranges"), total)
                rotation = spec.get("rotation", 0) % 360
                for idx in indices:
                    page = reader.pages[idx]
                    if rotation:
                        page.rotate(rotation)
                    writer.add_page(page)
            with open(self.output, "wb") as fh:
                writer.write(fh)
            writer.close()
            self.signals.done.emit(self.output)
        except Exception as exc:
            self.signals.failed.emit(str(exc))


def parse_split_ranges(spec: str, total: int) -> list[list[int]]:
    """Convierte "1-3,5,7-9" en partes separadas: [[0,1,2],[4],[6,7,8]].

    Cada tramo separado por coma se convierte en un PDF independiente.
    """
    parts = []
    for chunk in str(spec).split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            a, b = chunk.split("-", 1)
            start, end = int(a), int(b)
            if start > end:
                start, end = end, start
            pages = [p - 1 for p in range(start, end + 1) if 1 <= p <= total]
        else:
            p = int(chunk)
            pages = [p - 1] if 1 <= p <= total else []
        if pages:
            parts.append(pages)
    return parts


class SplitSignals(QObject):
    done = Signal(list)                 # rutas de los PDFs generados
    failed = Signal(str)


class SplitWorker(QRunnable):
    """Divide un PDF en varios archivos segun una lista de partes."""

    def __init__(self, path: str, parts: list[list[int]], out_dir: str,
                 base: str, single_pages: bool):
        super().__init__()
        self.path = path
        self.parts = parts
        self.out_dir = out_dir
        self.base = base
        self.single_pages = single_pages   # nombrar como pagina suelta
        self.signals = SplitSignals()

    @Slot()
    def run(self):
        try:
            reader = PdfReader(self.path)
            if reader.is_encrypted:
                reader.decrypt("")
            outputs = []
            for part in self.parts:
                writer = PdfWriter()
                for idx in part:
                    writer.add_page(reader.pages[idx])
                if self.single_pages or len(part) == 1:
                    name = f"{self.base}_pagina_{part[0] + 1}.pdf"
                else:
                    name = f"{self.base}_paginas_{part[0] + 1}-{part[-1] + 1}.pdf"
                out = os.path.join(self.out_dir, name)
                # evitar sobrescribir silenciosamente
                n = 2
                while os.path.exists(out):
                    out = os.path.join(self.out_dir, name[:-4] + f"_{n}.pdf")
                    n += 1
                with open(out, "wb") as fh:
                    writer.write(fh)
                writer.close()
                outputs.append(out)
            self.signals.done.emit(outputs)
        except Exception as exc:
            self.signals.failed.emit(str(exc))


class CompressSignals(QObject):
    done = Signal(list)                 # [(ruta, bytes_antes, bytes_despues)]
    failed = Signal(str)


class CompressWorker(QRunnable):
    """Comprime PDFs recomprimiendo imagenes y limpiando el documento."""

    def __init__(self, jobs: list, quality: int, dpi_target: int,
                 dpi_threshold: int):
        super().__init__()
        self.jobs = jobs                # lista de (origen, destino)
        self.quality = quality
        self.dpi_target = dpi_target
        self.dpi_threshold = dpi_threshold
        self.signals = CompressSignals()

    @Slot()
    def run(self):
        try:
            results = []
            for src, out in self.jobs:
                doc = fitz.open(src)
                # recomprimir/submuestrear imagenes (si la version lo soporta)
                try:
                    doc.rewrite_images(
                        dpi_threshold=self.dpi_threshold,
                        dpi_target=self.dpi_target,
                        quality=self.quality,
                        lossy=True, lossless=True,
                    )
                except Exception:
                    pass
                # reducir fuentes incrustadas a los glifos usados
                try:
                    doc.subset_fonts()
                except Exception:
                    pass
                doc.save(out, garbage=4, deflate=True, clean=True)
                doc.close()
                results.append((out, os.path.getsize(src), os.path.getsize(out)))
            self.signals.done.emit(results)
        except Exception as exc:
            self.signals.failed.emit(str(exc))


def parse_ranges(spec, total: int) -> list[int]:
    """Convierte "1-3,5,8-10" en indices 0-based validados. None/"" = todas."""
    if not spec or not str(spec).strip():
        return list(range(total))
    indices = []
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            start, end = int(a), int(b)
            if start > end:
                start, end = end, start
            for p in range(start, end + 1):
                if 1 <= p <= total:
                    indices.append(p - 1)
        else:
            p = int(part)
            if 1 <= p <= total:
                indices.append(p - 1)
    seen, result = set(), []
    for i in indices:
        if i not in seen:
            seen.add(i)
            result.append(i)
    return result or list(range(total))


# ----------------------------------------------------------------------------
# Imagenes de miniatura
# ----------------------------------------------------------------------------
def placeholder_pixmap() -> QPixmap:
    pix = QPixmap(THUMB_W, THUMB_H)
    pix.fill(QColor("#eef1f4"))
    p = QPainter(pix)
    p.setPen(QColor("#c4c9d0"))
    p.drawRect(0, 0, THUMB_W - 1, THUMB_H - 1)
    f = QFont()
    f.setPointSize(11)
    p.setFont(f)
    p.drawText(pix.rect(), Qt.AlignCenter, "PDF")
    p.end()
    return pix


def image_to_pixmap(img: QImage, rotation: int = 0) -> QPixmap:
    if rotation:
        img = img.transformed(QTransform().rotate(rotation))
    canvas = QPixmap(THUMB_W, THUMB_H)
    canvas.fill(Qt.white)
    p = QPainter(canvas)
    pm = QPixmap.fromImage(img).scaled(
        THUMB_W, THUMB_H, Qt.KeepAspectRatio, Qt.SmoothTransformation
    )
    p.drawPixmap((THUMB_W - pm.width()) // 2, (THUMB_H - pm.height()) // 2, pm)
    p.setPen(QColor("#dfe3e7"))
    p.drawRect(0, 0, THUMB_W - 1, THUMB_H - 1)
    p.end()
    return canvas


# ----------------------------------------------------------------------------
# Iconos vectoriales minimalistas (dibujados, nitidos en HiDPI)
# ----------------------------------------------------------------------------
def _blank(size: int) -> QPixmap:
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    return pm


def eye_pixmap(color: str, size: int = 18) -> QPixmap:
    """Ojo minimalista: contorno almendrado + pupila."""
    pm = _blank(size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.5)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    w = size
    path = QPainterPath()
    path.moveTo(2.2, w / 2)
    path.quadTo(w / 2, w * 0.14, w - 2.2, w / 2)
    path.quadTo(w / 2, w * 0.86, 2.2, w / 2)
    p.drawPath(path)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(w / 2, w / 2), w * 0.14, w * 0.14)
    p.end()
    return pm


def close_pixmap(color: str, size: int = 14) -> QPixmap:
    """Aspa fina de cerrar."""
    pm = _blank(size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.6)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    m = 4.0
    p.drawLine(QPointF(m, m), QPointF(size - m, size - m))
    p.drawLine(QPointF(size - m, m), QPointF(m, size - m))
    p.end()
    return pm


def rotate_pixmap(color: str, clockwise: bool = True, size: int = 16) -> QPixmap:
    """Flecha circular de rotacion."""
    pm = _blank(size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.6)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    margin = 3.0
    rect = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    p.drawArc(rect, 16 * 60, 16 * 300)   # arco con hueco arriba-derecha
    # punta de flecha en el extremo del arco (60 grados), tangente horaria
    cx = cy = size / 2
    radius = (size - 2 * margin) / 2
    theta = math.radians(60)
    px = cx + radius * math.cos(theta)
    py = cy - radius * math.sin(theta)
    tx, ty = math.sin(theta), math.cos(theta)        # direccion horaria
    nx, ny = math.cos(theta), -math.sin(theta)       # normal
    tip = QPointF(px + tx * 4.2, py + ty * 4.2)
    b1 = QPointF(px + nx * 2.6, py + ny * 2.6)
    b2 = QPointF(px - nx * 2.6, py - ny * 2.6)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawPolygon([tip, b1, b2])
    p.end()
    if not clockwise:
        pm = pm.transformed(QTransform().scale(-1, 1))
        pm.setDevicePixelRatio(2)
    return pm


def image_pixmap(color: str, size: int = 16) -> QPixmap:
    """Icono de imagen: marco con montana y sol."""
    pm = _blank(size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.5)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    frame = QRectF(2, 3, size - 4, size - 6)
    p.drawRoundedRect(frame, 2.5, 2.5)
    p.setClipRect(frame.adjusted(1, 1, -1, -1))
    # sol
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(size * 0.38, size * 0.42), 1.7, 1.7)
    # montanas
    path = QPainterPath()
    path.moveTo(2, size - 3)
    path.lineTo(size * 0.42, size * 0.52)
    path.lineTo(size * 0.60, size * 0.70)
    path.lineTo(size * 0.74, size * 0.56)
    path.lineTo(size - 2, size - 3)
    path.closeSubpath()
    p.drawPath(path)
    p.end()
    return pm


def split_pixmap(color: str, size: int = 16) -> QPixmap:
    """Icono de dividir: dos mitades de pagina separadas con linea de corte."""
    pm = _blank(size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.5)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    # dos mitades separadas
    p.drawRoundedRect(QRectF(2, 3, size / 2 - 4, size - 6), 2, 2)
    p.drawRoundedRect(QRectF(size / 2 + 2, 3, size / 2 - 4, size - 6), 2, 2)
    # linea de corte punteada al centro
    pen2 = QPen(QColor(color))
    pen2.setWidthF(1.3)
    pen2.setStyle(Qt.DashLine)
    p.setPen(pen2)
    p.drawLine(QPointF(size / 2, 1.5), QPointF(size / 2, size - 1.5))
    p.end()
    return pm


def compress_pixmap(color: str, size: int = 16) -> QPixmap:
    """Icono de comprimir: dos flechas convergiendo hacia una barra central."""
    pm = _blank(size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.5)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    c = size / 2
    # barra central
    p.drawLine(QPointF(3, c), QPointF(size - 3, c))
    # flecha superior hacia abajo
    p.drawLine(QPointF(c, 1.5), QPointF(c, c - 3.2))
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawPolygon([QPointF(c - 2.4, c - 3.6), QPointF(c + 2.4, c - 3.6),
                   QPointF(c, c - 1.2)])
    # flecha inferior hacia arriba
    p.setPen(pen)
    p.drawLine(QPointF(c, size - 1.5), QPointF(c, c + 3.2))
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawPolygon([QPointF(c - 2.4, c + 3.6), QPointF(c + 2.4, c + 3.6),
                   QPointF(c, c + 1.2)])
    p.end()
    return pm


class IconButton(QPushButton):
    """Boton redondo con icono vectorial que cambia de color al hover."""

    def __init__(self, normal_pm: QPixmap, hover_pm: QPixmap, parent=None):
        super().__init__(parent)
        self._normal = QIcon(normal_pm)
        self._hover = QIcon(hover_pm)
        self.setIcon(self._normal)
        ratio = normal_pm.devicePixelRatio()
        self.setIconSize(QSize(int(normal_pm.width() / ratio),
                               int(normal_pm.height() / ratio)))

    def enterEvent(self, event):
        self.setIcon(self._hover)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setIcon(self._normal)
        super().leaveEvent(event)


# ----------------------------------------------------------------------------
# Tarjeta de un PDF
# ----------------------------------------------------------------------------
class PdfCard(QFrame):
    def __init__(self, board, path, item_id):
        super().__init__(board)
        self.board = board
        self.path = path
        self.item_id = item_id
        self.rotation = 0
        self.ranges = None
        self.pages = None
        self.base_img = None
        self._selected = False
        self._dragging = False
        self._new = True

        self.setObjectName("card")
        self.setFixedSize(CARD_W, CARD_H)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(16)
        shadow.setColor(QColor(0, 0, 0, 45))
        shadow.setOffset(0, 3)
        self.setGraphicsEffect(shadow)
        self._shadow = shadow

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 12, 10, 10)
        lay.setSpacing(6)

        self.thumb = QLabel()
        self.thumb.setObjectName("thumb")
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setFixedHeight(THUMB_H)
        self.thumb.setPixmap(placeholder_pixmap())

        self.name = QLabel()
        self.name.setObjectName("cardName")
        self.name.setAlignment(Qt.AlignCenter)

        self.info = QLabel("...")
        self.info.setObjectName("cardInfo")
        self.info.setAlignment(Qt.AlignCenter)

        lay.addWidget(self.thumb)
        lay.addWidget(self.name)
        lay.addWidget(self.info)

        # numero de orden (esquina superior izquierda)
        self.badge = QLabel("1", self)
        self.badge.setObjectName("badge")
        self.badge.setFixedSize(22, 22)
        self.badge.setAlignment(Qt.AlignCenter)

        # boton cerrar (quitar) - aspa vectorial minimalista
        self.close_btn = IconButton(close_pixmap("#9aa1a9"),
                                    close_pixmap("#ffffff"), self)
        self.close_btn.setObjectName("cardClose")
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.setToolTip("Quitar")
        self.close_btn.clicked.connect(lambda: self.board.removeRequested.emit(self))

        # boton de ojo (previsualizar) - icono vectorial minimalista
        self.eye = IconButton(eye_pixmap("#4a5058"),
                              eye_pixmap("#ffffff"), self)
        self.eye.setObjectName("cardEye")
        self.eye.setFixedSize(28, 28)
        self.eye.setCursor(Qt.PointingHandCursor)
        self.eye.setToolTip("Previsualizar")
        self.eye.clicked.connect(lambda: self.board.previewRequested.emit(self))

        self.setCursor(Qt.OpenHandCursor)
        self._set_name()

        # animaciones reutilizables
        self._pos_anim = QPropertyAnimation(self, b"pos", self)
        self._pos_anim.setDuration(ANIM_MS)
        self._pos_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._blur_anim = QPropertyAnimation(self._shadow, b"blurRadius", self)
        self._blur_anim.setDuration(150)

        self._place_overlays()

    # ---- apariencia -----------------------------------------------------
    def _set_name(self):
        fm = QFontMetrics(self.name.font())
        self.name.setText(fm.elidedText(
            os.path.basename(self.path), Qt.ElideMiddle, CARD_W - 26))
        self.name.setToolTip(self.path)

    def _place_overlays(self):
        self.badge.move(16, 18)
        self.close_btn.move(self.width() - self.close_btn.width() - 15, 17)
        self.eye.move(self.width() - self.eye.width() - 16,
                      12 + THUMB_H - self.eye.height() - 6)

    def update_thumb(self):
        if self.base_img is None:
            self.thumb.setPixmap(placeholder_pixmap())
        else:
            self.thumb.setPixmap(image_to_pixmap(self.base_img, self.rotation))

    def update_info(self):
        pages = self.pages
        if isinstance(pages, int):
            eff = len(parse_ranges(self.ranges, pages))
            txt = f"{eff} pag."
            if self.ranges:
                txt += f"  p.{self.ranges}"
        elif pages is None:
            txt = "..."
        else:
            txt = "error"
        if self.rotation:
            txt += f"  ⟳{self.rotation}°"
        self.info.setText(txt)

    def set_order(self, n):
        self.badge.setText(str(n))

    def set_selected(self, value):
        self._selected = value
        self.setProperty("selected", "true" if value else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def set_dragging(self, value):
        self._dragging = value
        if value:
            self.setCursor(Qt.ClosedHandCursor)
            self._shadow.setColor(QColor(0, 0, 0, 80))
            self._shadow.setOffset(0, 10)
            self._anim_blur(38)
            self.raise_()
        else:
            self.setCursor(Qt.OpenHandCursor)
            self._shadow.setColor(QColor(0, 0, 0, 45))
            self._shadow.setOffset(0, 3)
            self._anim_blur(16)

    def _anim_blur(self, value):
        self._blur_anim.stop()
        self._blur_anim.setStartValue(self._shadow.blurRadius())
        self._blur_anim.setEndValue(value)
        self._blur_anim.start()

    def animate_to(self, pos: QPoint, animate=True):
        if animate:
            self._pos_anim.stop()
            self._pos_anim.setStartValue(self.pos())
            self._pos_anim.setEndValue(pos)
            self._pos_anim.start()
        else:
            self.move(pos)

    # ---- eventos --------------------------------------------------------
    def enterEvent(self, event):
        if not self._dragging:
            self._anim_blur(28)
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self._dragging:
            self._anim_blur(16)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.board.card_pressed(self, event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.board.card_moved(self, event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.board.card_released(self, event)

    def mouseDoubleClickEvent(self, event):
        self.board.previewRequested.emit(self)


# ----------------------------------------------------------------------------
# Tablero: coloca las tarjetas en una rejilla y las anima al reordenar
# ----------------------------------------------------------------------------
class CardBoard(QWidget):
    filesDropped = Signal(list)
    orderChanged = Signal()
    countChanged = Signal()
    selectionChanged = Signal()
    previewRequested = Signal(object)
    removeRequested = Signal(object)

    def __init__(self):
        super().__init__()
        self.setObjectName("board")
        self.setAcceptDrops(True)
        self.cards = []
        self._selected = []
        self._current = None
        # estado de arrastre
        self._press_card = None
        self._drag_card = None
        self._press_global = QPoint()
        self._press_offset = QPoint()

    # ---- rejilla --------------------------------------------------------
    def _cols(self):
        return max(1, (self.width() - GAP) // (CARD_W + GAP))

    def _slot(self, i, cols):
        row, col = divmod(i, cols)
        return QPoint(GAP + col * (CARD_W + GAP), GAP + row * (CARD_H + GAP))

    def relayout(self, animate=True, skip=None):
        cols = self._cols()
        for i, card in enumerate(self.cards):
            card.set_order(i + 1)
            slot = self._slot(i, cols)
            if card is skip:
                continue
            if card._new:
                card._new = False
                card.show()
                card.move(slot.x(), slot.y() + 28)  # entra deslizando hacia arriba
            card.animate_to(slot, animate)
        rows = (len(self.cards) + cols - 1) // cols if self.cards else 0
        self.setMinimumHeight(GAP + rows * (CARD_H + GAP))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.relayout(animate=False)

    def showEvent(self, event):
        super().showEvent(event)
        self.relayout(animate=False)

    def paintEvent(self, event):
        super().paintEvent(event)
        paint_watermark(self)   # logo corporativo de fondo (si el tema lo define)

    # ---- gestion de tarjetas -------------------------------------------
    def add_card(self, path):
        card = PdfCard(self, path, next(_id_counter))
        card.update_info()
        self.cards.append(card)
        self.relayout(animate=True)
        self.countChanged.emit()
        return card

    def remove_card(self, card):
        if card not in self.cards:
            return
        self.cards.remove(card)
        if card in self._selected:
            self._selected.remove(card)
        # desvanecer y eliminar
        eff = QGraphicsOpacityEffect(card)
        card.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", card)
        anim.setDuration(160)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.finished.connect(card.deleteLater)
        anim.start()
        card._fade = anim
        self.relayout(animate=True)
        self.countChanged.emit()
        self.selectionChanged.emit()

    def clear(self):
        for card in self.cards:
            card.deleteLater()
        self.cards = []
        self._selected = []
        self._current = None
        self.relayout(animate=False)
        self.countChanged.emit()
        self.selectionChanged.emit()

    def card_by_id(self, cid):
        for c in self.cards:
            if c.item_id == cid:
                return c
        return None

    def selected_cards(self):
        return list(self._selected)

    # ---- seleccion ------------------------------------------------------
    def _select(self, card, ctrl):
        if ctrl:
            if card in self._selected:
                self._selected.remove(card)
                card.set_selected(False)
            else:
                self._selected.append(card)
                card.set_selected(True)
        else:
            if not (card in self._selected and len(self._selected) == 1):
                for c in self._selected:
                    c.set_selected(False)
                self._selected = [card]
                card.set_selected(True)
        self._current = card
        self.selectionChanged.emit()

    def clear_selection(self):
        for c in self._selected:
            c.set_selected(False)
        self._selected = []
        self.selectionChanged.emit()

    def mousePressEvent(self, event):
        # click en zona vacia -> deseleccionar
        self.clear_selection()
        super().mousePressEvent(event)

    # ---- arrastre de tarjetas ------------------------------------------
    def card_pressed(self, card, event):
        self._press_card = card
        self._drag_card = None
        self._press_global = event.globalPosition().toPoint()
        self._press_offset = event.position().toPoint()
        self._select(card, bool(event.modifiers() & Qt.ControlModifier))

    def card_moved(self, card, event):
        if self._press_card is not card:
            return
        gp = event.globalPosition().toPoint()
        if self._drag_card is None:
            if (gp - self._press_global).manhattanLength() < QApplication.startDragDistance():
                return
            self._drag_card = card
            card._pos_anim.stop()
            card.set_dragging(True)
        # mover la tarjeta arrastrada siguiendo el cursor
        card.move(self.mapFromGlobal(gp) - self._press_offset)
        self._reorder_live(self.mapFromGlobal(gp))

    def card_released(self, card, event):
        if self._drag_card is card:
            card.set_dragging(False)
            self.relayout(animate=True)      # la tarjeta vuela a su hueco
            self.orderChanged.emit()
        self._press_card = None
        self._drag_card = None

    def _reorder_live(self, cursor):
        drag = self._drag_card
        others = [c for c in self.cards if c is not drag]
        cols = self._cols()
        target = 0
        for j in range(len(others)):
            slot = self._slot(j, cols)
            cx, cy = slot.x() + CARD_W / 2, slot.y() + CARD_H / 2
            if cursor.y() > cy + CARD_H / 2:
                target = j + 1
            elif cursor.y() >= cy - CARD_H / 2 and cursor.x() > cx:
                target = j + 1
        new_order = others[:target] + [drag] + others[target:]
        if new_order != self.cards:
            self.cards = new_order
            self.relayout(animate=True, skip=drag)

    # ---- soltar archivos externos --------------------------------------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        pdfs = _extract_pdfs(event.mimeData())
        if pdfs:
            self.filesDropped.emit(pdfs)
        event.acceptProposedAction()


def _extract_pdfs(mime) -> list[str]:
    """Rutas de PDFs e imagenes soltadas sobre la ventana."""
    paths = []
    if not mime.hasUrls():
        return paths
    for url in mime.urls():
        p = url.toLocalFile()
        if p.lower().endswith(SUPPORTED_EXTS) and os.path.isfile(p):
            paths.append(p)
    return paths


# ----------------------------------------------------------------------------
# Previsualizacion de un PDF (dialogo con render en segundo plano)
# ----------------------------------------------------------------------------
class PreviewSignals(QObject):
    page = Signal(int, QImage)
    done = Signal(int)
    failed = Signal(str)


class PreviewWorker(QRunnable):
    def __init__(self, path: str, rotation: int, width: int):
        super().__init__()
        self.path = path
        self.rotation = rotation % 360
        self.width = width
        self.signals = PreviewSignals()
        self._stop = False

    def stop(self):
        self._stop = True

    @Slot()
    def run(self):
        try:
            doc = fitz.open(self.path)
            if is_image(self.path):
                # pasar la imagen a PDF para poder rotar/paginar igual
                pdf_bytes = doc.convert_to_pdf()
                doc.close()
                doc = fitz.open("pdf", pdf_bytes)
            n = doc.page_count
            for i in range(n):
                if self._stop:
                    break
                page = doc.load_page(i)
                if self.rotation:
                    page.set_rotation((page.rotation + self.rotation) % 360)
                scale = self.width / page.rect.width
                pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                img = QImage(
                    pix.samples, pix.width, pix.height, pix.stride,
                    QImage.Format_RGB888,
                ).copy()
                self.signals.page.emit(i, img)
            doc.close()
            self.signals.done.emit(n)
        except Exception as exc:
            self.signals.failed.emit(str(exc))


class PreviewDialog(QDialog):
    def __init__(self, path: str, rotation: int = 0, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Vista previa  -  " + os.path.basename(path))
        icon_file = resource_path(APP_ICON)
        if os.path.exists(icon_file):
            self.setWindowIcon(QIcon(icon_file))
        self.resize(760, 820)
        self._count = 0

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        self.status = QLabel("Cargando vista previa...")
        self.status.setObjectName("previewStatus")
        v.addWidget(self.status)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setObjectName("previewScroll")
        self.container = QWidget()
        self.vbox = QVBoxLayout(self.container)
        self.vbox.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.vbox.setContentsMargins(16, 16, 16, 16)
        self.vbox.setSpacing(14)
        self.scroll.setWidget(self.container)
        v.addWidget(self.scroll, 1)

        self._worker = PreviewWorker(path, rotation, 660)
        self._worker.signals.page.connect(self._add_page)
        self._worker.signals.done.connect(self._done)
        self._worker.signals.failed.connect(self._failed)
        QThreadPool.globalInstance().start(self._worker)

    @Slot(int, QImage)
    def _add_page(self, index, img):
        lbl = QLabel()
        lbl.setPixmap(QPixmap.fromImage(img))
        lbl.setAlignment(Qt.AlignHCenter)
        lbl.setObjectName("previewPage")
        self.vbox.addWidget(lbl)
        self._count += 1
        self.status.setText(f"Pagina {self._count}")

    @Slot(int)
    def _done(self, n):
        self.status.setText(f"{n} pagina{'s' if n != 1 else ''}")

    @Slot(str)
    def _failed(self, msg):
        self.status.setText("No se pudo previsualizar: " + msg)

    def closeEvent(self, event):
        self._worker.stop()
        super().closeEvent(event)


# ----------------------------------------------------------------------------
# Zona vacia (estado inicial) que acepta archivos soltados
# ----------------------------------------------------------------------------
class DropZone(QFrame):
    filesDropped = Signal(list)
    selectClicked = Signal()

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setObjectName("dropzone")
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(18)

        title = QLabel("Arrastra y suelta tus archivos PDF o imagenes aqui")
        title.setAlignment(Qt.AlignCenter)
        title.setObjectName("dzTitle")

        sub = QLabel("o")
        sub.setAlignment(Qt.AlignCenter)
        sub.setObjectName("dzSub")

        btn = QPushButton("Seleccionar archivos PDF")
        btn.setObjectName("primary")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self.selectClicked.emit)

        wrap = QHBoxLayout()
        wrap.addStretch()
        wrap.addWidget(btn)
        wrap.addStretch()

        layout.addStretch()
        layout.addWidget(title)
        layout.addWidget(sub)
        layout.addLayout(wrap)
        layout.addStretch()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        pdfs = _extract_pdfs(event.mimeData())
        if pdfs:
            self.filesDropped.emit(pdfs)
        event.acceptProposedAction()

    def paintEvent(self, event):
        super().paintEvent(event)
        paint_watermark(self)


# ----------------------------------------------------------------------------
# Dialogo Dividir PDF (como ilovepdf: rangos, fijo cada N, extraer paginas)
# ----------------------------------------------------------------------------
class SplitDialog(QDialog):
    def __init__(self, path: str, total_pages: int, parent=None):
        super().__init__(parent)
        self.path = path
        self.total = total_pages
        self.setWindowTitle("Dividir PDF  -  " + os.path.basename(path))
        icon_file = resource_path(APP_ICON)
        if os.path.exists(icon_file):
            self.setWindowIcon(QIcon(icon_file))
        self.setMinimumWidth(440)

        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(12)

        info = QLabel(f"El documento tiene {total_pages} paginas. Elige como dividirlo:")
        info.setObjectName("splitInfo")
        v.addWidget(info)

        # modo 1: rangos personalizados
        self.rb_ranges = QRadioButton("Dividir por rangos personalizados")
        self.rb_ranges.setChecked(True)
        self.ed_ranges = QLineEdit()
        self.ed_ranges.setPlaceholderText(f"Ej: 1-3,4-{total_pages}   (cada tramo sera un PDF)")
        v.addWidget(self.rb_ranges)
        v.addWidget(self.ed_ranges)

        # modo 2: rango fijo cada N paginas
        self.rb_fixed = QRadioButton("Dividir en partes iguales, cada")
        row = QHBoxLayout()
        self.sp_n = QSpinBox()
        self.sp_n.setRange(1, max(1, total_pages))
        self.sp_n.setValue(1)
        lbl_n = QLabel("paginas")
        row.addWidget(self.rb_fixed)
        row.addWidget(self.sp_n)
        row.addWidget(lbl_n)
        row.addStretch()
        v.addLayout(row)

        # modo 3: extraer todas las paginas
        self.rb_all = QRadioButton("Extraer todas las paginas (un PDF por pagina)")
        v.addWidget(self.rb_all)

        self.summary = QLabel("")
        self.summary.setObjectName("splitSummary")
        v.addWidget(self.summary)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("Cancelar")
        cancel.setObjectName("secondary")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Dividir PDF")
        ok.setObjectName("primary")
        ok.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        v.addLayout(btns)

        # resumen en vivo
        self.rb_ranges.toggled.connect(self._update_summary)
        self.rb_fixed.toggled.connect(self._update_summary)
        self.rb_all.toggled.connect(self._update_summary)
        self.ed_ranges.textChanged.connect(self._update_summary)
        self.sp_n.valueChanged.connect(self._update_summary)
        self._update_summary()

    def _compute_parts(self):
        """Devuelve (partes, es_paginas_sueltas) segun el modo elegido."""
        if self.rb_all.isChecked():
            return [[i] for i in range(self.total)], True
        if self.rb_fixed.isChecked():
            n = self.sp_n.value()
            pages = list(range(self.total))
            return [pages[i:i + n] for i in range(0, self.total, n)], n == 1
        # rangos personalizados
        try:
            parts = parse_split_ranges(self.ed_ranges.text(), self.total)
        except ValueError:
            return None, False
        return parts, False

    def _update_summary(self, *args):
        self.ed_ranges.setEnabled(self.rb_ranges.isChecked())
        self.sp_n.setEnabled(self.rb_fixed.isChecked())
        parts, _ = self._compute_parts()
        if parts is None:
            self.summary.setText("⚠ Formato no valido. Usa numeros y guiones, ej: 1-3,4-6")
        elif not parts:
            self.summary.setText("Escribe los rangos de paginas para dividir.")
        else:
            self.summary.setText(
                f"Se generaran {len(parts)} archivo{'s' if len(parts) != 1 else ''} PDF.")

    def result_parts(self):
        return self._compute_parts()


# ----------------------------------------------------------------------------
# Dialogo Comprimir PDF (como ilovepdf: 3 niveles de compresion)
# ----------------------------------------------------------------------------
class CompressDialog(QDialog):
    # (calidad JPEG, dpi objetivo, umbral dpi)
    LEVELS = {
        "low":     (80, 150, 200),
        "medium":  (60, 120, 150),
        "extreme": (30, 72, 100),
    }

    def __init__(self, n_files: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Comprimir PDF")
        icon_file = resource_path(APP_ICON)
        if os.path.exists(icon_file):
            self.setWindowIcon(QIcon(icon_file))
        self.setMinimumWidth(430)

        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(10)

        info = QLabel(
            f"Se comprimira{'n' if n_files != 1 else ''} {n_files} "
            f"archivo{'s' if n_files != 1 else ''} PDF. Elige el nivel:")
        info.setObjectName("splitInfo")
        v.addWidget(info)

        def option(title, sub):
            rb = QRadioButton(title)
            lbl = QLabel(sub)
            lbl.setObjectName("compressSub")
            v.addWidget(rb)
            v.addWidget(lbl)
            return rb

        self.rb_low = option("Menos compresion",
                             "Alta calidad de imagen, reduce menos el tamano.")
        self.rb_medium = option("Compresion recomendada",
                                "Buena calidad y buena reduccion de tamano.")
        self.rb_medium.setChecked(True)
        self.rb_extreme = option("Compresion extrema",
                                 "Maxima reduccion de tamano, menor calidad.")

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("Cancelar")
        cancel.setObjectName("secondary")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Comprimir PDF")
        ok.setObjectName("primary")
        ok.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        v.addLayout(btns)

    def level_params(self):
        if self.rb_low.isChecked():
            return self.LEVELS["low"]
        if self.rb_extreme.isChecked():
            return self.LEVELS["extreme"]
        return self.LEVELS["medium"]


# ----------------------------------------------------------------------------
# Pastilla de credito clicable (abre el perfil del autor)
# ----------------------------------------------------------------------------
class BrandPill(QFrame):
    def __init__(self):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("LinkedIn — Lucas Corbo")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and CREDIT_URL:
            QDesktopServices.openUrl(QUrl(CREDIT_URL))
        super().mousePressEvent(event)


# ----------------------------------------------------------------------------
# Ventana principal
# ----------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(WINDOW_TITLE)
        icon_file = resource_path(APP_ICON)
        if os.path.exists(icon_file):
            self.setWindowIcon(QIcon(icon_file))
        self.resize(980, 720)
        self.pool = QThreadPool.globalInstance()
        self._merging = False

        # ---- barra superior: logo + titulo + marca -------------------------
        header = QWidget()
        header.setObjectName("header")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(20, 12, 20, 12)
        hl.setSpacing(10)

        logo = QLabel()
        header_logo = resource_path(HEADER_LOGO) if HEADER_LOGO else None
        if header_logo and os.path.exists(header_logo):
            # logo corporativo del tema
            logo.setPixmap(QPixmap(header_logo).scaledToHeight(
                40, Qt.SmoothTransformation))
        else:
            icon_png = resource_path(APP_ICON)
            if os.path.exists(icon_png):
                logo.setPixmap(QIcon(icon_png).pixmap(28, 28))
        title = QLabel("CONTROL PDF")
        title.setObjectName("appTitle")

        # credito: "by · <autor>" — pastilla fina y clicable (abre LinkedIn)
        brand = BrandPill()
        brand.setObjectName("brand")
        bl = QHBoxLayout(brand)
        if CREDIT_SMALL:
            bl.setContentsMargins(9, 1, 9, 1)
        else:
            bl.setContentsMargins(12, 2, 12, 2)
        bl.setSpacing(6)
        brand_by = QLabel("by")
        brand_by.setObjectName("brandBy")
        brand_dot = QLabel("·")
        brand_dot.setObjectName("brandDot")
        brand_name = QLabel(CREDIT_TEXT)
        brand_name.setObjectName("brandName")
        bl.addWidget(brand_by)
        bl.addWidget(brand_dot)
        bl.addWidget(brand_name)

        hl.addWidget(logo)
        hl.addWidget(title)
        hl.addStretch()
        hl.addWidget(brand)

        # ---- barra de herramientas -----------------------------------------
        toolbar = QWidget()
        toolbar.setObjectName("toolbar")
        tl = QHBoxLayout(toolbar)
        tl.setContentsMargins(18, 8, 18, 8)
        tl.setSpacing(8)

        def tool_button(text, style_name):
            b = QPushButton(text)
            b.setObjectName(style_name)
            b.setCursor(Qt.PointingHandCursor)
            return b

        self.add_btn = tool_button("+  Anadir archivos", "toolAdd")
        self.image_btn = tool_button("Imagen a PDF", "toolImage")
        self.image_btn.setIcon(QIcon(image_pixmap("#b03d72")))
        self.remove_btn = tool_button("Quitar", "toolDanger")
        self.clear_btn = tool_button("Vaciar", "toolDanger")
        self.rot_left_btn = tool_button("Rotar izq.", "toolRotate")
        self.rot_left_btn.setIcon(QIcon(rotate_pixmap("#2d5f9e", clockwise=False)))
        self.rot_right_btn = tool_button("Rotar der.", "toolRotate")
        self.rot_right_btn.setIcon(QIcon(rotate_pixmap("#2d5f9e", clockwise=True)))
        self.range_btn = tool_button("Rango de paginas...", "toolRange")
        self.split_btn = tool_button("Dividir PDF", "toolSplit")
        self.split_btn.setIcon(QIcon(split_pixmap("#197c8c")))
        self.compress_btn = tool_button("Comprimir PDF", "toolCompress")
        self.compress_btn.setIcon(QIcon(compress_pixmap("#a97a10")))

        sep = QFrame()
        sep.setObjectName("sep")
        sep.setFrameShape(QFrame.VLine)

        tl.addWidget(self.add_btn)
        tl.addWidget(self.image_btn)
        tl.addWidget(self.remove_btn)
        tl.addWidget(self.clear_btn)
        tl.addWidget(sep)
        tl.addWidget(self.rot_left_btn)
        tl.addWidget(self.rot_right_btn)
        tl.addWidget(self.range_btn)
        tl.addWidget(self.split_btn)
        tl.addWidget(self.compress_btn)
        tl.addStretch()

        # ---- centro: pila (zona vacia / tablero con scroll) ----------------
        self.dropzone = DropZone()
        self.board = CardBoard()
        self.scroll = QScrollArea()
        self.scroll.setObjectName("boardScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.board)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.dropzone)   # 0
        self.stack.addWidget(self.scroll)     # 1

        # ---- barra inferior -------------------------------------------------
        footer = QWidget()
        footer.setObjectName("footer")
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(18, 12, 18, 12)
        self.info = QLabel("0 archivos")
        self.info.setObjectName("info")
        self.merge_btn = QPushButton("Unir PDF")
        self.merge_btn.setObjectName("primary")
        self.merge_btn.setCursor(Qt.PointingHandCursor)
        self.merge_btn.setMinimumWidth(160)
        fl.addWidget(self.info)
        fl.addStretch()
        fl.addWidget(self.merge_btn)

        central = QWidget()
        cl = QVBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(header)
        cl.addWidget(toolbar)
        cl.addWidget(self.stack, 1)
        cl.addWidget(footer)
        self.setCentralWidget(central)

        # ---- conexiones -----------------------------------------------------
        self.add_btn.clicked.connect(self.pick_files)
        self.image_btn.clicked.connect(self.pick_images)
        self.remove_btn.clicked.connect(self.remove_selected)
        self.clear_btn.clicked.connect(self.clear_all)
        self.rot_left_btn.clicked.connect(lambda: self.rotate_selected(-90))
        self.rot_right_btn.clicked.connect(lambda: self.rotate_selected(90))
        self.range_btn.clicked.connect(self.set_range_selected)
        self.split_btn.clicked.connect(self.split_selected)
        self.compress_btn.clicked.connect(self.compress_selected)
        self.merge_btn.clicked.connect(self.merge)
        self.dropzone.selectClicked.connect(self.pick_files)
        self.dropzone.filesDropped.connect(self.add_files)
        self.board.filesDropped.connect(self.add_files)
        self.board.orderChanged.connect(self._update_info)
        self.board.countChanged.connect(self._on_count_changed)
        self.board.selectionChanged.connect(self._update_state)
        self.board.previewRequested.connect(self.preview_card)
        self.board.removeRequested.connect(self.remove_card)

        self.setStyleSheet(STYLE)
        self._update_state()

    # ------------------------------------------------------------------ files
    def pick_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Selecciona archivos PDF o imagenes", "",
            "PDF e imagenes (*.pdf *.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff *.gif);;"
            "Archivos PDF (*.pdf)"
        )
        if paths:
            self.add_files(paths)

    def pick_images(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Selecciona imagenes para convertir a PDF", "",
            "Imagenes (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff *.gif)"
        )
        if paths:
            self.add_files(paths)

    def add_files(self, paths):
        for path in paths:
            if not path.lower().endswith(SUPPORTED_EXTS):
                continue
            card = self.board.add_card(path)
            worker = ThumbWorker(card.item_id, path)
            worker.signals.done.connect(self._thumb_ready)
            worker.signals.failed.connect(self._thumb_failed)
            self.pool.start(worker)
        self._update_state()

    def remove_selected(self):
        for card in self.board.selected_cards():
            self.board.remove_card(card)
        self._update_state()

    def remove_card(self, card):
        self.board.remove_card(card)
        self._update_state()

    def clear_all(self):
        self.board.clear()
        self._update_state()

    # --------------------------------------------------------------- thumbs
    @Slot(int, QImage, int)
    def _thumb_ready(self, item_id, img, n_pages):
        card = self.board.card_by_id(item_id)
        if card is None:
            return
        card.base_img = img
        card.pages = n_pages
        card.update_thumb()
        card.update_info()
        self._update_info()

    @Slot(int, str)
    def _thumb_failed(self, item_id, msg):
        card = self.board.card_by_id(item_id)
        if card is None:
            return
        card.pages = "?"
        card.update_info()

    # ------------------------------------------------------------- rotate/range
    def rotate_selected(self, delta):
        cards = self.board.selected_cards()
        if not cards:
            QMessageBox.information(self, "Rotar",
                                    "Selecciona una o varias tarjetas para rotarlas.")
            return
        for card in cards:
            card.rotation = (card.rotation + delta) % 360
            card.update_thumb()
            card.update_info()

    def set_range_selected(self):
        cards = self.board.selected_cards()
        if not cards:
            QMessageBox.information(self, "Rango de paginas",
                                    "Selecciona una tarjeta para elegir su rango.")
            return
        ref = cards[0]
        total_txt = f" (1-{ref.pages})" if isinstance(ref.pages, int) else ""
        text, ok = QInputDialog.getText(
            self, "Rango de paginas",
            f"Paginas a incluir{total_txt}. Ej: 1-3,5  |  vacio = todas:",
            text=ref.ranges or "",
        )
        if not ok:
            return
        text = text.strip()
        if text:
            try:
                for part in text.split(","):
                    part = part.strip()
                    if not part:
                        continue
                    if "-" in part:
                        a, b = part.split("-", 1)
                        int(a); int(b)
                    else:
                        int(part)
            except ValueError:
                QMessageBox.warning(self, "Rango invalido",
                                    "Formato no valido. Usa numeros y guiones, ej: 1-3,5")
                return
        for card in cards:
            card.ranges = text or None
            card.update_info()
        self._update_info()

    # --------------------------------------------------------------- split
    def split_selected(self):
        cards = self.board.selected_cards()
        if len(cards) != 1:
            QMessageBox.information(
                self, "Dividir PDF",
                "Selecciona exactamente un PDF para dividirlo.")
            return
        card = cards[0]
        if is_image(card.path):
            QMessageBox.information(
                self, "Dividir PDF",
                "Las imagenes tienen una sola pagina: no se pueden dividir.\n"
                "Selecciona un archivo PDF.")
            return
        if not isinstance(card.pages, int):
            QMessageBox.information(
                self, "Dividir PDF",
                "Espera un momento: el documento aun se esta analizando.")
            return

        dlg = SplitDialog(card.path, card.pages, self)
        if dlg.exec() != QDialog.Accepted:
            return
        parts, single_pages = dlg.result_parts()
        if not parts:
            QMessageBox.warning(self, "Dividir PDF",
                                "No hay rangos validos para dividir.")
            return

        out_dir = QFileDialog.getExistingDirectory(
            self, "Carpeta donde guardar los PDFs divididos",
            os.path.dirname(card.path))
        if not out_dir:
            return

        base = os.path.splitext(os.path.basename(card.path))[0]
        self.split_btn.setEnabled(False)
        self.split_btn.setText("Dividiendo...")
        worker = SplitWorker(card.path, parts, out_dir, base, single_pages)
        worker.signals.done.connect(self._split_done)
        worker.signals.failed.connect(self._split_failed)
        self.pool.start(worker)

    @Slot(list)
    def _split_done(self, files):
        self.split_btn.setText("Dividir PDF")
        self._update_state()
        box = QMessageBox(self)
        box.setWindowTitle("Listo")
        box.setIcon(QMessageBox.Information)
        box.setText(f"El PDF se dividio en {len(files)} archivo"
                    f"{'s' if len(files) != 1 else ''}.")
        box.setInformativeText("\n".join(os.path.basename(f) for f in files[:8])
                               + ("\n..." if len(files) > 8 else ""))
        open_btn = box.addButton("Abrir carpeta", QMessageBox.AcceptRole)
        box.addButton("Cerrar", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() == open_btn and files:
            os.startfile(os.path.dirname(files[0]))

    @Slot(str)
    def _split_failed(self, msg):
        self.split_btn.setText("Dividir PDF")
        self._update_state()
        QMessageBox.critical(self, "Error al dividir",
                             f"No se pudo dividir el PDF:\n\n{msg}")

    # ------------------------------------------------------------ compress
    def compress_selected(self):
        cards = [c for c in self.board.selected_cards() if not is_image(c.path)]
        if not cards:
            QMessageBox.information(
                self, "Comprimir PDF",
                "Selecciona al menos un archivo PDF para comprimir.\n"
                "(Las imagenes no se comprimen aqui.)")
            return

        dlg = CompressDialog(len(cards), self)
        if dlg.exec() != QDialog.Accepted:
            return
        quality, dpi_target, dpi_threshold = dlg.level_params()

        jobs = []
        if len(cards) == 1:
            src = cards[0].path
            base = os.path.splitext(os.path.basename(src))[0]
            default_out = os.path.join(os.path.dirname(src),
                                       base + "_comprimido.pdf")
            out, _ = QFileDialog.getSaveFileName(
                self, "Guardar PDF comprimido", default_out,
                "Archivos PDF (*.pdf)")
            if not out:
                return
            if not out.lower().endswith(".pdf"):
                out += ".pdf"
            jobs.append((src, out))
        else:
            out_dir = QFileDialog.getExistingDirectory(
                self, "Carpeta donde guardar los PDFs comprimidos",
                os.path.dirname(cards[0].path))
            if not out_dir:
                return
            for c in cards:
                base = os.path.splitext(os.path.basename(c.path))[0]
                out = os.path.join(out_dir, base + "_comprimido.pdf")
                n = 2
                while os.path.exists(out):
                    out = os.path.join(out_dir, f"{base}_comprimido_{n}.pdf")
                    n += 1
                jobs.append((c.path, out))

        self.compress_btn.setEnabled(False)
        self.compress_btn.setText("Comprimiendo...")
        worker = CompressWorker(jobs, quality, dpi_target, dpi_threshold)
        worker.signals.done.connect(self._compress_done)
        worker.signals.failed.connect(self._compress_failed)
        self.pool.start(worker)

    @staticmethod
    def _fmt_size(n: int) -> str:
        for unit in ("B", "KB", "MB", "GB"):
            if n < 1024 or unit == "GB":
                return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
            n /= 1024
        return f"{n:.1f} GB"

    @Slot(list)
    def _compress_done(self, results):
        self.compress_btn.setText("Comprimir PDF")
        self._update_state()
        before = sum(r[1] for r in results)
        after = sum(r[2] for r in results)
        saved = (1 - after / before) * 100 if before else 0
        lines = [
            f"{os.path.basename(out)}:  "
            f"{self._fmt_size(b)} → {self._fmt_size(a)}"
            for out, b, a in results[:8]
        ]
        if len(results) > 8:
            lines.append("...")
        box = QMessageBox(self)
        box.setWindowTitle("Listo")
        box.setIcon(QMessageBox.Information)
        box.setText(f"Compresion completada: {self._fmt_size(before)} → "
                    f"{self._fmt_size(after)}  (−{saved:.0f}%)")
        box.setInformativeText("\n".join(lines))
        open_btn = box.addButton("Abrir carpeta", QMessageBox.AcceptRole)
        box.addButton("Cerrar", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() == open_btn and results:
            os.startfile(os.path.dirname(results[0][0]))

    @Slot(str)
    def _compress_failed(self, msg):
        self.compress_btn.setText("Comprimir PDF")
        self._update_state()
        QMessageBox.critical(self, "Error al comprimir",
                             f"No se pudo comprimir:\n\n{msg}")

    # ------------------------------------------------------------- preview
    def preview_card(self, card):
        if card is None:
            return
        PreviewDialog(card.path, card.rotation, self).exec()

    # --------------------------------------------------------------- estado
    def _on_count_changed(self):
        self._update_state()
        self._update_info()

    def _update_info(self):
        cards = self.board.cards
        total = 0
        for c in cards:
            if isinstance(c.pages, int):
                total += len(parse_ranges(c.ranges, c.pages))
        n = len(cards)
        if n == 0:
            self.info.setText("0 archivos")
        else:
            self.info.setText(
                f"{n} archivo{'s' if n != 1 else ''}  -  {total} paginas en total")

    def _update_state(self):
        n = len(self.board.cards)
        sel = len(self.board.selected_cards())
        self.stack.setCurrentIndex(1 if n else 0)
        self.merge_btn.setEnabled(n >= 1 and not self._merging)
        self.remove_btn.setEnabled(sel > 0)
        self.clear_btn.setEnabled(n > 0)
        self.rot_left_btn.setEnabled(sel > 0)
        self.rot_right_btn.setEnabled(sel > 0)
        self.range_btn.setEnabled(sel > 0)
        self.split_btn.setEnabled(sel == 1)
        self.compress_btn.setEnabled(sel > 0)

    # ------------------------------------------------------------------ merge
    def merge(self):
        cards = self.board.cards
        if not cards:
            QMessageBox.information(self, "Unir PDF",
                                    "Anade al menos un archivo PDF o una imagen.")
            return
        first_dir = os.path.dirname(cards[0].path)
        default_out = os.path.join(first_dir, "documento_unido.pdf")
        out, _ = QFileDialog.getSaveFileName(
            self, "Guardar PDF unido", default_out, "Archivos PDF (*.pdf)")
        if not out:
            return
        if not out.lower().endswith(".pdf"):
            out += ".pdf"

        specs = [{"path": c.path, "rotation": c.rotation, "ranges": c.ranges}
                 for c in cards]
        self._merging = True
        self.merge_btn.setEnabled(False)
        self.merge_btn.setText("Uniendo...")

        worker = MergeWorker(specs, out)
        worker.signals.done.connect(self._merge_done)
        worker.signals.failed.connect(self._merge_failed)
        self.pool.start(worker)

    @Slot(str)
    def _merge_done(self, out):
        self._merging = False
        self.merge_btn.setText("Unir PDF")
        self._update_state()
        box = QMessageBox(self)
        box.setWindowTitle("Listo")
        box.setIcon(QMessageBox.Information)
        box.setText("Los PDF se unieron correctamente.")
        box.setInformativeText(out)
        open_btn = box.addButton("Abrir carpeta", QMessageBox.AcceptRole)
        box.addButton("Cerrar", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() == open_btn:
            os.startfile(os.path.dirname(out))

    @Slot(str)
    def _merge_failed(self, msg):
        self._merging = False
        self.merge_btn.setText("Unir PDF")
        self._update_state()
        QMessageBox.critical(self, "Error al unir",
                             f"No se pudieron unir los archivos:\n\n{msg}")


# ----------------------------------------------------------------------------
# Estilos (QSS)
# ----------------------------------------------------------------------------
STYLE = f"""
QMainWindow, QWidget {{
    background: #ffffff;
    font-family: 'Segoe UI', Arial, sans-serif;
    color: #33383f;
}}
QLabel {{ background: transparent; }}
#header {{ background: #ffffff; border-bottom: 1px solid #e8ebee; }}
#appTitle {{ font-size: 20px; font-weight: 700; color: {TITLE_COLOR}; letter-spacing: -0.3px; }}
#brand {{
    background: {PILL_BG};
    border: 1px solid {PILL_BORDER};
    border-radius: {'9px' if CREDIT_SMALL else '11px'};
}}
#brand:hover {{ border-color: {ACCENT}; }}
#brandBy {{ font-size: {'9px' if CREDIT_SMALL else '10px'}; font-style: italic; color: #93a09a; background: transparent; }}
#brandDot {{ font-size: {'9px' if CREDIT_SMALL else '10px'}; color: #b9c8c1; background: transparent; }}
#brandName {{
    font-size: {'10px' if CREDIT_SMALL else '11px'}; font-weight: 600; color: {ACCENT};
    letter-spacing: {'1px' if CREDIT_SMALL else '1.5px'}; background: transparent;
}}
#toolbar {{ background: #ffffff; border-bottom: 1px solid #e8ebee; }}
#sep {{ color: #e0e3e7; margin: 2px 4px; }}
#footer {{ background: #fafbfc; border-top: 1px solid #e8ebee; }}
#info {{ color: #7a828c; font-size: 13px; }}

QPushButton#primary {{
    background: {ACCENT}; color: white; border: none; border-radius: 8px;
    padding: 10px 24px; font-size: 14px; font-weight: 600;
}}
QPushButton#primary:hover {{ background: {ACCENT_DARK}; }}
QPushButton#primary:pressed {{ background: {ACCENT_PRESSED}; }}
QPushButton#primary:disabled {{ background: #b9d2c7; }}
QPushButton#secondary {{
    background: #ffffff; color: #4a5058; border: 1px solid #d8dde2;
    border-radius: 8px; padding: 7px 14px; font-size: 13px;
}}
QPushButton#secondary:hover {{ background: #f4f6f8; border-color: #c6cdd4; }}
QPushButton#secondary:pressed {{ background: #eceff2; }}
QPushButton#secondary:disabled {{ color: #c3c9cf; border-color: #edeff2; }}

/* --- botones de la barra de herramientas, con color por accion --- */
QPushButton#toolAdd {{
    background: {ACCENT}; color: white; border: none;
    border-radius: 8px; padding: 8px 16px; font-size: 13px; font-weight: 600;
}}
QPushButton#toolAdd:hover {{ background: {ACCENT_DARK}; }}
QPushButton#toolAdd:pressed {{ background: {ACCENT_PRESSED}; }}

QPushButton#toolImage {{
    background: #fdeef4; color: #b03d72; border: 1px solid #f5cede;
    border-radius: 8px; padding: 7px 14px; font-size: 13px; font-weight: 600;
}}
QPushButton#toolImage:hover {{ background: #fadbe8; border-color: #edb9cf; }}
QPushButton#toolImage:pressed {{ background: #f5c8dc; }}

QPushButton#toolSplit {{
    background: #e6f7f9; color: #197c8c; border: 1px solid #c8e9ee;
    border-radius: 8px; padding: 7px 14px; font-size: 13px; font-weight: 600;
}}
QPushButton#toolSplit:hover {{ background: #d4f0f4; border-color: #a9dde5; }}
QPushButton#toolSplit:pressed {{ background: #c2e8ee; }}
QPushButton#toolSplit:disabled {{
    background: #f7f8f9; color: #c3c9cf; border-color: #edeff2;
}}

QPushButton#toolCompress {{
    background: #fbf3e0; color: #a97a10; border: 1px solid #efdcb2;
    border-radius: 8px; padding: 7px 14px; font-size: 13px; font-weight: 600;
}}
QPushButton#toolCompress:hover {{ background: #f6e9c8; border-color: #e5cd96; }}
QPushButton#toolCompress:pressed {{ background: #f0dfb2; }}
QPushButton#toolCompress:disabled {{
    background: #f7f8f9; color: #c3c9cf; border-color: #edeff2;
}}

QPushButton#toolDanger {{
    background: #fdeeee; color: #b8352f; border: 1px solid #f2cfcd;
    border-radius: 8px; padding: 7px 14px; font-size: 13px; font-weight: 600;
}}
QPushButton#toolDanger:hover {{ background: #f9dbd9; border-color: #e8b3b0; }}
QPushButton#toolDanger:pressed {{ background: #f3c6c3; }}
QPushButton#toolDanger:disabled {{
    background: #f7f8f9; color: #c3c9cf; border-color: #edeff2;
}}

QPushButton#toolRotate {{
    background: #eaf1fb; color: #2d5f9e; border: 1px solid #cdddf1;
    border-radius: 8px; padding: 7px 14px; font-size: 13px; font-weight: 600;
}}
QPushButton#toolRotate:hover {{ background: #dbe8f7; border-color: #b3cbe8; }}
QPushButton#toolRotate:pressed {{ background: #c9dcf2; }}
QPushButton#toolRotate:disabled {{
    background: #f7f8f9; color: #c3c9cf; border-color: #edeff2;
}}

QPushButton#toolRange {{
    background: {RANGE_BG}; color: {RANGE_FG}; border: 1px solid {RANGE_BORDER};
    border-radius: 8px; padding: 7px 14px; font-size: 13px; font-weight: 600;
}}
QPushButton#toolRange:hover {{ background: {RANGE_HOVER}; }}
QPushButton#toolRange:pressed {{ background: {RANGE_BORDER}; }}
QPushButton#toolRange:disabled {{
    background: #f7f8f9; color: #c3c9cf; border-color: #edeff2;
}}

#dropzone {{
    background: #fbfcfd; border: 2px dashed #c9d0d8; border-radius: 12px; margin: 24px;
}}
#dzTitle {{ font-size: 18px; color: #545b64; font-weight: 600; }}
#dzSub {{ font-size: 14px; color: #9aa1a9; }}

#boardScroll {{ border: none; background: #f6f8fa; }}
#board {{ background: #f6f8fa; }}

#card {{
    background: #ffffff;
    border: 1px solid #e6e9ec;
    border-radius: 12px;
}}
#card[selected="true"] {{
    border: 2px solid {ACCENT};
    background: {SELECTED_BG};
}}
#thumb {{ background: transparent; }}
#cardName {{ font-size: 12px; font-weight: 600; color: #3b414a; }}
#cardInfo {{ font-size: 11px; color: #8a919b; }}
#badge {{
    background: {ACCENT}; color: white; font-size: 11px; font-weight: 700;
    border-radius: 11px;
}}
QPushButton#cardClose {{
    background: transparent; border: none; border-radius: 12px;
}}
QPushButton#cardClose:hover {{ background: #e5484d; }}
QPushButton#cardEye {{
    background: rgba(255,255,255,0.94); border: 1px solid #dfe3e7;
    border-radius: 14px;
}}
QPushButton#cardEye:hover {{ background: {ACCENT}; border-color: {ACCENT}; }}

#splitInfo {{ font-size: 13px; color: #3b414a; font-weight: 600; }}
#compressSub {{ font-size: 11px; color: #8a919b; margin-left: 26px; }}
#splitSummary {{ font-size: 12px; color: {ACCENT}; font-weight: 600; padding-top: 2px; }}
QRadioButton {{ font-size: 13px; color: #3b414a; spacing: 8px; }}
QLineEdit {{
    border: 1px solid #d8dde2; border-radius: 6px; padding: 7px 10px;
    font-size: 13px; background: #ffffff;
}}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QLineEdit:disabled {{ background: #f5f6f8; color: #b6bcc3; }}
QSpinBox {{
    border: 1px solid #d8dde2; border-radius: 6px; padding: 4px 6px;
    font-size: 13px; background: #ffffff; min-width: 56px;
}}
QSpinBox:disabled {{ background: #f5f6f8; color: #b6bcc3; }}

#previewStatus {{
    background: {ACCENT}; color: white; font-size: 13px; font-weight: 600; padding: 8px 16px;
}}
#previewScroll {{ background: #eef1f4; border: none; }}
QLabel#previewPage {{ border: 1px solid #cfd4da; background: white; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #c7ced6; border-radius: 6px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #aab3bd; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
"""


def main():
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "LucasCorbo.UnirPDF.1")
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName("CONTROL PDF")
    app.setFont(QFont("Segoe UI", 10))
    icon_file = resource_path(APP_ICON)
    if os.path.exists(icon_file):
        app.setWindowIcon(QIcon(icon_file))
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
