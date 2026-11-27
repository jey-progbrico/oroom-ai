"""Connecteurs MCP EN LIGNE (ex. Notion) : « Se connecter » dans le navigateur, puis outils utilisés par l'agent.

Connexion (OAuth 2.1, standard MCP) :
  1. Oroom lit l'adresse de connexion publiée par le service (.well-known) ;
  2. il s'inscrit tout seul comme application (inscription dynamique : rien à créer chez le service) ;
  3. le navigateur s'ouvre sur la page du service : l'utilisateur clique « Autoriser » ;
  4. le service renvoie le navigateur vers un petit récepteur local (127.0.0.1, port au hasard, une seule requête) ;
  5. Oroom échange ce code contre une clé d'accès (vérifiée par PKCE), rangée chiffrée par Windows (coffre.py).
Aucun mot de passe n'est vu par Oroom : l'utilisateur se connecte sur le site du service lui-même.

Échanges : JSON-RPC en HTTP (« Streamable HTTP »), réponses JSON ou flux SSE, clé renouvelée seule quand elle expire.
"""
import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import coffre

VERSION_PROTOCOLE = "2025-06-18"
AGENT = {"User-Agent": "Oroom/1.0"}


def _json(url, donnees=None, entetes=None, formulaire=False, delai=20):
    corps = None
    h = {**AGENT, "Accept": "application/json", **(entetes or {})}
    if donnees is not None:
        if formulaire:
            corps = urllib.parse.urlencode(donnees).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            corps = json.dumps(donnees).encode()
            h["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, corps, h), timeout=delai) as r:
        return json.loads(r.read() or b"{}")


def decouvrir(url_mcp):
    """Adresses de connexion publiées par le service (RFC 9728 puis RFC 8414)."""
    p = urllib.parse.urlparse(url_mcp)
    origine = f"{p.scheme}://{p.netloc}"
    try:
        ressource = _json(f"{origine}/.well-known/oauth-protected-resource{p.path}")
    except Exception:
        ressource = _json(f"{origine}/.well-known/oauth-protected-resource")
    serveur = ressource["authorization_servers"][0].rstrip("/")
    return _json(f"{serveur}/.well-known/oauth-authorization-server"), ressource.get("scopes_supported") or []


PAGE_RETOUR = """<!doctype html><meta charset="utf-8"><title>Oroom</title>
<body style="font-family:Segoe UI,sans-serif;background:#1e1e1e;color:#ddd;display:grid;place-items:center;height:90vh">
<div style="text-align:center"><h2>{titre}</h2><p>{texte}</p></div></body>"""


def connecter(url_mcp, nom_service, delai=300):
    """Ouvre la page d'autorisation du service et attend le retour. Renvoie les jetons (à chiffrer)."""
    meta, portees = decouvrir(url_mcp)
    recu = {}
    fini = threading.Event()

    class Recepteur(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if not urllib.parse.urlparse(self.path).path.startswith("/retour"):
                self.send_response(404)
                self.end_headers()
                return
            recu.update({k: v[0] for k, v in q.items()})
            ok = "code" in recu and recu.get("state") == etat
            page = PAGE_RETOUR.format(titre=f"✓ Oroom est connecté à {nom_service}" if ok else "Connexion annulée",
                                      texte="Tu peux fermer cet onglet et revenir dans Oroom." if ok
                                      else "Reviens dans Oroom et réessaie si besoin.")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(page.encode("utf-8"))
            fini.set()

        def log_message(self, *a):
            pass

    recepteur = HTTPServer(("127.0.0.1", 0), Recepteur)
    retour = f"http://127.0.0.1:{recepteur.server_address[1]}/retour"
    threading.Thread(target=recepteur.serve_forever, daemon=True).start()
    try:
        inscription = _json(meta["registration_endpoint"], {
            "client_name": "Oroom", "redirect_uris": [retour], "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"], "token_endpoint_auth_method": "none"})
        client_id = inscription["client_id"]
        verificateur = secrets.token_urlsafe(64)
        defi = base64.urlsafe_b64encode(hashlib.sha256(verificateur.encode()).digest()).rstrip(b"=").decode()
        etat = secrets.token_urlsafe(16)
        params = {"response_type": "code", "client_id": client_id, "redirect_uri": retour, "code_challenge": defi,
                  "code_challenge_method": "S256", "state": etat, "resource": url_mcp}
        if "default" in portees:
            params["scope"] = "default"
        webbrowser.open(meta["authorization_endpoint"] + "?" + urllib.parse.urlencode(params))
        if not fini.wait(delai):
            raise RuntimeError("pas de réponse du navigateur après 5 minutes : réessaie")
        if recu.get("error"):
            raise RuntimeError("autorisation refusée" + (f" ({recu.get('error_description') or recu['error']})"))
        if recu.get("state") != etat or "code" not in recu:
            raise RuntimeError("réponse du navigateur incomplète : réessaie")
        jetons = _json(meta["token_endpoint"], {"grant_type": "authorization_code", "code": recu["code"], "redirect_uri": retour,
                                               "client_id": client_id, "code_verifier": verificateur, "resource": url_mcp},
                       formulaire=True)
    finally:
        recepteur.shutdown()
        recepteur.server_close()
    return {"client_id": client_id, "token_endpoint": meta["token_endpoint"], "acces": jetons["access_token"],
            "renouvellement": jetons.get("refresh_token", ""), "expire": time.time() + int(jetons.get("expires_in", 3600))}


# ---------------------------------------------------------------- connexion « par code » (GitHub : flux de l'appareil)
# Pour les services sans inscription automatique : Oroom est déclaré UNE fois chez le service (identifiant public,
# aucun secret). L'utilisateur recopie un code de 8 caractères sur la page du service, puis clique « Autoriser ».
def appareil_debut(client_id, portees, url_code):
    d = _json(url_code, {"client_id": client_id, "scope": " ".join(portees)}, formulaire=True)
    if "device_code" not in d:
        raise RuntimeError(d.get("error_description") or d.get("error") or "le service refuse la connexion")
    webbrowser.open(d["verification_uri"])
    return d


def appareil_attendre(client_id, debut, url_jeton, delai=900):
    pause, fin = int(debut.get("interval", 5)), time.time() + min(delai, int(debut.get("expires_in", 900)))
    while time.time() < fin:
        time.sleep(pause)
        r = _json(url_jeton, {"client_id": client_id, "device_code": debut["device_code"],
                              "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}, formulaire=True)
        if "access_token" in r:
            return {"client_id": client_id, "token_endpoint": url_jeton, "acces": r["access_token"],
                    "renouvellement": r.get("refresh_token", ""),
                    "expire": time.time() + int(r["expires_in"]) if r.get("expires_in") else 1e12}
        erreur = r.get("error")
        if erreur == "slow_down":
            pause += 5
        elif erreur == "access_denied":
            raise RuntimeError("autorisation refusée sur la page du service")
        elif erreur == "expired_token":
            break
        elif erreur != "authorization_pending":
            raise RuntimeError(r.get("error_description") or erreur or "réponse inattendue du service")
    raise RuntimeError("le code a expiré (15 minutes) : recommence")


class ClientDistant:
    """Même forme qu'un client MCP local (connecteurs.Client) : outils, erreur, demarrer(), appeler(), vivant(), arreter()."""

    def __init__(self, nom, conf, enregistrer=None):
        self.nom, self.conf, self.erreur = nom, conf, None
        self.enregistrer = enregistrer        # fonction(conf) : garde les jetons renouvelés
        self.outils, self.sans_accord, self.session, self.pret = [], set(), None, False
        self.suivant, self.verrou = 0, threading.Lock()

    # -------------------------------------------------- jetons
    def _jetons(self):
        return json.loads(coffre.dechiffrer(self.conf["secret"]))

    def _renouveler(self):
        j = self._jetons()
        if not j.get("renouvellement"):
            raise RuntimeError(f"la connexion à {self.nom} a expiré : clique « Déconnecter » puis reconnecte-toi")
        try:
            n = _json(j["token_endpoint"], {"grant_type": "refresh_token", "refresh_token": j["renouvellement"],
                                            "client_id": j["client_id"], "resource": self.conf["url"]}, formulaire=True)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"la connexion à {self.nom} a expiré : clique « Déconnecter » puis reconnecte-toi") from e
        j.update({"acces": n["access_token"], "renouvellement": n.get("refresh_token") or j["renouvellement"],
                  "expire": time.time() + int(n.get("expires_in", 3600))})
        self.conf["secret"] = coffre.chiffrer(json.dumps(j))
        if self.enregistrer:
            self.enregistrer(self.conf)

    # -------------------------------------------------- échanges
    def _envoyer(self, message, deja_renouvele=False):
        j = self._jetons()
        if j.get("expire", 0) < time.time() + 60 and not deja_renouvele:
            self._renouveler()
            j = self._jetons()
        h = {**AGENT, "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
             "Authorization": f"Bearer {j['acces']}", "MCP-Protocol-Version": VERSION_PROTOCOLE}
        if self.session:
            h["Mcp-Session-Id"] = self.session
        try:
            r = urllib.request.urlopen(urllib.request.Request(self.conf["url"], json.dumps(message).encode(), h), timeout=120)
        except urllib.error.HTTPError as e:
            if e.code == 401 and not deja_renouvele:
                self._renouveler()
                return self._envoyer(message, True)
            if e.code == 404 and self.session:   # session oubliée par le service : on recommence proprement
                self.session = None
                raise RuntimeError("session expirée, réessaie") from e
            raise RuntimeError(f"{self.nom} répond {e.code}") from e
        self.session = r.headers.get("Mcp-Session-Id") or self.session
        if "id" not in message:
            return None
        corps = r.read().decode("utf-8", "replace")
        if "text/event-stream" in r.headers.get("Content-Type", ""):
            for ligne in corps.splitlines():
                if ligne.startswith("data:"):
                    try:
                        m = json.loads(ligne[5:].strip())
                    except ValueError:
                        continue
                    if m.get("id") == message["id"]:
                        return m
            raise RuntimeError(f"pas de réponse de {self.nom}")
        return json.loads(corps)

    def requete(self, methode, params):
        with self.verrou:
            self.suivant += 1
            ident = self.suivant
        rep = self._envoyer({"jsonrpc": "2.0", "id": ident, "method": methode, "params": params})
        if "error" in rep:
            raise RuntimeError(rep["error"].get("message", str(rep["error"])))
        return rep.get("result", {})

    def demarrer(self):
        self.session = None
        self.requete("initialize", {"protocolVersion": VERSION_PROTOCOLE, "capabilities": {},
                                    "clientInfo": {"name": "oroom", "version": "1.0"}})
        self._envoyer({"jsonrpc": "2.0", "method": "notifications/initialized"})
        outils, curseur = [], None
        for _ in range(10):
            r = self.requete("tools/list", {"cursor": curseur} if curseur else {})
            outils += r.get("tools", [])
            curseur = r.get("nextCursor")
            if not curseur:
                break
        if self.conf.get("outils"):   # sélection des outils utiles (une IA locale se perd avec trop d'outils)
            outils = [o for o in outils if o["name"] in self.conf["outils"]]
        self.outils = outils
        # lectures (annoncées par le service) : sans fenêtre d'accord ; tout ce qui écrit reste montré avant
        self.sans_accord = {o["name"] for o in outils if (o.get("annotations") or {}).get("readOnlyHint")}
        self.pret = True
        return outils

    def appeler(self, outil, arguments, delai=120):
        try:
            r = self.requete("tools/call", {"name": outil, "arguments": arguments or {}})
        except RuntimeError as e:
            return f"ERREUR : {e}"
        morceaux = [c["text"] if c.get("type") == "text" else f"[{c.get('type')}]" for c in r.get("content", [])]
        texte = "\n".join(morceaux) or json.dumps(r.get("structuredContent", {}), ensure_ascii=False)
        return ("ERREUR : " if r.get("isError") else "") + texte

    def vivant(self):
        return self.pret

    def arreter(self):
        self.pret = False
