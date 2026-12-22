"""Unit tests for the GitHub release update system."""

import io
import json
import os
import tarfile
import tempfile
import unittest
import urllib.error
import zipfile
from types import SimpleNamespace
from unittest.mock import patch

from revendik import __version__
from revendik.updater import (
    LATEST_RELEASE_URL,
    LINUX_EXE_NAME,
    RELEASES_PAGE_URL,
    ReleaseAsset,
    ReleaseInfo,
    UpdateInfo,
    build_linux_update_script,
    build_windows_update_script,
    check_for_update,
    download_asset,
    extract_update_archive,
    fetch_latest_release,
    find_extracted_app_dir,
    is_frozen,
    is_git_checkout,
    is_newer_version,
    launch_update_script,
    parse_latest_release,
    parse_version,
    prepare_linux_update,
    prepare_update,
    prepare_windows_update,
    run_git_pull,
    safe_extract_tar,
    safe_extract_zip,
    select_asset_for_platform,
    select_linux_asset,
    select_windows_asset,
)


def _make_release(version: str = "2.3.0", assets=None) -> ReleaseInfo:
    return ReleaseInfo(
        tag=f"v{version}" if not version.startswith("v") else version,
        version=version,
        html_url=f"https://github.com/Quantum-Caffeine/revendik-sptsss/releases/tag/{version}",
        assets=tuple(assets or []),
    )


class TestSemver(unittest.TestCase):
    def test_parse_version(self) -> None:
        self.assertEqual(parse_version("2.2.0"), (2, 2, 0))
        self.assertEqual(parse_version("v2.10.1"), (2, 10, 1))
        self.assertEqual(parse_version(" 1.0.9 "), (1, 0, 9))

    def test_parse_version_rejects_invalid(self) -> None:
        for invalid in ("", "abc", "1.2", "1.2.3.4", "v", None):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    parse_version(invalid)  # type: ignore[arg-type]

    def test_is_newer_version(self) -> None:
        self.assertTrue(is_newer_version("2.3.0", "2.2.0"))
        self.assertTrue(is_newer_version("v2.10.0", "2.9.9"))
        self.assertFalse(is_newer_version("2.2.0", "2.2.0"))
        self.assertFalse(is_newer_version("2.1.9", "2.2.0"))
        self.assertFalse(is_newer_version("version-invalide", "2.2.0"))
        self.assertFalse(is_newer_version("2.3.0", "invalide"))


