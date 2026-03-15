"""
Plugin installation (ZIP) and deletion utilities.
"""

from __future__ import annotations

import os
import mimetypes
import json
import re
import shutil
import tempfile
import urllib.request
import zipfile
from collections.abc import Callable
from configparser import ConfigParser, Error as ConfigParserError
from pathlib import Path
from urllib.parse import urlparse


# ---------------------------------------------------------------------------
# ZIP / web import helpers
# ---------------------------------------------------------------------------

def _read_desktop_config_from_zip(zf: zipfile.ZipFile, desktop_filename: str) -> ConfigParser:
    cfg = ConfigParser()
    try:
        cfg.read_string(zf.read(desktop_filename).decode("utf-8"))
    except (ConfigParserError, UnicodeDecodeError, KeyError) as exc:
        raise ValueError(f"Desktop parse error: {exc}")
    return cfg


def _source_map_path(pykrita_dir: str) -> Path:
    return Path(pykrita_dir) / ".kpm_sources.json"


def load_import_sources(pykrita_dir: str) -> dict[str, dict]:
    """Return source map for tracked plugins.

    Old string-only entries (written by earlier versions) are transparently
    normalised to the new dict format on read.
    """
    path = _source_map_path(pykrita_dir)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    result: dict[str, dict] = {}
    for k, v in data.items():
        if isinstance(v, str):
            result[str(k)] = {
                "url": v,
                "version": "",
                "mode": "release",
                "branch": "",
            }
        elif isinstance(v, dict):
            result[str(k)] = {
                "url": str(v.get("url", "")),
                "version": str(v.get("version", "")),
                "mode": str(v.get("mode", "release")),
                "branch": str(v.get("branch", "")),
            }
    return result


def _save_import_sources(pykrita_dir: str, mapping: dict[str, str]):
    path = _source_map_path(pykrita_dir)
    path.write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")


def record_import_sources(
    pykrita_dir: str,
    plugin_names: list[str],
    source_url: str,
    version: str = "",
    mode: str = "release",
    branch: str = "",
):
    if not source_url:
        return
    mapping = load_import_sources(pykrita_dir)
    for name in plugin_names:
        mapping[name] = {
            "url": source_url,
            "version": version,
            "mode": mode,
            "branch": branch,
        }
    _save_import_sources(pykrita_dir, mapping)


def update_plugin_version(pykrita_dir: str, plugin_name: str, version: str):
    """Update the stored version tag for a plugin without changing its source URL."""
    if not version:
        return
    mapping = load_import_sources(pykrita_dir)
    if plugin_name in mapping:
        mapping[plugin_name]["version"] = version
        _save_import_sources(pykrita_dir, mapping)


def remove_import_source(pykrita_dir: str, plugin_name: str):
    mapping = load_import_sources(pykrita_dir)
    if plugin_name in mapping:
        del mapping[plugin_name]
        _save_import_sources(pykrita_dir, mapping)


def update_import_source_strategy(
    pykrita_dir: str,
    plugin_keys: list[str],
    mode: str,
    branch: str = "",
) -> bool:
    """Update source strategy for existing tracked plugin key(s)."""
    mapping = load_import_sources(pykrita_dir)
    normalized_mode = mode if mode in {"release", "git"} else "release"
    normalized_branch = normalize_branch_name(branch) if normalized_mode == "git" else ""

    updated = False
    for key in plugin_keys:
        if key in mapping and isinstance(mapping[key], dict):
            mapping[key]["mode"] = normalized_mode
            mapping[key]["branch"] = normalized_branch
            updated = True

    if updated:
        _save_import_sources(pykrita_dir, mapping)
    return updated


