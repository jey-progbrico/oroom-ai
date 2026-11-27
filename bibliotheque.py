"""Trouver des IA gratuites EN DIRECT et savoir lesquelles tournent sur CE PC.

Rien n'est écrit en dur :
  - matériel : cartes graphiques NVIDIA (nvidia-smi), mémoire du PC, place libre sur le disque des IA ;
  - liste des IA : page publique https://ollama.com/library (triée par popularité), relue à chaque actualisation ;
  - poids exact de chaque variante : registre officiel d'Ollama (manifeste de chaque étiquette).
Compatibilité : poids × 1,15 + 1 Go (mémoire de conversation) comparé à la mémoire de la carte, puis à celle du PC.
"""
import ctypes
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path

SANS_FENETRE = 0x08000000
ENTETES = {"User-Agent": "Oroom/1.0 (+https://ollama.com)"}
CACHE = {"quand": 0, "liste": None}
TAILLES = {}            # "nom:etiquette" → octets (cache du registre)
_VERROU = threading.Lock()


# ---------------------------------------------------------------- matériel
def variable_utilisateur(nom):
    """Variable d'environnement de l'utilisateur, lue dans le registre (à jour même si Oroom a été lancé avant son réglage)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return str(winreg.QueryValueEx(k, nom)[0]).strip()
    except OSError:
        return ""


def dossier_ia():
    """Où sont rangées les IA : réglage d'Oroom, sinon variable OLLAMA_MODELS (celle qu'Ollama lit aussi),
    sinon emplacement par défaut d'Ollama."""
    try:
        choix = json.loads((Path(__file__).resolve().parent / "config" / "atelier.json").read_text(encoding="utf-8")).get("dossier_ia")
    except (OSError, ValueError):
        choix = None
    return (choix or variable_utilisateur("OLLAMA_MODELS") or os.environ.get("OLLAMA_MODELS")
            or str(Path.home() / ".ollama" / "models"))


def taille_ia(dossier):
    """Nombre d'IA et place prise (Go) dans un dossier des IA."""
    d = Path(dossier)
    n = sum(1 for m in (d / "manifests").rglob("*") if m.is_file()) if (d / "manifests").is_dir() else 0
    go = sum(f.stat().st_size for f in (d / "blobs").glob("*") if f.is_file()) / 1e9 if (d / "blobs").is_dir() else 0
    return n, round(go, 1)


def materiel():
    cartes = []
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=8, creationflags=SANS_FENETRE)
        for l in r.stdout.strip().splitlines():
            nom, total, utilise = [x.strip() for x in l.split(",")]
            cartes.append({"nom": nom, "memoire_go": round(int(total) / 1024, 1), "utilisee_go": round(int(utilise) / 1024, 1)})
    except (OSError, ValueError, subprocess.SubprocessError):
        pass

    class MEM(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                    ("libre", ctypes.c_ulonglong), ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong),
                    ("c", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong)]
    m = MEM()
    m.dwLength = ctypes.sizeof(MEM)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    dossier = dossier_ia()
    try:
        disque = round(shutil.disk_usage(Path(dossier).anchor or dossier).free / 1e9, 1)
    except OSError:
        disque = None
    return {"cartes": cartes, "carte_go": round(sum(c["memoire_go"] for c in cartes), 1),
            "memoire_pc_go": round(m.total / 2**30, 1), "memoire_pc_libre_go": round(m.libre / 2**30, 1),
            "dossier_ia": dossier, "disque_libre_go": disque}


def compatibilite(poids_go, mat, ident=""):
    """'carte' (rapide), 'partage' (déborde sur la mémoire du PC : lente) ou 'trop_gros'.
    Les IA « MoE » (ex. 35b-a3b : seuls 3B travaillent à la fois) supportent bien d'occuper la mémoire du PC."""
    besoin = poids_go * 1.15 + 1.0
    if mat["carte_go"] and besoin <= mat["carte_go"] * 0.95:
        return "carte"
    moe = bool(re.search(r"(^|[-:])a\d+(\.\d+)?b($|[^a-z0-9])", ident))
    if besoin <= mat["carte_go"] + mat["memoire_pc_go"] * (0.8 if moe else 0.5):
        return "partage"
    return "trop_gros"


# ---------------------------------------------------------------- liste en ligne
def _lire(url, accept=None, delai=20):
    req = urllib.request.Request(url, headers={**ENTETES, **({"Accept": accept} if accept else {})})
    return urllib.request.urlopen(req, timeout=delai).read()


def _texte(html):
    return unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))).strip()


