"""Deterministic offline tests for Plume v2.10 (launcher and notes_041 fixes).

Covers the defects reproduced from notes_041:
- the source sign-in entry used console python.exe, so a terminal window
  stayed open for as long as Plume sat in the tray,
- Plume.bat kept a console open, paused on errors and dropped its arguments,
- Tesseract path resolution, timeout reporting and embedded NUL handling.

Plume.bat runs for real in cmd.exe, but from a temporary copy whose `start` is
replaced by `echo`, so these tests never launch anything.
"""

import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import plume  # noqa: E402
import plume_ocr  # noqa: E402
from tools import ocr_poc  # noqa: E402

CUSTOM = r"C:\Tools\Tesseract OCR\tesseract.exe"
ON_PATH = r"D:\Apps\Tesseract\tesseract.exe"
DEFAULT = plume_ocr.DEFAULT_TESSERACT_PATH
NUL_PATH = "C:\\bad\x00path"


def touch(folder, *names):
    for name in names:
        with open(os.path.join(folder, name), "w", encoding="ascii"):
            pass


class TestSignInCommand(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name
        self.script = os.path.abspath(plume.__file__)

    def path(self, name):
        return os.path.join(self.folder, name)

    def registered(self, executable):
        """The value Settings would write to the Run key, via a fake winreg."""
        fake = mock.MagicMock()
        with mock.patch.object(plume, "WINREG_AVAILABLE", True), \
                mock.patch.object(plume, "TRAY_AVAILABLE", True), \
                mock.patch.object(plume, "_winreg", fake), \
                mock.patch.object(plume.sys, "executable", self.path(executable)):
            plume.set_launch_at_sign_in(True)
        return fake.SetValueEx.call_args[0][4]

    def test_source_entry_uses_the_windowless_interpreter(self):
        touch(self.folder, "python.exe", "pythonw.exe")
        self.assertEqual(
            self.registered("python.exe"),
            '"{}" "{}" --start-minimised'.format(
                self.path("pythonw.exe"), self.script))

    def test_source_entry_keeps_the_interpreter_without_a_windowless_one(self):
        touch(self.folder, "python.exe")
        self.assertEqual(
            self.registered("python.exe"),
            '"{}" "{}" --start-minimised'.format(
                self.path("python.exe"), self.script))

    def test_packaged_entry_is_unchanged(self):
        touch(self.folder, "Plume.exe", "pythonw.exe")
        with mock.patch.object(plume.sys, "frozen", True, create=True):
            self.assertEqual(
                self.registered("Plume.exe"),
                '"{}" --start-minimised'.format(self.path("Plume.exe")))

    def test_send_to_command_is_windowless_too(self):
        touch(self.folder, "python.exe", "pythonw.exe")
        target = self.path("Plume.cmd")
        with mock.patch.object(plume, "send_to_cmd_path", return_value=target), \
                mock.patch.object(plume.sys, "executable", self.path("python.exe")):
            plume.set_send_to_shortcut(True)
        with open(target, encoding="ascii") as fh:
            self.assertIn(
                'start "" "{}" "{}" --import "%~1"'.format(
                    self.path("pythonw.exe"), self.script), fh.read())


class TestMissingRequirementMessage(unittest.TestCase):
    """Without a console (pythonw), sys.stderr is None."""

    def start(self, stderr, *flags):
        api = mock.MagicMock()
        with mock.patch.object(plume, "GUI_AVAILABLE", False), \
                mock.patch.object(plume, "ctypes", api), \
                mock.patch.object(plume.sys, "platform", "win32"), \
                mock.patch.object(plume.sys, "argv", ["plume.py", *flags]), \
                mock.patch.object(plume.sys, "stderr", stderr):
            code = plume.main()
        self.assertEqual(code, 1)
        return api.windll.user32.MessageBoxW

    def test_windowless_start_shows_a_message_box(self):
        box = self.start(None)
        box.assert_called_once()
        self.assertIn("pip install customtkinter", box.call_args[0][1])

    def test_sign_in_start_never_waits_for_a_click(self):
        self.start(None, "--start-minimised").assert_not_called()

    def test_console_start_still_writes_to_stderr(self):
        stderr = io.StringIO()
        self.start(stderr).assert_not_called()
        self.assertIn("pip install customtkinter", stderr.getvalue())


@unittest.skipUnless(sys.platform == "win32", "Plume.bat needs cmd.exe")
class TestPlumeBat(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # A space and brackets: both can break a carelessly quoted batch file.
        self.folder = os.path.join(tmp.name, "Plume (copy)")
        self.caller = os.path.join(tmp.name, "caller")
        self.bin = os.path.join(tmp.name, "bin")
        for folder in (self.folder, self.caller, self.bin):
            os.mkdir(folder)
        touch(self.folder, "plume.py")
        with open(os.path.join(ROOT, "Plume.bat"), encoding="ascii") as fh:
            self.text = fh.read()

    def run_bat(self, arguments="", interpreters=("pyw.exe", "pythonw.exe")):
        """(exit code, output) of the launcher with only *interpreters* on PATH."""
        touch(self.bin, *interpreters)
        bat = os.path.join(self.folder, "Plume.bat")
        with open(bat, "w", encoding="ascii", newline="") as fh:
            fh.write(self.text.replace(
                'start "" ', "echo CWD=%CD%&echo LAUNCH "))
        system32 = os.path.join(os.environ["SystemRoot"], "System32")
        proc = subprocess.run(
            '"{}" /d /s /c ""{}" {}"'.format(
                os.path.join(system32, "cmd.exe"), bat, arguments),
            cwd=self.caller, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=30, creationflags=0x08000000,
            env={"SystemRoot": os.environ["SystemRoot"],
                 "PATH": self.bin + os.pathsep + system32,
                 "PATHEXT": ".COM;.EXE;.BAT;.CMD"})
        return proc.returncode, proc.stdout.decode("oem", "replace")

    def launched(self, *args, **kwargs):
        """(interpreter, forwarded arguments, folder it starts in)."""
        code, out = self.run_bat(*args, **kwargs)
        match = re.search(
            r'CWD=(.*?)\s*\nLAUNCH (.+?) "([^"]+)" ?(.*?)\s*$', out)
        self.assertIsNotNone(match, out)
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.samefile(
            match.group(3), os.path.join(self.folder, "plume.py")))
        return match.group(2), match.group(4), match.group(1)

    def test_starts_detached_with_the_windowless_launcher(self):
        self.assertEqual(self.launched()[:2], ("pyw -3", ""))

    def test_falls_back_to_pythonw(self):
        self.assertEqual(
            self.launched(interpreters=("pythonw.exe",))[0], "pythonw")

    def test_forwards_every_argument(self):
        for arguments in ('--import "my notes (1).docx" --allow-multiple',
                          r"--import C:\docs\notes(1).docx"):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.launched(arguments)[1], arguments)

    def test_relative_paths_still_mean_the_callers_folder(self):
        folder = self.launched('--import "notes.docx"')[2]
        self.assertTrue(os.path.samefile(folder, self.caller), folder)

    def test_missing_python_exits_at_once(self):
        code, out = self.run_bat(interpreters=())
        self.assertEqual(code, 1, out)
        self.assertIn("Python", out)
        self.assertNotIn("LAUNCH", out)
        self.assertNotIn("Press any key", out)

    def test_a_program_in_the_callers_folder_is_never_run(self):
        # cmd looks in the current folder first, and that may be Downloads.
        # `call` finds programs as `start` does, but opens no window.
        self.text = self.text.replace('start "" ', "call ")
        with open(os.path.join(self.caller, "pyw.bat"), "w",
                  encoding="ascii") as fh:
            fh.write("@echo DECOY\n")
        code, out = self.run_bat(interpreters=())
        self.assertEqual(code, 1, out)
        self.assertNotIn("DECOY", out)
        with open(os.path.join(self.bin, "pyw.bat"), "w",
                  encoding="ascii") as fh:
            fh.write("@echo REAL\n")
        self.assertIn("REAL", self.run_bat(interpreters=())[1])

    def test_unreachable_folder_stops_before_launching(self):
        self.assertIn('pushd "%~dp0" ||', self.text)
        self.text = self.text.replace('pushd "%~dp0"', 'pushd "%~dp0missing"')
        code, out = self.run_bat()
        self.assertEqual(code, 1, out)
        self.assertNotIn("LAUNCH", out)


