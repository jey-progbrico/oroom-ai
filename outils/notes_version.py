"""Notes d'une version pour la page GitHub : section de NOUVEAUTES.md + empreintes SHA-256 des installateurs.

Usage : python outils/notes_version.py [version]   (par défaut : celle du fichier VERSION)
"""
import hashlib
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def section(version):
    texte = (RACINE / "NOUVEAUTES.md").read_text(encoding="utf-8")
    m = re.search(rf"^## {re.escape(version)}\s*$(.*?)(?=^## |\Z)", texte, re.M | re.S)
    if not m:
        sys.exit(f"Pas de section « ## {version} » dans NOUVEAUTES.md : écris les nouveautés avant de publier.")
    return m.group(1).strip()


if __name__ == "__main__":
    version = sys.argv[1] if len(sys.argv) > 1 else (RACINE / "VERSION").read_text(encoding="utf-8").strip()
    lignes = [section(version), "", "---",
              "**Installer** : télécharge `Installer-Oroom-AI.exe` ci-dessous et lance-le (Windows 10/11). "
              "Tes réglages et conversations sont gardés lors d'une mise à jour.", ""]
    exes = sorted((RACINE / "installateur" / "sortie").glob("Installer-Oroom-AI*.exe"))
    if exes:
        lignes.append("Empreintes SHA-256 (pour vérifier le fichier téléchargé) :")
        lignes += [f"- `{e.name}` : `{hashlib.sha256(e.read_bytes()).hexdigest()}`" for e in exes]
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(lignes))
