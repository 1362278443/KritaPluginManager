"""
Install-plugin dialog (local ZIP and web URL) with tabbed interface.
"""

from __future__ import annotations

try:
    from PyQt6.QtWidgets import (
        QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
        QMessageBox, QPushButton, QStackedWidget,
        QVBoxLayout, QWidget,
    )
    from PyQt6.QtCore import Qt, QSize, pyqtSignal

    _Yes       = QMessageBox.StandardButton.Yes
    _YesNo     = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
    _AlignCenter = Qt.AlignmentFlag.AlignCenter
    _PointingHand = Qt.CursorShape.PointingHandCursor

except ImportError:
    from PyQt5.QtWidgets import (
        QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
        QMessageBox, QPushButton, QStackedWidget,
        QVBoxLayout, QWidget,
    )
    from PyQt5.QtCore import Qt, QSize, pyqtSignal

    _Yes       = QMessageBox.Yes
    _YesNo     = QMessageBox.Yes | QMessageBox.No
    _AlignCenter = Qt.AlignCenter
    _PointingHand = Qt.PointingHandCursor

from . import installer
from .i18n import _
from .constants import STATUS_COLOR, STYLESHEET, get_secondary_text_stylesheet
from .icons import icon as svg_icon, pixmap as svg_pixmap
from .workers import CloneWorker, LocalInstallWorker