class TestReleaseParsing(unittest.TestCase):
    def test_parse_latest_release(self) -> None:
        payload = {
            "tag_name": "v2.3.0",
            "html_url": "https://github.com/Quantum-Caffeine/revendik-sptsss/releases/tag/2.3.0",
            "published_at": "2026-12-20T10:00:00Z",
            "assets": [
                {
                    "name": "Revendik-SPTSSS-v2.3.0-Windows.zip",
                    "browser_download_url": "https://example.com/revendik.zip",
                    "size": 12345,
                },
                {"name": "notes.txt", "browser_download_url": "https://example.com/notes.txt"},
                {"name": "sans-url"},
                "invalide",
            ],
        }
        release = parse_latest_release(payload)
        assert release is not None
        self.assertEqual(release.tag, "v2.3.0")
        self.assertEqual(release.version, "2.3.0")
        self.assertEqual(len(release.assets), 2)
        self.assertEqual(release.assets[0].name, "Revendik-SPTSSS-v2.3.0-Windows.zip")
        self.assertEqual(release.assets[0].size, 12345)
        self.assertEqual(release.published_at, "2026-12-20T10:00:00Z")

    def test_parse_latest_release_handles_missing_fields(self) -> None:
        release = parse_latest_release({"tag_name": "2.3.0"})
        assert release is not None
        self.assertEqual(release.html_url, RELEASES_PAGE_URL)
        self.assertEqual(release.assets, ())

        self.assertIsNone(parse_latest_release({}))
        self.assertIsNone(parse_latest_release({"tag_name": ""}))
        self.assertIsNone(parse_latest_release([]))
        self.assertIsNone(parse_latest_release(None))

    def test_select_windows_asset(self) -> None:
        exact = ReleaseAsset("Revendik-SPTSSS-v2.3.0-Windows.zip", "https://example.com/exact.zip")
        other = ReleaseAsset("autre.zip", "https://example.com/autre.zip")
        release = _make_release("2.3.0", [other, exact])
        self.assertEqual(select_windows_asset(release), exact)

        fallback = ReleaseAsset("Revendik-Windows-build.zip", "https://example.com/fb.zip")
        release_fb = _make_release("2.3.0", [other, fallback])
        self.assertEqual(select_windows_asset(release_fb), fallback)

        release_none = _make_release("2.3.0", [other])
        self.assertIsNone(select_windows_asset(release_none))

    def test_select_linux_asset(self) -> None:
        exact = ReleaseAsset(
            "Revendik-SPTSSS-v2.4.0-Linux.tar.gz", "https://example.com/exact.tar.gz"
        )
        windows = ReleaseAsset(
            "Revendik-SPTSSS-v2.4.0-Windows.zip", "https://example.com/win.zip"
        )
        release = _make_release("2.4.0", [windows, exact])
        self.assertEqual(select_linux_asset(release), exact)

        fallback = ReleaseAsset("Revendik-Linux-build.tar.gz", "https://example.com/fb.tar.gz")
        release_fb = _make_release("2.4.0", [windows, fallback])
        self.assertEqual(select_linux_asset(release_fb), fallback)

        release_none = _make_release("2.4.0", [windows])
        self.assertIsNone(select_linux_asset(release_none))

    def test_select_asset_for_platform(self) -> None:
        win = ReleaseAsset("Revendik-SPTSSS-v2.4.0-Windows.zip", "https://example.com/win.zip")
        linux = ReleaseAsset("Revendik-SPTSSS-v2.4.0-Linux.tar.gz", "https://example.com/linux.tar.gz")
        release = _make_release("2.4.0", [win, linux])
        self.assertEqual(select_asset_for_platform(release, "Windows"), win)
        self.assertEqual(select_asset_for_platform(release, "Linux"), linux)
        self.assertIsNone(select_asset_for_platform(release, "Darwin"))

    def test_fetch_latest_release_uses_expected_request(self) -> None:
        payload = {
            "tag_name": "v2.3.0",
            "html_url": "https://example.com/release",
            "assets": [
                {
                    "name": "Revendik-SPTSSS-v2.3.0-Windows.zip",
                    "browser_download_url": "https://example.com/revendik.zip",
                    "size": 10,
                }
            ],
        }

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(payload).encode("utf-8")

        with patch("urllib.request.urlopen", return_value=FakeResponse()) as urlopen:
            release = fetch_latest_release(timeout=2.0)

        self.assertIsNotNone(release)
        assert release is not None
        self.assertEqual(release.version, "2.3.0")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, LATEST_RELEASE_URL)
        self.assertEqual(request.get_header("User-agent"), f"Revendik-SPTSSS/{__version__}")
        self.assertEqual(request.get_header("Accept"), "application/vnd.github+json")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 2.0)

    def test_fetch_latest_release_returns_none_on_network_error(self) -> None:
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("hors-ligne")):
            self.assertIsNone(fetch_latest_release())
        with patch("urllib.request.urlopen", side_effect=TimeoutError("timeout")):
            self.assertIsNone(fetch_latest_release())
        with patch("urllib.request.urlopen", side_effect=ValueError("json invalide")):
            self.assertIsNone(fetch_latest_release())