def set_plugin_enabled_by_key(plugin_key: str, enabled: bool) -> bool:
    """Match Krita builtin importer activation logic.

    Equivalent behavior to:
        Application.writeSetting('python', f'enable_{plugin_key}', 'true'/'false')
    """
    key = (plugin_key or "").strip()
    if not key:
        return False
    value = "true" if enabled else "false"

    try:
        from krita import Krita
        app = Krita.instance()
        if app is not None:
            app.writeSetting("python", f"enable_{key}", value)
    except Exception:
        pass

    # Persist to known kritarc locations for reliability.
    paths = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        paths.append(Path(local) / "kritarc")
    appdata = os.environ.get("APPDATA")
    if appdata:
        paths.append(Path(appdata) / "krita" / "kritarc")
    # Linux / macOS
    paths.append(Path.home() / ".config" / "kritarc")

    wrote = False
    for p in paths:
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.exists():
                lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
            else:
                lines = []

            out = []
            section = ""
            in_python = False
            python_found = False
            key_written = False
            normalized_target = f"enable_{key}".strip().lower().replace("-", "_")

            for raw in lines:
                line = raw.rstrip("\n")
                stripped = line.strip()

                if stripped.startswith("[") and stripped.endswith("]"):
                    if in_python and not key_written:
                        out.append(f"enable_{key}={value}")
                        key_written = True

                    section = stripped.lower()
                    in_python = (section == "[python]")
                    if in_python:
                        python_found = True
                    out.append(line)
                    continue

                if in_python and "=" in line:
                    k, _v = line.split("=", 1)
                    nk = k.strip().lower().replace("-", "_")
                    if nk == normalized_target:
                        if not key_written:
                            out.append(f"enable_{key}={value}")
                            key_written = True
                        continue

                out.append(line)

            if python_found and not key_written:
                out.append(f"enable_{key}={value}")

            if not python_found:
                if out and out[-1] != "":
                    out.append("")
                out.append("[python]")
                out.append(f"enable_{key}={value}")

            p.write_text("\n".join(out) + "\n", encoding="utf-8")
            wrote = True
        except Exception:
            continue

    return wrote


def _find_source_module(zf: zipfile.ZipFile, module_name: str) -> str | None:
    """Find '<any path>/<module_name>/' containing __init__.py like Krita importer."""
    names = zf.namelist()
    for filename in names:
        if filename.endswith(f"/{module_name}/") or filename == f"{module_name}/":
            if f"{filename}__init__.py" in names:
                return filename
    return None


def _find_source_action(zf: zipfile.ZipFile, module_name: str) -> str | None:
    for filename in zf.namelist():
        if filename.endswith(".action") and os.path.basename(filename) == f"{module_name}.action":
            return filename
    return None


def _collect_plugins_from_zip(zf: zipfile.ZipFile) -> list[dict[str, str]]:
    plugins: list[dict[str, str]] = []
    for filename in zf.namelist():
        if not filename.endswith(".desktop"):
            continue

        cfg = _read_desktop_config_from_zip(zf, filename)
        try:
            name = cfg["Desktop Entry"]["X-KDE-Library"]
            ui_name = cfg["Desktop Entry"].get("Name", name)
        except KeyError as exc:
            raise ValueError(f"Desktop file missing key: {exc}")

        module = _find_source_module(zf, name)
        if not module:
            continue

        plugins.append(
            {
                "name": name,
                "ui_name": ui_name,
                "desktop": filename,
                "module": module,
                "action": _find_source_action(zf, name) or "",
            }
        )

    return plugins


def validate_zip(zip_path: str) -> tuple[bool, str, list[str]]:
    """
    Inspect a ZIP file and return ``(valid, message, plugin_names)``.

    Validation follows Krita's builtin plugin importer strategy:
    1) find .desktop files
    2) read X-KDE-Library from desktop
    3) find matching module dir with __init__.py
    4) optional matching .action file
    """
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            plugins = _collect_plugins_from_zip(zf)
    except (zipfile.BadZipFile, OSError) as exc:
        return False, str(exc), []
    except ValueError as exc:
        return False, str(exc), []

    if not plugins:
        return False, "No valid plugin structure found in ZIP", []

    names = sorted({p["name"] for p in plugins})
    return True, f"Found plugins: {', '.join(names)}", names


