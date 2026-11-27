"""Fabrique l'installateur d'Oroom : installateur/sortie/Installer-Oroom-AI-<version>.exe

Usage (depuis le dossier IA_LOCALE) :   .venv\\Scripts\\python installateur\\construire.py

Ce qu'il assemble dans installateur/construit/ (puis Inno Setup en fait un seul .exe) :
- les fichiers d'Oroom suivis par Git (jamais config/*.json perso, brouillons, versions : ils sont dans .gitignore) ;
- python\\ : le Python 3.12.10 portable de python.org + tkinter (fenêtre « Choisir un dossier »),
  repris du Python 3.12.10 du PC, + les bibliothèques de requirements.txt.
À préparer une fois (dossier installateur/cache/, hors Git) :
- python-3.12.10-embed-amd64.zip  (https://www.python.org/ftp/python/3.12.10/)
- roues/ : .venv\\Scripts\\python -m pip wheel -r requirements.txt -w installateur/cache/roues
Inno Setup 6 :  winget install JRSoftware.InnoSetup --scope user
"""
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parent
CACHE, CONSTRUIT, SORTIE = ICI / "cache", ICI / "construit", ICI / "sortie"
PY_ZIP = CACHE / "python-3.12.10-embed-amd64.zip"
PY_PC = Path(sys.base_prefix)   # Python complet du PC (même version), pour tkinter
# Inno Setup : installé pour l'utilisateur (PC de l'auteur) ou pour tous (serveur de fabrication GitHub), ou variable ISCC
ISCC = next((c for c in (Path(os.environ.get("ISCC", "")),
                         Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
                         Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Inno Setup 6" / "ISCC.exe")
             if c.name == "ISCC.exe" and c.is_file()), Path("ISCC.exe"))
# Clé SECRÈTE de l'auteur (jamais dans Git) : signe les versions officielles (voir integrite.py)
CLE_SIGNATURE = Path(os.environ["LOCALAPPDATA"]) / "SOBRIK" / "oroom-cle-signature.txt"
PAS_LIVRES = (".gitignore", "installateur/", "outils/")
PTH = "python312.zip\n.\nLib\nLib\\site-packages\n..\nimport site\n"   # « .. » = dossier d'Oroom (serveur.py…)


def etape(texte):
    print("•", texte, flush=True)


def verifier():
    manque = []
    if sys.version_info[:3] != (3, 12, 10):
        manque.append(f"lancer avec Python 3.12.10 (ici {sys.version.split()[0]})")
    if not os.environ.get("OROOM_CLE_SIGNATURE") and not CLE_SIGNATURE.exists():
        manque.append(f"clé de signature introuvable : {CLE_SIGNATURE} (ou variable OROOM_CLE_SIGNATURE)")
    for p in (PY_ZIP, CACHE / "roues", ISCC, PY_PC / "Lib" / "tkinter", PY_PC / "tcl" / "tcl8.6"):
        if not p.exists():
            manque.append(f"introuvable : {p}")
    if manque:
        sys.exit("Impossible de construire :\n  " + "\n  ".join(manque))


def copier_oroom():
    # suivis par Git + nouveaux fichiers pas encore commités (mais jamais ceux que .gitignore exclut)
    fichiers = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=RACINE,
                              capture_output=True, text=True, check=True).stdout.split("\n")
    copies = []
    for f in filter(None, fichiers):
        if f.startswith(PAS_LIVRES) or not (RACINE / f).is_file():
            continue
        (CONSTRUIT / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(RACINE / f, CONSTRUIT / f)
        copies.append(f)
    return copies


def signer_oroom(copies, version):
    """Liste signée des fichiers livrés (integrite.json) : sans elle, « À propos » n'affiche pas la signature de l'auteur."""
    sys.path.insert(0, str(RACINE))
    import integrite
    # Sur le serveur de fabrication GitHub : clé fournie par le secret OROOM_CLE_SIGNATURE (jamais dans le code)
    secret = bytes.fromhex((os.environ.get("OROOM_CLE_SIGNATURE") or CLE_SIGNATURE.read_text(encoding="utf-8")).split()[-1])
    if integrite.cle_publique(secret).hex() != integrite.CLE_PUBLIQUE:
        sys.exit("La clé de signature ne correspond pas à la clé publique d'integrite.py.")
    liste = integrite.fabriquer_liste(CONSTRUIT, copies, version, secret)
    (CONSTRUIT / integrite.FICHIER).write_text(json.dumps(liste, ensure_ascii=False, indent=1), encoding="utf-8")
    etat = integrite.etat(CONSTRUIT)
    if not etat["officielle"]:
        sys.exit("Signature refusée à la relecture : " + etat["detail"])
    return len(liste["fichiers"])


def preparer_python():
    py = CONSTRUIT / "python"
    with zipfile.ZipFile(PY_ZIP) as z:
        z.extractall(py)
    (py / "python312._pth").write_text(PTH, encoding="utf-8")
    sans_cache = shutil.ignore_patterns("__pycache__", "test", "*.lib", "*.sh")
    shutil.copytree(PY_PC / "Lib" / "tkinter", py / "Lib" / "tkinter", ignore=sans_cache)
    for dll in ("_tkinter.pyd", "tcl86t.dll", "tk86t.dll", "zlib1.dll"):
        shutil.copy2(PY_PC / "DLLs" / dll, py / dll)
    for d in ("tcl8.6", "tk8.6", "tcl8"):
        shutil.copytree(PY_PC / "tcl" / d, py / "tcl" / d, ignore=sans_cache)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--no-index",
                    "--find-links", str(CACHE / "roues"), "--target", str(py / "Lib" / "site-packages"),
                    "-r", str(RACINE / "requirements.txt")], check=True)
    for d in (py / "Lib" / "site-packages" / "bin",):   # petits programmes en ligne de commande, inutiles ici
        shutil.rmtree(d, ignore_errors=True)