class TestUpdateDecision(unittest.TestCase):
    def test_check_for_update_available(self) -> None:
        asset = ReleaseAsset("Revendik-SPTSSS-v2.3.0-Windows.zip", "https://example.com/revendik.zip")
        release = _make_release("2.3.0", [asset])
        with patch("revendik.updater.fetch_latest_release", return_value=release):
            result = check_for_update(current_version="2.2.0", system="Windows")
        self.assertEqual(result.status, "update_available")
        assert result.update is not None
        self.assertEqual(result.update.current_version, "2.2.0")
        self.assertEqual(result.update.latest_version, "2.3.0")
        self.assertEqual(result.update.asset, asset)

    def test_check_for_update_selects_linux_asset_on_linux(self) -> None:
        win = ReleaseAsset("Revendik-SPTSSS-v2.4.0-Windows.zip", "https://example.com/win.zip")
        linux = ReleaseAsset(
            "Revendik-SPTSSS-v2.4.0-Linux.tar.gz", "https://example.com/linux.tar.gz"
        )
        release = _make_release("2.4.0", [win, linux])
        with patch("revendik.updater.fetch_latest_release", return_value=release):
            result = check_for_update(current_version="2.3.0", system="Linux")
        self.assertEqual(result.status, "update_available")
        assert result.update is not None
        self.assertEqual(result.update.asset, linux)

    def test_check_for_update_up_to_date(self) -> None:
        release = _make_release("2.2.0")
        with patch("revendik.updater.fetch_latest_release", return_value=release):
            result = check_for_update(current_version="2.2.0")
        self.assertEqual(result.status, "up_to_date")
        self.assertIsNone(result.update)

    def test_check_for_update_older_remote_is_up_to_date(self) -> None:
        release = _make_release("2.1.1")
        with patch("revendik.updater.fetch_latest_release", return_value=release):
            result = check_for_update(current_version="2.2.0")
        self.assertEqual(result.status, "up_to_date")

    def test_check_for_update_network_failure(self) -> None:
        with patch("revendik.updater.fetch_latest_release", return_value=None):
            result = check_for_update(current_version="2.2.0")
        self.assertEqual(result.status, "error")
        self.assertTrue(result.error)
        self.assertIsNone(result.update)

    def test_check_for_update_without_platform_asset(self) -> None:
        release = _make_release("2.3.0", [ReleaseAsset("notes.txt", "https://example.com/n.txt")])
        with patch("revendik.updater.fetch_latest_release", return_value=release):
            result = check_for_update(current_version="2.2.0", system="Windows")
        self.assertEqual(result.status, "update_available")
        assert result.update is not None
        self.assertIsNone(result.update.asset)

    def test_check_for_update_without_linux_asset(self) -> None:
        release = _make_release(
            "2.4.0",
            [ReleaseAsset("Revendik-SPTSSS-v2.4.0-Windows.zip", "https://example.com/win.zip")],
        )
        with patch("revendik.updater.fetch_latest_release", return_value=release):
            result = check_for_update(current_version="2.3.0", system="Linux")
        self.assertEqual(result.status, "update_available")
        assert result.update is not None
        self.assertIsNone(result.update.asset)


