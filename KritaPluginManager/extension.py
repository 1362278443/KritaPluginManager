from __future__ import annotations

import os
from krita import Extension, Krita

from .i18n import _


class KritaPluginManagerExtension(Extension):
    def __init__(self, parent):
        super().__init__(parent)

    def setup(self):
        pass

    def createActions(self, window):
        action = window.createAction(
            "KritaPluginManager",
            _("Krita Plugin Manager"),
            "tools/scripts",
        )
        action.triggered.connect(self._show_dialog)

    def _show_dialog(self):
        from .dialog import KritaPluginManagerDialog

        pykrita_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        active_window = Krita.instance().activeWindow()
        parent = active_window.qwindow() if active_window else None

        dlg = KritaPluginManagerDialog(pykrita_dir, parent)
        dlg.exec()
