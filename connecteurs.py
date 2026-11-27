"""Connecteurs MCP (Model Context Protocol) : brancher des outils externes à l'agent.

Chaque connecteur est un petit programme (souvent lancé par `npx` ou `uvx`) qui parle MCP sur son
entrée / sortie standard. Oroom le démarre caché, lui demande sa liste d'outils et les donne à
l'agent sous le nom `mcp__<connecteur>__<outil>`.

Sécurité :
  - les connecteurs sont déclarés dans config/mcp.json (hors Git : il peut contenir des clés) ;
  - par défaut, CHAQUE appel d'un outil MCP est montré à l'utilisateur pour accord (réglable par connecteur) ;
  - tous les connecteurs sont rattachés à un « job » Windows : si le serveur d'Oroom s'arrête,
    Windows les arrête aussi (aucun programme orphelin).
"""
import ctypes
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

RACINE = Path(__file__).resolve().parent
FICHIER = RACINE / "config" / "mcp.json"
SANS_FENETRE = 0x08000000
VERSION_PROTOCOLE = "2025-06-18"


# ---------------------------------------------------------------- job Windows « tout s'arrête avec moi »
class _Job:
    def __init__(self):
        self.poignee = None
        try:
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self.k32 = k32
            self.poignee = k32.CreateJobObjectW(None, None)

            class LIMITES(ctypes.Structure):
                _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", ctypes.c_uint32),
                            ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", ctypes.c_uint32),
                            ("f", ctypes.c_size_t), ("g", ctypes.c_uint32), ("h", ctypes.c_uint32)]

            class ES(ctypes.Structure):
                _fields_ = [("r", ctypes.c_uint64 * 6)]

            class ETENDU(ctypes.Structure):
                _fields_ = [("base", LIMITES), ("io", ES), ("p1", ctypes.c_size_t), ("p2", ctypes.c_size_t),
                            ("p3", ctypes.c_size_t), ("p4", ctypes.c_size_t)]

            info = ETENDU()
            info.base.LimitFlags = 0x2000   # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            k32.SetInformationJobObject(self.poignee, 9, ctypes.byref(info), ctypes.sizeof(info))
        except Exception:
            self.poignee = None

    def rattacher(self, processus):
        if self.poignee:
            try:
                self.k32.AssignProcessToJobObject(self.poignee, int(processus._handle))
            except Exception:
                pass


JOB = _Job()


# ---------------------------------------------------------------- configuration
def lire_config():
    if not FICHIER.exists():
        return {"serveurs": {}}
    try:
        return json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"serveurs": {}}


def ecrire_config(conf):
    FICHIER.parent.mkdir(exist_ok=True)
    tmp = FICHIER.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(conf, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, FICHIER)


def nom_valide(nom):
    return re.sub(r"[^a-z0-9_]", "_", nom.strip().lower())[:24].strip("_")


# ---------------------------------------------------------------- client MCP (JSON-RPC ligne par ligne)
class Client:
    def __init__(self, nom, conf):
        self.nom, self.conf = nom, conf
        self.processus = None
        self.outils = []
        self.erreur = None
        self.attente = {}
        self.suivant = 0
        self.verrou = threading.Lock()
        self.journal = []

    def demarrer(self, delai=60):
        commande = self.conf.get("commande", "").strip()
        exe = shutil.which(commande) or commande
        env = {**os.environ, **{k: str(v) for k, v in (self.conf.get("env") or {}).items()}}
        self.processus = subprocess.Popen(
            [exe, *self.conf.get("arguments", [])], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env=env, creationflags=SANS_FENETRE, cwd=self.conf.get("dossier") or None)
        JOB.rattacher(self.processus)
        threading.Thread(target=self._lire, daemon=True).start()
        threading.Thread(target=self._lire_erreurs, daemon=True).start()
        self.requete("initialize", {"protocolVersion": VERSION_PROTOCOLE, "capabilities": {},
                                    "clientInfo": {"name": "oroom", "version": "1.0"}}, delai)
        self.notifier("notifications/initialized")
        self.outils = self.requete("tools/list", {}, 30).get("tools", [])
        return self.outils

    def _lire(self):
        for ligne in self.processus.stdout:
            try:
                msg = json.loads(ligne)
            except ValueError:
                continue
            if "id" in msg and msg["id"] in self.attente:
                boite = self.attente[msg["id"]]
                boite["reponse"] = msg
                boite["evenement"].set()
        for boite in list(self.attente.values()):   # le programme s'est arrêté
            boite["evenement"].set()

    def _lire_erreurs(self):
        for ligne in self.processus.stderr:
            self.journal = (self.journal + [ligne.decode("utf-8", "replace").rstrip()])[-30:]

    def envoyer(self, obj):
        with self.verrou:
            self.processus.stdin.write((json.dumps(obj) + "\n").encode())
            self.processus.stdin.flush()

    def notifier(self, methode, params=None):
        self.envoyer({"jsonrpc": "2.0", "method": methode, **({"params": params} if params else {})})

    def requete(self, methode, params, delai=120):
        with self.verrou:
            self.suivant += 1
            ident = self.suivant
        boite = {"evenement": threading.Event(), "reponse": None}
        self.attente[ident] = boite
        self.envoyer({"jsonrpc": "2.0", "id": ident, "method": methode, "params": params})
        boite["evenement"].wait(delai)
        self.attente.pop(ident, None)
        rep = boite["reponse"]
        if rep is None:
            fin = " / ".join(self.journal[-3:])
            raise RuntimeError(f"pas de réponse de « {self.nom} »" + (f" ({fin})" if fin else ""))
        if "error" in rep:
            raise RuntimeError(rep["error"].get("message", str(rep["error"])))
        return rep.get("result", {})

    def appeler(self, outil, arguments, delai=120):
        r = self.requete("tools/call", {"name": outil, "arguments": arguments or {}}, delai)
        morceaux = []
        for c in r.get("content", []):
            if c.get("type") == "text":
                morceaux.append(c["text"])
            elif c.get("type") == "resource":
                morceaux.append(c.get("resource", {}).get("text", "[ressource]"))
            else:
                morceaux.append(f"[{c.get('type')}]")
        texte = "\n".join(morceaux) or json.dumps(r.get("structuredContent", {}), ensure_ascii=False)
        return ("ERREUR : " if r.get("isError") else "") + texte

    def vivant(self):
        return self.processus is not None and self.processus.poll() is None

    def arreter(self):
        if self.processus and self.processus.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.processus.pid)],
                           capture_output=True, creationflags=SANS_FENETRE)


