"""
Main dialog for Krita Plugin Manager.

Compatible with both PyQt5 and PyQt6.
"""

from __future__ import annotations

import os

try:
    from PyQt6.QtWidgets import (
        QAbstractButton, QApplication, QDialog, QFrame,
        QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton,
        QScrollArea, QTextBrowser, QVBoxLayout, QWidget,
    )
    from PyQt6.QtCore import Qt, QRect, QSize, QUrl, QTimer, pyqtSignal, pyqtProperty, QPropertyAnimation, QEasingCurve
    from PyQt6.QtGui import QAction, QColor, QDesktopServices, QPainter

    _AlignCenter      = Qt.AlignmentFlag.AlignCenter
    _ContextMenu      = Qt.ContextMenuPolicy.CustomContextMenu
    _Yes              = QMessageBox.StandardButton.Yes
    _YesNo            = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
    _WaitCursor       = Qt.CursorShape.WaitCursor
    _PointingHand     = Qt.CursorShape.PointingHandCursor
    _NoPen            = Qt.PenStyle.NoPen
    _ScrollBarOff     = Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    _HLine            = QFrame.Shape.HLine
    _VLine            = QFrame.Shape.VLine
    _NoFrame          = QFrame.Shape.NoFrame
    _Sunken           = QFrame.Shadow.Sunken
    _Antialiasing     = QPainter.RenderHint.Antialiasing

except ImportError:
    from PyQt5.QtWidgets import (
        QAbstractButton, QApplication, QAction, QDialog, QFrame,
        QHBoxLayout, QLabel, QLineEdit,
        QMenu, QMessageBox, QPushButton, QScrollArea, QTextBrowser,
        QVBoxLayout, QWidget,
    )
    from PyQt5.QtCore import Qt, QRect, QSize, QUrl, QTimer, pyqtSignal, pyqtProperty, QPropertyAnimation, QEasingCurve
    from PyQt5.QtGui import QColor, QDesktopServices, QPainter

    _AlignCenter      = Qt.AlignCenter
    _ContextMenu      = Qt.CustomContextMenu
    _Yes              = QMessageBox.Yes
    _YesNo            = QMessageBox.Yes | QMessageBox.No
    _WaitCursor       = Qt.WaitCursor
    _PointingHand     = Qt.PointingHandCursor
    _NoPen            = Qt.NoPen
    _ScrollBarOff     = Qt.ScrollBarAlwaysOff
    _HLine            = QFrame.HLine
    _VLine            = QFrame.VLine
    _NoFrame          = QFrame.NoFrame
    _Sunken           = QFrame.Sunken
    _Antialiasing     = QPainter.Antialiasing


from . import installer
from .i18n import _
from .constants import ICON_COLORS, STATUS_COLOR, STYLESHEET, get_secondary_text_stylesheet
from .icons import icon as svg_icon, pixmap as svg_pixmap
from .install_dialog import InstallDialog
from .scanner import PluginInfo, scan_plugins
from .workers import CloneWorker, UpdateCheckWorker


# ======================================================================
# Toggle Switch Widget
# ======================================================================

