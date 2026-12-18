"""UI tests for the grievance template selector (skipped when Tk is unavailable)."""

import tempfile
import unittest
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
except ImportError:  # pragma: no cover
    tk = None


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


if __name__ == "__main__":
    unittest.main()