class TestDownloadAndExtraction(unittest.TestCase):
    def test_download_asset_reports_progress(self) -> None:
        payload = b"a" * 100000 + b"b" * 50000

        class FakeResponse:
            headers = {"Content-Length": str(len(payload))}

            def __init__(self):
                self._stream = io.BytesIO(payload)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size: int = -1):
                return self._stream.read(size)

        progress = []
        asset = ReleaseAsset("update.zip", "https://example.com/update.zip", size=len(payload))
        with tempfile.TemporaryDirectory() as tmp, patch(
            "urllib.request.urlopen", return_value=FakeResponse()
        ):
            path = download_asset(asset, tmp, progress_callback=lambda d, t: progress.append((d, t)))

            self.assertTrue(os.path.exists(path))
            with open(path, "rb") as f:
                self.assertEqual(f.read(), payload)
        self.assertTrue(progress)
        self.assertEqual(progress[-1], (len(payload), len(payload)))

    def _create_zip(self, zip_path: str, entries: dict[str, bytes]) -> None:
        with zipfile.ZipFile(zip_path, "w") as archive:
            for name, data in entries.items():
                archive.writestr(name, data)

    def test_safe_extract_zip_and_find_app_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = os.path.join(tmp, "update.zip")
            self._create_zip(
                zip_path,
                {
                    "Revendik-SPTSSS-v2.3.0-Windows/Revendik-SPTSSS.exe": b"exe",
                    "Revendik-SPTSSS-v2.3.0-Windows/README.md": b"readme",
                    "Revendik-SPTSSS-v2.3.0-Windows/config/config.json": b"{}",
                },
            )
            extract_dir = os.path.join(tmp, "extrait")
            app_dir = extract_update_archive(zip_path, extract_dir)
            self.assertEqual(os.path.basename(app_dir), "Revendik-SPTSSS-v2.3.0-Windows")
            self.assertTrue(os.path.exists(os.path.join(app_dir, "Revendik-SPTSSS.exe")))
            self.assertEqual(find_extracted_app_dir(extract_dir), app_dir)

    def test_safe_extract_zip_rejects_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = os.path.join(tmp, "malveillant.zip")
            self._create_zip(zip_path, {"../evade.txt": b"bad"})
            with self.assertRaises(ValueError):
                safe_extract_zip(zip_path, os.path.join(tmp, "extrait"))

    def test_extract_update_archive_requires_exe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = os.path.join(tmp, "update.zip")
            self._create_zip(zip_path, {"dossier/README.md": b"readme"})
            with self.assertRaises(FileNotFoundError):
                extract_update_archive(zip_path, os.path.join(tmp, "extrait"))

    def _create_tar(self, tar_path: str, entries: dict[str, bytes], symlink: str | None = None) -> None:
        with tarfile.open(tar_path, "w:gz") as archive:
            for name, data in entries.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mode = 0o755
                archive.addfile(info, io.BytesIO(data))
            if symlink:
                info = tarfile.TarInfo(symlink)
                info.type = tarfile.SYMTYPE
                info.linkname = "/etc/passwd"
                archive.addfile(info)

    def test_extract_linux_tar_gz_and_find_app_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tar_path = os.path.join(tmp, "Revendik-SPTSSS-v2.4.0-Linux.tar.gz")
            self._create_tar(
                tar_path,
                {
                    "Revendik-SPTSSS-v2.4.0-Linux/Revendik-SPTSSS": b"binary",
                    "Revendik-SPTSSS-v2.4.0-Linux/_internal/data/modeles_griefs.json": b"{}",
                    "Revendik-SPTSSS-v2.4.0-Linux/config/config.json": b"{}",
                },
            )
            extract_dir = os.path.join(tmp, "extrait")
            app_dir = extract_update_archive(tar_path, extract_dir, exe_name=LINUX_EXE_NAME)
            self.assertEqual(os.path.basename(app_dir), "Revendik-SPTSSS-v2.4.0-Linux")
            self.assertTrue(os.path.exists(os.path.join(app_dir, LINUX_EXE_NAME)))
            self.assertEqual(find_extracted_app_dir(extract_dir, LINUX_EXE_NAME), app_dir)

    def test_safe_extract_tar_rejects_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tar_path = os.path.join(tmp, "malveillant.tar.gz")
            self._create_tar(tar_path, {"../evade.txt": b"bad"})
            with self.assertRaises(ValueError):
                safe_extract_tar(tar_path, os.path.join(tmp, "extrait"))

    def test_safe_extract_tar_rejects_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tar_path = os.path.join(tmp, "lien.tar.gz")
            self._create_tar(tar_path, {"dossier/README.md": b"readme"}, symlink="dossier/lien")
            with self.assertRaises(ValueError):
                safe_extract_tar(tar_path, os.path.join(tmp, "extrait"))

    def test_extract_update_archive_linux_requires_exe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tar_path = os.path.join(tmp, "update.tar.gz")
            self._create_tar(tar_path, {"dossier/README.md": b"readme"})
            with self.assertRaises(FileNotFoundError):
                extract_update_archive(tar_path, os.path.join(tmp, "extrait"), exe_name=LINUX_EXE_NAME)


