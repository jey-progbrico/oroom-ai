"""Mises à jour d'Oroom : vérifie la dernière version publiée sur GitHub et l'installe en un clic.

- Vérification : à l'ouverture puis tous les quarts d'heure tant qu'Oroom est ouvert (et seulement si le réglage est actif),
  Oroom demande à GitHub le numéro de la dernière version publiée. Rien d'autre n'est envoyé.
- Installation : l'installateur officiel est téléchargé depuis la page des versions du dépôt, puis lancé en mode
  « mise à jour » (/MAJ) : il ferme Oroom, remplace le programme et le rouvre. Conversations, réglages, mémoire,
  brouillons et connexions sont gardés (ils sont rangés à part et l'installateur n'y touche pas).
"""
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

DEPOT = "jey-progbrico/oroom-ai"
SOURCE = f"https://github.com/{DEPOT}/releases/download/"
_CACHE = {"quand": 0, "info": None}


def version_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")) or (0,)


def verifier(version_actuelle, forcer=False):
    if not forcer and _CACHE["info"] and time.time() - _CACHE["quand"] < 10 * 60:   # GitHub : 60 demandes/h permises par adresse
        info = _CACHE["info"]
    else:
        r = urllib.request.urlopen(urllib.request.Request(f"https://api.github.com/repos/{DEPOT}/releases/latest", headers={
            "Accept": "application/vnd.github+json", "User-Agent": "Oroom"}), timeout=15)
        d = json.loads(r.read())
        exe = next((a for a in d.get("assets", []) if a["name"].lower().endswith(".exe")
                    and a["browser_download_url"].startswith(SOURCE)), None)
        info = {"version": (d.get("tag_name") or "").lstrip("vV"), "notes": (d.get("body") or "")[:4000],
                "page": d.get("html_url", f"https://github.com/{DEPOT}/releases"),
                "installateur": exe["browser_download_url"] if exe else "", "taille_mo": round(exe["size"] / 1e6) if exe else 0}
        _CACHE.update({"quand": time.time(), "info": info})
    return {**info, "actuelle": version_actuelle,
            "disponible": version_tuple(info["version"]) > version_tuple(version_actuelle)}


def installer(racine, version_actuelle):
    """Télécharge l'installateur de la dernière version et le lance (il fermera Oroom puis le rouvrira)."""
    if not (Path(racine) / "python" / "pythonw.exe").exists():
        raise RuntimeError("copie de développement : mets-la à jour avec Git")
    info = verifier(version_actuelle, forcer=True)
    if not info["disponible"]:
        raise RuntimeError("Oroom est déjà à jour")
    if not info["installateur"].startswith(SOURCE):
        raise RuntimeError("installateur introuvable dans la dernière version")
    dossier = Path(tempfile.gettempdir()) / "Oroom-mise-a-jour"
    dossier.mkdir(exist_ok=True)
    cible = dossier / f"Installer-Oroom-AI-{re.sub(r'[^0-9.]', '', info['version'])}.exe"
    tmp = cible.with_suffix(".part")
    with urllib.request.urlopen(urllib.request.Request(info["installateur"], headers={"User-Agent": "Oroom"}), timeout=60) as r, \
            open(tmp, "wb") as f:
        while bloc := r.read(1 << 20):
            f.write(bloc)
    os.replace(tmp, cible)
    # Processus détaché : il survit à la fermeture d'Oroom (que l'installateur provoque lui-même).
    subprocess.Popen([str(cible), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/MAJ"],
                     creationflags=0x00000008 | 0x00000200, close_fds=True)   # DETACHED_PROCESS | NEW_PROCESS_GROUP
    return {"ok": True, "version": info["version"]}
