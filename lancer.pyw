"""Lanceur d'Oroom (double-clic sur l'icône du bureau ou du menu Démarrer).

Oroom ne vit QUE pendant que sa fenêtre est ouverte :
1. Démarre le moteur Ollama et le serveur d'Oroom (serveur.py), avec un jeton secret :
   aucun autre programme du PC ne peut lui parler.
2. Ouvre Oroom dans sa propre fenêtre d'application (pywebview + WebView2, déjà présent sur Windows 10/11).
   Sans pywebview : fenêtre Edge en mode application, comme avant.
3. Quand la fenêtre est fermée : décharge les IA, arrête le serveur et le moteur Ollama.
   La carte graphique et la mémoire redeviennent entièrement libres.

Oroom déjà ouvert : un double-clic ramène simplement sa fenêtre au premier plan.
Un souci au démarrage : message clair + détail dans %LOCALAPPDATA%\\Oroom\\journal.txt.
Fichier .pyw = Python sans fenêtre noire.
"""
import ctypes
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path

RACINE = Path(__file__).resolve().parent
LOCAL = Path(os.environ["LOCALAPPDATA"])
# OROOM_ESSAI=1 (tests) : données à part, titre « Oroom (essai) », Ollama jamais arrêté à la fermeture.
ESSAI = os.environ.get("OROOM_ESSAI") == "1"
DONNEES = LOCAL / ("Oroom-essai" if ESSAI else "Oroom")   # fenêtre (conversations), journal, session en cours
JOURNAL = DONNEES / "journal.txt"
SESSION = DONNEES / "session.json"
OLLAMA = "http://127.0.0.1:11434"
TITRE = "Oroom AI (essai)" if ESSAI else "Oroom AI"
PORT_PREFERE = 8800   # toujours le même si possible : les conversations sont rangées par adresse
SANS_FENETRE = 0x08000000  # CREATE_NO_WINDOW : console cachée, héritée par les sous-programmes
# ⚠ Ne pas ajouter DETACHED_PROCESS : sans console, chaque sous-programme d'Ollama ouvre sa propre
#   fenêtre CMD visible (33 fenêtres mesurées au démarrage + 1re réponse ; 0 avec ce réglage).
PROFIL_EDGE = LOCAL / "AtelierIA" / "fenetre"   # ancienne fenêtre Edge (secours, et conversations d'avant)


def noter(texte):
    """Journal des démarrages et des erreurs (gardé petit)."""
    try:
        DONNEES.mkdir(parents=True, exist_ok=True)
        if JOURNAL.exists() and JOURNAL.stat().st_size > 200_000:
            JOURNAL.write_text(JOURNAL.read_text(encoding="utf-8", errors="replace")[-50_000:], encoding="utf-8")
        with open(JOURNAL, "a", encoding="utf-8") as f:
            f.write(time.strftime("%d/%m/%Y %H:%M:%S ") + texte.rstrip() + "\n")
    except OSError:
        pass


def message(texte, oui_non=False):
    """Boîte de dialogue Windows. Renvoie True si l'utilisateur a cliqué Oui."""
    style = 0x40 | 0x10000 | (0x4 if oui_non else 0)   # information, premier plan, (Oui/Non)
    return ctypes.windll.user32.MessageBoxW(0, texte, TITRE, style) == 6


def repond(url, jeton=""):
    try:
        urllib.request.urlopen(urllib.request.Request(url, headers={"X-Oroom-Jeton": jeton}), timeout=1)
        return True
    except Exception:
        return False


def attendre(url, secondes, jeton=""):
    fin = time.time() + secondes
    while time.time() < fin:
        if repond(url, jeton):
            return True
        time.sleep(0.3)
    return False


def port_libre():
    """8800 s'il est libre, sinon un port au hasard."""
    for port in (PORT_PREFERE, 0):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise OSError("aucun port libre")


def python_oroom():
    """Python livré avec Oroom (installé), sinon celui de .venv (développement), sinon celui-ci."""
    for p in (RACINE / "python" / "pythonw.exe", RACINE / ".venv" / "Scripts" / "pythonw.exe"):
        if p.exists():
            return p
    return Path(sys.executable).with_name("pythonw.exe")