def lire_bibliotheque():
    html = _lire("https://ollama.com/library?sort=popular").decode("utf-8", "replace")
    sortie = []
    for rang, bloc in enumerate(re.findall(r'(<li[^>]*>\s*<a href="/library/[^"]+".*?</li>)', html, re.S)):
        nom = re.search(r'href="/library/([^"]+)"', bloc).group(1)
        desc = re.search(r'<p class="max-w-lg[^"]*"[^>]*>(.*?)</p>', bloc, re.S)
        capacites = [c.strip() for c in re.findall(r'bg-indigo-50[^>]*>([^<]+)<', bloc)]
        etiquettes = [t.strip() for t in re.findall(r'bg-\[#ddf4ff\][^>]*>([^<]+)<', bloc)]
        texte = _texte(bloc)
        telech = re.search(r"([\d.,]+[KMB]?)\s*Pulls", texte)
        maj = texte.rsplit("Updated", 1)[-1].strip() if "Updated" in texte else ""   # le dernier : la description peut aussi dire « Updated »
        sortie.append({"nom": nom, "description": _texte(desc.group(1)) if desc else "", "capacites": capacites,
                       "etiquettes": etiquettes, "telechargements": telech.group(1) if telech else "",
                       "mise_a_jour": maj.replace(" ago", "").replace("years", "ans").replace("year", "an")
                                         .replace("months", "mois").replace("month", "mois").replace("weeks", "semaines")
                                         .replace("week", "semaine").replace("days", "jours").replace("day", "jour"), "rang": rang})
    return sortie


def poids(nom, etiquette):
    """Poids exact (octets) d'une variante, lu dans le manifeste du registre officiel."""
    cle = f"{nom}:{etiquette}"
    if cle in TAILLES:
        return TAILLES[cle]
    try:
        man = json.loads(_lire(f"https://registry.ollama.ai/v2/library/{nom}/manifests/{etiquette}",
                               "application/vnd.docker.distribution.manifest.v2+json", 15))
        TAILLES[cle] = sum(l.get("size", 0) for l in man.get("layers", []))
    except Exception:
        TAILLES[cle] = None
    return TAILLES[cle]


def installes():
    try:
        rep = json.loads(urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5).read())
        return {m["name"]: m.get("size", 0) for m in rep.get("models", [])}
    except Exception:
        return {}


def catalogue_en_ligne(forcer=False, combien=80):
    """Les `combien` IA les plus populaires, chaque variante avec poids exact et compatibilité avec CE PC."""
    with _VERROU:
        if forcer or not CACHE["liste"] or time.time() - CACHE["quand"] > 6 * 3600:
            CACHE["liste"] = lire_bibliotheque()
            CACHE["quand"] = time.time()
        liste = [m for m in CACHE["liste"] if "embedding" not in m["capacites"]][:combien]
    mat = materiel()
    a_mesurer = [(m["nom"], t) for m in liste for t in (m["etiquettes"] or ["latest"])]
    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(lambda x: poids(*x), a_mesurer))
    deja = installes()
    for m in liste:
        variantes = []
        for t in m["etiquettes"] or ["latest"]:
            o = TAILLES.get(f"{m['nom']}:{t}")
            if not o:
                continue          # variante seulement « cloud » ou introuvable : on ne la propose pas
            go = round(o / 1e9, 1)
            variantes.append({"etiquette": t, "id": f"{m['nom']}:{t}", "poids_go": go,
                              "compatibilite": compatibilite(go, mat, t), "installee": f"{m['nom']}:{t}" in deja})
        m["variantes"] = variantes
    return {"materiel": mat, "modeles": [m for m in liste if m["variantes"]],
            "actualise": time.strftime("%d/%m/%Y %H:%M", time.localtime(CACHE["quand"]))}


# ---------------------------------------------------------------- configuration conseillée
def anciennete_jours(texte):
    m = re.match(r"(\d+)\s*(jour|semaine|mois|an)", texte or "")
    if not m:
        return 0 if texte else 9999
    return int(m.group(1)) * {"jour": 1, "semaine": 7, "mois": 30, "an": 365}[m.group(2)]


def poids_milliards(etiquette):
    m = re.search(r"(\d+(?:\.\d+)?)\s*([bm])", etiquette)
    return (float(m.group(1)) / (1000 if m.group(2) == "m" else 1)) if m else 0