class _DropZone(QFrame):
    """Click-and-drag-drop zone for ZIP files."""

    def __init__(self, on_file, parent=None):
        super().__init__(parent)
        self._on_file = on_file  # called with path str, or None to open dialog
        self.setAcceptDrops(True)

    # -- Mouse click -------------------------------------------------------

    def mousePressEvent(self, event):
        self._on_file(None)

    # -- Drag & drop -------------------------------------------------------

    def dragEnterEvent(self, event):
        if self._accepts(event.mimeData()):
            event.acceptProposedAction()
            self._highlight(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._accepts(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._highlight(False)

    def dropEvent(self, event):
        self._highlight(False)
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith(".zip"):
                event.acceptProposedAction()
                self._on_file(path)
                return
        event.ignore()

    # -- Helpers -----------------------------------------------------------

    @staticmethod
    def _accepts(mime_data) -> bool:
        return mime_data.hasUrls() and any(
            u.toLocalFile().lower().endswith(".zip")
            for u in mime_data.urls()
        )

    def _highlight(self, active: bool):
        self.setProperty("dragOver", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)


class InstallDialog(QDialog):
    """Dialog for installing plugins from a local ZIP or a web URL."""

    install_completed = pyqtSignal()

    def __init__(self, pykrita_dir: str, parent=None):
        super().__init__(parent)
        self.pykrita_dir = pykrita_dir
        self._url_worker: CloneWorker | None = None
        self._local_worker: LocalInstallWorker | None = None
        self.setWindowTitle(_("Import Plugin"))
        self.resize(500, 300)
        self.setMaximumWidth(600)
        self.setStyleSheet(STYLESHEET)
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # -- Tab bar --------------------------------------------------------
        tab_bar = QWidget()
        tb_lay = QHBoxLayout(tab_bar)
        tb_lay.setContentsMargins(20, 0, 20, 0)
        tb_lay.setSpacing(0)

        self._tab_file = QPushButton(_("From File"))
        self._tab_file.setIcon(svg_icon("upload", 16))
        self._tab_file.setIconSize(QSize(16, 16))
        self._tab_file.setProperty("class", "tabBtn")
        self._tab_file.setCheckable(True)
        self._tab_file.setChecked(True)
        self._tab_file.setCursor(_PointingHand)
        tb_lay.addWidget(self._tab_file)

        self._tab_url = QPushButton(_("From URL"))
        self._tab_url.setIcon(svg_icon("link", 16))
        self._tab_url.setIconSize(QSize(16, 16))
        self._tab_url.setProperty("class", "tabBtn")
        self._tab_url.setCheckable(True)
        self._tab_url.setChecked(False)
        self._tab_url.setCursor(_PointingHand)
        tb_lay.addWidget(self._tab_url)

        tb_lay.addStretch()
        root.addWidget(tab_bar)

        # Tab switching
        self._tab_file.clicked.connect(lambda: self._switch_tab(0))
        self._tab_url.clicked.connect(lambda: self._switch_tab(1))

        # -- Stacked content ------------------------------------------------
        self._stack = QStackedWidget()

        # FILE TAB
        file_page = QWidget()
        fp_lay = QVBoxLayout(file_page)
        fp_lay.setContentsMargins(20, 12, 20, 12)

        # Drop zone
        drop_zone = _DropZone(self._handle_drop_zone)
        drop_zone.setObjectName("dropZone")
        drop_zone.setCursor(_PointingHand)
        dz_lay = QVBoxLayout(drop_zone)
        dz_lay.setContentsMargins(20, 18, 20, 18)
        dz_lay.setSpacing(6)

        # Upload icon circle
        upload_icon = QLabel()
        upload_icon.setObjectName("uploadIconCircle")
        upload_icon.setFixedSize(56, 56)
        upload_icon.setAlignment(_AlignCenter)
        upload_icon.setPixmap(svg_pixmap("upload", 28))
        dz_lay.addWidget(upload_icon, 0, _AlignCenter)

        dz_title = QLabel(f"<b>{_('Click or drag a ZIP file here')}</b>")
        dz_title.setAlignment(_AlignCenter)
        dz_lay.addWidget(dz_title)

        dz_sub = QLabel(_("Browse for a plugin ZIP file to install"))
        dz_sub.setAlignment(_AlignCenter)
        dz_sub.setStyleSheet(get_secondary_text_stylesheet(self, 12))
        dz_lay.addWidget(dz_sub)

        dz_format = QLabel(_("Supported formats: .zip"))
        dz_format.setAlignment(_AlignCenter)
        dz_format.setStyleSheet(get_secondary_text_stylesheet(self, 11))
        dz_lay.addWidget(dz_format)

        fp_lay.addWidget(drop_zone)

        fp_lay.addStretch()
        self._stack.addWidget(file_page)

        # URL TAB
        url_page = QWidget()
        up_lay = QVBoxLayout(url_page)
        up_lay.setContentsMargins(20, 12, 20, 12)
        up_lay.setSpacing(10)

        url_label = QLabel(f"<b>{_('Plugin URL')}</b>")
        up_lay.addWidget(url_label)

        self.url_input = QLineEdit()
        self.url_input.setObjectName("urlInput")
        self.url_input.setPlaceholderText("https://github.com/user/plugin")
        up_lay.addWidget(self.url_input)

        # Info box
        info_box = QFrame()
        info_box.setObjectName("urlInfoBox")
        ib_lay = QHBoxLayout(info_box)
        ib_lay.setContentsMargins(12, 10, 12, 10)
        ib_lay.setSpacing(10)

        info_icon = QLabel()
        info_icon.setFixedSize(20, 20)
        info_icon.setAlignment(_AlignCenter)
        info_icon.setPixmap(svg_pixmap("info", 16))
        ib_lay.addWidget(info_icon, 0, _AlignCenter)

        info_text = QLabel(
            _("Supports GitHub repository URLs and direct ZIP download links.")
        )
        info_text.setWordWrap(True)
        info_text.setStyleSheet(get_secondary_text_stylesheet(self, 12))
        ib_lay.addWidget(info_text, 1)

        up_lay.addWidget(info_box)
        up_lay.addStretch()
        self._stack.addWidget(url_page)

        root.addWidget(self._stack, 1)

        # -- Global Status Label (Shared) -----------------------------------
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(get_secondary_text_stylesheet(self, 12))
        status_box = QHBoxLayout()
        status_box.setContentsMargins(20, 0, 20, 0)
        status_box.addWidget(self.status_label)
        root.addLayout(status_box)

        # -- Global Footer --------------------------------------------------
        footer = QHBoxLayout()
        footer.setContentsMargins(20, 10, 20, 14)
        footer.addStretch()

        btn_cancel = QPushButton(_("Cancel"))
        btn_cancel.setProperty("class", "toolBtn")
        btn_cancel.clicked.connect(self.accept)
        footer.addWidget(btn_cancel)

        footer.addSpacing(12)

        self.btn_install = QPushButton(_("Install"))
        self.btn_install.setObjectName("primaryBtn")
        self.btn_install.setCursor(_PointingHand)
        self.btn_install.clicked.connect(self._start_url_install)
        footer.addWidget(self.btn_install)

        root.addLayout(footer)

    def _switch_tab(self, index: int):
        self._stack.setCurrentIndex(index)
        self._tab_file.setChecked(index == 0)
        self._tab_url.setChecked(index == 1)

    # -- ZIP actions ------------------------------------------------------

    def _handle_drop_zone(self, path):
        if path is None:
            self._browse_zip()
        else:
            self._install_zip_file(path)

    def _install_zip_file(self, path: str):
        if self._local_worker and self._local_worker.isRunning():
            return

        self.status_label.setText(
            f'<span style="color:{STATUS_COLOR["behind"]};">'
            + _("Installing from file...")
            + "</span>"
        )
        self.btn_install.setEnabled(False)

        self._local_worker = LocalInstallWorker(path, self.pykrita_dir)
        self._local_worker.install_finished.connect(self._on_local_install_done)
        self._local_worker.start()

    def _on_local_install_done(self, success: bool, message: str, installed):
        self.btn_install.setEnabled(True)
        self.btn_install.setText(_("Install"))
        if success:
            self.status_label.setText(
                f'<span style="color:{STATUS_COLOR["up_to_date"]};">{_("Install succeeded:")} {message}</span>'
            )
            self._confirm_enable_imported_plugins(installed or [])
            self.install_completed.emit()
        else:
            self.status_label.setText(
                f'<span style="color:#F44336;">'
                + _("Install failed:") + " " + message
                + "</span>"
            )
            QMessageBox.warning(self, _("Install Plugin"),
                                _("Install failed:") + "\n" + message)

    def _browse_zip(self):
        path, _filter = QFileDialog.getOpenFileName(
            self, _("Select ZIP File"), "", "ZIP files (*.zip)"
        )
        if not path:
            return
        self._install_zip_file(path)

    # -- Web URL actions --------------------------------------------------

    def _start_url_install(self):
        url = self.url_input.text().strip()
        if not url:
            self.status_label.setText(
                f'<span style="color:#F44336;">'
                + _("Please enter a repository URL.")
                + "</span>"
            )
            return

        # Simple validation
        if not url.startswith(("http://", "https://")):
            self.status_label.setText(
                f'<span style="color:#F44336;">'
                + _("Invalid URL. Must start with http:// or https://")
                + "</span>"
            )
            return

        self.btn_install.setEnabled(False)
        self.btn_install.setText(_("Installing..."))
        self.status_label.setText(
            f'<span style="color:{STATUS_COLOR["behind"]};">'
            + _("Downloading {url}...").format(url=url)
            + "</span>"
        )

        self._url_worker = CloneWorker(
            url,
            self.pykrita_dir,
            source_url=url,
        )
        self._url_worker.log_line.connect(
            lambda msg: self.status_label.setText(
                f'<span style="color:{STATUS_COLOR["behind"]};">{msg}</span>'
            )
        )
        self._url_worker.clone_finished.connect(self._on_url_install_done)
        self._url_worker.start()

    def _on_url_install_done(self, success: bool, message: str, installed):
        self.btn_install.setEnabled(True)
        self.btn_install.setText(_("Install"))
        if success:
            self.status_label.setText(
                f'<span style="color:{STATUS_COLOR["up_to_date"]};">{message}</span>'
            )
            self._confirm_enable_imported_plugins(installed or [])
            self.install_completed.emit()
        else:
            self.status_label.setText(
                f'<span style="color:#F44336;">'
                + _("Download failed:") + " " + message
                + "</span>"
            )

    # -- Shared -----------------------------------------------------------

    def _confirm_enable_imported_plugins(self, plugin_names: list[str]):
        if not plugin_names:
            return

        names_html = "".join(f"<li>{n}</li>" for n in plugin_names)
        message = (
            "<p>" + _("The following plugins were imported:") + "</p>"
            + "<ul>" + names_html + "</ul>"
            + "<p><strong>" + _("Enable plugins now? (Requires restart)") + "</strong></p>"
        )

        reply = QMessageBox.question(
            self,
            _("Activate Plugins?"),
            message,
            _YesNo,
        )
        if reply != _Yes:
            return

        for name in plugin_names:
            installer.set_plugin_enabled_by_key(name, True)