def variable_utilisateur(nom):
    """Variable d'environnement de l'utilisateur lue dans le registre (Oroom a pu être lancé avant qu'elle soit réglée)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return str(winreg.QueryValueEx(k, nom)[0]).strip()
    except OSError:
        return ""


def trouver_ollama():
    for p in (RACINE.parent / "Ollama" / "ollama.exe", LOCAL / "Programs" / "Ollama" / "ollama.exe",
              Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Ollama" / "ollama.exe"):
        if p.is_file():
            return p
    trouve = shutil.which("ollama")
    return Path(trouve) if trouve else None


def reglages():
    """Réglages personnels (config/atelier.json, modifiables dans Paramètres › Avancé)."""
    try:
        return json.loads((RACINE / "config" / "atelier.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def poids_ia_mo(nom, dossier):
    """Taille sur la carte d'une IA installée (fichiers du modèle, d'images et d'aide), lue dans son manifeste Ollama."""
    nom, _, etiquette = nom.partition(":")
    chemin = nom.split("/") if "/" in nom else ["library", nom]
    try:
        m = json.loads((dossier / "manifests" / "registry.ollama.ai" / Path(*chemin) / (etiquette or "latest")).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    types = ("model", "projector", "draft")
    return sum(c["size"] for c in m.get("layers", []) if c.get("mediaType", "").rsplit(".", 1)[-1] in types) / 2**20


def ia_en_parallele(r, dossier_ia):
    """Nombre de demandes qu'une même IA traite en même temps (OLLAMA_NUM_PARALLEL).
    Chaque place en plus réserve sa mémoire de conversation sur la carte ; si la carte déborde, Ollama
    passe une partie de l'IA sur le processeur et tout ralentit. « Auto » (0) : autant de places que la carte
    peut en loger en gardant de la marge (Windows, partage d'écran…), entre 1 et 4. Renvoie (nombre, explication)."""
    choix = int(r.get("ia_en_parallele", 0) or 0)
    if choix:
        return choix, "choisi dans Paramètres"
    try:
        sortie = subprocess.run(["nvidia-smi", "--query-gpu=memory.total,memory.used", "--format=csv,noheader,nounits"],
                                capture_output=True, text=True, timeout=8, creationflags=SANS_FENETRE).stdout
        total, utilise = (int(x) for x in sortie.strip().splitlines()[0].split(","))
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return 1, "auto : carte graphique non mesurée"
    try:
        agent = json.loads((RACINE / "config" / "agent.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        agent = {}
    poids = poids_ia_mo(agent.get("modele", ""), dossier_ia)
    if not poids:
        return 1, "auto : IA de l'agent pas encore installée"
    contexte = max(int(agent.get("contexte", 16384)), int(r.get("contexte", 8192)))
    par_place = poids * 0.012 * contexte / 1024   # mémoire de conversation d'une place (estimation prudente)
    marge = 1500                                   # ce qu'Ollama garde libre + partage d'écran, navigateur…
    libre = total - utilise
    n = max(1, min(4, int((libre - poids - marge) // par_place)))
    return n, f"auto : {libre / 1024:.1f} Go libres sur la carte, IA de l'agent {poids / 1024:.1f} Go".replace(".", ",")


def ramener_fenetre():
    """Oroom déjà ouvert ? On ramène sa fenêtre au premier plan."""
    try:
        s = json.loads(SESSION.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    adresse = f"http://127.0.0.1:{s['port']}"
    if not repond(adresse + "/api/catalogue", s["jeton"]):
        return False
    hwnd = ctypes.windll.user32.FindWindowW(None, TITRE)
    if hwnd:
        ctypes.windll.user32.ShowWindow(hwnd, 9)   # SW_RESTORE
        ctypes.windll.user32.SetForegroundWindow(hwnd)
    else:
        fenetre_edge(f"{adresse}/?jeton={s['jeton']}")
    return True


def reprendre_conversations():
    """Une seule fois : les conversations de l'ancienne fenêtre Edge passent dans la nouvelle (copie, l'ancienne reste)."""
    ancien = PROFIL_EDGE / "Default" / "Local Storage"
    neuf = DONNEES / "fenetre" / "EBWebView" / "Default" / "Local Storage"
    if ancien.is_dir() and not neuf.exists() and not ESSAI:
        try:
            shutil.copytree(ancien, neuf)
            noter("conversations reprises de l'ancienne fenêtre Edge")
        except OSError as e:
            noter(f"reprise des conversations impossible : {e}")


def navigateur():
    candidats = [Path(os.environ.get(v, "")) / s for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
                 for s in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")]
    return next((c for c in candidats if c.is_file()), candidats[0])


def fenetre_edge(url):
    return subprocess.Popen([str(navigateur()), f"--app={url}", f"--user-data-dir={PROFIL_EDGE}",
                             "--window-size=1400,900", "--no-first-run"])


def edge_encore_ouvert():
    cmd = ["powershell", "-NoProfile", "-Command",
           f"Get-CimInstance Win32_Process -Filter \"Name='{navigateur().name}'\" | "
           "Where-Object { $_.CommandLine -like '*AtelierIA*' } | Measure-Object | Select-Object -ExpandProperty Count"]
    try:
        return int(subprocess.run(cmd, capture_output=True, text=True, creationflags=SANS_FENETRE).stdout.strip() or 0) > 0
    except Exception:
        return False


def ouvrir_fenetre(url):
    """Fenêtre d'application ; rend la main quand l'utilisateur la ferme."""
    try:
        import webview
        reprendre_conversations()
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SOBRIK.Oroom")  # icône à part dans la barre des tâches
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.create_window(TITRE, url, width=1400, height=900, min_size=(900, 600))
        webview.start(gui="edgechromium", private_mode=False, storage_path=str(DONNEES / "fenetre"),
                      icon=str(RACINE / "interface" / "icone.ico"))
        return
    except Exception:
        noter("fenêtre d'application indisponible, fenêtre Edge à la place :\n" + traceback.format_exc())
    fenetre_edge(url).wait()
    time.sleep(2)
    while edge_encore_ouvert():  # au cas où Edge aurait confié la fenêtre à un autre processus
        time.sleep(3)


def tout_arreter(adresse, jeton, serveur, moteur):
    try:  # décharge les IA proprement
        urllib.request.urlopen(urllib.request.Request(adresse + "/api/liberer", b"{}", {
            "Content-Type": "application/json", "X-Oroom-Jeton": jeton}), timeout=20)
    except Exception:
        pass
    for p in (serveur, moteur):
        if p and p.poll() is None:
            p.terminate()
    # Ollama lancé ailleurs (icône de la barre des tâches, ancienne session) : on l'arrête aussi.
    for nom in ("ollama app.exe", "ollama.exe") if not ESSAI else ():
        subprocess.run(["taskkill", "/F", "/IM", nom], capture_output=True, creationflags=SANS_FENETRE)
    SESSION.unlink(missing_ok=True)


def principal():
    DONNEES.mkdir(parents=True, exist_ok=True)
    try:
        import webview  # noqa: F401
    except ImportError:  # lancé avec un Python sans pywebview (vieux raccourci) → celui d'Oroom prend le relais
        autre = python_oroom()
        if autre.exists() and autre.resolve() != Path(sys.executable).resolve():
            subprocess.Popen([str(autre), str(Path(__file__).resolve())], cwd=RACINE)
            return
    if ramener_fenetre():
        return

    moteur, paralleles = None, 0   # 0 = Ollama déjà lancé ailleurs : son propre réglage
    if not repond(OLLAMA + "/api/version"):
        ollama = trouver_ollama()
        if not ollama:
            if message("Oroom a besoin du moteur gratuit Ollama, qui n'est pas installé sur ce PC.\n\n"
                       "Ouvrir la page de téléchargement d'Ollama ?", oui_non=True):
                webbrowser.open("https://ollama.com/download/windows")
            return
        r = reglages()
        env = dict(os.environ)
        dossier = r.get("dossier_ia") or variable_utilisateur("OLLAMA_MODELS")   # sinon : emplacement par défaut d'Ollama
        if dossier:
            env["OLLAMA_MODELS"] = dossier
        dossier_ia = Path(env.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")
        paralleles, pourquoi = ia_en_parallele(r, dossier_ia)
        env["OLLAMA_NUM_PARALLEL"] = str(paralleles)
        noter(f"IA en parallèle : {paralleles} ({pourquoi})")
        moteur = subprocess.Popen([str(ollama), "serve"], creationflags=SANS_FENETRE, env=env)
        if not attendre(OLLAMA + "/api/version", 30):
            noter("Ollama ne répond pas après 30 s")

    port, jeton = port_libre(), secrets.token_urlsafe(24)
    adresse = f"http://127.0.0.1:{port}"
    env = {**os.environ, "ATELIER_PORT": str(port), "OROOM_JETON": jeton, "PYTHONUNBUFFERED": "1",
           "OROOM_PARALLELE": str(paralleles)}   # affiché dans Paramètres › Avancé
    with open(DONNEES / "serveur.log", "w", encoding="utf-8") as sortie:
        serveur = subprocess.Popen([str(python_oroom()), str(RACINE / "serveur.py")], cwd=RACINE, env=env,
                                   creationflags=SANS_FENETRE, stdout=sortie, stderr=subprocess.STDOUT)
    try:
        if not attendre(adresse + "/api/catalogue", 30, jeton):
            noter("le serveur d'Oroom ne répond pas (détail : serveur.log)")
            message("Oroom n'a pas réussi à démarrer.\n\nFerme cette fenêtre et réessaie. Si ça recommence, "
                    f"envoie ces deux fichiers à la personne qui t'a donné Oroom :\n{JOURNAL}\n{DONNEES / 'serveur.log'}")
            return
        SESSION.write_text(json.dumps({"port": port, "jeton": jeton}), encoding="utf-8")
        noter(f"Oroom ouvert (port {port})")
        ouvrir_fenetre(f"{adresse}/?jeton={jeton}")
    finally:
        tout_arreter(adresse, jeton, serveur, moteur)


try:
    principal()
except Exception:
    noter(traceback.format_exc())
    message(f"Oroom a rencontré un problème et doit se fermer.\n\nLe détail est noté dans :\n{JOURNAL}")