def install_from_zip(
    zip_path: str,
    pykrita_dir: str,
    confirm_overwrite_callback: Callable[[dict[str, str]], bool] | None = None,
    source_url: str = "",
    version: str = "",
    source_mode: str = "release",
    source_branch: str = "",
) -> tuple[bool, str, list[str]]:
    """Extract and install plugin(s) from ZIP using Krita builtin importer rules."""
    valid, msg, plugins = validate_zip(zip_path)
    if not valid:
        return False, msg, []

    resources_dir = str(Path(pykrita_dir).parent)
    dest_pykrita = Path(resources_dir) / "pykrita"
    dest_actions = Path(resources_dir) / "actions"
    dest_pykrita.mkdir(parents=True, exist_ok=True)
    dest_actions.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            plugin_infos = _collect_plugins_from_zip(zf)

            installed: list[str] = []
            for plugin in plugin_infos:
                module_dst = dest_pykrita / plugin["name"]
                desktop_dst = dest_pykrita / f"{plugin['name']}.desktop"
                action_dst = dest_actions / f"{plugin['name']}.action"

                exists = module_dst.exists() or desktop_dst.exists()
                if exists and confirm_overwrite_callback is not None:
                    if not confirm_overwrite_callback(plugin):
                        continue

                # Desktop
                with open(desktop_dst, "wb") as f:
                    f.write(zf.read(plugin["desktop"]))

                # Module directory
                with tempfile.TemporaryDirectory(prefix="kpm_zip_") as tmp_dir:
                    for name in zf.namelist():
                        if name.startswith(plugin["module"]):
                            zf.extract(name, tmp_dir)

                    module_src = Path(tmp_dir) / Path(*plugin["module"].split("/"))
                    if module_dst.exists():
                        shutil.rmtree(str(module_dst), onerror=_on_rm_error)
                    shutil.copytree(str(module_src), str(module_dst))

                # Optional action file
                if plugin["action"]:
                    with open(action_dst, "wb") as f:
                        f.write(zf.read(plugin["action"]))

                installed.append(plugin["name"])

        if not installed:
            return False, "No plugins were installed", []

        record_import_sources(
            pykrita_dir,
            installed,
            source_url,
            version=version,
            mode=source_mode,
            branch=source_branch,
        )
        return True, ", ".join(installed), installed

    except OSError as exc:
        return False, str(exc), []


def _parse_github_owner_repo(url: str) -> tuple[str, str] | None:
    """Extract ``(owner, repo)`` from a GitHub repo URL, or ``None`` if not GitHub.

    Accepts ``https://github.com/owner/repo`` and ``.git`` variants.
    """
    clean = url.strip().rstrip("/")
    if clean.endswith(".git"):
        clean = clean[:-4]
    m = re.match(r"https?://github\.com/([^/]+)/([^/#?]+)$", clean)
    if m:
        return m.group(1), m.group(2)
    return None


def normalize_branch_name(branch: str) -> str:
    return (branch or "").strip()


def fetch_latest_github_release(owner: str, repo: str) -> tuple[str, str]:
    """Query the GitHub Releases API for the latest release of *owner/repo*.

    Returns ``(tag_name, download_url)`` where *download_url* is the first
    ``.zip`` release asset, or ``zipball_url`` as fallback.

    Raises ``urllib.error.URLError`` / ``ValueError`` on failure so callers
    can decide how to handle errors.
    """
    api_url = f"https://api.github.com/repos/{owner}/{repo}/releases/latest"
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "krita-plugin-manager",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    tag_name = data.get("tag_name", "")

    # Prefer an explicit .zip release asset; fall back to GitHub's zipball
    download_url = ""
    for asset in data.get("assets", []):
        if asset.get("name", "").lower().endswith(".zip"):
            download_url = asset.get("browser_download_url", "")
            break
    if not download_url:
        download_url = data.get("zipball_url", "")

    if not download_url:
        raise ValueError(f"No download URL found in GitHub release for {owner}/{repo}")

    return tag_name, download_url


def fetch_github_branch_head(owner: str, repo: str, branch: str) -> tuple[str, str]:
    """Return ``(short_sha, zip_url)`` for the given branch head commit."""
    b = normalize_branch_name(branch)
    if b:
        api_url = f"https://api.github.com/repos/{owner}/{repo}/commits/{b}"
    else:
        # Get head commit of default branch
        api_url = f"https://api.github.com/repos/{owner}/{repo}/commits?per_page=1"

    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "krita-plugin-manager",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if isinstance(data, list) and data:
        sha = str(data[0].get("sha", ""))
    elif isinstance(data, dict):
        sha = str(data.get("sha", ""))
    else:
        sha = ""

    if not sha:
        raise ValueError(f"No commit sha found for {owner}/{repo}@{b or 'default'}")

    short_sha = sha[:8]
    if b:
        zip_url = f"https://github.com/{owner}/{repo}/archive/refs/heads/{b}.zip"
    else:
        # Use exact SHA archive for default branch - more robust than /zipball/
        zip_url = f"https://github.com/{owner}/{repo}/archive/{sha}.zip"
    return short_sha, zip_url


