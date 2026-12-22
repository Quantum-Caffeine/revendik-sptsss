"""UI tests for update dialogs and preferences (skipped when Tk is unavailable)."""

import os
import tempfile
import unittest
from unittest.mock import patch

from revendik.config import AppConfig, PathManager
from revendik.pdf import PDFGenerator
from revendik.renderer import TemplateRenderer
from revendik.signatures import SignatureManager
from revendik.updater import ReleaseAsset, ReleaseInfo, UpdateInfo

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:  # pragma: no cover
    tk = None
    ttk = None


def _make_update(asset=None) -> UpdateInfo:
    release = ReleaseInfo(
        tag="v2.3.0",
        version="2.3.0",
        html_url="https://github.com/Quantum-Caffeine/revendik-sptsss/releases/tag/2.3.0",
        assets=(asset,) if asset else (),
    )
    return UpdateInfo("2.2.0", "2.3.0", release, asset)


@unittest.skipIf(tk is None, "Tkinter indisponible")
class TestUpdaterUI(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.paths = PathManager(base_dir=self.temp_dir.name)
        try:
            self.root = tk.Tk()
            self.root.withdraw()
        except tk.TclError as exc:
            self.root = None
            self.temp_dir.cleanup()
            self.skipTest(f"Affichage Tk indisponible: {exc}")

    def tearDown(self) -> None:
        if getattr(self, "root", None) is not None:
            self.root.destroy()
        self.temp_dir.cleanup()

    def test_settings_dialog_update_checkbox_persists(self) -> None:
        from revendik.ui.dialogs.settings_dialog import SettingsDialog

        config = AppConfig(verifier_mises_a_jour=True)
        checked = []
        dialog = SettingsDialog(
            self.root,
            paths=self.paths,
            config=config,
            sig_manager=SignatureManager(self.paths),
            on_save_callback=lambda: None,
            on_check_updates=lambda: checked.append(True),
        )
        self.assertTrue(dialog.var_verifier_maj.get())
        self.assertIsInstance(dialog.btn_check_updates, ttk.Button)
        dialog.btn_check_updates.invoke()
        self.assertEqual(checked, [True])

        dialog.var_verifier_maj.set(False)
        dialog.save_settings()
        loaded = AppConfig.load(self.paths.config_file)
        self.assertFalse(loaded.verifier_mises_a_jour)

    def test_update_dialog_buttons(self) -> None:
        from revendik.ui.dialogs.update_dialog import UpdateDialog

        calls = []
        asset = ReleaseAsset("Revendik-SPTSSS-v2.3.0-Windows.zip", "https://example.com/a.zip")
        dialog = UpdateDialog(
            self.root,
            update=_make_update(asset),
            on_update_now=lambda: calls.append("now"),
            on_open_release=lambda: calls.append("release"),
        )
        dialog._update_now()
        self.assertEqual(calls, ["now"])

        dialog2 = UpdateDialog(
            self.root,
            update=_make_update(asset),
            on_update_now=lambda: calls.append("now2"),
            on_open_release=lambda: calls.append("release2"),
        )
        dialog2._open_release()
        self.assertEqual(calls, ["now", "release2"])

    def test_progress_dialog_updates_determinate_bar(self) -> None:
        from revendik.ui.dialogs.update_dialog import UpdateProgressDialog

        dialog = UpdateProgressDialog(self.root)
        dialog.update_progress(500, 1000)
        self.assertEqual(str(dialog.progress.cget("mode")), "determinate")
        self.assertEqual(int(float(dialog.progress["value"])), 500)
        dialog.update_progress(2048, 0)
        self.assertIn("Mo", dialog.lbl_detail.cget("text"))
        dialog.destroy()

    def test_app_startup_check_respects_config_and_is_silent_on_error(self) -> None:
        from revendik.ui.app import RevendikApp

        app = RevendikApp(self.root)
        app.paths.modeles_griefs_file = PathManager().modeles_griefs_file

        app.config.verifier_mises_a_jour = False
        with patch("revendik.ui.app.RevendikApp._check_updates_async") as check_async:
            app._schedule_startup_update_check()
        check_async.assert_not_called()

        app.config.verifier_mises_a_jour = True
        with patch("revendik.ui.app.RevendikApp._check_updates_async") as check_async:
            app._schedule_startup_update_check()
        check_async.assert_called_once_with(manual=False)

    def test_ui_event_queue_dispatches_update_result(self) -> None:
        from revendik.ui.app import RevendikApp
        from revendik.updater import UpdateCheckResult

        app = RevendikApp(self.root)
        app.paths.modeles_griefs_file = PathManager().modeles_griefs_file
        with patch.object(app, "_handle_update_result") as handler:
            app._post_ui_event("update_result", (UpdateCheckResult("up_to_date", "2.3.0"), True))
            app._poll_ui_events()
            handler.assert_called_once()

    def test_git_pull_failure_offers_release_page(self) -> None:
        from revendik.ui.app import RevendikApp

        app = RevendikApp(self.root)
        app.paths.modeles_griefs_file = PathManager().modeles_griefs_file
        with patch("revendik.ui.app.messagebox.askyesno", return_value=True) as ask, patch(
            "revendik.ui.app.open_url"
        ) as open_url:
            app._on_git_pull_done(False, "erreur", "https://example.com/release")
        ask.assert_called_once()
        open_url.assert_called_once_with("https://example.com/release")

    def test_git_pull_success_reports_restart(self) -> None:
        from revendik.ui.app import RevendikApp

        app = RevendikApp(self.root)
        app.paths.modeles_griefs_file = PathManager().modeles_griefs_file
        with patch("revendik.ui.app.messagebox.showinfo") as showinfo:
            app._on_git_pull_done(True, "Already up to date.")
        showinfo.assert_called_once()
        self.assertIn("Redémarrez", showinfo.call_args.args[1])

    def test_frozen_linux_update_uses_binary_install(self) -> None:
        from revendik.ui.app import RevendikApp

        app = RevendikApp(self.root)
        app.paths.modeles_griefs_file = PathManager().modeles_griefs_file
        asset = ReleaseAsset(
            "Revendik-SPTSSS-v2.4.0-Linux.tar.gz", "https://example.com/linux.tar.gz"
        )
        update = _make_update(asset)
        with patch("revendik.ui.app.is_frozen", return_value=True), patch(
            "revendik.ui.app.platform.system", return_value="Linux"
        ), patch.object(app, "_install_frozen_update") as install:
            app._start_update_install(update)
        install.assert_called_once_with(update)

    def test_manual_check_reports_up_to_date_and_error(self) -> None:
        from revendik.ui.app import RevendikApp
        from revendik.updater import UpdateCheckResult

        app = RevendikApp(self.root)
        app.paths.modeles_griefs_file = PathManager().modeles_griefs_file
        with patch("revendik.ui.app.messagebox.showinfo") as showinfo:
            app._handle_update_result(UpdateCheckResult("up_to_date", "2.2.0"), manual=True)
        showinfo.assert_called_once()
        self.assertIn("2.2.0", showinfo.call_args.args[1])

        with patch("revendik.ui.app.messagebox.showwarning") as showwarning:
            app._handle_update_result(UpdateCheckResult("error", "2.2.0", error="réseau"), manual=True)
        showwarning.assert_called_once()

        with patch("revendik.ui.app.messagebox.showwarning") as showwarning:
            app._handle_update_result(UpdateCheckResult("error", "2.2.0", error="réseau"), manual=False)
        showwarning.assert_not_called()


if __name__ == "__main__":
    unittest.main()