class ToggleSwitch(QAbstractButton):
    """A custom toggle-switch widget with smooth animation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(48, 26)
        self._offset = 3.0  # thumb x offset (animated)

        self._anim = QPropertyAnimation(self, b"offset")
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutCubic if hasattr(QEasingCurve, 'Type') else QEasingCurve.InOutCubic)

        self.toggled.connect(self._animate)

    def _get_offset(self):
        return self._offset

    def _set_offset(self, val):
        self._offset = val
        self.update()

    offset = pyqtProperty(float, _get_offset, _set_offset)

    def _animate(self, checked):
        margin = 3
        thumb_d = self.height() - 2 * margin
        end = self.width() - thumb_d - margin if checked else margin
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(float(end))
        self._anim.start()

    def sizeHint(self):
        return QSize(48, 26)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(_Antialiasing)
        w, h = self.width(), self.height()
        r = h / 2.0

        # Track — interpolate color based on offset
        margin = 3
        thumb_d = h - 2 * margin
        max_x = w - thumb_d - margin
        t = (self._offset - margin) / (max_x - margin) if max_x > margin else 0.0
        t = max(0.0, min(1.0, t))

        off_color = self.palette().mid().color()
        on_color = self.palette().highlight().color()
        track_color = QColor(
            int(off_color.red()   + t * (on_color.red()   - off_color.red())),
            int(off_color.green() + t * (on_color.green() - off_color.green())),
            int(off_color.blue()  + t * (on_color.blue()  - off_color.blue())),
        )

        p.setPen(_NoPen)
        p.setBrush(track_color)
        p.drawRoundedRect(0, 0, w, h, r, r)

        # Thumb
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(int(self._offset), margin, int(thumb_d), int(thumb_d))
        p.end()

    def setChecked(self, checked):
        """Override to snap offset without animation on initial setup."""
        super().setChecked(checked)
        margin = 3
        thumb_d = self.height() - 2 * margin
        self._offset = float(self.width() - thumb_d - margin) if checked else float(margin)
        self.update()


class HoverIconButton(QPushButton):
    """A button that swaps its icon when hovered."""

    def __init__(self, normal_icon, hover_icon, parent=None):
        super().__init__(parent)
        self.normal_icon = normal_icon
        self.hover_icon = hover_icon
        self.setIcon(normal_icon)

    def enterEvent(self, event):
        self.setIcon(self.hover_icon)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setIcon(self.normal_icon)
        super().leaveEvent(event)


# ======================================================================
# Plugin Card Widget
# ======================================================================

def _icon_color_for(name: str) -> str:
    return ICON_COLORS[hash(name) % len(ICON_COLORS)]


class PluginCard(QFrame):
    """Visual card representing one plugin in the list."""

    detail_requested    = pyqtSignal()
    toggle_changed      = pyqtSignal(bool)
    update_requested    = pyqtSignal()
    delete_requested    = pyqtSignal()
    open_folder_requested = pyqtSignal()

    def __init__(self, plugin: PluginInfo, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self.setProperty("class", "pluginCard")
        self._build_ui()

    def _build_ui(self):
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(14)

        # -- Icon box --------------------------------------------------------
        icon_color = _icon_color_for(self.plugin.name)
        icon_lbl = QLabel()
        icon_lbl.setFixedSize(48, 48)
        icon_lbl.setAlignment(_AlignCenter)
        icon_lbl.setProperty("class", "pluginIcon")
        icon_lbl.setPixmap(svg_pixmap("package", 26, "#ffffff"))
        icon_lbl.setStyleSheet(f"background-color: {icon_color};")
        lay.addWidget(icon_lbl)

        # -- Info section ----------------------------------------------------
        info_lay = QVBoxLayout()
        info_lay.setContentsMargins(0, 0, 0, 0)
        info_lay.setSpacing(2)

        # Row 1: name + update badge
        name_row = QHBoxLayout()
        name_row.setSpacing(8)

        name_lbl = QLabel(self.plugin.display_name)
        f = name_lbl.font()
        f.setBold(True)
        ps = f.pointSize()
        if ps > 0:
            f.setPointSize(ps + 2)
        name_lbl.setFont(f)
        name_row.addWidget(name_lbl)

        self._version_label = QLabel()
        self._version_label.setObjectName("versionBadge")
        self._version_label.setAlignment(_AlignCenter)
        self._version_label.setFixedHeight(20)
        self._version_label.setVisible(False)
        self._version_label.setStyleSheet(get_secondary_text_stylesheet(self, 11))
        name_row.addWidget(self._version_label)

        self._update_badge = QLabel(_("Update available"))
        self._update_badge.setFixedHeight(20)
        self._update_badge.setProperty("class", "updateBadge")
        self._update_badge.setStyleSheet(
            f"background-color: {STATUS_COLOR['behind']}20; color: {STATUS_COLOR['behind']};"
        )
        self._update_badge.setVisible(False)
        name_row.addWidget(self._update_badge)
        name_row.addStretch()

        info_lay.addLayout(name_row)

        # Row 2: description (single line, elided)
        desc_text = self.plugin.description or ""
        self._desc_label = QLabel(desc_text)
        self._desc_label.setWordWrap(False)
        self._desc_label.setProperty("class", "pluginDescription")
        info_lay.addWidget(self._desc_label)

        lay.addLayout(info_lay, 1)

        # -- Vertical separator ----------------------------------------------
        sep = QFrame()
        sep.setFrameShape(_VLine)
        sep.setFrameShadow(_Sunken)
        lay.addWidget(sep)

        # -- Action buttons --------------------------------------------------
        actions_lay = QHBoxLayout()
        actions_lay.setContentsMargins(0, 0, 0, 0)
        actions_lay.setSpacing(6)

        btn_detail = self._make_icon_btn(svg_icon("book-open", 20), _("Show details"))
        btn_detail.clicked.connect(self.detail_requested.emit)
        actions_lay.addWidget(btn_detail)

        self._btn_update = self._make_icon_btn(
            svg_icon("refresh-cw", 18, STATUS_COLOR["behind"]),
            _("Update"),
            css_class="iconBtn",
        )
        self._btn_update.clicked.connect(self.update_requested.emit)
        self._btn_update.setVisible(False)
        actions_lay.addWidget(self._btn_update)

        btn_delete = self._make_icon_btn(svg_icon("trash-2", 20, "#EF5350"), _("Delete"))
        btn_delete.setProperty("class", "dangerIconBtn")
        btn_delete.clicked.connect(self.delete_requested.emit)
        actions_lay.addWidget(btn_delete)

        actions_lay.addSpacing(8)

        # Toggle switch
        self._toggle = ToggleSwitch()
        self._toggle.setChecked(self.plugin.enabled)
        self._toggle.toggled.connect(self.toggle_changed.emit)
        actions_lay.addWidget(self._toggle)

        lay.addLayout(actions_lay)

    @staticmethod
    def _make_icon_btn(qicon, tooltip: str, css_class: str = "iconBtn") -> QPushButton:
        btn = QPushButton()
        btn.setIcon(qicon)
        btn.setIconSize(QSize(20, 20))
        btn.setProperty("class", css_class)
        btn.setFixedSize(36, 36)
        btn.setToolTip(tooltip)
        btn.setCursor(_PointingHand)
        return btn

    # -- Public update helpers -----------------------------------------------

    def set_update_available(self, available: bool):
        self._btn_update.setVisible(available)
        self._update_badge.setVisible(available)

    def set_version_display(self, text: str):
        if text:
            self._version_label.setText(text)
            self._version_label.setVisible(True)
        else:
            self._version_label.setVisible(False)

    @property
    def is_update_available(self) -> bool:
        return self._btn_update.isVisible()


# ======================================================================
# Main Dialog
# ======================================================================

class KritaPluginManagerDialog(QDialog):

    def __init__(self, pykrita_dir: str, parent=None):
        super().__init__(parent)
        self.pykrita_dir = pykrita_dir
        self.plugins: list[PluginInfo] = []
        self._refreshing = False
        self._source_worker: CloneWorker | None = None
        self._import_sources: dict[str, dict] = {}
        self._pending_source_updates: list[PluginInfo] = []
        self._batch_fail_count: int = 0
        self._cards: dict[str, PluginCard] = {}  # path -> card
        self._selected_plugin: PluginInfo | None = None
        self._update_worker: UpdateCheckWorker | None = None
        self._update_info: dict[str, dict] = {}  # plugin.name -> {has_update, version, download_url}
        self._update_check_gen: int = 0

        self.setWindowTitle(_("Krita Plugin Manager"))
        self.resize(1200, 780)
        self.setStyleSheet(STYLESHEET)
        self._build_ui()
        self._refresh()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # -- Sidebar --------------------------------------------------------
        root.addWidget(self._build_sidebar())

        # -- Main area (header + content) -----------------------------------
        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        main.addWidget(self._build_header())
        main.addWidget(self._build_scroll_area(), 1)

        # Bottom status bar
        main.addWidget(self._build_status_bar())

        root.addLayout(main, 1)

        # -- Detail panel (overlay, not in layout) --------------------------
        self._build_detail_panel()

    # -- Sidebar -----------------------------------------------------------

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(200)

        lay = QVBoxLayout(sidebar)
        lay.setContentsMargins(16, 20, 16, 16)
        lay.setSpacing(4)

        # Logo / title area
        logo_row = QHBoxLayout()
        logo_row.setSpacing(10)

        icon_lbl = QLabel()
        icon_lbl.setFixedSize(36, 36)
        icon_lbl.setAlignment(_AlignCenter)
        icon_lbl.setObjectName("sidebarLogoIcon")
        icon_lbl.setPixmap(svg_pixmap("grid", 22, "#ffffff"))
        logo_row.addWidget(icon_lbl)

        title_lbl = QLabel(_("Plugin Manager"))
        title_lbl.setObjectName("sidebarTitle")
        logo_row.addWidget(title_lbl)
        logo_row.addStretch()

        lay.addLayout(logo_row)
        lay.addSpacing(20)

        # Navigation buttons
        self._nav_installed = QPushButton(_('Installed'))
        self._nav_installed.setIcon(svg_icon("package", 18))
        self._nav_installed.setIconSize(QSize(18, 18))
        self._nav_installed.setProperty("class", "navBtn")
        self._nav_installed.setCheckable(True)
        self._nav_installed.setChecked(True)
        self._nav_installed.setCursor(_PointingHand)
        lay.addWidget(self._nav_installed)

        self._nav_discover = QPushButton(_('Discover'))
        self._nav_discover.setIcon(svg_icon("download", 18))
        self._nav_discover.setIconSize(QSize(18, 18))
        self._nav_discover.setProperty("class", "navBtn")
        self._nav_discover.setCheckable(True)
        self._nav_discover.setChecked(False)
        self._nav_discover.setEnabled(False)
        self._nav_discover.setCursor(_PointingHand)
        self._nav_discover.setToolTip(_("Coming soon"))
        lay.addWidget(self._nav_discover)

        # Make nav buttons mutually exclusive manually
        self._nav_installed.clicked.connect(
            lambda: (self._nav_installed.setChecked(True), self._nav_discover.setChecked(False))
        )
        self._nav_discover.clicked.connect(
            lambda: (self._nav_discover.setChecked(True), self._nav_installed.setChecked(False))
        )

        lay.addStretch()

        return sidebar

    # -- Header ------------------------------------------------------------

    def _build_header(self) -> QWidget:
        header = QWidget()
        header.setObjectName("header")
        lay = QHBoxLayout(header)
        lay.setContentsMargins(24, 12, 24, 12)
        lay.setSpacing(12)

        # Search input
        self._search_input = QLineEdit()
        self._search_input.setObjectName("searchInput")
        self._search_input.setPlaceholderText(_("Search plugins..."))
        self._search_input.setFixedWidth(280)
        self._search_input.textChanged.connect(self._filter_cards)
        lay.addWidget(self._search_input)

        lay.addStretch()

        # Import button
        self.btn_install = QPushButton(_('Import Plugin'))
        self.btn_install.setIcon(svg_icon("plus", 16, "#ffffff"))
        self.btn_install.setIconSize(QSize(16, 16))
        self.btn_install.setObjectName("primaryBtn")
        self.btn_install.setCursor(_PointingHand)
        self.btn_install.clicked.connect(self._open_install_dialog)
        lay.addWidget(self.btn_install)

        # Refresh button
        self.btn_refresh = QPushButton(_('Refresh'))
        self.btn_refresh.setIcon(svg_icon("refresh-cw", 16))
        self.btn_refresh.setIconSize(QSize(16, 16))
        self.btn_refresh.setProperty("class", "toolBtn")
        self.btn_refresh.clicked.connect(self._refresh)
        lay.addWidget(self.btn_refresh)

        return header

    # -- Scroll area (card list) -------------------------------------------

    def _build_scroll_area(self) -> QScrollArea:
        self._scroll = QScrollArea()
        self._scroll.setObjectName("pluginScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(_ScrollBarOff)
        self._scroll.setFrameShape(_NoFrame)

        scroll_inner = QWidget()
        inner_lay = QVBoxLayout(scroll_inner)
        inner_lay.setContentsMargins(24, 16, 24, 16)
        inner_lay.setSpacing(10)

        # Section header row
        section_row = QHBoxLayout()
        self._section_title = QLabel(f"<b style='font-size:16px;'>{_('Installed')}</b>")
        section_row.addWidget(self._section_title)

        self._plugin_count_label = QLabel("")
        self._plugin_count_label.setProperty("class", "secondaryTextSmall")
        section_row.addWidget(self._plugin_count_label)
        section_row.addStretch()

        self.btn_update_all = QPushButton(_("Update All Plugins"))
        self.btn_update_all.setProperty("class", "toolBtn")
        self.btn_update_all.setEnabled(False)
        self.btn_update_all.clicked.connect(self._update_all_plugins)
        section_row.addWidget(self.btn_update_all)

        inner_lay.addLayout(section_row)

        # Cards layout
        self._cards_layout = QVBoxLayout()
        self._cards_layout.setSpacing(8)
        inner_lay.addLayout(self._cards_layout)

        inner_lay.addStretch()
        self._scroll.setWidget(scroll_inner)
        return self._scroll

    # -- Detail panel (overlay on right side) ---------------------------------

    def _build_detail_panel(self):
        # -- Backdrop (click to close) -----------------------------------------
        self._detail_backdrop = QWidget(self)
        self._detail_backdrop.setObjectName("detailBackdrop")
        self._detail_backdrop.setVisible(False)
        self._detail_backdrop.mousePressEvent = lambda e: self._hide_detail()

        # -- Panel ----------------------------------------------------------
        self._detail_panel = QFrame(self)  # direct child, not in any layout
        self._detail_panel.setObjectName("detailPanel")
        self._detail_panel.setVisible(False)
        self._detail_panel_width = 460
        self._detail_min_width = 300
        self._detail_max_width = 800

        # Slide animation (animate x position only — no layout thrashing)
        self._detail_anim = QPropertyAnimation(self._detail_panel, b"geometry")
        self._detail_anim.setDuration(200)
        ec = QEasingCurve.Type.OutCubic if hasattr(QEasingCurve, 'Type') else QEasingCurve.OutCubic
        self._detail_anim.setEasingCurve(ec)
        self._detail_anim.finished.connect(self._on_detail_anim_finished)
        self._detail_hiding = False

        # -- Resize grip (left edge) ----------------------------------------
        self._detail_grip = QFrame(self._detail_panel)
        self._detail_grip.setFixedWidth(5)
        self._detail_grip.setCursor(Qt.CursorShape.SizeHorCursor if hasattr(Qt, 'CursorShape') else Qt.SizeHorCursor)
        self._detail_grip.setObjectName("detailGrip")
        self._detail_grip.mousePressEvent = self._grip_press
        self._detail_grip.mouseMoveEvent = self._grip_move

        lay = QVBoxLayout(self._detail_panel)
        lay.setContentsMargins(5, 0, 0, 0)  # left margin for resize grip
        lay.setSpacing(0)

        # -- Panel header ---------------------------------------------------
        panel_header = QWidget()
        ph_lay = QHBoxLayout(panel_header)
        ph_lay.setContentsMargins(16, 14, 16, 14)
        ph_lay.setSpacing(10)

        self._detail_icon = QLabel()
        self._detail_icon.setFixedSize(40, 40)
        self._detail_icon.setAlignment(_AlignCenter)
        self._detail_icon.setObjectName("detailIcon")
        self._detail_icon.setPixmap(svg_pixmap("package", 22, "#ffffff"))
        self._detail_icon.setStyleSheet("background-color: #5C6BC0;")
        ph_lay.addWidget(self._detail_icon)

        name_col = QVBoxLayout()
        name_col.setSpacing(1)
        self._detail_name = QLabel("")
        f = self._detail_name.font()
        f.setBold(True)
        ps = f.pointSize()
        if ps > 0:
            f.setPointSize(ps + 2)
        self._detail_name.setFont(f)
        name_col.addWidget(self._detail_name)

        self._detail_meta = QLabel("")
        self._detail_meta.setProperty("class", "secondaryTextSmall")
        name_col.addWidget(self._detail_meta)
        ph_lay.addLayout(name_col, 1)

        btn_close_detail = QPushButton()
        btn_close_detail.setIcon(svg_icon("x", 16))
        btn_close_detail.setIconSize(QSize(16, 16))
        btn_close_detail.setProperty("class", "iconBtn")
        btn_close_detail.setFixedSize(32, 32)
        btn_close_detail.setToolTip(_("Close"))
        btn_close_detail.setCursor(_PointingHand)
        btn_close_detail.clicked.connect(self._hide_detail)
        ph_lay.addWidget(btn_close_detail)

        lay.addWidget(panel_header)

        # Separator
        h_sep = QFrame()
        h_sep.setFrameShape(_HLine)
        h_sep.setFrameShadow(_Sunken)
        lay.addWidget(h_sep)

        # -- Panel content --------------------------------------------------
        self._detail_browser = QTextBrowser()
        self._detail_browser.setObjectName("detailContent")
        self._detail_browser.setReadOnly(True)
        self._detail_browser.setOpenExternalLinks(True)
        lay.addWidget(self._detail_browser, 1)

        self._detail_links_row = QWidget()
        self._detail_links_row.setObjectName("detailLinksRow")
        self._detail_links_row.setVisible(False)
        lr = QHBoxLayout(self._detail_links_row)
        lr.setContentsMargins(16, 8, 16, 8)
        lr.setSpacing(8)

        text_color = self.palette().text().color().name()
        self._detail_source_btn = HoverIconButton(
            svg_icon("globe", 16, text_color),
            svg_icon("globe", 16, "#2196F3"),
        )
        self._detail_source_btn.setText(_("Website"))
        self._detail_source_btn.setIconSize(QSize(16, 16))
        self._detail_source_btn.setProperty("class", "linkBtn")
        self._detail_source_btn.setCursor(_PointingHand)
        self._detail_source_btn.setVisible(False)
        self._detail_source_btn.clicked.connect(self._detail_open_website)
        lr.addWidget(self._detail_source_btn)
        lr.addStretch()

        lay.addWidget(self._detail_links_row)

        # -- Panel footer ---------------------------------------------------
        footer = QWidget()
        footer.setObjectName("detailFooter")
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(16, 10, 16, 10)
        fl.setSpacing(8)

        self._detail_toggle_btn = QPushButton(_("Enable"))
        self._detail_toggle_btn.setProperty("class", "toolBtn")
        self._detail_toggle_btn.clicked.connect(self._detail_toggle_enable)
        fl.addWidget(self._detail_toggle_btn)

        btn_open_folder = QPushButton(_('Open Folder'))
        btn_open_folder.setIcon(svg_icon("folder-open", 16))
        btn_open_folder.setIconSize(QSize(16, 16))
        btn_open_folder.setProperty("class", "toolBtn")
        btn_open_folder.clicked.connect(self._detail_open_folder)
        fl.addWidget(btn_open_folder)

        fl.addStretch()

        self._detail_delete_btn = QPushButton(_("Uninstall"))
        self._detail_delete_btn.setObjectName("dangerBtn")
        self._detail_delete_btn.clicked.connect(self._detail_delete)
        fl.addWidget(self._detail_delete_btn)

        lay.addWidget(footer)

    # -- Detail panel overlay positioning -----------------------------------

    def _position_detail_panel(self):
        """Position the detail panel as an overlay on the right side."""
        panel_w = self._detail_panel_width
        x = self.width() - panel_w
        y = 0
        h = self.height()
        self._detail_panel.setGeometry(x, y, panel_w, h)
        self._detail_grip.setGeometry(0, 0, 5, h)
        self._detail_backdrop.setGeometry(0, 0, self.width(), h)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._detail_panel.isVisible():
            self._position_detail_panel()

    def _grip_press(self, event):
        self._grip_start_x = event.globalX() if hasattr(event, 'globalX') else event.globalPosition().toPoint().x()
        self._grip_start_w = self._detail_panel_width

    def _grip_move(self, event):
        gx = event.globalX() if hasattr(event, 'globalX') else event.globalPosition().toPoint().x()
        delta = self._grip_start_x - gx
        new_w = max(self._detail_min_width, min(self._detail_max_width, self._grip_start_w + delta))
        self._detail_panel_width = new_w
        self._position_detail_panel()

    # -- Status bar --------------------------------------------------------

    def _build_status_bar(self) -> QWidget:
        bar = QWidget()
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(24, 6, 24, 6)

        self._status_bar_label = QLabel("")
        self._status_bar_label.setObjectName("statusLabel")
        self._status_bar_label.setStyleSheet(get_secondary_text_stylesheet(self, 13))
        lay.addWidget(self._status_bar_label)
        lay.addStretch()

        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(
            lambda: self._status_bar_label.setText("")
        )

        return bar

    def _show_status(self, msg: str, kind: str = "success", duration: int = 3000):
        """Show a message in the status bar. duration=0 persists until replaced."""
        _color = {
            "success": STATUS_COLOR["up_to_date"],
            "info":    STATUS_COLOR["behind"],
        }.get(kind, STATUS_COLOR["up_to_date"])
        self._status_bar_label.setText(f'<span style="color:{_color};">{msg}</span>')
        self._status_timer.stop()
        if duration > 0:
            self._status_timer.start(duration)

    # ------------------------------------------------------------------
    # Install dialog
    # ------------------------------------------------------------------

    def _open_install_dialog(self):
        dlg = InstallDialog(self.pykrita_dir, self)
        dlg.install_completed.connect(self._on_install_completed)
        dlg.exec()

    def _on_install_completed(self):
        self._refresh()
        self._show_status(_("Plugin installed. List refreshed."))

    # ------------------------------------------------------------------
    # Detail panel actions
    # ------------------------------------------------------------------

    def _show_detail(self, plugin: PluginInfo):
        self._selected_plugin = plugin

        icon_color = _icon_color_for(plugin.name)
        self._detail_icon.setPixmap(svg_pixmap("package", 22, "#ffffff"))
        self._detail_icon.setStyleSheet(f"background-color: {icon_color};")
        self._detail_name.setText(plugin.display_name)

        # Meta info — show version if available
        installed_ver = self._get_installed_version(plugin)
        info = self._update_info.get(plugin.name, {})
        latest_ver = info.get("version", "")
        has_update = info.get("has_update", False)
        if installed_ver and has_update and latest_ver:
            meta = f"{plugin.plugin_id}  \u2022  {installed_ver} \u2192 {latest_ver}"
        elif installed_ver:
            meta = f"{plugin.plugin_id}  \u2022  {installed_ver}"
        else:
            meta = plugin.plugin_id
        self._detail_meta.setText(meta)
        self._detail_meta.setStyleSheet(get_secondary_text_stylesheet(self, 12))

        # Toggle button text
        if plugin.enabled:
            self._detail_toggle_btn.setText(_("Disable"))
        else:
            self._detail_toggle_btn.setText(_("Enable"))

        website_url = self._get_website_url(plugin)
        self._detail_source_btn.setVisible(bool(website_url))
        self._detail_links_row.setVisible(bool(website_url))
        self._detail_source_btn.setEnabled(bool(website_url))
        if website_url:
            self._detail_source_btn.setToolTip(website_url)
        else:
            self._detail_source_btn.setToolTip("")

        # Content
        if plugin.manual:
            self._detail_browser.document().setBaseUrl(QUrl.fromLocalFile(plugin.path + os.sep))
            self._detail_browser.setHtml(plugin.manual)
        else:
            self._detail_browser.document().setBaseUrl(QUrl())
            desc = plugin.description or _("No description available.")
            self._detail_browser.setHtml(f"<p>{desc}</p>")

        self._detail_backdrop.setGeometry(0, 0, self.width(), self.height())
        self._detail_backdrop.setVisible(True)
        self._detail_backdrop.raise_()

        # Slide in from right edge
        panel_w = self._detail_panel_width
        h = self.height()
        start_x = self.width()  # off-screen right
        end_x = self.width() - panel_w

        self._detail_panel.setGeometry(start_x, 0, panel_w, h)
        self._detail_panel.setVisible(True)
        self._detail_panel.raise_()
        self._detail_grip.setGeometry(0, 0, 5, h)

        self._detail_hiding = False
        self._detail_anim.stop()

        self._detail_anim.setStartValue(QRect(start_x, 0, panel_w, h))
        self._detail_anim.setEndValue(QRect(end_x, 0, panel_w, h))
        self._detail_anim.start()

    def _hide_detail(self):
        self._selected_plugin = None
        self._detail_backdrop.setVisible(False)

        # Slide out to right edge
        panel_w = self._detail_panel_width
        h = self.height()
        current_x = self._detail_panel.x()
        end_x = self.width()

        self._detail_hiding = True
        self._detail_anim.stop()

        self._detail_anim.setStartValue(QRect(current_x, 0, panel_w, h))
        self._detail_anim.setEndValue(QRect(end_x, 0, panel_w, h))
        self._detail_anim.start()

    def _on_detail_anim_finished(self):
        if self._detail_hiding:
            self._detail_panel.setVisible(False)
            self._detail_hiding = False

    def _detail_toggle_enable(self):
        if not self._selected_plugin:
            return
        plugin = self._selected_plugin
        new_state = not plugin.enabled
        self._toggle_plugin(plugin, new_state)
        # Sync detail panel and card toggle if the change succeeded
        if plugin.enabled == new_state:
            self._show_detail(plugin)
            card = self._cards.get(plugin.path)
            if card:
                card._toggle.setChecked(new_state)

    def _detail_open_folder(self):
        if self._selected_plugin:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._selected_plugin.path))

    def _detail_open_website(self):
        if not self._selected_plugin:
            return
        website_url = self._get_website_url(self._selected_plugin)
        if website_url:
            QDesktopServices.openUrl(QUrl(website_url))

    def _detail_delete(self):
        if self._selected_plugin:
            self._delete_plugin(self._selected_plugin)

    # ------------------------------------------------------------------
    # Context menu
    # ------------------------------------------------------------------

    def _show_context_menu(self, plugin: PluginInfo, global_pos):
        menu = QMenu(self)

        source_url = self._get_import_source(plugin)
        if source_url:
            act_update = QAction(_("Update"), self)
            act_update.triggered.connect(lambda: self._start_source_update(plugin))
            menu.addAction(act_update)

            if installer._parse_github_owner_repo(source_url):
                menu.addSeparator()

                act_set_release = QAction(_("Use Latest Release Channel"), self)
                act_set_release.triggered.connect(
                    lambda: self._switch_plugin_update_channel(plugin, "release")
                )
                menu.addAction(act_set_release)

                act_set_git = QAction(_("Use Git Branch Channel"), self)
                act_set_git.triggered.connect(
                    lambda: self._switch_plugin_update_channel(plugin, "git")
                )
                menu.addAction(act_set_git)

            menu.addSeparator()

        act_detail = QAction(_("Show details"), self)
        act_detail.triggered.connect(lambda: self._show_detail(plugin))
        menu.addAction(act_detail)

        act_open = QAction(_("Open Folder"), self)
        act_open.triggered.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(plugin.path))
        )
        menu.addAction(act_open)

        menu.addSeparator()

        act_delete = QAction(_("Delete Plugin"), self)
        act_delete.triggered.connect(lambda: self._delete_plugin(plugin))
        menu.addAction(act_delete)

        menu.exec(global_pos)

    # ------------------------------------------------------------------
    # Enable/Disable logic
    # ------------------------------------------------------------------

    def _toggle_plugin(self, plugin: PluginInfo, checked: bool):
        success = installer.set_plugin_enabled_by_key(plugin.plugin_id, checked)
        if not success:
            QMessageBox.warning(self, _("Error"), _("Failed to update [python] enable_<plugin> in kritarc."))
        else:
            plugin.enabled = checked
            _msg = (_("{name} enabled. Restart Krita to apply.") if checked else _("{name} disabled. Restart Krita to apply.")).format(name=plugin.display_name)
            self._show_status(_msg, kind="info", duration=3000)

    # ------------------------------------------------------------------
    # Delete plugin
    # ------------------------------------------------------------------

    def _delete_plugin(self, plugin: PluginInfo):
        if self._source_worker and self._source_worker.isRunning():
            self._log_warn(_("Cannot delete while an operation is in progress."))
            return

        if plugin.name == "KritaPluginManager":
            self._log_warn(_("Cannot delete the plugin manager itself."))
            return

        reply = QMessageBox.question(
            self,
            _("Delete Plugin"),
            _("Are you sure you want to delete '{name}'?\n\n"
              "This will remove:\n  {path}\n  {desktop}").format(
                name=plugin.name,
                path=plugin.path,
                desktop=plugin.desktop_file,
            ),
            _YesNo,
        )

        if reply != _Yes:
            return

        ok, msg = installer.delete_plugin(plugin.path, plugin.desktop_file)
        if ok:
            installer.remove_import_source(self.pykrita_dir, plugin.plugin_id)
            if plugin.name != plugin.plugin_id:
                installer.remove_import_source(self.pykrita_dir, plugin.name)
            self._show_status(_("Deleted plugin:") + " " + plugin.name)
        else:
            QMessageBox.warning(self, _("Delete Plugin"), _("Failed to delete plugin:") + "\n" + msg)

        if self._selected_plugin and self._selected_plugin.path == plugin.path:
            self._hide_detail()
        self._refresh()

    # ------------------------------------------------------------------
    # Search filter
    # ------------------------------------------------------------------

    def _filter_cards(self, text: str):
        query = text.strip().lower()
        for card in self._cards.values():
            if query:
                visible = query in card.plugin.display_name.lower() or query in (card.plugin.description or "").lower()
            else:
                visible = True
            card.setVisible(visible)

    # ------------------------------------------------------------------
    # Scan & build cards
    # ------------------------------------------------------------------

    def _refresh(self):
        self._begin_refresh_feedback()

        # Remember selected plugin
        selected_path = self._selected_plugin.path if self._selected_plugin else None

        self.plugins = scan_plugins(self.pykrita_dir)
        self._import_sources = installer.load_import_sources(self.pykrita_dir)

        # Invalidate any in-flight update check
        self._update_info = {}
        self._update_check_gen += 1

        self._update_update_all_button()
        self._rebuild_cards()

        # Restore selection
        if selected_path:
            for p in self.plugins:
                if p.path == selected_path:
                    self._show_detail(p)
                    break
            else:
                self._hide_detail()

        self._end_refresh_feedback()
        self._start_update_check()

    def _rebuild_cards(self):
        # Clear existing cards
        self._cards.clear()
        while self._cards_layout.count():
            item = self._cards_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        for plugin in self.plugins:
            card = PluginCard(plugin, parent=None)

            # Update badge starts hidden; _start_update_check enables it per-plugin
            card.set_update_available(False)
            card.set_version_display(self._version_badge_text(plugin))

            # Connect signals
            card.detail_requested.connect(lambda p=plugin: self._show_detail(p))
            card.toggle_changed.connect(lambda checked, p=plugin: self._toggle_plugin(p, checked))
            card.update_requested.connect(lambda p=plugin: self._start_source_update(p))
            card.delete_requested.connect(lambda p=plugin: self._delete_plugin(p))
            card.open_folder_requested.connect(
                lambda p=plugin: QDesktopServices.openUrl(QUrl.fromLocalFile(p.path))
            )

            # Context menu
            card.setContextMenuPolicy(_ContextMenu)
            card.customContextMenuRequested.connect(
                lambda pos, c=card, p=plugin: self._show_context_menu(p, c.mapToGlobal(pos))
            )

            self._cards[plugin.path] = card
            self._cards_layout.addWidget(card)

        # Update counts
        self._plugin_count_label.setText(
            _("{n} plugins installed").format(n=len(self.plugins))
        )
        self._plugin_count_label.setStyleSheet(get_secondary_text_stylesheet(self, 12))

        # Re-apply search filter
        self._filter_cards(self._search_input.text())

    # ------------------------------------------------------------------
    # Update checking
    # ------------------------------------------------------------------

    def _start_update_check(self):
        """Start background version checks for all sourced plugins."""
        checks = []
        for plugin in self.plugins:
            source_url = self._get_import_source(plugin)
            if source_url:
                checks.append(
                    (
                        plugin.name,
                        source_url,
                        self._get_installed_version(plugin),
                        self._get_import_mode(plugin),
                        self._get_import_branch(plugin),
                    )
                )

        if not checks:
            return

        gen = self._update_check_gen
        self._update_worker = UpdateCheckWorker(checks)
        self._update_worker.update_result.connect(
            lambda name, has_upd, ver, dl, g=gen: (
                self._on_update_check_result(name, has_upd, ver, dl)
                if g == self._update_check_gen else None
            )
        )
        self._update_worker.all_done.connect(
            lambda g=gen: (
                self._on_update_check_done()
                if g == self._update_check_gen else None
            )
        )
        self._update_worker.start()
        self._show_status(_("Checking for updates..."), kind="info", duration=0)

    def _on_update_check_result(
        self, plugin_name: str, has_update: bool, latest_version: str, download_url: str
    ):
        """Called per-plugin as UpdateCheckWorker emits results."""
        if plugin_name == "__KPM_SYSTEM__":
            if latest_version == "rate_limit":
                self._status_bar_label.setText(f'<span style="color:{STATUS_COLOR["behind"]};">{download_url}</span>')
                self._status_timer.stop()
                self._status_timer.start(5000)
            return

        self._update_info[plugin_name] = {
            "has_update": has_update,
            "version": latest_version,
            "download_url": download_url,
        }
        for plugin in self.plugins:
            if plugin.name == plugin_name:
                card = self._cards.get(plugin.path)
                if card:
                    card.set_update_available(has_update)
                    if has_update and latest_version:
                        ver_text = self._version_badge_text(plugin, latest_version=latest_version)
                    else:
                        ver_text = self._version_badge_text(plugin)
                    card.set_version_display(ver_text)
                # Refresh detail panel version line if this plugin is open
                if self._selected_plugin and self._selected_plugin.name == plugin_name:
                    self._show_detail(self._selected_plugin)
                break
        self._update_update_all_button()

    def _on_update_check_done(self):
        """Called when all plugins have been checked."""
        n = self._count_updatable_plugins()
        if n > 0:
            self._show_status(
                _("{n} update(s) available").format(n=n), kind="info", duration=5000
            )
        else:
            self._show_status("")

    # ------------------------------------------------------------------
    # Source update operations
    # ------------------------------------------------------------------

    def _get_import_source(self, plugin: PluginInfo) -> str:
        """Return the source URL for a plugin, or '' if none recorded."""
        entry = self._get_import_entry(plugin)
        if isinstance(entry, dict):
            return entry.get("url", "")
        return entry or ""

    def _get_website_url(self, plugin: PluginInfo) -> str:
        return self._get_import_source(plugin) or (plugin.source_url or "")

    def _get_import_entry(self, plugin: PluginInfo):
        return self._import_sources.get(plugin.plugin_id) or self._import_sources.get(plugin.name)

    def _get_import_mode(self, plugin: PluginInfo) -> str:
        entry = self._get_import_entry(plugin)
        if isinstance(entry, dict):
            mode = str(entry.get("mode", "release"))
            return mode if mode in {"release", "git"} else "release"
        return "release"

    def _get_import_branch(self, plugin: PluginInfo) -> str:
        entry = self._get_import_entry(plugin)
        if isinstance(entry, dict):
            return str(entry.get("branch", ""))
        return ""

    def _get_installed_version(self, plugin: PluginInfo) -> str:
        """Return the stored version tag for a plugin, or '' if none recorded."""
        entry = self._get_import_entry(plugin)
        if isinstance(entry, dict):
            return entry.get("version", "") or plugin.version
        return plugin.version

    @staticmethod
    def _normalize_version_tag(version: str, mode: str = "release") -> str:
        v = (version or "").strip()
        if not v:
            return ""
        if mode == "git":
            # Show 'git-abc1234' format
            short_v = v[:7] if not v.lower().startswith("v") else v
            return f"git-{short_v}"
        if v.lower().startswith("v"):
            return v
        return f"v{v}"

    def _version_badge_text(self, plugin: PluginInfo, latest_version: str = "") -> str:
        mode = self._get_import_mode(plugin)
        installed = self._normalize_version_tag(self._get_installed_version(plugin), mode=mode)
        latest = self._normalize_version_tag(latest_version, mode=mode)

        if latest:
            if installed:
                return f"{installed} -> {latest}"
            return f"-> {latest}"

        if installed:
            return installed
        return _("Unknown version")

    def _start_source_update(self, plugin: PluginInfo):
        if self._source_worker and self._source_worker.isRunning():
            self._log_warn(_("An operation is already in progress."))
            return

        source_url = self._get_import_source(plugin)
        if not source_url:
            self._log_warn(_("No import source URL recorded for this plugin."))
            return

        info = self._update_info.get(plugin.name, {})
        latest_version = info.get("version", "")
        source_mode = self._get_import_mode(plugin)
        source_branch = self._get_import_branch(plugin)

        self._set_buttons_enabled(False)
        self._source_worker = CloneWorker(
            source_url,
            self.pykrita_dir,
            source_url=source_url,
            version=latest_version,
            source_mode=source_mode,
            source_branch=source_branch,
        )
        self._source_worker.clone_finished.connect(
            lambda success, message, _installed, p=plugin: self._on_source_update_done(p, success, message)
        )
        self._source_worker.log_line.connect(
            lambda msg: self._show_status(msg, kind="info", duration=0)
        )
        self._source_worker.start()
        self._update_update_all_button()
        self._show_status(_("Updating {name}...").format(name=plugin.display_name),
                          kind="info", duration=0)

    def _switch_plugin_update_channel(self, plugin: PluginInfo, mode: str):
        if not self._get_import_source(plugin):
            self._log_warn(_("No import source URL recorded for this plugin."))
            return

        branch = ""
        changed = installer.update_import_source_strategy(
            self.pykrita_dir,
            [plugin.plugin_id, plugin.name],
            mode,
            branch,
        )
        if not changed:
            self._log_warn(_("No import source URL recorded for this plugin."))
            return

        self._refresh()
        if mode == "git":
            display_branch = branch if branch else _("Default Branch")
            self._show_status(_("Switched update channel to Git branch: {branch}").format(branch=display_branch))
        else:
            self._show_status(_("Switched update channel to Latest Release"))

        # Automatically trigger update after channel switch
        self._start_source_update(plugin)

    def _on_source_update_done(self, plugin: PluginInfo, success: bool, message: str):
        self._set_buttons_enabled(True)
        self._refresh()
        if not success:
            self._batch_fail_count += 1
            QMessageBox.warning(
                self,
                _("Update"),
                _("Update failed for '{name}'.\n{msg}").format(name=plugin.display_name, msg=message),
            )

        if self._pending_source_updates:
            self._start_next_source_update()
        elif self._batch_fail_count == 0:
            self._show_status(_("Update completed successfully."))

    def _start_next_source_update(self):
        while self._pending_source_updates:
            plugin = self._pending_source_updates.pop(0)
            if self._get_import_source(plugin):
                self._start_source_update(plugin)
                return

    def _update_all_plugins(self):
        if self._source_worker and self._source_worker.isRunning():
            self._log_warn(_("An operation is already in progress."))
            return

        source_targets = [
            p for p in self.plugins
            if self._update_info.get(p.name, {}).get("has_update", False)
        ]

        if not source_targets:
            self._log_warn(_("No plugins need updates."))
            return

        self._pending_source_updates = source_targets
        self._batch_fail_count = 0
        self._start_next_source_update()

    def _count_updatable_plugins(self) -> int:
        return sum(1 for card in self._cards.values() if card.is_update_available)

    def _update_update_all_button(self):
        n = self._count_updatable_plugins()
        self.btn_update_all.setText(_("Update All Plugins ({n})").format(n=n))
        self.btn_update_all.setEnabled(
            n > 0 and not (self._source_worker and self._source_worker.isRunning())
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _set_buttons_enabled(self, enabled: bool):
        # Header buttons
        for btn in (self.btn_refresh, self.btn_install):
            if btn:
                btn.setEnabled(enabled)

        # "Update All" should be disabled if an operation is in progress
        self._update_update_all_button()

    def _begin_refresh_feedback(self):
        if self._refreshing:
            return
        self._refreshing = True
        self.btn_refresh.setText(_('Refreshing...'))
        self.btn_refresh.setIcon(svg_icon("hourglass", 16))
        self.btn_refresh.setEnabled(False)
        QApplication.setOverrideCursor(_WaitCursor)
        self._status_bar_label.setText(_("Refreshing..."))

    def _end_refresh_feedback(self):
        if not self._refreshing:
            return
        self._refreshing = False
        self.btn_refresh.setText(_('Refresh'))
        self.btn_refresh.setIcon(svg_icon("refresh-cw", 16))
        
        # Only re-enable if no update operation is running
        if not (self._source_worker and self._source_worker.isRunning()):
            self.btn_refresh.setEnabled(True)
            
        QApplication.restoreOverrideCursor()
        # Don't clear status bar immediately if update check is starting

    def _log_warn(self, msg: str):
        QMessageBox.warning(self, _("Warning"), msg)
