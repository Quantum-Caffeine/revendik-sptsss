"""Unit tests for grievance models and validation."""

import unittest
from revendik.models import GrievanceDepot, GrievanceRetrait, GrievanceRetraitItem, SignatureConfig


class TestModels(unittest.TestCase):
    def test_depot_validation_fails_when_empty(self) -> None:
        depot = GrievanceDepot()
        errors = depot.validate()
        self.assertTrue(len(errors) >= 2)
        self.assertTrue(any("numéro de grief" in e.lower() for e in errors))
        self.assertTrue(any("nom" in e.lower() for e in errors))

    def test_depot_validation_passes_when_valid(self) -> None:
        depot = GrievanceDepot(no_grief="2026-042", nom="Marie Curie")
        self.assertEqual(depot.validate(), [])
        self.assertEqual(depot.sanitize_filename(), "Grief_2026-042.pdf")

    def test_depot_syndical_validation_omits_nom(self) -> None:
        depot = GrievanceDepot(no_grief="2026-042", type_grief="Syndical")
        self.assertEqual(depot.validate(), [])

        depot_sans_grief = GrievanceDepot(type_grief="Syndical")
        self.assertTrue(any("numéro de grief" in e.lower() for e in depot_sans_grief.validate()))

    def test_depot_serialization_roundtrip(self) -> None:
        depot = GrievanceDepot(
            no_grief="2026-001",
            nom="Alice Dupont",
            no_employe="E12345",
            titre="Ergothérapeute",
            installation="CLSC Ste-Foy",
            service="Santé Courante",
            etablissement="Santé-Québec",
            date="14 octobre 2026",
            type_grief="Syndical",
            signature_nom="Alice",
            description="Ligne 1\nLigne 2",
            reclamation="Paiement rétroactif",
        )
        data = depot.to_dict()
        loaded = GrievanceDepot.from_dict(data)
        self.assertEqual(loaded.no_grief, "2026-001")
        self.assertEqual(loaded.type_grief, "Syndical")
        self.assertEqual(loaded.description, "Ligne 1\nLigne 2")

    def test_depot_sans_date_serialization_and_legacy_default(self) -> None:
        depot = GrievanceDepot(
            no_grief="2026-SD",
            nom="Sans Date",
            sans_date=True,
        )
        self.assertTrue(depot.to_dict()["sans_date"])
        self.assertTrue(GrievanceDepot.from_dict(depot.to_dict()).sans_date)

        legacy = GrievanceDepot.from_dict({"no_grief": "2026-OLD", "date": "14 octobre 2026"})
        self.assertFalse(legacy.sans_date)
        self.assertEqual(legacy.date, "14 octobre 2026")

    def test_motifs_retrait_contains_partial_employer_motif(self) -> None:
        from revendik.models import MOTIFS_RETRAIT

        self.assertIn("L'Employeur a fait droit partiellement", MOTIFS_RETRAIT)

    def test_retrait_validation(self) -> None:
        retrait = GrievanceRetrait(griefs=[])
        errors = retrait.validate()
        self.assertTrue(len(errors) > 0)

        retrait_valid = GrievanceRetrait(
            griefs=[GrievanceRetraitItem(num="2026/001", nom="Jean", mat="111")]
        )
        self.assertEqual(retrait_valid.validate(), [])
        self.assertEqual(retrait_valid.sanitize_filename(), "Retrait 2026-001.pdf")

    def test_retrait_syndical_validation_omits_nom(self) -> None:
        retrait = GrievanceRetrait(
            griefs=[GrievanceRetraitItem(num="2026/001", type="Syndical")],
        )
        self.assertEqual(retrait.validate(), [])

        individuel_sans_nom = GrievanceRetrait(
            griefs=[GrievanceRetraitItem(num="2026/001")],
        )
        self.assertTrue(any("nom" in e.lower() for e in individuel_sans_nom.validate()))

        mixte = GrievanceRetrait(
            griefs=[
                GrievanceRetraitItem(num="2026/001", nom="Jean", type="Individuel"),
                GrievanceRetraitItem(num="2026/002", type="Syndical"),
            ],
        )
        self.assertEqual(mixte.validate(), [])

    def test_retrait_type_serialization_roundtrip(self) -> None:
        retrait = GrievanceRetrait(
            griefs=[GrievanceRetraitItem(num="2026-1", type="Syndical")],
        )
        loaded = GrievanceRetrait.from_dict(retrait.to_dict())
        self.assertEqual(loaded.griefs[0].type, "Syndical")
        self.assertEqual(GrievanceRetrait.from_dict({}).griefs[0].type, "Individuel")

    def test_retrait_legacy_draft_type_falls_back_to_items(self) -> None:
        legacy = {"griefs": [{"num": "2026-1"}], "type": "Syndical"}
        loaded = GrievanceRetrait.from_dict(legacy)
        self.assertEqual(loaded.griefs[0].type, "Syndical")

    def test_many_retraits_use_a_bounded_filename(self) -> None:
        retrait = GrievanceRetrait(
            griefs=[
                GrievanceRetraitItem(num=f"2026-GRIEF-{i:04d}", nom=f"Employé {i}")
                for i in range(14)
            ],
            date_retrait="14 octobre 2026",
        )

        filename = retrait.sanitize_filename()

        self.assertLessEqual(len(filename), 120)
        self.assertTrue(filename.startswith("Retrait de griefs multiples - 14 octobre 2026_"))
        self.assertNotIn("2026-GRIEF", filename)
        self.assertEqual(len(filename.removesuffix(".pdf").rsplit("_", 1)[-1]), 8)
        self.assertTrue(filename.endswith(".pdf"))

    def test_multiple_retrait_filename_is_bounded_for_long_dates(self) -> None:
        retrait = GrievanceRetrait(
            griefs=[
                GrievanceRetraitItem(num="2026-001"),
                GrievanceRetraitItem(num="2026-002"),
            ],
            date_retrait="x" * 200,
        )

        self.assertLessEqual(len(retrait.sanitize_filename()), 120)

    def test_retrait_serialization_roundtrip(self) -> None:
        retrait = GrievanceRetrait(
            griefs=[
                GrievanceRetraitItem(num="2026-1", nom="User 1", mat="101"),
                GrievanceRetraitItem(num="2026-2", nom="User 2", mat="102"),
            ],
            motif="Règlement par entente entre les parties.",
            signature_nom="Sig1",
        )
        data = retrait.to_dict()
        loaded = GrievanceRetrait.from_dict(data)
        self.assertEqual(len(loaded.griefs), 2)
        self.assertEqual(loaded.griefs[1].nom, "User 2")
        self.assertEqual(loaded.motif, "Règlement par entente entre les parties.")


if __name__ == "__main__":
    unittest.main()
