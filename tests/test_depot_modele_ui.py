"""UI tests for the grievance template selector (skipped when Tk is unavailable)."""

import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from revendik.config import AppConfig, PathManager
from revendik.drafts import DraftManager
from revendik.modeles_griefs import find_modele, load_modeles_griefs
from revendik.models import GrievanceDepot
from revendik.pdf import PDFGenerator
from revendik.renderer import TemplateRenderer
from revendik.signatures import SignatureManager

try:
    import tkinter as tk
    from tkinter import ttk
    from tkinter import font as tkfont
except ImportError:  # pragma: no cover
    tk = None
    ttk = None
    tkfont = None


@unittest.skipIf(tk is None, "Tkinter indisponible")
class TestDepotModeleUI(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.paths = PathManager(base_dir=self.temp_dir.name)
        self.paths.modeles_griefs_file = PathManager().modeles_griefs_file
        try:
            self.root = tk.Tk()
            self.root.withdraw()
        except tk.TclError as exc:
            self.root = None
            self.temp_dir.cleanup()
            self.skipTest(f"Affichage Tk indisponible: {exc}")

        from revendik.ui.tabs.depot_tab import DepotTab

        self.statuses = []
        self.tab = DepotTab(
            self.root,
            paths=self.paths,
            config=AppConfig(),
            renderer=TemplateRenderer(self.paths),
            pdf_gen=PDFGenerator(browser_path="nonexistent"),
            sig_manager=SignatureManager(self.paths),
            draft_manager=DraftManager(self.paths),
            set_status=self.statuses.append,
        )
        self.tab.pack(fill="both", expand=True)

    def tearDown(self) -> None:
        if getattr(self, "root", None) is not None:
            self.root.destroy()
        self.temp_dir.cleanup()

    def _select_model(self, categorie: str, modele: str) -> None:
        self.tab.combo_categorie.set(categorie)
        self.tab._on_categorie_selected()
        self.tab.combo_modele.set(modele)
        self.tab._on_modele_selected()

    def test_category_updates_model_list_and_model_prefills_fields(self) -> None:
        self.tab.combo_categorie.set("Mesure Administrative")
        self.tab._on_categorie_selected()
        self.assertEqual(
            list(self.tab.combo_modele["values"]),
            ["Absentéisme excessif", "Retrait de poste / fonction"],
        )

        self._select_model("Mesure Administrative", "Absentéisme excessif")
        modele = find_modele(
            load_modeles_griefs(paths=self.paths), "Mesure Administrative", "Absentéisme excessif"
        )
        assert modele is not None
        self.assertEqual(self.tab.txt_desc.get("1.0", "end-1c"), modele.description)
        self.assertEqual(self.tab.txt_recl.get("1.0", "end-1c"), modele.reclamation)
        self.assertEqual(self.tab.var_type.get(), "Individuel")

    def test_existing_text_requires_confirmation_before_overwrite(self) -> None:
        self.tab.txt_desc.insert("1.0", "Texte personnalisé")
        self.tab.combo_categorie.set("Postes")
        self.tab._on_categorie_selected()
        self.tab.combo_modele.set("Exigences non convenues processus de qualification")

        with patch("revendik.ui.tabs.depot_tab.messagebox.askyesno", return_value=False) as ask:
            self.tab._on_modele_selected()
        ask.assert_called_once()
        self.assertEqual(self.tab.txt_desc.get("1.0", "end-1c"), "Texte personnalisé")
        self.assertEqual(self.tab.combo_modele.get(), "")

        self.tab.combo_modele.set("Exigences non convenues processus de qualification")
        with patch("revendik.ui.tabs.depot_tab.messagebox.askyesno", return_value=True) as ask:
            self.tab._on_modele_selected()
        ask.assert_called_once()
        self.assertIn("convention collective", self.tab.txt_desc.get("1.0", "end-1c"))
        self.assertTrue(self.tab.txt_recl.get("1.0", "end-1c").strip())

    def test_clear_fields_resets_text_and_selectors(self) -> None:
        self._select_model("Reconnaissance", "Reconnaissance d’Expérience")
        with patch("revendik.ui.tabs.depot_tab.messagebox.askyesno", return_value=True):
            self.tab.clear_modele_fields()
        self.assertEqual(self.tab.txt_desc.get("1.0", "end-1c"), "")
        self.assertEqual(self.tab.txt_recl.get("1.0", "end-1c"), "")
        self.assertEqual(self.tab.combo_categorie.get(), "")
        self.assertEqual(self.tab.combo_modele.get(), "")
        self.assertEqual(list(self.tab.combo_modele["values"]), [])

    def test_populate_form_resets_model_selectors(self) -> None:
        self._select_model("Reconnaissance", "Reconnaissance d’Expérience")
        self.tab.populate_form(GrievanceDepot(description="Brouillon", reclamation="Demande"))
        self.assertEqual(self.tab.txt_desc.get("1.0", "end-1c"), "Brouillon")
        self.assertEqual(self.tab.txt_recl.get("1.0", "end-1c"), "Demande")
        self.assertEqual(self.tab.combo_categorie.get(), "")
        self.assertEqual(self.tab.combo_modele.get(), "")

    def test_text_areas_use_app_font_and_vertical_scrollbars(self) -> None:
        from revendik.ui.theme import Theme

        expected_family = Theme.FONT_TEXT_AREA[0]
        expected_size = Theme.FONT_TEXT_AREA[1]
        for widget, scrollbar in (
            (self.tab.txt_desc, self.tab.scroll_desc),
            (self.tab.txt_recl, self.tab.scroll_recl),
        ):
            font = tkfont.Font(font=widget.cget("font"))
            actual = font.actual()
            self.assertEqual(actual["family"], expected_family)
            self.assertEqual(int(actual["size"]), expected_size)
            self.assertNotEqual(actual["family"].lower(), "courier")
            self.assertIsInstance(scrollbar, ttk.Scrollbar)
            self.assertEqual(str(scrollbar.cget("orient")), "vertical")
            self.assertTrue(widget.cget("yscrollcommand"))

    def _drag_handle(self, key: str, delta_px: float) -> None:
        start = 100
        self.tab._on_handle_press(key, SimpleNamespace(y_root=start))
        self.tab._on_handle_drag(key, SimpleNamespace(y_root=start + delta_px))
        self.tab._on_handle_release(key, SimpleNamespace(y_root=start + delta_px))

    def test_each_text_area_has_independent_resize_handle(self) -> None:
        for grip in (self.tab.grip_desc, self.tab.grip_recl):
            self.assertEqual(str(grip.cget("cursor")), "sb_v_double_arrow")
            self.assertEqual(grip.winfo_manager(), "pack")

        self.assertEqual(int(self.tab.txt_desc.cget("height")), 7)
        self.assertEqual(int(self.tab.txt_recl.cget("height")), 5)

        desc_linespace = self.tab._resize_states["desc"]["linespace"]
        self._drag_handle("desc", 3 * desc_linespace)
        self.assertEqual(int(self.tab.txt_desc.cget("height")), 10)
        self.assertEqual(int(self.tab.txt_recl.cget("height")), 5)

        recl_linespace = self.tab._resize_states["recl"]["linespace"]
        self._drag_handle("recl", 2 * recl_linespace)
        self.assertEqual(int(self.tab.txt_desc.cget("height")), 10)
        self.assertEqual(int(self.tab.txt_recl.cget("height")), 7)

        self._drag_handle("desc", -10000)
        self.assertEqual(int(self.tab.txt_desc.cget("height")), 4)
        self.assertEqual(int(self.tab.txt_recl.cget("height")), 7)

        self._drag_handle("recl", 10000)
        self.assertEqual(int(self.tab.txt_desc.cget("height")), 4)
        self.assertEqual(int(self.tab.txt_recl.cget("height")), 40)

    def test_scrollable_content_stretches_when_window_grows(self) -> None:
        self.root.deiconify()
        self.root.geometry("740x820")
        self.root.update_idletasks()
        self.root.update()
        canvas_height = self.tab.scroll_frame.canvas.winfo_height()
        content_height = self.tab.scroll_frame.scrollable_content.winfo_height()
        self.assertGreater(canvas_height, 0)
        self.assertGreaterEqual(content_height, canvas_height)


@unittest.skipIf(tk is None, "Tkinter indisponible")
class TestAppAbout(unittest.TestCase):
    def test_about_dialog_shows_package_version(self) -> None:
        from revendik import __version__
        from revendik.ui.app import RevendikApp

        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Affichage Tk indisponible: {exc}")
        try:
            with patch("revendik.ui.app.messagebox.showinfo") as showinfo:
                app = RevendikApp(root)
                app.show_about()
            showinfo.assert_called_once()
            message = showinfo.call_args.args[1]
            self.assertIn(f"Revendik-SPTSSS v{__version__}", message)
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