class TestTesseractResolution(unittest.TestCase):
    def resolve(self, value, on_path=None, **kwargs):
        with mock.patch("shutil.which", return_value=on_path):
            return plume_ocr.resolve_tesseract_path(value, **kwargs)

    def test_explorer_quotes_are_removed(self):
        for value in ('"{}"', ' "{}" ', '" {} "'):
            with self.subTest(value=value):
                self.assertEqual(self.resolve(value.format(CUSTOM)), CUSTOM)

    def test_blank_or_bare_command_uses_path_first(self):
        for value in (None, "", '""', "tesseract", "Tesseract.EXE", '"tesseract"'):
            with self.subTest(value=value):
                self.assertEqual(
                    self.resolve(value, on_path=ON_PATH), ON_PATH)

    def test_blank_or_bare_command_falls_back_to_the_standard_install(self):
        for value in ("", "tesseract", "tesseract.exe"):
            with self.subTest(value=value):
                self.assertEqual(self.resolve(value), DEFAULT)

    def test_a_program_in_the_current_folder_is_never_picked_up(self):
        self.assertEqual(self.resolve("", on_path=r".\tesseract.EXE"), DEFAULT)

    def test_blank_setting_in_the_app_reaches_path(self):
        # plume.py stores the standard path for a blank Settings box.
        stored = plume.coerce_tesseract_path("")
        for installed, expected in ((False, ON_PATH), (True, DEFAULT)):
            with self.subTest(installed=installed):
                self.assertEqual(
                    self.resolve(stored, on_path=ON_PATH,
                                 isfile=lambda path: installed), expected)

    def test_a_chosen_path_is_never_swapped_for_path(self):
        self.assertEqual(self.resolve(CUSTOM, on_path=ON_PATH), CUSTOM)