class TestWindowsScript(unittest.TestCase):
    def test_build_script_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script_path = os.path.join(tmp, "installer.bat")
            zip_path = os.path.join(tmp, "update.zip")
            script = build_windows_update_script(
                pid=1234,
                source_dir=os.path.join(tmp, "src"),
                install_dir=os.path.join(tmp, "dst"),
                script_path=script_path,
                cleanup_files=[zip_path],
            )
            self.assertTrue(os.path.exists(script_path))
            self.assertIn('set "APP_PID=1234"', script)
            self.assertIn("tasklist", script)
            self.assertIn('copy /Y "%SRC%\\%EXE_NAME%" "%DST%\\%EXE_NAME%"', script)
            self.assertIn('if not exist "%DST%\\config\\config.json"', script)
            self.assertIn(f'del /F /Q "{os.path.abspath(zip_path)}"', script)
            self.assertIn('start "" "%DST%\\%EXE_NAME%"', script)
            self.assertIn('del "%~f0"', script)
            self.assertIn("src", script)
            self.assertIn("dst", script)

    def test_launch_update_script_calls_detached_process(self) -> None:
        with patch("revendik.updater.subprocess.Popen") as popen, patch(
            "revendik.updater.sys.platform", "win32"
        ):
            launch_update_script(r"C:\temp\installer.bat")
        popen.assert_called_once()
        args, kwargs = popen.call_args
        self.assertEqual(args[0][:2], ["cmd.exe", "/c"])
        self.assertTrue(kwargs["close_fds"])

    def test_prepare_windows_update_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = os.path.join(tmp, "Revendik-SPTSSS-v2.3.0-Windows.zip")
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("Revendik-SPTSSS-v2.3.0-Windows/Revendik-SPTSSS.exe", b"exe")
                archive.writestr("Revendik-SPTSSS-v2.3.0-Windows/README.md", b"readme")
            asset = ReleaseAsset("Revendik-SPTSSS-v2.3.0-Windows.zip", "https://example.com/revendik.zip")
            update = UpdateInfo("2.2.0", "2.3.0", _make_release("2.3.0", [asset]), asset)
            work_dir = os.path.join(tmp, "work")
            install_dir = os.path.join(tmp, "install")
            with patch("revendik.updater.download_asset", return_value=zip_path):
                script_path = prepare_windows_update(update, install_dir, work_dir=work_dir)
            self.assertTrue(os.path.exists(script_path))
            with open(script_path, "r", encoding="utf-8") as f:
                content = f.read()
            self.assertIn(str(os.path.abspath(install_dir)), content)
            self.assertIn("Revendik-SPTSSS.exe", content)

    def test_prepare_windows_update_requires_asset(self) -> None:
        update = UpdateInfo("2.2.0", "2.3.0", _make_release("2.3.0"), None)
        with self.assertRaises(FileNotFoundError):
            prepare_windows_update(update, "C:\\app")


