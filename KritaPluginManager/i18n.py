from __future__ import annotations

import os
import json

try:
    from PyQt6.QtCore import QLocale
except ImportError:
    from PyQt5.QtCore import QLocale

_translations = {}

_locales_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locales")


def _load_translations():
    global _translations
    locale_name = QLocale.system().name()  # e.g. "zh_CN", "en_US"

    for candidate in [locale_name, locale_name.split("_")[0]]:
        path = os.path.join(_locales_dir, f"{candidate}.json")
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    _translations = json.load(f)
                return
            except Exception as e:
                print(f"[KritaPluginManager i18n] Failed to load {path}: {e}")
                return


def _(text):
    """Translate a string. Returns the original if no translation is found."""
    return _translations.get(text, text)


_load_translations()
