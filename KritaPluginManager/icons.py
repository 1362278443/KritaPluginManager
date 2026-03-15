"""
SVG icon rendering for the Krita Plugin Manager UI.

Loads SVG files from the icons/ directory and renders them via QSvgRenderer.
Icons are Lucide-style (24x24 viewBox, stroke-based, rounded caps/joins).
"""

from __future__ import annotations

import os
import re

try:
    from PyQt6.QtCore import QByteArray
    from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
except ImportError:
    from PyQt5.QtCore import QByteArray
    from PyQt5.QtGui import QColor, QIcon, QPainter, QPixmap

try:
    try:
        from PyQt6.QtSvg import QSvgRenderer
    except ImportError:
        from PyQt5.QtSvg import QSvgRenderer
    _HAS_SVG = True
except ImportError:
    _HAS_SVG = False

# ---------------------------------------------------------------------------
# Load SVG files from the icons/ directory
# ---------------------------------------------------------------------------

_ICONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")

_svg_cache: dict[str, bytes] = {}


def _load_svg(name: str) -> bytes | None:
    """Load an SVG file by name and return its raw bytes."""
    if name in _svg_cache:
        return _svg_cache[name]
    path = os.path.join(_ICONS_DIR, f"{name}.svg")
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        data = f.read()
    _svg_cache[name] = data
    return data


def _recolor_svg(svg_data: bytes, color: str) -> bytes:
    """Replace stroke='currentColor' with the given color."""
    text = svg_data.decode("utf-8")
    text = re.sub(
        r'stroke="currentColor"',
        f'stroke="{color}"',
        text,
    )
    return text.encode("utf-8")


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------

def pixmap(name: str, size: int = 16, color: str = "#888888") -> QPixmap:
    """Render a named icon to a QPixmap at *size* x *size* pixels."""
    svg_data = _load_svg(name)
    if svg_data is None:
        svg_data = _load_svg("package")

    if _HAS_SVG and svg_data is not None:
        colored = _recolor_svg(svg_data, color)
        renderer = QSvgRenderer(QByteArray(colored))
        pm = QPixmap(size, size)
        pm.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pm)
        renderer.render(painter)
        painter.end()
        return pm

    # Fallback: plain colored square when QtSvg is unavailable
    pm = QPixmap(size, size)
    pm.fill(QColor(color))
    return pm


def icon(name: str, size: int = 16, color: str = "#888888") -> QIcon:
    """Render a named icon to a QIcon."""
    return QIcon(pixmap(name, size, color))

