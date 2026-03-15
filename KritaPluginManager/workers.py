"""
Background QThread workers for the Krita Plugin Manager.
"""

from __future__ import annotations

import tempfile
import urllib.error

try:
    from PyQt6.QtCore import QThread, pyqtSignal
except ImportError:
    from PyQt5.QtCore import QThread, pyqtSignal

from . import installer
from .i18n import _


class CloneWorker(QThread):
    """Downloads a plugin ZIP from URL and imports it on a worker thread."""

    log_line = pyqtSignal(str)
    clone_finished = pyqtSignal(bool, str, object)  # (success, message, installed_names)

    def __init__(
        self,
        url: str,
        pykrita_dir: str,
        source_url: str = "",
        version: str = "",
        source_mode: str = "release",
        source_branch: str = "",
    ):
        super().__init__()
        self.url = url
        self.pykrita_dir = pykrita_dir
        self.source_url = source_url
        self.version = version
        self.source_mode = source_mode
        self.source_branch = source_branch

    def run(self):
        try:
            self.log_line.emit(_("Analyzing URL..."))
            download_url = self.url
            version = self.version
            mode = self.source_mode
            branch = installer.normalize_branch_name(self.source_branch)

            if mode not in {"release", "git"}:
                mode = "release"

            parsed = installer._parse_github_owner_repo(self.url)

            if mode == "git" and parsed:
                owner, repo = parsed
                version, download_url = installer.fetch_github_branch_head(owner, repo, branch)
            elif mode == "release" and (not version) and parsed:
                owner, repo = parsed
                try:
                    version, download_url = installer.fetch_latest_github_release(owner, repo)
                except Exception:
                    # FALLBACK: Try Git mode if Release mode fails for a new import
                    self.log_line.emit(_("No releases found, falling back to default branch..."))
                    try:
                        mode = "git"
                        branch = installer.normalize_branch_name("")
                        version, download_url = installer.fetch_github_branch_head(owner, repo, branch)
                    except Exception as fallback_exc:
                        raise ValueError(
                            _("No GitHub release or branch found: {err}").format(err=str(fallback_exc))
                        ) from fallback_exc

            self.log_line.emit(_("Downloading {url}...").format(url=download_url))
            with tempfile.TemporaryDirectory(prefix="kpm_web_") as tmp:
                zip_path = installer.download_plugin_zip(download_url, tmp)
                ok, msg, installed = installer.install_from_zip(
                    zip_path,
                    self.pykrita_dir,
                    source_url=self.source_url,
                    version=version,
                    source_mode=mode,
                    source_branch=branch if mode == "git" else "",
                )
                if ok:
                    self.clone_finished.emit(True, _("Install succeeded:") + " " + msg, installed)
                else:
                    self.clone_finished.emit(False, msg, [])
        except Exception as exc:
            self.clone_finished.emit(False, str(exc), [])


class UpdateCheckWorker(QThread):
    """Check for available updates via HTTP (no git dependency).

    For each GitHub repository URL the GitHub Releases API is queried and the
    returned ``tag_name`` is compared to the locally-stored version.
    Non-GitHub URLs are reported as always updatable since no version
    information can be retrieved.

    Results are emitted per-plugin as they arrive so the UI can update
    incrementally without waiting for all checks to finish.
    """

    # (plugin_name, has_update, latest_version, download_url)
    update_result = pyqtSignal(str, bool, str, str)
    all_done = pyqtSignal()

    def __init__(self, checks: list):
        """
        *checks* – list of ``(plugin_name, source_url, installed_version, mode, branch)`` tuples.
        """
        super().__init__()
        self._checks = checks

    def run(self):
        try:
            for plugin_name, source_url, installed_version, mode, branch in self._checks:
                try:
                    parsed = installer._parse_github_owner_repo(source_url)
                    if parsed:
                        owner, repo = parsed
                        strategy = mode if mode in {"release", "git"} else "release"

                        if strategy == "git":
                            head, download_url = installer.fetch_github_branch_head(
                                owner, repo, installer.normalize_branch_name(branch)
                            )
                            has_update = bool(head) and (head != installed_version)
                            self.update_result.emit(plugin_name, has_update, head, download_url)
                        else:
                            tag, download_url = installer.fetch_latest_github_release(owner, repo)
                            # has_update: a release exists AND its tag differs from what is installed.
                            # If installed_version is "" (first install before version tracking),
                            # the comparison is True so the user is prompted to update once.
                            has_update = bool(tag) and (tag != installed_version)
                            self.update_result.emit(plugin_name, has_update, tag, download_url)
                    else:
                        # Non-GitHub: no version information available — always show as updatable.
                        self.update_result.emit(plugin_name, True, "", source_url)
                except urllib.error.HTTPError as err:
                    if err.code == 403:
                        # Rate limit reached
                        self.update_result.emit(
                            "__KPM_SYSTEM__", 
                            False, 
                            "rate_limit", 
                            _("GitHub API rate limit exceeded. Please try again later.")
                        )
                        break
                    
                    if mode == "release":
                        self.update_result.emit(plugin_name, False, "", source_url)
                    else:
                        self.update_result.emit(plugin_name, True, "", source_url)
                except Exception:
                    # Generic network error / API errors.
                    if mode == "release":
                        self.update_result.emit(plugin_name, False, "", source_url)
                    else:
                        self.update_result.emit(plugin_name, True, "", source_url)
        finally:
            self.all_done.emit()

class LocalInstallWorker(QThread):
    """Integrates local ZIP installation into a worker thread."""

    install_finished = pyqtSignal(bool, str, object)  # (success, message, installed_names)

    def __init__(self, zip_path: str, pykrita_dir: str):
        super().__init__()
        self.zip_path = zip_path
        self.pykrita_dir = pykrita_dir

    def run(self):
        try:
            self.install_finished.emit(False, _("Starting installation..."), [])
            ok, msg, installed = installer.install_from_zip(
                self.zip_path,
                self.pykrita_dir,
            )
            self.install_finished.emit(ok, msg, installed)
        except Exception as exc:
            self.install_finished.emit(False, str(exc), [])
