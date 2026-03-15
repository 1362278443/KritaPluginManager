"""
Shared constants for the Krita Plugin Manager UI.
"""

from __future__ import annotations

import os

try:
    from PyQt6.QtGui import QColor
except ImportError:
    from PyQt5.QtGui import QColor

STATUS_COLOR = {
    "up_to_date" : "#4CAF50",   # green  — success / up to date
    "behind"     : "#2196F3",   # blue   — update available / info
}

ICON_COLORS = [
    "#5C6BC0", "#26A69A", "#7E57C2", "#AB47BC",
    "#42A5F5", "#66BB6A", "#FFA726", "#8D6E63",
]

# ---------------------------------------------------------------------------
# Helper for secondary text color
# ---------------------------------------------------------------------------

def get_secondary_text_stylesheet(widget, font_size: int = 12) -> str:
    """Calculate a secondary text color stylesheet based on system palette.

    Returns a QSS string with a color that adapts to light/dark themes
    and provides good contrast for secondary information.
    """
    try:
        text_color = widget.palette().text().color()
        bg_color = widget.palette().window().color()
        
        # Determine if we are in a dark or light theme based on background luminance
        # Formula: 0.299*R + 0.587*G + 0.114*B
        bg_lum = (0.299 * bg_color.red() + 0.587 * bg_color.green() + 0.114 * bg_color.blue())
        
        h, s, v, a = text_color.getHsv()
        
        if bg_lum > 128:  # Light theme (dark text)
            # Make text a medium-dark gray for better contrast
            new_v = max(0, int(v * 0.6)) 
        else:  # Dark theme (light text)
            # Make text a soft light gray, but not too dim
            new_v = min(255, int(v * 0.8))
            
        secondary_color = QColor.fromHsv(h, s, new_v, a)
        color_hex = secondary_color.name()
        return f"color: {color_hex}; font-size: {font_size}px;"
    except Exception:
        # Fallback if palette calculation fails
        return f"color: palette(mid); font-size: {font_size}px;"


# ---------------------------------------------------------------------------
# QSS stylesheet — loaded from style.qss
# ---------------------------------------------------------------------------
_qss_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "style.qss")
with open(_qss_path, "r", encoding="utf-8") as _f:
    STYLESHEET = _f.read()