# ---------------------------------------------------------------- gestionnaire
CLIENTS = {}
_VERROU = threading.Lock()


def client(nom):
    """Démarre le connecteur au besoin (une seule fois) et le renvoie."""
    with _VERROU:
        c = CLIENTS.get(nom)
        if c and c.vivant():
            return c
        conf = lire_config()["serveurs"].get(nom)
        if not conf:
            raise KeyError(nom)
        if conf.get("distant"):   # service en ligne (Notion…) : connexion par le navigateur, échanges HTTP (distant.py)
            import distant
            c = distant.ClientDistant(nom, conf, enregistrer=lambda n, nom=nom: _garder_secret(nom, n["secret"]))
        elif conf.get("integre"):   # Mail, Agenda… codés dans Oroom (integres.py) : rien à lancer
            import integres
            c = integres.creer(nom, conf)
        else:
            c = Client(nom, conf)
        CLIENTS[nom] = c
    try:
        c.demarrer()
        c.erreur = None
    except Exception as e:
        c.erreur = str(e)
        c.arreter()
    return c


def _garder_secret(nom, secret):
    """Jetons renouvelés par un service en ligne : on garde la nouvelle version (chiffrée)."""
    with _VERROU_CONFIG:
        conf = lire_config()
        if nom in conf.get("serveurs", {}):
            conf["serveurs"][nom]["secret"] = secret
            ecrire_config(conf)


_VERROU_CONFIG = threading.Lock()


def arreter(nom):
    c = CLIENTS.pop(nom, None)
    if c:
        c.arreter()


def etat():
    """Liste des connecteurs pour l'écran Paramètres (sans les valeurs des variables d'environnement)."""
    sortie = []
    for nom, conf in lire_config()["serveurs"].items():
        c = CLIENTS.get(nom)
        sortie.append({
            "nom": nom, "integre": conf.get("integre", ""), "compte": (conf.get("compte") or {}).get("adresse", ""),
            "commande": conf.get("commande", ""), "arguments": conf.get("arguments", []),
            "variables": sorted((conf.get("env") or {}).keys()), "actif": conf.get("actif", True),
            "demander_accord": conf.get("demander_accord", True), "description": conf.get("description", ""),
            "demarre": bool(c and c.vivant()), "erreur": c.erreur if c else None,
            "outils": [{"nom": o["name"], "description": (o.get("description") or "")[:200]} for o in (c.outils if c else [])],
        })
    return sortie


def outils_pour_agent(max_outils=24):
    """Outils MCP des connecteurs actifs, au format « tools » d'Ollama (démarre les connecteurs au besoin)."""
    outils, index = [], {}
    for nom, conf in lire_config()["serveurs"].items():
        if not conf.get("actif", True):
            continue
        c = client(nom)
        if c.erreur:
            continue
        lectures = getattr(c, "sans_accord", ())
        for o in sorted(c.outils, key=lambda o: o["name"] not in lectures):   # lectures d'abord si la place manque
            if len(outils) >= max_outils:
                break
            cle = f"mcp__{nom}__{re.sub(r'[^A-Za-z0-9_]', '_', o['name'])}"[:64]
            # lectures d'un connecteur intégré (mails, agenda) : sans fenêtre d'accord ; le reste selon le réglage
            index[cle] = (nom, o["name"], conf.get("demander_accord", True) and o["name"] not in getattr(c, "sans_accord", ()))
            schema = o.get("inputSchema") or {"type": "object", "properties": {}}
            outils.append({"type": "function", "function": {
                "name": cle, "description": f"[Connecteur {nom}] " + (o.get("description") or o["name"])[:600],
                "parameters": schema}})
    return outils, index
