from __future__ import annotations

from krita import Krita
from .extension import KritaPluginManagerExtension

app = Krita.instance()
app.addExtension(KritaPluginManagerExtension(app))