class TestTesseractChecks(unittest.TestCase):
    @staticmethod
    def runner(result):
        return mock.Mock(side_effect=[result])

    def languages(self):
        return self.runner(subprocess.CompletedProcess(
            [], 0, b"List of available languages (1):\nfra\n", b""))

    def check(self, path, runner=None, isfile=lambda path: True):
        return plume_ocr.check_tesseract(path, runner=runner, isfile=isfile)

    def test_quoted_path_passes_and_runs_unquoted(self):
        runner = self.languages()
        self.assertEqual(self.check('"{}"'.format(CUSTOM), runner), "")
        self.assertEqual(runner.call_args[0][0], [CUSTOM, "--list-langs"])

    def test_path_install_is_the_one_checked(self):
        runner = self.languages()
        with mock.patch("shutil.which", return_value=ON_PATH):
            self.assertEqual(self.check("tesseract", runner), "")
        self.assertEqual(runner.call_args[0][0][0], ON_PATH)

    def test_timeout_is_not_reported_as_a_failed_start(self):
        slow = self.check(CUSTOM, self.runner(
            subprocess.TimeoutExpired("tesseract", plume_ocr.CHECK_TIMEOUT)))
        failed = self.check(CUSTOM, self.runner(OSError(13, "denied")))
        self.assertIn("10 s", slow)
        self.assertNotIn("could not be started", slow)
        self.assertEqual(
            failed, plume_ocr.TESSERACT_START_FAILED_MESSAGE.format(path=CUSTOM))

    def test_embedded_nul_is_a_missing_path_with_a_clean_message(self):
        def isfile(path):
            raise ValueError("embedded null character")

        self.assertEqual(
            self.check(NUL_PATH, isfile=isfile),
            plume_ocr.TESSERACT_MISSING_MESSAGE.format(path="C:\\badpath"))

    def test_wrapper_reports_an_embedded_nul_as_a_failed_start(self):
        # The real subprocess.run: it refuses the argument, so nothing starts.
        with self.assertRaises(ocr_poc.OcrFailed):
            ocr_poc.Tesseract(NUL_PATH, timeout=5).list_languages()


class TestReadImagePaths(unittest.TestCase):
    """The image steps are stubbed, so these also run without Pillow."""

    def read(self, path, runner=None):
        with mock.patch.object(plume_ocr, "preprocess"), \
                mock.patch.object(ocr_poc, "png_bytes", return_value=b"png"):
            return plume_ocr.read_image(None, path, runner=runner)

    def test_quoted_path_runs_unquoted(self):
        runner = mock.Mock(
            return_value=subprocess.CompletedProcess([], 0, b"", b""))
        self.read('"{}"'.format(CUSTOM), runner)
        self.assertEqual(runner.call_args[0][0][0], CUSTOM)

    def test_embedded_nul_is_a_capture_error(self):
        with self.assertRaises(plume_ocr.CaptureError) as caught:
            self.read(NUL_PATH)
        self.assertEqual(str(caught.exception), plume_ocr.OCR_FAILED_MESSAGE)


class TestVersionAndFreeze(unittest.TestCase):
    def test_app_version_is_210(self):
        self.assertEqual(plume.APP_VERSION, "2.10")

    def test_all_12_watch_gate_constants_remain_frozen(self):
        expected = {
            "WATCH_GATE_ADVERT_KEYWORDS": 3,
            "WATCH_GATE_ERRATIC_CASE_FLIPS": 2,
            "WATCH_GATE_MAX_LINK_SHARE": 0.6,
            "WATCH_GATE_MAX_LOW_CONF_SHARE": 0.5,
            "WATCH_GATE_MAX_NOISY_SHARE": 0.3,
            "WATCH_GATE_MAX_SYMBOL_RATIO": 0.4,
            "WATCH_GATE_MIN_LETTERS": 3,
            "WATCH_GATE_MIN_LONG_WORD": 3,
            "WATCH_GATE_MIN_REAL_RATIO": 0.4,
            "WATCH_GATE_MIN_WORD_CONF": 40,
            "WATCH_GATE_REAL_RATIO_MIN_WORDS": 3,
            "WATCH_GATE_SINGLE_SIGNAL_FRENCH_RATIO": 0.5,
        }
        actual = {name: getattr(plume, name) for name in dir(plume)
                  if name.startswith("WATCH_GATE_")}
        self.assertEqual(len(expected), 12)
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
