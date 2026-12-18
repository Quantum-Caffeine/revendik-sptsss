"""Unit tests for predefined grievance templates (modèles de grief)."""

import json
import os
import tempfile
import unittest

from revendik.config import PathManager
from revendik.drafts import DraftManager
from revendik.modeles_griefs import (
    MODELES_GRIEFS_VERSION,
    find_modele,
    load_modeles_griefs,
    parse_modeles_griefs,
)
from revendik.models import GrievanceDepot

EXPECTED_CATEGORIES = [
    (
        "Mesures Disciplinaires",
        [
            "Avis Écrit et suspension",
            "Congédiement",
            "Refus de retrait d’avis écrit pour harcèlement",
        ],
    ),
    ("Mesure Administrative", ["Absentéisme excessif", "Retrait de poste / fonction"]),
    ("Postes", ["Exigences non convenues processus de qualification"]),
    ("Allocation de déplacement", ["KM Garantis"]),
    ("Reconnaissance", ["Reconnaissance d’Expérience"]),
]


class TestModelesGriefs(unittest.TestCase):
    def setUp(self) -> None:
        self.paths = PathManager()
        self.categories = load_modeles_griefs(paths=self.paths)

    def test_json_file_is_bundled_under_data(self) -> None:
        self.assertTrue(os.path.exists(self.paths.modeles_griefs_file))
        self.assertEqual(
            os.path.normcase(self.paths.modeles_griefs_file),
            os.path.normcase(os.path.join(self.paths.base_dir, "data", "modeles_griefs.json")),
        )

    def test_categories_and_models_structure(self) -> None:
        self.assertEqual(
            [(c.nom, [m.nom for m in c.modeles]) for c in self.categories],
            EXPECTED_CATEGORIES,
        )
        self.assertEqual(sum(len(c.modeles) for c in self.categories), 8)

    def test_every_model_has_description_and_reclamation(self) -> None:
        for categorie in self.categories:
            for modele in categorie.modeles:
                with self.subTest(modele=modele.nom):
                    self.assertTrue(modele.description.strip())
                    self.assertTrue(modele.reclamation.strip())
                    self.assertFalse(modele.description.startswith("Description du grief"))
                    self.assertFalse(modele.reclamation.startswith("Réclamation"))
                    self.assertIn("arbitre", modele.reclamation)

    def test_model_content_is_faithful_to_document(self) -> None:
        avis = find_modele(self.categories, "Mesures Disciplinaires", "Avis Écrit et suspension")
        assert avis is not None
        self.assertIn("xxxxxx", avis.description)
        self.assertIn("Nom de l’objet de la lettre", avis.description)
        self.assertIn("7 novembre 2023", avis.reclamation)

        refus = find_modele(
            self.categories, "Mesures Disciplinaires", "Refus de retrait d’avis écrit pour harcèlement"
        )
        assert refus is not None
        self.assertIn("DATE", refus.description)
        self.assertIn("XXXXXXXXXXXX", refus.description)

        exigeances = find_modele(
            self.categories, "Postes", "Exigences non convenues processus de qualification"
        )
        assert exigeances is not None
        self.assertIn("(titre d’emploi) no (123456)", exigeances.description)

        km = find_modele(self.categories, "Allocation de déplacement", "KM Garantis")
        assert km is not None
        self.assertIn("kilométrage garanti", km.description)
        self.assertIn("article 25", km.reclamation)

        reco = find_modele(self.categories, "Reconnaissance", "Reconnaissance d’Expérience")
        assert reco is not None
        self.assertIn("***", reco.description)
        self.assertIn("****", reco.reclamation)

        absenteisme = find_modele(self.categories, "Mesure Administrative", "Absentéisme excessif")
        assert absenteisme is not None
        self.assertIn("JOUR MOIS ANNÉE", absenteisme.description)
        self.assertIn("Attentes relatives au respect de votre contrat de travail", absenteisme.description)
        self.assertIn("dossier d’employée", absenteisme.description)
        self.assertIn("Charte des droits et libertés", absenteisme.description)
        self.assertIn("JOUR MOIS ANNÉE", absenteisme.reclamation)
        self.assertTrue(absenteisme.reclamation.endswith("Je réclame que l’arbitre rende toute autre ordonnance jugée utile."))

    def test_final_reclamation_sentence_is_separate_paragraph(self) -> None:
        for categorie in self.categories:
            for modele in categorie.modeles:
                with self.subTest(modele=modele.nom):
                    paragraphs = modele.reclamation.split("\n\n")
                    self.assertEqual(len(paragraphs), 2)
                    final = paragraphs[-1]
                    self.assertRegex(final, r"^(Le Syndicat r[ée]clame|Je r[ée]clame) que l’arbitre ")
                    self.assertTrue(final.endswith("utile."))
                    self.assertTrue(paragraphs[0].endswith("autres droits dévolus."))

    def test_renderer_converts_paragraph_break_to_br_pair(self) -> None:
        from revendik.config import PathManager
        from revendik.models import GrievanceDepot
        from revendik.renderer import TemplateRenderer

        modele = find_modele(self.categories, "Reconnaissance", "Reconnaissance d’Expérience")
        assert modele is not None
        depot = GrievanceDepot(no_grief="2026-P", nom="Test", reclamation=modele.reclamation)
        html = TemplateRenderer(PathManager()).render_depot(depot)
        self.assertIn("autres droits dévolus.<br><br>Je réclame que l’arbitre", html)

    def test_load_returns_empty_list_on_missing_or_invalid_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(load_modeles_griefs(path=os.path.join(tmp, "absent.json")), [])

            invalid = os.path.join(tmp, "invalid.json")
            with open(invalid, "w", encoding="utf-8") as f:
                f.write("{not json")
            self.assertEqual(load_modeles_griefs(path=invalid), [])

            wrong_version = os.path.join(tmp, "wrong_version.json")
            with open(wrong_version, "w", encoding="utf-8") as f:
                json.dump({"version": 999, "categories": []}, f)
            self.assertEqual(load_modeles_griefs(path=wrong_version), [])

    def test_parse_skips_malformed_entries(self) -> None:
        data = {
            "version": MODELES_GRIEFS_VERSION,
            "categories": [
                {"nom": "", "modeles": [{"nom": "X"}]},
                {"nom": "Vide", "modeles": []},
                {"nom": "Valide", "modeles": [{"nom": "M1", "description": "D", "reclamation": "R"}]},
                "invalide",
            ],
        }
        categories = parse_modeles_griefs(data)
        self.assertEqual(len(categories), 1)
        self.assertEqual(categories[0].nom, "Valide")
        self.assertEqual(categories[0].modeles[0].nom, "M1")

    def test_find_modele(self) -> None:
        modele = find_modele(self.categories, "Postes", "Exigences non convenues processus de qualification")
        self.assertIsNotNone(modele)
        self.assertIsNone(find_modele(self.categories, "Postes", "Inexistant"))
        self.assertIsNone(find_modele(self.categories, "Catégorie inconnue", "KM Garantis"))

    def test_existing_draft_without_model_fields_still_loads(self) -> None:
        legacy_draft = {
            "no_grief": "2026-LEGACY",
            "nom": "Ancien Brouillon",
            "date": "14 octobre 2026",
            "type": "Individuel",
            "description": "Texte existant",
            "reclamation": "Demande existante",
        }
        with tempfile.TemporaryDirectory() as tmp:
            paths = PathManager(base_dir=tmp)
            draft_path = os.path.join(tmp, "depot_legacy.json")
            with open(draft_path, "w", encoding="utf-8") as f:
                json.dump(legacy_draft, f, ensure_ascii=False)

            depot = DraftManager(paths).load_depot_draft(draft_path)
            self.assertEqual(depot.no_grief, "2026-LEGACY")
            self.assertEqual(depot.description, "Texte existant")
            self.assertEqual(depot.reclamation, "Demande existante")
            self.assertEqual(depot.validate(), [])

            # Les nouveaux champs de modèle ne sont pas requis dans les brouillons.
            self.assertNotIn("modele", depot.to_dict())

    def test_draft_roundtrip_with_model_content(self) -> None:
        modele = find_modele(self.categories, "Reconnaissance", "Reconnaissance d’Expérience")
        assert modele is not None
        depot = GrievanceDepot(
            no_grief="2026-MODELE",
            nom="Marie Tremblay",
            description=modele.description,
            reclamation=modele.reclamation,
        )
        with tempfile.TemporaryDirectory() as tmp:
            paths = PathManager(base_dir=tmp)
            manager = DraftManager(paths)
            draft_path = os.path.join(tmp, "depot_modele.json")
            manager.save_depot_draft(depot, draft_path)
            loaded = manager.load_depot_draft(draft_path)
        self.assertEqual(loaded.description, modele.description)
        self.assertEqual(loaded.reclamation, modele.reclamation)
        self.assertEqual(loaded.validate(), [])


if __name__ == "__main__":
    unittest.main()
