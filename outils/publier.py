"""Publier une nouvelle version d'Oroom sur GitHub (historique public séparé, sans les commits personnels).

Usage (depuis le dossier d'Oroom, sur la branche main, tout commité) :
    .venv\\Scripts\\python outils\\publier.py          → vérifie tout et montre ce qui va partir
    .venv\\Scripts\\python outils\\publier.py --oui    → publie

Étapes :
  1. vérifications : branche main propre, section de NOUVEAUTES.md pour la version du fichier VERSION, version pas déjà
     publiée, aucun mot interdit dans les fichiers suivis (liste PERSONNELLE hors du dépôt, voir INTERDITS) ;
  2. la branche `public` reçoit l'état exact de main, en un seul nouveau commit signé de l'adresse anonyme GitHub ;
  3. envoi de `public` → main du dépôt public, et de l'étiquette vX.Y.Z → GitHub fabrique l'installateur et crée la
     version (.github/workflows/installateur.yml) ; Oroom l'annonce ensuite à ses utilisateurs.
"""
import os
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DISTANT = "public"
AUTEUR = ["-c", "user.name=jey-progbrico", "-c", "user.email=282695438+jey-progbrico@users.noreply.github.com"]
# Mots qui ne doivent JAMAIS être publiés (adresse mail, chemins, noms privés…) : un par ligne, gardés sur le PC seulement.
INTERDITS = Path(os.environ.get("LOCALAPPDATA", "")) / "SOBRIK" / "oroom-publication-interdits.txt"


def git(*args, sortie=True):
    r = subprocess.run(["git", *args], cwd=RACINE, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        sys.exit(f"git {' '.join(args)} a échoué :\n{r.stderr.strip()}")
    return r.stdout.strip() if sortie else None


def verifier():
    if git("branch", "--show-current") != "main":
        sys.exit("Passe d'abord sur la branche main.")
    if git("status", "--porcelain", "--untracked-files=no"):
        sys.exit("Des modifications ne sont pas commitées : commite-les d'abord.")
    version = (RACINE / "VERSION").read_text(encoding="utf-8").strip()
    sys.path.insert(0, str(RACINE / "outils"))
    import notes_version
    notes_version.section(version)                       # s'arrête s'il manque les nouveautés
    git("fetch", "-q", DISTANT, "--tags")
    if git("tag", "--list", f"v{version}"):
        sys.exit(f"La version {version} est déjà publiée : augmente le numéro dans VERSION (et NOUVEAUTES.md).")
    if not INTERDITS.exists():
        sys.exit(f"Liste des mots interdits introuvable : {INTERDITS}")
    mots = [m.strip() for m in INTERDITS.read_text(encoding="utf-8").splitlines() if m.strip() and not m.startswith("#")]
    trouves = []
    for f in git("ls-files").splitlines():
        try:
            texte = (RACINE / f).read_text(encoding="utf-8", errors="ignore").lower()
        except OSError:
            continue
        trouves += [f"{f} : « {m} »" for m in mots if m.lower() in texte]
    if trouves:
        sys.exit("Données personnelles trouvées, rien n'est publié :\n  " + "\n  ".join(trouves))
    return version


def publier(version):
    git("switch", "-q", "public")
    try:
        git("read-tree", "-u", "--reset", "main")          # état exact de main (fichiers ajoutés, modifiés, supprimés)
        if git("status", "--porcelain", "--untracked-files=no"):
            git(*AUTEUR, "commit", "-q", "-m", f"Oroom AI {version}")
        git(*AUTEUR, "tag", "-a", f"v{version}", "-m", f"Oroom AI {version}")
        git("push", "-q", DISTANT, "public:main")
        git("push", "-q", DISTANT, f"v{version}")
    finally:
        git("switch", "-q", "main")


if __name__ == "__main__":
    version = verifier()
    fichiers = git("diff", "--stat", "public", "main") or "(aucun changement de fichier)"
    print(f"Version {version} prête à publier sur github.com/jey-progbrico/oroom-ai\n\nChangements :\n{fichiers}\n")
    if "--oui" not in sys.argv:
        print("Rien n'est parti. Relance avec --oui pour publier.")
        sys.exit(0)
    publier(version)
    print(f"Publié. GitHub fabrique maintenant l'installateur (5 à 10 min) : "
          f"https://github.com/jey-progbrico/oroom-ai/actions puis /releases")
