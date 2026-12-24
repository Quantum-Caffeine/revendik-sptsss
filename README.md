# Revendik-SPTSSS

Application de gestion, de dépôt et de retrait de griefs pour le **SPTSSS** (*Syndicat des professionnelles et professionnels du milieu de la santé et des services sociaux de la Capitale-Nationale*).

Version actuelle : **2.4.1**.

---

## Télécharger l'application (Windows et Linux)

Des exécutables prêts à l'emploi sont publiés dans les [releases GitHub](https://github.com/Quantum-Caffeine/revendik-sptsss/releases) :

1. Ouvrez la [dernière release](https://github.com/Quantum-Caffeine/revendik-sptsss/releases/latest).
2. **Windows** : téléchargez l'archive `Revendik-SPTSSS-vX.Y.Z-Windows.zip` (par exemple `Revendik-SPTSSS-v2.4.1-Windows.zip`), décompressez-la et lancez `Revendik-SPTSSS.exe`. Aucune installation de Python n'est requise.
3. **Linux** : téléchargez l'archive `Revendik-SPTSSS-vX.Y.Z-Linux.tar.gz` (par exemple `Revendik-SPTSSS-v2.4.1-Linux.tar.gz`), extrayez-la puis lancez le binaire `Revendik-SPTSSS` :

   ```bash
   tar -xzf Revendik-SPTSSS-v2.4.1-Linux.tar.gz
   cd Revendik-SPTSSS-v2.4.1-Linux
   ./Revendik-SPTSSS
   ```

   Aucune installation de Python n'est requise, mais un navigateur Chromium/Google Chrome doit être installé pour générer les PDF (`sudo apt install chromium` ou `google-chrome`).

Pour utiliser l'application depuis les sources (Windows, macOS ou Linux), suivez les sections [Prérequis](#prérequis) et [Installation et lancement](#installation-et-lancement-depuis-les-sources).

---

## Nouveautés récentes

### Version 2.4.1

- **Correction de l'exportation PDF** : l'application pouvait afficher un message de réussite sans produire aucun fichier PDF. La conversion headless utilise désormais un profil de navigateur temporaire dédié (l'export fonctionne même si une instance de Chrome/Edge est déjà ouverte) et vérifie que le fichier PDF a bien été créé avant d'annoncer le succès ; sinon, une erreur est affichée.

### Version 2.4.0

- **Binaire Linux** : une archive `Revendik-SPTSSS-vX.Y.Z-Linux.tar.gz` (binaire PyInstaller `--onedir` avec Tkinter, gabarits, images et modèles de griefs intégrés) est désormais construite automatiquement par GitHub Actions sur `ubuntu-latest` et attachée à chaque release.
- **Mise à jour automatique du binaire Linux** : l'application sélectionne l'archive Linux de la release, la télécharge et prépare un script shell détaché qui attend la fermeture de l'application, remplace les fichiers (en conservant `config/config.json`), relance le binaire puis se supprime.
- **Compatibilité Linux** : icône de fenêtre au format PNG via `iconphoto`, repli vers le dossier de données utilisateur (`~/.local/share/revendik-sptsss`) si le dossier de l'application n'est pas inscriptible, et prise en charge de Chromium/Chrome sous Linux pour la génération PDF.
- **Workflow de publication** : déclenchement par tag numérique (ex. `2.4.0`) ou manuel (`workflow_dispatch`), exécution de la suite de tests sous Xvfb, test de fumée du binaire (`check-env` et lancement GUI) et téléversement de l'archive Linux sur la release GitHub.

### Version 2.3.0

- **Vérification des mises à jour au démarrage** : l'application interroge la dernière release GitHub de façon non bloquante (thread, délai court, échec silencieux hors-ligne). Un popup propose de mettre à jour maintenant, d'ouvrir la page de la release ou de le faire plus tard.
- **Mise à jour depuis les Préférences** : nouvelle section « Mises à jour » avec la case « Vérifier les mises à jour au démarrage » (réglage `verifier_mises_a_jour` dans `config.json`) et le bouton « Vérifier maintenant ».
- **Mise à jour automatique du binaire Windows** : téléchargement de l'archive de la release avec barre de progression, remplacement de l'exécutable et du README après la fermeture de l'application (la configuration de l'utilisateur est conservée), puis relance automatique.
- **Mise à jour des sources Python** : exécute `git pull --ff-only` si le dossier est un dépôt git, sinon ouvre la page GitHub de la release.

### Version 2.2.0

- **Sélecteur de « Modèle de grief »** dans le formulaire de dépôt : deux listes liées **Catégorie → Modèle** pré-remplissent la « Description du grief » et la « Réclamation ». Une confirmation est demandée avant d'écraser un texte déjà saisi, et un bouton permet d'effacer les champs.
- **8 modèles prédéfinis** dans `data/modeles_griefs.json`, répartis en 5 catégories (Mesures Disciplinaires, Mesure Administrative, Postes, Allocation de déplacement, Reconnaissance). La phrase finale demandant à l'arbitre de rendre toute autre ordonnance utile est présentée dans son propre paragraphe.
- **Zones de texte plus confortables** : la Description et la Réclamation utilisent la police de l'application (Segoe UI 10), disposent d'une barre de défilement verticale et peuvent être redimensionnées indépendamment l'une de l'autre grâce à une poignée située sous chaque zone.
- **Section « À propos »** : affiche désormais la version réelle de l'application.

### Version 2.1.1

- **Option « Sans date »** dans le dépôt de grief : permet de générer un dépôt sans date imprimée.
- **Nouveau motif de retrait** : « L'Employeur a fait droit partiellement ».

### Version 2.1.0

- **Type de grief par grief au retrait** (Individuel ou Syndical) : les champs nom et matricule sont masqués pour un grief syndical.
- **Dépôt syndical** sans nom ni matricule, avec un rendu épuré (point à la place du nom de l'employé).
- **Nommage borné des retraits multiples** : les fichiers sont nommés « Retrait de griefs multiples - date » avec un suffixe unique, même pour un grand nombre de griefs ou une date très longue.
- **Correctif Tkinter** (compatibilité de l'interface).

### Version 2.0 (Refonte)

- **Interface adaptative et défilement fluide** : Finie la fenêtre tronquée sur les petits écrans d'ordinateurs portables. Les formulaires sont intégrés dans des conteneurs déroulants (*scrollables*) à la molette ou avec barre de défilement.
- **Liste dynamique pour les retraits** : Possibilité d'ajouter autant de griefs que nécessaire ou d'en retirer dynamiquement plutôt que d'être restreint à 4 cases fixes.
- **Aperçu instantané dans le navigateur** : Bouton « Aperçu (Navigateur) » pour visualiser le document mis en page avant l'exportation PDF définitive.
- **Gestionnaire de brouillons et historique récent** : Sauvegarde automatique horodatée, accès direct aux derniers brouillons via le menu *Brouillons*.
- **Fenêtre de préférences** : Configuration claire de l'établissement par défaut, de la signature par défaut et diagnostic du moteur PDF.
- **Architecture modulaire et testée** : Séparation stricte de la logique métier (modèles, rendu Jinja2, génération PDF, gestion des signatures) et de l'interface graphique. Suite de tests unitaires automatisés intégrée.
- **Ligne de commande (CLI)** : Possibilité d'exécuter un diagnostic (`check-env`), de lister les brouillons ou d'exporter des PDF directement en ligne de commande.

---

## Prérequis

- **Python 3.10** ou version plus récente
- **Un navigateur compatible** : Microsoft Edge, Google Chrome, Brave ou Chromium (utilisé pour la conversion sans en-tête/pied-de-page des PDF).

Les dépendances de `requirements.txt` sont communes à Windows, macOS et Linux (`Jinja2` et `Pillow`).

### Windows
Installez Python depuis [python.org](https://www.python.org/downloads/) en cochant **« Add Python to PATH »**. Tkinter et Microsoft Edge sont déjà fournis avec Windows.

### macOS
Installez Python 3 via `brew install python-tk` ou le programme d'installation officiel. Google Chrome ou Edge doit être installé.

### Linux (Debian/Ubuntu)
```bash
sudo apt update
sudo apt install python3-tk chromium
```

---

## Installation et lancement (depuis les sources)

### 1. Cloner ou ouvrir le dossier
Dans un terminal (PowerShell sous Windows, ou Bash sous macOS/Linux) :

#### Windows (PowerShell)
```powershell
py -m venv .env
.\.env\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python revendik.py
```

#### macOS et Linux
```bash
python3 -m venv .env
source .env/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python revendik.py
```

---

## Utilisation en ligne de commande (CLI)

Le projet peut également être exécuté sans interface graphique pour le diagnostic ou l'automatisation :

```bash
# Vérifier l'environnement et le moteur PDF détecté
python -m revendik check-env

# Lister les brouillons récents
python -m revendik list-drafts

# Lister les signatures enregistrées
python -m revendik list-signatures

# Exporter un PDF à partir d'un fichier brouillon JSON
python -m revendik render config/sauvegardes/mon_brouillon.json -o export.pdf

# Lancer l'interface graphique
python -m revendik gui
# ou
python revendik.py
```

---

## Exécution des tests unitaires

Pour exécuter la suite complète de tests automatisés :

```bash
python -m unittest discover -s tests
```

Avec `pytest` (si installé) :

```bash
python -m pytest -q
```

---

## Structure du projet

```
revendik-sptsss/
├── config/                  # Configuration locale et signatures
│   ├── config.json          # Paramètres utilisateur (établissement, signature)
│   ├── sauvegardes/         # Brouillons et sauvegardes automatiques
│   └── signatures/          # Fichiers de signatures et métadonnées
├── data/
│   ├── gabarits/            # Modèles HTML (gabarit.html, gabarit_retrait.html)
│   ├── images/              # Logos officiels (SPTSSS logo, logo_revendik)
│   └── modeles_griefs.json  # Modèles de grief prédéfinis (catégories, description, réclamation)
├── exports/                 # Dossier d'exportation des PDF générés
│   ├── griefs/
│   └── retraits de grief/
├── revendik/                # Package Python modulaire
│   ├── config.py            # Chemins et chargement de configuration
│   ├── models.py            # Modèles de données typés et validations
│   ├── modeles_griefs.py    # Chargement des modèles de grief prédéfinis
│   ├── renderer.py          # Moteur de rendu de gabarits Jinja2
│   ├── pdf.py               # Détection de navigateur et conversion PDF
│   ├── signatures.py        # Gestion et calculs de coordonnées de signature
│   ├── drafts.py            # Sauvegarde, chargement et historique des brouillons
│   ├── cli.py               # Interface en ligne de commande
│   └── ui/                  # Composants graphiques Tkinter / TTK
│       ├── app.py           # Fenêtre principale et menus
│       ├── theme.py         # Styles et thème visuel
│       ├── components/      # Conteneurs réutilisables (ScrollableFrame)
│       ├── tabs/            # Onglets Dépôt, Retrait et Signatures
│       └── dialogs/         # Boîte de dialogue des préférences
├── tests/                   # Suite de tests unitaires automatisés
├── .github/workflows/       # CI GitHub Actions (build-linux.yml : binaire Linux + release)
├── revendik.py              # Point d'entrée rétrocompatible
└── requirements.txt         # Dépendances Python (Jinja2, Pillow)
```