class TestLinuxScript(unittest.TestCase):
    def test_build_linux_script_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script_path = os.path.join(tmp, "installer.sh")
            archive_path = os.path.join(tmp, "update.tar.gz")
            script = build_linux_update_script(
                pid=4321,
                source_dir=os.path.join(tmp, "src"),
                install_dir=os.path.join(tmp, "dst"),
                script_path=script_path,
                cleanup_files=[archive_path],
            )
            self.assertTrue(os.path.exists(script_path))
            self.assertTrue(script.startswith("#!/bin/sh"))
            self.assertIn("APP_PID=4321", script)
            self.assertIn('while kill -0 "$APP_PID"', script)
            self.assertIn('cp -a "$SRC"/. "$DST"/', script)
            self.assertIn('if [ -f "$DST/config/config.json" ]', script)
            self.assertIn('cp -p "$CONFIG_BACKUP" "$DST/config/config.json"', script)
            self.assertIn('chmod +x "$DST/$EXE_NAME"', script)
            self.assertIn('nohup "./$EXE_NAME"', script)
            self.assertIn('rm -f -- "$0"', script)
            self.assertIn("rm -f --", script)
            self.assertIn(os.path.abspath(archive_path), script)
            self.assertIn("src", script)
            self.assertIn("dst", script)

    def test_launch_update_script_linux_calls_detached_process(self) -> None:
        with patch("revendik.updater.subprocess.Popen") as popen, patch(
            "revendik.updater.sys.platform", "linux"
        ):
            launch_update_script("/tmp/installer_mise_a_jour.sh")
        popen.assert_called_once()
        args, kwargs = popen.call_args
        self.assertEqual(args[0], ["sh", "/tmp/installer_mise_a_jour.sh"])
        self.assertTrue(kwargs["start_new_session"])
        self.assertTrue(kwargs["close_fds"])

    def test_launch_update_script_rejects_unsupported_platform(self) -> None:
        with patch("revendik.updater.sys.platform", "darwin"):
            with self.assertRaises(RuntimeError):
                launch_update_script("/tmp/installer.sh")

    def test_prepare_linux_update_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tar_path = os.path.join(tmp, "Revendik-SPTSSS-v2.4.0-Linux.tar.gz")
            with tarfile.open(tar_path, "w:gz") as archive:
                for name, data in {
                    "Revendik-SPTSSS-v2.4.0-Linux/Revendik-SPTSSS": b"binary",
                    "Revendik-SPTSSS-v2.4.0-Linux/README.md": b"readme",
                    "Revendik-SPTSSS-v2.4.0-Linux/config/config.json": b"{}",
                }.items():
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    info.mode = 0o755
                    archive.addfile(info, io.BytesIO(data))
            asset = ReleaseAsset(
                "Revendik-SPTSSS-v2.4.0-Linux.tar.gz", "https://example.com/linux.tar.gz"
            )
            update = UpdateInfo("2.3.0", "2.4.0", _make_release("2.4.0", [asset]), asset)
            work_dir = os.path.join(tmp, "work")
            install_dir = os.path.join(tmp, "install")
            with patch("revendik.updater.download_asset", return_value=tar_path):
                script_path = prepare_linux_update(update, install_dir, work_dir=work_dir)
            self.assertTrue(os.path.exists(script_path))
            self.assertTrue(script_path.endswith(".sh"))
            with open(script_path, "r", encoding="utf-8") as f:
                content = f.read()
            self.assertIn(str(os.path.abspath(install_dir)), content)
            self.assertIn(LINUX_EXE_NAME, content)

    def test_prepare_linux_update_requires_asset(self) -> None:
        update = UpdateInfo("2.3.0", "2.4.0", _make_release("2.4.0"), None)
        with self.assertRaises(FileNotFoundError):
            prepare_linux_update(update, "/opt/revendik")

    def test_prepare_update_dispatches_by_platform(self) -> None:
        asset = ReleaseAsset("update.bin", "https://example.com/update.bin")
        update = UpdateInfo("2.3.0", "2.4.0", _make_release("2.4.0", [asset]), asset)
        with patch("revendik.updater.prepare_windows_update", return_value="win.bat") as win:
            self.assertEqual(prepare_update(update, "/app", system="Windows"), "win.bat")
        win.assert_called_once()
        with patch("revendik.updater.prepare_linux_update", return_value="linux.sh") as linux:
            self.assertEqual(prepare_update(update, "/app", system="Linux"), "linux.sh")
        linux.assert_called_once()
        with self.assertRaises(RuntimeError):
            prepare_update(update, "/app", system="Darwin")


class TestSourceModeHelpers(unittest.TestCase):
    def test_is_frozen_uses_sys_flag(self) -> None:
        with patch.object(__import__("sys"), "frozen", True, create=True):
            self.assertTrue(is_frozen())
        self.assertFalse(is_frozen())

    def test_is_git_checkout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(is_git_checkout(tmp))
            os.makedirs(os.path.join(tmp, ".git"))
            self.assertTrue(is_git_checkout(tmp))

    def test_run_git_pull_success_and_failure(self) -> None:
        completed = SimpleNamespace(returncode=0, stdout="Already up to date.", stderr="")
        with patch("revendik.updater.subprocess.run", return_value=completed) as run:
            ok, output = run_git_pull("/repo")
        self.assertTrue(ok)
        self.assertEqual(output, "Already up to date.")
        self.assertEqual(run.call_args.args[0], ["git", "-C", "/repo", "pull", "--ff-only"])

        failed = SimpleNamespace(returncode=1, stdout="", stderr="error: local changes")
        with patch("revendik.updater.subprocess.run", return_value=failed):
            ok, output = run_git_pull("/repo")
        self.assertFalse(ok)
        self.assertIn("local changes", output)

        with patch("revendik.updater.subprocess.run", side_effect=OSError("git absent")):
            ok, output = run_git_pull("/repo")
        self.assertFalse(ok)
        self.assertIn("git absent", output)


if __name__ == "__main__":
    unittest.main()
