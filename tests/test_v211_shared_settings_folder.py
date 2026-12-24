"""Deterministic offline tests for Plume v2.11 (one settings folder).

Source runs used to keep plume_config.json, API keys included, beside
plume.py. They now share %LOCALAPPDATA%\\Plume with the packaged app. Old files
are moved across once, and PLUME_CONFIG_DIR keeps test runs off the real ones.
"""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import plume  # noqa: E402

# unittest imports every test module before it runs any. In a full run this
# therefore keeps a test that forgets to isolate itself off the real settings.
STRAY = os.path.join(
    tempfile.gettempdir(), "plume-stray-settings-{}".format(os.getpid()))
os.environ["PLUME_CONFIG_DIR"] = STRAY


class SettingsFolderCase(unittest.TestCase):
    """A pretend source folder and a pretend %LOCALAPPDATA%, no override."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = os.path.join(tmp.name, "source")
        self.local = os.path.join(tmp.name, "local")
        self.shared = os.path.join(self.local, "Plume")
        self.other = os.path.join(tmp.name, "other")
        for folder in (self.source, self.local):
            os.mkdir(folder)
        for patcher in (
                mock.patch.dict(os.environ, {"LOCALAPPDATA": self.local,
                                             "PLUME_CONFIG_DIR": ""}),
                mock.patch.object(plume, "__file__",
                                  os.path.join(self.source, "plume.py"))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def packaged(self):
        return mock.patch.object(plume.sys, "frozen", True, create=True)

    def put(self, folder, name, value):
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
            json.dump(value, fh)

    def get(self, folder, name):
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)


class TestSettingsFolder(SettingsFolderCase):
    def test_source_and_packaged_runs_share_one_folder(self):
        self.assertEqual(plume.config_dir(), self.shared)
        with self.packaged():
            self.assertEqual(plume.config_dir(), self.shared)

    def test_override_moves_every_live_file(self):
        with mock.patch.dict(os.environ, {"PLUME_CONFIG_DIR": self.other}):
            self.assertEqual(
                {os.path.dirname(path) for path in (
                    plume.config_path(), plume.history_path(),
                    plume.watch_debug_log_path())},
                {self.other})
            with self.packaged():
                self.assertEqual(plume.config_dir(), self.other)

    def test_first_save_from_source_creates_the_folder(self):
        plume.save_config(dict(plume.DEFAULT_CONFIG, backend="ollama"))
        self.assertEqual(
            self.get(self.shared, "plume_config.json")["backend"], "ollama")
        self.assertEqual(os.listdir(self.source), [])


class TestMovingOldFiles(SettingsFolderCase):
    def test_old_settings_and_history_move_across(self):
        self.put(self.source, "plume_config.json", {"backend": "ollama"})
        self.put(self.source, "plume_history.json", [{"n": 1}])
        plume.adopt_old_source_files()
        self.assertEqual(
            self.get(self.shared, "plume_config.json"), {"backend": "ollama"})
        self.assertEqual(self.get(self.shared, "plume_history.json"), [{"n": 1}])
        self.assertEqual(os.listdir(self.source), [])  # no key left behind

    def test_existing_settings_always_win_and_the_old_file_is_kept(self):
        self.put(self.source, "plume_config.json", {"backend": "ollama"})
        self.put(self.shared, "plume_config.json", {"backend": "gemini"})
        plume.adopt_old_source_files()
        self.assertEqual(
            self.get(self.shared, "plume_config.json"), {"backend": "gemini"})
        self.assertEqual(
            self.get(self.source, "plume_config.json"), {"backend": "ollama"})

    def test_a_test_run_or_packaged_run_never_moves_them(self):
        self.put(self.source, "plume_config.json", {"backend": "ollama"})
        with mock.patch.dict(os.environ, {"PLUME_CONFIG_DIR": self.other}):
            plume.adopt_old_source_files()
        with self.packaged():
            plume.adopt_old_source_files()
        self.assertEqual(os.listdir(self.source), ["plume_config.json"])
        self.assertFalse(os.path.exists(self.shared))
        self.assertFalse(os.path.exists(self.other))

    def test_a_failed_move_keeps_the_old_file_and_does_not_stop_plume(self):
        self.put(self.source, "plume_config.json", {"backend": "ollama"})
        with mock.patch("shutil.move", side_effect=PermissionError):
            plume.adopt_old_source_files()
        self.assertEqual(
            self.get(self.source, "plume_config.json"), {"backend": "ollama"})


class TestStartupOrder(SettingsFolderCase):
    def start(self, acquired):
        calls = mock.Mock()
        calls.SingleInstance.return_value.acquire.return_value = acquired
        with mock.patch.object(plume, "GUI_AVAILABLE", True), \
                mock.patch.object(plume.sys, "argv", ["plume.py"]), \
                mock.patch.object(plume, "SingleInstance", calls.SingleInstance), \
                mock.patch.object(plume, "adopt_old_source_files", calls.adopt), \
                mock.patch.object(plume, "PlumeApp", calls.PlumeApp, create=True):
            self.assertEqual(plume.main(), 0)
        return [name for name, _, _ in calls.mock_calls
                if name in ("SingleInstance", "adopt", "PlumeApp")]

    def test_files_move_before_the_window_loads_settings(self):
        self.assertEqual(
            self.start(acquired=True), ["SingleInstance", "adopt", "PlumeApp"])

    def test_a_second_start_moves_nothing(self):
        self.assertEqual(self.start(acquired=False), ["SingleInstance"])


class TestSuiteIsolation(unittest.TestCase):
    def test_no_earlier_test_saved_settings_unprotected(self):
        self.assertEqual(plume.config_dir(), STRAY)
        self.assertFalse(
            os.path.exists(STRAY),
            "a test wrote to the settings folder without isolating itself")


class TestVersion(unittest.TestCase):
    def test_app_version_is_211(self):
        self.assertEqual(plume.APP_VERSION, "2.11")


if __name__ == "__main__":
    unittest.main()