def _is_zip_url(url: str) -> bool:
    guessed = (mimetypes.guess_type(url)[0] or "").lower()
    if guessed in {
        "application/zip",
        "application/x-zip-compressed",
        "multipart/x-zip",
    }:
        return True

    path = urlparse(url).path.lower()
    if path.endswith(".zip"):
        return True

    try:
        request = urllib.request.Request(
            url,
            method="HEAD",
            headers={"User-Agent": "krita-plugin-manager"},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            content_type = (response.getheader("Content-Type") or "").lower()
            return "zip" in content_type
    except Exception:
        return False


def _get_zipurl(url: str) -> str:
    # Same behavior as Krita plugin_importer: accept direct zip or GitHub repo URL.

    # GitHub API download URLs (zipball/tarball from Releases API) — download directly.
    # urlopen follows the redirect to the actual S3 ZIP automatically.
    if "api.github.com" in url:
        return url

    if _is_zip_url(url):
        return url

    # If already an archive/zipball URL, don't try to append /archive/refs/...
    if any(x in url.lower() for x in ["/archive/", "/zipball/", "/tarball/"]):
        return url

    # GitHub release asset URLs are direct downloadable artifacts. Some servers
    # may not report a strict zip MIME for HEAD, so treat this path form as valid.
    if re.match(r"https?://github\.com/[^/]+/[^/]+/releases/download/", url):
        return url

    if "github.com" in url:
        base = url.rstrip("/")
        if base.endswith(".git"):
            base = base[:-4]

        candidates = [
            base + "/archive/refs/heads/main.zip",
            base + "/archive/refs/heads/master.zip",
            base + "/archive/main.zip",
            base + "/archive/master.zip",
        ]

        for c in candidates:
            try:
                if _is_zip_url(c):
                    return c
            except Exception:
                continue

    raise ValueError("URL is not a zip and not a supported GitHub repository URL")


def download_plugin_zip(url: str, dest_dir: str) -> str:
    dest_path = os.path.join(dest_dir, "plugin.zip")
    zip_url = _get_zipurl(url)
    headers = {"User-Agent": "krita-plugin-importer"}
    request = urllib.request.Request(zip_url, headers=headers)
    with urllib.request.urlopen(request, timeout=15) as source:
        with open(dest_path, "wb") as destination:
            destination.write(source.read())
    return dest_path


# ---------------------------------------------------------------------------
# Delete plugin
# ---------------------------------------------------------------------------

def _on_rm_error(func, path, _exc_info):
    """Force-remove read-only files (common inside .git directories)."""
    os.chmod(path, 0o777)
    func(path)


def delete_plugin(plugin_path: str, desktop_file: str) -> tuple[bool, str]:
    """Remove a plugin directory and its ``.desktop`` file."""
    try:
        if os.path.isdir(plugin_path):
            shutil.rmtree(plugin_path, onerror=_on_rm_error)
        if os.path.isfile(desktop_file):
            os.remove(desktop_file)
        return True, "Deleted successfully"
    except OSError as exc:
        return False, str(exc)


# ---------------------------------------------------------------------------
# Desktop file generation
# ---------------------------------------------------------------------------

def generate_desktop_file(name: str, pykrita_dir: str) -> str:
    """Create a minimal ``.desktop`` file for a plugin that lacks one."""
    path = os.path.join(pykrita_dir, f"{name}.desktop")
    with open(path, "w", encoding="utf-8") as f:
        f.write(
            "[Desktop Entry]\n"
            "Type=Service\n"
            "ServiceTypes=Krita/PythonPlugin\n"
            f"X-KDE-Library={name}\n"
            f"Name={name}\n"
            "Comment=Plugin installed via Krita Plugin Manager\n"
        )
    return path
