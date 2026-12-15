"""Unit tests for HTML template rendering."""

import os
import unittest
from revendik.config import PathManager
from revendik.models import GrievanceDepot, GrievanceRetrait, GrievanceRetraitItem, SignatureConfig
from revendik.renderer import TemplateRenderer


class TestRenderer(unittest.TestCase):
    def setUp(self) -> None:
        self.paths = PathManager()
        self.renderer = TemplateRenderer(self.paths)

    def test_render_depot_html(self) -> None:
        depot = GrievanceDepot(
            no_grief="G-2026-999",
            nom="Martin Vachon",
            no_employe="998877",
            titre="Physiothérapeute",
            installation="Hôpital St-Sacrement",
            service="Réadaptation",
            etablissement="Santé-Québec Capitale-Nationale",
            date="14 octobre 2026",
            type_grief="Individuel",
            description="Détail du grief\nDeuxième paragraphe.",
            reclamation="Compensation financière.",
        )
        sig = SignatureConfig(nom="Martin", image="martin.png", css_left=10, css_bottom=5, css_width=180)
        html = self.renderer.render_depot(depot, signature=sig)

        self.assertIn("G-2026-999", html)
        self.assertIn("Martin Vachon", html)
        self.assertIn("Détail du grief<br>Deuxième paragraphe.", html)
        self.assertIn("checked", html)

    def test_render_depot_sans_date_omits_date(self) -> None:
        depot = GrievanceDepot(
            no_grief="G-2026-SANSDATE",
            nom="Julie Lemieux",
            date="14 octobre 2026",
            sans_date=True,
        )
        html = self.renderer.render_depot(depot)
        self.assertIn("G-2026-SANSDATE", html)
        self.assertNotIn("14 octobre 2026", html)

    def test_render_depot_without_sans_date_keeps_today_fallback(self) -> None:
        from revendik.config import get_today_date_fr

        depot = GrievanceDepot(no_grief="G-2026-DATE", nom="Julie Lemieux", date="")
        html = self.renderer.render_depot(depot)
        self.assertIn(get_today_date_fr(), html)

    def test_render_depot_syndical_shows_dot(self) -> None:
        depot = GrievanceDepot(
            no_grief="G-2026-SYND",
            nom="",
            no_employe="",
            type_grief="Syndical",
        )
        html = self.renderer.render_depot(depot)
        self.assertIn("G-2026-SYND", html)
        self.assertIn('checkbox-box checked"></span><span>Syndical', html)
        self.assertIn('fill-line text-value">.', html)

    def test_render_retrait_html(self) -> None:
        retrait = GrievanceRetrait(
            griefs=[
                GrievanceRetraitItem(num="2026-10", nom="Lucie Belleau", mat="4567"),
                GrievanceRetraitItem(num="2026-11", nom="Marc Tremblay", mat="8910"),
            ],
            motif="L’Employeur a fait droit au grief.",
            date_retrait="14 octobre 2026",
        )
        html = self.renderer.render_retrait(retrait)

        self.assertIn("Avis de retrait de grief(s)", html)
        self.assertIn("Lucie Belleau", html)
        self.assertIn("Marc Tremblay", html)
        self.assertIn("L’Employeur a fait droit au grief.", html)

    def test_render_retrait_partial_employer_motif(self) -> None:
        retrait = GrievanceRetrait(
            griefs=[GrievanceRetraitItem(num="2026-14", nom="Lucie Belleau", mat="4567")],
            motif="L'Employeur a fait droit partiellement",
            date_retrait="14 octobre 2026",
        )
        html = self.renderer.render_retrait(retrait)
        self.assertIn("L'Employeur a fait droit partiellement", html)

    def test_render_depot_no_signature_leaves_space_empty(self) -> None:
        depot = GrievanceDepot(
            no_grief="G-2026-EMPTY",
            nom="Julie Lemieux",
            signature_nom="Aucune signature",
        )
        html = self.renderer.render_depot(depot, signature=None, signature_image_path=None)
        # Verify that no signature image and no font span are rendered
        self.assertNotIn("class=\"signature-img\"", html)
        self.assertNotIn("class=\"signature-font\"", html)
        self.assertNotIn("Julie Lemieux</i>", html)
        self.assertIn("G-2026-EMPTY", html)

    def test_render_retrait_syndical_line_has_no_separators_or_dots(self) -> None:
        retrait = GrievanceRetrait(
            griefs=[
                GrievanceRetraitItem(num="2026-12", nom="Lucie", mat="4567"),
                GrievanceRetraitItem(num="2026-13", type="Syndical"),
            ],
            date_retrait="14 octobre 2026",
        )
        html = self.renderer.render_retrait(retrait)
        self.assertIn("<strong>2026-12</strong> &nbsp;|&nbsp; Lucie &nbsp;|&nbsp; #. 4567", html)
        self.assertIn("<strong>2026-13</strong>\n", html)
        self.assertNotIn("2026-13</strong> &nbsp;|&nbsp;", html)
        self.assertNotIn("#. .", html)

    def test_render_retrait_no_signature_leaves_space_empty(self) -> None:
        retrait = GrievanceRetrait(
            griefs=[GrievanceRetraitItem(num="2026-R-EMPTY", nom="Sophie", mat="123")],
            signature_nom="Aucune signature",
        )
        html = self.renderer.render_retrait(retrait, signature=None, signature_image_path=None)
        self.assertNotIn("class=\"signature-img\"", html)
        self.assertIn("2026-R-EMPTY", html)


if __name__ == "__main__":
    unittest.main()