# Ce que demande chaque rôle. « obligatoire » : sans lui Oroom ne marche pas.
# « conseille » : ajouté à la configuration conseillée ; les autres restent désactivés (téléchargement plus léger).
RECETTES = {
    "aiguilleur": {"titre": "Aiguilleur", "caps": {"tools"}, "taille": (1.5, 4.5), "poids_max": 3.5, "obligatoire": True,
                   "pourquoi": "petite et rapide : elle tourne sur le processeur pour choisir l'IA de chaque question"},
    "redaction": {"titre": "IA du quotidien", "caps": {"vision", "tools"}, "plus_grosse": True, "obligatoire": True,
                  "pourquoi": "la plus grosse IA récente qui tient sur ta carte, qui voit les images et sait utiliser des outils"},
    "agent": {"titre": "Agent", "meme_que": "redaction", "obligatoire": True,
              "pourquoi": "la même que l'IA du quotidien : une seule IA en mémoire, donc plus rapide"},
    "rapide": {"titre": "L'éclair", "caps": {"tools"}, "taille": (2.5, 5), "poids_max": 4.0, "conseille": True,
               "pourquoi": "petite IA pour les questions simples, réponses quasi instantanées"},
    "reflexion": {"titre": "La stratège", "caps": {"thinking", "tools"}, "plus_grosse": True, "autre_que": "redaction", "conseille": True,
                  "pourquoi": "réfléchit avant de répondre, pour comparer et décider"},
    "code": {"titre": "La technicienne", "mots": ("coder", "code", "devstral"), "plus_grosse": True,
             "pourquoi": "spécialisée dans le code"},
    "redaction_soignee": {"titre": "La plume", "caps": {"vision", "tools"}, "plus_grosse": True, "partage": True, "autre_que": "redaction",
                          "pourquoi": "plus grosse (déborde sur la mémoire du PC) : plus lente, plus soignée"},
    "logique": {"titre": "La logicienne", "caps": {"thinking"}, "taille": (6, 10),
                "pourquoi": "calculs et problèmes logiques"},
    "legere": {"titre": "La légère", "caps": {"vision"}, "taille": (1, 3),
               "pourquoi": "toute petite, pour un PC sans carte graphique"},
}
RECENTE_JOURS = 240


def recommander(donnees, installees=None):
    """Pour chaque rôle : l'IA conseillée sur CE PC (familles récentes, populaires, qui tiennent sur la carte)."""
    installees = installees or {}
    familles = [m for m in donnees["modeles"] if anciennete_jours(m["mise_a_jour"]) <= RECENTE_JOURS]
    sans_carte = not donnees.get("materiel", {}).get("carte_go")   # pas de carte : tout tourne sur le processeur
    choisis, sortie = {}, []
    for role, r in RECETTES.items():
        choix = None
        if r.get("meme_que"):
            choix = choisis.get(r["meme_que"])
        else:
            for m in familles:   # déjà triées par popularité
                if r.get("caps") and not r["caps"] <= set(m["capacites"]):
                    continue
                if r.get("mots") and not any(w in m["nom"] for w in r["mots"]):
                    continue
                if sans_carte:   # processeur seul : petites IA uniquement (plus de 5 Go = trop lent)
                    ok = [v for v in m["variantes"] if v["compatibilite"] != "trop_gros" and v["poids_go"] <= 5]
                else:
                    ok = [v for v in m["variantes"]
                          if v["compatibilite"] == "carte" or (r.get("partage") and v["compatibilite"] == "partage")]
                if "taille" in r:
                    ok = [v for v in ok if r["taille"][0] <= poids_milliards(v["etiquette"]) <= r["taille"][1]]
                if "poids_max" in r:
                    ok = [v for v in ok if v["poids_go"] <= r["poids_max"]]
                autre = choisis.get(r.get("autre_que", ""))
                if autre and r.get("partage"):          # la plume : plus grosse que l'IA du quotidien
                    ok = [v for v in ok if v["poids_go"] > autre["poids_go"]]
                elif autre and m["nom"] == autre["famille"]:
                    continue                             # un deuxième avis : une autre famille d'IA
                if r.get("partage") and not sans_carte:
                    ok = [v for v in ok if v["compatibilite"] == "partage"] or []
                if ok:
                    v = max(ok, key=lambda v: v["poids_go"]) if r.get("plus_grosse") or r.get("partage") else min(ok, key=lambda v: v["poids_go"])
                    choix = {**v, "famille": m["nom"]}
                    break
        if choix:
            choisis[role] = choix
        actif = bool(choix) and (r.get("obligatoire") or r.get("conseille"))
        sortie.append({"role": role, "titre": r["titre"], "obligatoire": bool(r.get("obligatoire")), "actif": actif,
                       "id": choix["id"] if choix else None, "poids_go": choix["poids_go"] if choix else 0,
                       "installee": bool(choix) and choix["id"] in installees, "pourquoi": r["pourquoi"]})
    a_telecharger = {x["id"]: x["poids_go"] for x in sortie if x["actif"] and not x["installee"]}
    return {"roles": sortie, "a_telecharger_go": round(sum(a_telecharger.values()), 1), "a_telecharger": sorted(a_telecharger)}


def capacites_installee(nom):
    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/show", data=json.dumps({"model": nom}).encode(),
                                     headers={"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req, timeout=10).read()).get("capabilities", [])
    except Exception:
        return []


def liste_installees():
    """IA déjà sur le disque, avec leurs capacités (pour choisir l'IA de l'agent, supprimer…)."""
    deja = installes()
    with ThreadPoolExecutor(max_workers=6) as pool:
        caps = dict(zip(deja, pool.map(capacites_installee, deja)))
    mat = materiel()
    return [{"id": n, "poids_go": round(o / 1e9, 1), "capacites": caps.get(n, []),
             "compatibilite": compatibilite(o / 1e9, mat, n)} for n, o in sorted(deja.items())]
