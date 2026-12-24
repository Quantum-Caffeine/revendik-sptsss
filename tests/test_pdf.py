"""Unit tests for PDF generator and browser detection."""

import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from revendik.pdf import find_browser, detect_browser_info, PDFGenerator


class TestPDF(unittest.TestCase):
    def test_browser_detection(self) -> None:
        browser = find_browser()
        found, info = detect_browser_info()
        self.assertEqual(bool(browser), found)
        if found:
            self.assertIn("(", info)

    def test_pdf_generator_instance(self) -> None:
        gen = PDFGenerator()
        if gen.browser_path:
            self.assertTrue(bool(gen.ensure_browser()))

    def _run_convert_with_mock_browser(self, write_pdf: bool) -> bool:
        """Run convert_html_to_pdf with a mocked browser; return True if the PDF file remains."""
        html_file = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False)
        html_file.write("<html><body>test</body></html>")
        html_file.close()
        out_dir = tempfile.mkdtemp(prefix="revendik_test_")
        out_pdf = os.path.join(out_dir, "sous-dossier", "sortie.pdf")

        def fake_run(command, *args, **kwargs):
            if write_pdf:
                os.makedirs(os.path.dirname(command[-2].split("=", 1)[1]), exist_ok=True)
                with open(command[-2].split("=", 1)[1], "wb") as f:
                    f.write(b"%PDF-1.4 fake")
            return subprocess.CompletedProcess(command, 0)

        produced = False
        try:
            with mock.patch.object(PDFGenerator, "ensure_browser", return_value="browser"), \
                 mock.patch("subprocess.run", side_effect=fake_run):
                PDFGenerator().convert_html_to_pdf(html_file.name, out_pdf)
            produced = os.path.isfile(out_pdf)
        finally:
            os.remove(html_file.name)
            shutil.rmtree(out_dir, ignore_errors=True)
        return produced

    def test_convert_raises_when_browser_produces_no_file(self) -> None:
        with self.assertRaises(RuntimeError):
            self._run_convert_with_mock_browser(write_pdf=False)

    def test_convert_succeeds_when_pdf_is_written(self) -> None:
        self.assertTrue(self._run_convert_with_mock_browser(write_pdf=True))


if __name__ == "__main__":
    unittest.main()
