"""Chargement des modèles de grief prédéfinis (fichier JSON versionné)."""

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from revendik.config import PathManager

MODELES_GRIEFS_VERSION = 1


@dataclass(frozen=True)
class ModeleGrief:
    """Un modèle de grief avec sa description et sa réclamation."""

    nom: str
    description: str
    reclamation: str

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ModeleGrief":
        return cls(
            nom=str(data.get("nom", "")).strip(),
            description=str(data.get("description", "")),
            reclamation=str(data.get("reclamation", "")),
        )


@dataclass(frozen=True)
class CategorieModeles:
    """Une catégorie de modèles de grief."""

    nom: str
    modeles: List[ModeleGrief] = field(default_factory=list)


def parse_modeles_griefs(data: Dict[str, Any]) -> List[CategorieModeles]:
    """Convertit le contenu JSON en catégories de modèles."""
    if not isinstance(data, dict) or data.get("version") != MODELES_GRIEFS_VERSION:
        return []
    raw_categories = data.get("categories")
    if not isinstance(raw_categories, list):
        return []

    categories: List[CategorieModeles] = []
    for raw_cat in raw_categories:
        if not isinstance(raw_cat, dict):
            continue
        nom_cat = str(raw_cat.get("nom", "")).strip()
        raw_modeles = raw_cat.get("modeles")
        if not nom_cat or not isinstance(raw_modeles, list):
            continue
        modeles = [
            ModeleGrief.from_dict(raw_modele)
            for raw_modele in raw_modeles
            if isinstance(raw_modele, dict)
        ]
        modeles = [m for m in modeles if m.nom]
        if modeles:
            categories.append(CategorieModeles(nom=nom_cat, modeles=modeles))
    return categories


def load_modeles_griefs(
    path: Optional[str] = None, paths: Optional[PathManager] = None
) -> List[CategorieModeles]:
    """Charge les modèles de grief depuis le JSON. Retourne une liste vide en cas d'erreur."""
    if path is None:
        paths = paths or PathManager()
        path = paths.modeles_griefs_file
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    return parse_modeles_griefs(data)


def find_modele(
    categories: List[CategorieModeles], categorie_nom: str, modele_nom: str
) -> Optional[ModeleGrief]:
    """Retrouve un modèle par nom de catégorie et nom de modèle."""
    for categorie in categories:
        if categorie.nom != categorie_nom:
            continue
        for modele in categorie.modeles:
            if modele.nom == modele_nom:
                return modele
        return None
    return None
