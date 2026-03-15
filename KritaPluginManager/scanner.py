"""
Scans a pykrita directory to discover installed plugins.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class PluginInfo:
    name: str            # stem of .desktop file
    plugin_id: str       # real plugin id used by Krita (X-KDE-Library)
    display_name: str    # Name= from .desktop (falls back to name)
    description: str     # Comment= from .desktop
    version: str         # Plugin version from desktop or module __version__
    source_url: str      # Source/homepage URL from desktop metadata
    path: str            # absolute path to the plugin package directory
    desktop_file: str    # absolute path to the .desktop file
    enabled: bool = False # Effective enabled state from Krita [python] settings
    manual: str = ""     # Contents of manual.html if it exists
    manual_path: str = "" # Path to manual.html relative to plugin_dir


def _parse_desktop(filepath: str) -> tuple[str, str, str, str, str, str]:
    """Read desktop metadata including plugin id used by Krita."""
    name = ""
    comment = ""
    version = ""
    source_url = ""
    manual_path = ""
    plugin_id = Path(filepath).stem
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("Name="):
                    name = line[5:]
                elif line.startswith("Comment="):
                    comment = line[8:]
                elif line.startswith("X-KDE-Library="):
                    value = line.split("=", 1)[1].strip()
                    if value:
                        plugin_id = value
                elif line.startswith("X-KDE-PluginInfo-Version="):
                    value = line.split("=", 1)[1].strip()
                    if value:
                        version = value
                elif line.startswith("Version="):
                    value = line.split("=", 1)[1].strip()
                    if value and not version:
                        version = value
                elif line.startswith("X-KDE-PluginInfo-Website="):
                    value = line.split("=", 1)[1].strip()
                    if value and not source_url:
                        source_url = value
                elif line.startswith("Homepage="):
                    value = line.split("=", 1)[1].strip()
                    if value and not source_url:
                        source_url = value
                elif line.startswith("URL="):
                    value = line.split("=", 1)[1].strip()
                    if value and not source_url:
                        source_url = value
                elif line.startswith("X-Source-Code="):
                    value = line.split("=", 1)[1].strip()
                    if value and not source_url:
                        source_url = value
                elif line.startswith("X-Krita-Manual="):
                    manual_path = line.split("=", 1)[1].strip()
    except OSError:
        pass
    return name, comment, plugin_id, version, source_url, manual_path


def _read_module_version(plugin_dir: Path) -> str:
    """Best-effort parse for __version__ from plugin package __init__.py."""
    init_file = plugin_dir / "__init__.py"
    if not init_file.is_file():
        return ""
    try:
        text = init_file.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
    m = re.search(r"(?m)^__version__\s*=\s*['\"]([^'\"]+)['\"]", text)
    if m:
        return m.group(1).strip()
    return ""


def _kritarc_paths() -> list[Path]:
    paths: list[Path] = []

    localapp = os.environ.get("LOCALAPPDATA")
    if localapp:
        # Krita on this Windows setup writes main config here.
        paths.append(Path(localapp) / "kritarc")

    appdata = os.environ.get("APPDATA")
    if appdata:
        paths.append(Path(appdata) / "krita" / "kritarc")

    home = Path.home()
    paths.append(home / ".config" / "kritarc")
    paths.append(home / "AppData" / "Roaming" / "krita" / "kritarc")

    unique: list[Path] = []
    seen = set()
    for p in paths:
        rp = str(p)
        if rp not in seen:
            unique.append(p)
            seen.add(rp)
    return unique


def _to_bool(value: str):
    v = value.strip().lower()
    if v in {"1", "true", "yes", "on"}:
        return True
    if v in {"0", "false", "no", "off"}:
        return False
    return None


def _normalize_plugin_key(value: str) -> str:
    return value.strip().lower().replace("-", "_")


def _read_enabled_from_krita_runtime(plugin_key: str):
    """Read plugin enabled state from Krita runtime settings when available."""
    try:
        from krita import Krita
    except Exception:
        return None

    app = Krita.instance()
    if app is None:
        return None

    key = plugin_key.strip()
    if not key:
        return None

    v1 = app.readSetting("python", f"enable_{key}", "")
    b1 = _to_bool(v1)
    if b1 is not None:
        return b1

    return None


def _read_enabled_from_kritarc(plugin_key: str):
    target = _normalize_plugin_key(plugin_key)
    if not target:
        return None

    for kritarc in _kritarc_paths():
        if not kritarc.exists():
            continue

        try:
            lines = kritarc.read_text(encoding="utf-8", errors="ignore").splitlines()
        except Exception:
            continue

        section = ""
        for raw in lines:
            line = raw.strip()
            if not line or line.startswith("#") or line.startswith(";"):
                continue
            if line.startswith("[") and line.endswith("]"):
                section = line.strip().lower()
                continue
            if section != "[python]":
                continue
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            if _normalize_plugin_key(key) == f"enable_{target}":
                parsed = _to_bool(value)
                if parsed is not None:
                    return parsed
    return None


def _read_manual_content(plugin_dir: Path, plugin_name: str, desktop_manual: str = "") -> tuple[str, str]:
    candidates = []
    
    if desktop_manual:
        candidates.append(plugin_dir / desktop_manual)

    candidates += [
        plugin_dir / "manual.html",
        plugin_dir / f"{plugin_name}manual.html",
        plugin_dir / f"{plugin_name}_manual.html",
        plugin_dir / f"{plugin_name}-manual.html",
        plugin_dir / "Manual.html",
        plugin_dir / "MANUAL.html",
    ]

    for c in candidates:
        if c.exists() and c.is_file():
            try:
                with open(c, "r", encoding="utf-8") as f:
                    return f.read(), c.name
            except OSError:
                pass

    # Fallback: look for any html that contains "manual" in name.
    for html in plugin_dir.glob("*manual*.htm*"):
        if html.is_file():
            try:
                with open(html, "r", encoding="utf-8") as f:
                    return f.read(), html.name
            except OSError:
                pass

    return "", ""


def scan_plugins(pykrita_dir: str) -> list[PluginInfo]:
    """
    Return a list of PluginInfo for every plugin found in *pykrita_dir*.

    A plugin is identified by a ``<name>.desktop`` file paired with a
    directory of the same ``<name>``.
    """
    results: list[PluginInfo] = []
    root = Path(pykrita_dir)

    if not root.is_dir():
        return results

    for desktop in sorted(root.glob("*.desktop")):
        plugin_name = desktop.stem
        plugin_dir = root / plugin_name

        if not plugin_dir.is_dir():
            continue

        display_name, description, plugin_id, desktop_version, source_url, desktop_manual = _parse_desktop(str(desktop))
        detected_version = desktop_version or _read_module_version(plugin_dir)
        enabled_runtime = _read_enabled_from_krita_runtime(plugin_id)
        enabled_override = _read_enabled_from_kritarc(plugin_id)
        if enabled_runtime is not None:
            enabled = enabled_runtime
        elif enabled_override is not None:
            enabled = enabled_override
        else:
            enabled = False
        manual_content, manual_filename = _read_manual_content(plugin_dir, plugin_name, desktop_manual)

        results.append(
            PluginInfo(
                name=plugin_name,
                plugin_id=plugin_id,
                display_name=display_name or plugin_name,
                description=description,
                version=detected_version,
                source_url=source_url,
                path=str(plugin_dir),
                desktop_file=str(desktop),
                enabled=enabled,
                manual=manual_content,
                manual_path=manual_filename,
            )
        )

    return results