def essai_python():
    """Le Python livré doit trouver Oroom, ses bibliothèques, tkinter et la fenêtre d'application."""
    code = ("import sys, tkinter, webview, pypdf, pypdfium2, PIL, openpyxl, docx, pptx, odf, winpty, lecteurs; "
            "tkinter.Tcl(); import webview.platforms.winforms; print('ok', sys.version.split()[0])")
    r = subprocess.run([str(CONSTRUIT / "python" / "python.exe"), "-c", code], cwd=CONSTRUIT / "python",
                       capture_output=True, text=True)
    if r.returncode or not r.stdout.startswith("ok"):
        sys.exit("Le Python livré ne fonctionne pas :\n" + r.stdout + r.stderr)
    return r.stdout.strip()


def fabriquer(version):
    SORTIE.mkdir(exist_ok=True)
    subprocess.run([str(ISCC), "/Q", f"/DVersion={version}", f"/DConstruit={CONSTRUIT}", f"/DSortie={SORTIE}",
                    str(ICI / "oroom.iss")], check=True)
    return SORTIE / f"Installer-Oroom-AI-{version}.exe"


if __name__ == "__main__":
    verifier()
    version = (RACINE / "VERSION").read_text(encoding="utf-8").strip()
    etape(f"Oroom {version}")
    shutil.rmtree(CONSTRUIT, ignore_errors=True)
    CONSTRUIT.mkdir(parents=True)
    copies = copier_oroom()
    etape(f"{len(copies)} fichiers d'Oroom copiés, {signer_oroom(copies, version)} signés")
    etape("Python portable + bibliothèques…")
    preparer_python()
    etape("vérification du Python livré : " + essai_python())
    etape("Inno Setup…")
    exe = fabriquer(version)
    etape(f"prêt : {exe}  ({exe.stat().st_size / 1e6:.0f} Mo)")
