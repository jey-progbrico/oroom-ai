# Oroom — code de l'interface IA locale

Interface web maison pour les IA locales (Ollama).

## Ouvrir l'interface
Double-clic sur **« Oroom »** sur le bureau. Le lanceur (`lancer.pyw`) démarre Ollama et le serveur, puis ouvre Oroom dans sa propre fenêtre d'application (pywebview, données dans `%LOCALAPPDATA%\Oroom` ; repli : Edge en mode application). Le serveur n'accepte que la fenêtre (jeton secret). **Fermer la fenêtre éteint tout** (IA, serveur, Ollama). Ollama ne démarre plus avec Windows.

Pendant que l'atelier est ouvert, un surveillant laisse la priorité aux jeux et logiciels lourds (`config/priorite.json`) : IA déchargées et atelier en pause tant qu'ils tournent.

À la main : `.venv\Scripts\python serveur.py` puis http://localhost:8800.

Installation (une seule fois) : `python -m venv .venv` puis `.venv\Scripts\python -m pip install -r requirements.txt` (lecteurs PDF, Excel, Word, PowerPoint, photos).

## Fichiers
| Fichier | Rôle |
| :--- | :--- |
| `lancer.pyw` | Lanceur de l'icône du bureau (journal : `%LOCALAPPDATA%\Oroom\journal.txt`) |
| `serveur.py` | Sert la page, contient l'aiguilleur (choix de l'IA + besoin d'Internet), relaie les réponses d'Ollama |
| `lecteurs.py` | Lit les PDF (même scannés), Excel, Word, PowerPoint, OpenOffice ; réduit les photos |
| `recherche.py` | Recherche Internet automatique (DuckDuckGo) et lecture des pages |
| `equipe.py` | Agent façon Claude Code (mode 👥 Équipe) : outils de lecture libres, écriture et commandes après accord ; montre d'abord son **plan** (modifiable) avant toute modification |
| `config/agent.json` | Réglages de l'agent (IA, contexte, étapes…) : **à changer le jour d'une plus grosse carte graphique** |
| `interface/equipe.js` | Scène animée en pixel art du mode équipe (personnages dessinés en code) |
| `interface/reglages.js` | Barre de menus, fenêtre Paramètres (⚙ en bas à gauche, Ctrl+,), compteur de jetons |
| `bibliotheque.py` | « Trouver des IA » : liste en direct des IA gratuites d'Ollama, détection du matériel, compatibilité, installation |
| `terminal.py` / `interface/console.js` | Terminal PowerShell intégré sous la colonne du milieu (Ctrl+Alt+T) |
| `interface/icones.js` | Pictos monochromes (remplacent les emojis de l'interface) |
| `interface/vendor/` | xterm.js (affichage du terminal), licence MIT jointe |
| `VERSION` | Version publique (ex. 2026.11), changée seulement à une vraie sortie |
| `selecteur.py` | Fenêtre Windows « Choisir un dossier / un fichier » (boutons Parcourir des Paramètres) |
| `connecteurs.py` | Connecteurs MCP : donne à l'agent les outils de programmes externes (accord demandé à chaque utilisation) |
| `integres.py` · `coffre.py` | Connecteurs prêts à l'emploi Mail (lire, chercher, brouillons) et Agenda (lien iCal) ; mots de passe chiffrés par Windows, jamais envoyés ailleurs qu'au fournisseur |
| `distant.py` | Connecteurs en ligne (Notion, GitHub) : « Se connecter » dans le navigateur, clé d'accès chiffrée, échanges MCP en HTTP |
| `config/atelier.json` | **Tes réglages personnels** (liste « Ne jamais modifier », sujets privés, dossier des IA, réglages avancés). Hors Git : jamais dans l'installateur |
| `config/profil.json` / `config/historique.json` | Prénom et première configuration faite / derniers changements de réglages (Annuler). Hors Git |
| `config/mcp.json` | Liste des connecteurs MCP (géré depuis Paramètres › Connecteurs). **Hors Git** : peut contenir des clés |
| `requirements.txt` / `.venv/` | Bibliothèques des lecteurs, dans un environnement isolé (hors Git) |
| `config/defaut/` | **Réglages neutres livrés avec Oroom** (agent, dossiers, IA, priorité aux jeux). Copiés dans `config/` à la première ouverture s'ils manquent ; ces copies sont celles de l'utilisateur (hors Git), une mise à jour n'y touche jamais |
| `config/dossiers.json` | Dossiers affichés et emplacement du fichier **mémoire** (par défaut `brouillons/memoire.md`, créé vierge). Blocages (système, secrets) : `est_bloque()` dans `serveur.py` ; protections en écriture : `ecriture_protegee()` + `config/atelier.json` |
| `brouillons/` | Dossier où vont les réponses enregistrées avec 💾. Hors Git |
| `versions/` | Copies de secours faites avant chaque écrasement, un sous-dossier par fichier (avec `chemin_d_origine.txt`) ; bouton « 🕘 Versions » pour restaurer. Hors Git |
| `config/modeles.json` | Catalogue des IA : rôle (lu par l'aiguilleur), vitesse, paires compatibles |
| `interface/` | La page (HTML, CSS, JS). Conversations gardées dans le navigateur |
| `integrite.py` | Signature d'origine : « Créé par SOBRIK » dans À propos seulement sur une copie officielle intacte (liste signée par `installateur/construire.py`) |
| `mises_a_jour.py` | Vérifie la dernière version publiée sur GitHub et l'installe en un clic (réglages gardés) |
| `NOUVEAUTES.md` · `outils/publier.py` | Nouveautés de chaque version ; publication d'une version sur le dépôt public (GitHub fabrique alors l'installateur : `.github/workflows/installateur.yml`) |
| `installateur/` | `construire.py` fabrique `sortie/Installer-Oroom-AI-<version>.exe` (Python portable + bibliothèques + Inno Setup, recette `oroom.iss`, conditions `conditions.txt`) |
| `interface/logo.svg` · `outils/dessiner_logo.py` | Logo d'Oroom (source) ; le script refait `interface/icone.ico` et `interface/logo.png` |
| `outils/banc_essai.py` | Mesure chaque IA sur la carte → `banc_essai.json` à côté du dossier des IA |

Aucun modèle ni fichier lourd ici : ils sont dans le dossier des IA (Paramètres › Avancé).
