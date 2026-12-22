"""Unit tests for config and path management."""

import os
import tempfile
import unittest
from datetime import datetime
from unittest.mock import patch

from revendik.config import AppConfig, PathManager, get_today_date_fr


class TestConfig(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.paths = PathManager(base_dir=self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_ensure_dirs_creates_required_directories(self) -> None:
        for key in ("images", "gabarits", "signatures", "sauvegardes", "exports_griefs", "exports_retraits"):
            path = self.paths.get_path(key)
            self.assertTrue(os.path.isdir(path), f"Directory {key} should exist")

    def test_app_config_load_save(self) -> None:
        cfg_file = os.path.join(self.temp_dir.name, "config", "config.json")
        cfg = AppConfig(
            etablissement_defaut="Hôpital Enfant-Jésus",
            signature_defaut="Jean_Tremblay",
        )
        cfg.save(cfg_file)

        loaded = AppConfig.load(cfg_file)
        self.assertEqual(loaded.etablissement_defaut, "Hôpital Enfant-Jésus")
        self.assertEqual(loaded.signature_defaut, "Jean_Tremblay")

    def test_get_today_date_fr(self) -> None:
        dt = datetime(2026, 10, 15)
        formatted = get_today_date_fr(dt)
        self.assertEqual(formatted, "15 octobre 2026")

    def test_verifier_mises_a_jour_default_true_and_roundtrip(self) -> None:
        cfg_file = os.path.join(self.temp_dir.name, "config", "config.json")
        cfg = AppConfig()
        self.assertTrue(cfg.verifier_mises_a_jour)

        cfg.verifier_mises_a_jour = False
        cfg.save(cfg_file)
        loaded = AppConfig.load(cfg_file)
        self.assertFalse(loaded.verifier_mises_a_jour)

        with open(cfg_file, "r", encoding="utf-8") as f:
            raw = f.read()
        self.assertIn("verifier_mises_a_jour", raw)

    def test_legacy_config_without_update_setting_enables_check(self) -> None:
        cfg_file = os.path.join(self.temp_dir.name, "config", "config.json")
        os.makedirs(os.path.dirname(cfg_file), exist_ok=True)
        with open(cfg_file, "w", encoding="utf-8") as f:
            f.write('{"etablissement_defaut": "Test", "signature_defaut": ""}')
        loaded = AppConfig.load(cfg_file)
        self.assertTrue(loaded.verifier_mises_a_jour)
        self.assertEqual(loaded.etablissement_defaut, "Test")

    def test_path_manager_falls_back_to_user_data_dir_when_base_not_writable(self) -> None:
        with tempfile.TemporaryDirectory() as fallback:
            with patch("revendik.config._is_dir_writable", return_value=False), patch(
                "revendik.config.get_user_data_dir", return_value=fallback
            ):
                paths = PathManager(base_dir=self.temp_dir.name)
            self.assertEqual(paths.data_dir, fallback)
            self.assertEqual(paths.config_file, os.path.join(fallback, "config", "config.json"))
            self.assertTrue(os.path.isdir(os.path.join(fallback, "exports", "griefs")))
            self.assertTrue(os.path.isdir(os.path.join(fallback, "config", "signatures")))


if __name__ == "__main__":
    unittest.main()
