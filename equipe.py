"""Mode « 👥 Équipe » : un agent façon Claude Code, animé par 5 personnages.

L'IA (réglée dans config/agent.json) enchaîne seule des actions avec de VRAIS outils :
  - sans demander : explorer un dossier, chercher des fichiers, lire un fichier (texte, PDF, Excel, Word…),
    chercher sur Internet, lire une page web ;
  - APRÈS VALIDATION de l'utilisateur (bouton Accepter / Refuser) : modifier un fichier (remplacement exact),
    créer ou réécrire un fichier, lancer une commande PowerShell.
Toutes les écritures passent par ecrire() du serveur : copie de secours, zones protégées (Factures, Devis,
VISION, .git), système et secrets invisibles.

Chaque action fait bouger le personnage qui « s'en occupe » dans la scène :
  Capitaine (réfléchit au bureau) · Pixel (fichiers, archives) · Nova (Internet, portail) ·
  Bolt (commandes, terminaux) · Plume (écrit les modifications et la réponse finale, atelier).
"""
import json
import re
import subprocess
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RACINE = Path(__file__).resolve().parent
AGENTS = {
    "capitaine": {"nom": "Capitaine", "role": "réfléchit et décide de la prochaine action"},
    "archiviste": {"nom": "Pixel", "role": "explore, cherche et lit les fichiers"},
    "eclaireur": {"nom": "Nova", "role": "cherche sur Internet"},
    "analyste": {"nom": "Bolt", "role": "lance les commandes (avec ton accord)"},
    "redactrice": {"nom": "Plume", "role": "écrit les modifications (avec ton accord) et la réponse"},
}
VALIDATIONS = {}   # id → {"evenement": threading.Event, "accepte": bool, "texte": plan corrigé} ; rempli par POST /api/valider
PRECISIONS = {}   # mission → [textes] : ce que l'utilisateur ajoute pendant que l'agent travaille (POST /api/precision)
VERROU_PRECISIONS = threading.Lock()
CONSIGNE_PLAN = (
    "PHASE DE PRÉPARATION — tu ne modifies AUCUN fichier et ne lances AUCUNE commande pour l'instant "
    "(outils disponibles : lecture, Internet, et les connecteurs s'il y en a).\n"
    "0. Tu ne connais PAS le contenu du PC. Si la tâche parle d'un dossier, d'un fichier ou de ce qu'il contient, "
    "ouvre-le D'ABORD avec les outils (lister_dossier, chercher_fichiers, lire_fichier) : n'invente jamais un nom de fichier ni un contenu.\n"
    "1. Si la tâche est une simple question, un résumé ou une recherche SANS aucun fichier à modifier ni commande à lancer : "
    "utilise les outils utiles (dont les connecteurs) puis réponds directement, normalement.\n"
    "2. Sinon : explore juste ce qu'il faut pour savoir QUELS fichiers sont concernés (chemins exacts), puis réponds avec un plan, "
    "dans ce format exact :\n"
    "PLAN\n1. … (action concrète, avec le chemin complet du fichier ou la commande)\n2. …\n"
    "3 à 7 étapes maximum, une ligne chacune, en français simple. Rien d'autre après le plan.\n"
    "3. Si la conversation contient déjà un PLAN proposé et que l'utilisateur te demande maintenant de le lancer "
    "(« vas-y », « ok », « lance-le »…) : reprends CE plan tel quel (ligne PLAN puis ses étapes), sans tout réexplorer.")
# La tâche parle du contenu du PC (dossier, fichier, document, chemin, nom avec extension…) : l'agent doit ouvrir avant de répondre.
PARLE_DU_PC = re.compile(r"\b(dossiers?|fichiers?|r[ée]pertoires?|documents?|brouillons?|second cerveau|disque|bureau|t[ée]l[ée]chargements|"
                         r"mes (notes|projets|photos)|ce qu'il y a dans|contenu de)\b|[a-z]:\\|\.\w{2,4}\b", re.I)
COMMANDES_INTERDITES = re.compile(
    r"(format\s+[a-z]:|remove-item\s+[a-z]:\\?\s*-recurse|rm\s+-rf\s+/|del\s+/s|rd\s+/s\s+[a-z]:\\?$|diskpart|bcdedit|"
    r"reg\s+(add|delete)|set-itemproperty\s+hklm|shutdown|restart-computer|stop-computer|cipher\s+/w|vssadmin|"
    r"invoke-webrequest.+\|\s*iex|iex\s*\(|downloadstring|set-executionpolicy|net\s+user|takeown|icacls)", re.I)


def config():
    return json.loads((RACINE / "config" / "agent.json").read_text(encoding="utf-8"))


# Permission de chaque outil : « libre » (sans demander), « accord » (fenêtre ✋), « jamais » (outil retiré à l'agent).
# Les commandes ne peuvent jamais être « libres » : une commande ne se rattrape pas (pas de copie de secours).
PERMISSIONS_DEFAUT = {"lister_dossier": "libre", "chercher_fichiers": "libre", "lire_fichier": "libre",
                      "chercher_internet": "libre", "lire_page_web": "libre",
                      "remplacer_texte": "accord", "ecrire_fichier": "accord", "executer_commande": "accord"}
JAMAIS_LIBRE = {"executer_commande"}


def permissions(conf=None):
    p = {**PERMISSIONS_DEFAUT, **((conf or config()).get("permissions") or {})}
    for o in JAMAIS_LIBRE:
        if p.get(o) == "libre":
            p[o] = "accord"
    return p


def outil(nom, description, proprietes, requis):
    return {"type": "function", "function": {"name": nom, "description": description,
            "parameters": {"type": "object", "properties": proprietes, "required": requis}}}


CHEMIN = {"type": "string", "description": "chemin complet Windows, ex. D:\\Documents\\projet\\fichier.md"}
OUTILS = [
    outil("lister_dossier", "Liste le contenu d'un dossier (sous-dossiers et fichiers).", {"chemin": CHEMIN}, ["chemin"]),
    outil("chercher_fichiers", "Cherche des fichiers dans un dossier et ses sous-dossiers, par nom et/ou par texte contenu.",
          {"dossier": CHEMIN, "nom": {"type": "string", "description": "morceau du nom de fichier (optionnel)"},
           "texte": {"type": "string", "description": "texte à trouver dans les fichiers texte (optionnel)"}}, ["dossier"]),
    outil("lire_fichier", "Lit un fichier : texte, code, Markdown, PDF, Excel, Word, PowerPoint.", {"chemin": CHEMIN}, ["chemin"]),
    outil("chercher_internet", "Cherche sur Internet et renvoie le texte des meilleures pages avec leurs adresses.",
          {"requete": {"type": "string", "description": "3 à 8 mots-clés"}}, ["requete"]),
    outil("lire_page_web", "Lit le texte d'une page web précise.", {"url": {"type": "string"}}, ["url"]),
    outil("remplacer_texte", "Modifie un fichier existant en remplaçant UN passage exact par un nouveau texte. "
          "Lis le fichier avant. 'ancien' doit être copié à l'identique et n'apparaître qu'une fois. "
          "L'utilisateur valide avant l'enregistrement.",
          {"chemin": CHEMIN, "ancien": {"type": "string"}, "nouveau": {"type": "string"}}, ["chemin", "ancien", "nouveau"]),
    outil("ecrire_fichier", "Crée un nouveau fichier texte (ou réécrit entièrement un petit fichier). L'utilisateur valide avant.",
          {"chemin": CHEMIN, "contenu": {"type": "string"}}, ["chemin", "contenu"]),
    outil("executer_commande", "Lance une commande PowerShell dans un dossier (ex. : git status, npm run build, python script.py). "
          "L'utilisateur valide avant. Jamais de commande destructrice.",
          {"commande": {"type": "string"}, "dossier": CHEMIN}, ["commande", "dossier"]),
]
LECTURE = {"lister_dossier", "chercher_fichiers", "lire_fichier", "chercher_internet", "lire_page_web"}
PERSONNAGE = {"lister_dossier": ("archiviste", "archives", "explore"), "chercher_fichiers": ("archiviste", "archives", "fouille"),
              "lire_fichier": ("archiviste", "archives", "lit"), "chercher_internet": ("eclaireur", "internet", "cherche"),
              "lire_page_web": ("eclaireur", "internet", "lit une page"), "remplacer_texte": ("redactrice", "atelier", "prépare une modification"),
              "ecrire_fichier": ("redactrice", "atelier", "prépare un fichier"), "executer_commande": ("analyste", "terminal", "prépare une commande")}


class Agent:
    def __init__(self, o, emettre):
        self.o = o
        self._emettre = emettre
        self.verrou = threading.Lock()
        self.conf = config()
        self.sources = []
        self.mcp_index = {}           # nom d'outil → (connecteur, outil, accord demandé)
        self.permissions = permissions(self.conf)
        self.outils = [o for o in OUTILS if self.permissions.get(o["function"]["name"]) != "jamais"]
        self.jetons = {"entree": 0, "sortie": 0}
        self.mission = uuid.uuid4().hex[:12]
        with VERROU_PRECISIONS:
            PRECISIONS[self.mission] = []

    def prendre_precisions(self, messages):
        """Précisions envoyées par l'utilisateur depuis l'étape précédente : ajoutées à la conversation de l'agent,
        qui en tient compte dès l'étape suivante, sans repartir de zéro. Renvoie True s'il y en avait."""
        with VERROU_PRECISIONS:
            textes = PRECISIONS.get(self.mission, [])
            if self.mission in PRECISIONS:
                PRECISIONS[self.mission] = []
        if not textes:
            return False
        messages.append({"role": "user", "content": "Précision de l'utilisateur pendant ton travail (tiens-en compte pour la suite, "
                                                    "sans recommencer ce qui est déjà fait) :\n" + "\n".join(textes)})
        self.emettre({"type": "precision_lue", "textes": textes})
        self.etat("capitaine", "bureau", "lit ta précision", textes[-1])
        return True

    def fermer(self):
        """Fin de mission : rend les précisions arrivées trop tard (l'interface les envoie ensuite comme messages)."""
        with VERROU_PRECISIONS:
            return PRECISIONS.pop(self.mission, [])

    def emettre(self, ev):
        with self.verrou:
            self._emettre(ev)

    def attendre_reponse(self, ident, evenement):
        """Attend ta réponse (plan, fichier, commande) sans limite courte : tu peux faire autre chose et revenir.
        Un petit signe de vie part toutes les 30 s ; si la fenêtre est fermée ou « Arrêter » cliqué, il échoue et la
        mission s'arrête proprement. Garde-fou : abandon après `attente_validation_h` heures (12 par défaut)."""
        try:
            fin = time.time() + float(self.conf.get("attente_validation_h", 12)) * 3600
            while not evenement.wait(30):
                if time.time() > fin:
                    break
                self.emettre({"type": "attente", "id": ident})
        finally:
            v = VALIDATIONS.pop(ident, {})   # retiré même si la fenêtre a été fermée (l'erreur remonte alors)
        return v

    def historique_utile(self, historique):
        """La conversation jusqu'ici, des messages les plus récents aux plus anciens, tant qu'elle tient dans environ
        un tiers de la mémoire de travail de l'IA (avant : seulement les 6 derniers messages)."""
        budget = int(self.conf.get("contexte", 16384))      # ≈ 1 caractère par jeton ici, soit ~⅓ de la fenêtre
        garde, total = [], 0
        for m in reversed(historique or []):
            texte = str(m.get("content") or "")
            if len(texte) > 4000:                             # message très long : début et fin
                texte = texte[:2500] + "\n[…]\n" + texte[-1200:]
            if garde and total + len(texte) > budget:
                break
            garde.append({"role": m["role"], "content": texte})
            total += len(texte)
            if len(garde) >= 30:
                break
        while garde and garde[-1]["role"] != "user":          # commencer par une question de l'utilisateur
            garde.pop()
        return list(reversed(garde))

    def etat(self, agent, lieu, action, detail=""):
        self.emettre({"type": "etat", "agent": agent, "lieu": lieu, "action": action, "detail": str(detail)[:160]})

    # ------------------------------------------------------------------ chemins
    def resoudre(self, chemin):
        """Chemin complet → (racine, relatif) via la liste des dossiers connus (le plus précis gagne)."""
        cible = Path(chemin.strip().strip('"')).expanduser()
        tout, _ = self.o["racines"]()
        meilleurs = sorted(((len(str(v["chemin"])), k, v["chemin"]) for k, v in tout.items()
                            if cible.resolve() == v["chemin"] or v["chemin"] in cible.resolve().parents), reverse=True)
        if not meilleurs:
            raise PermissionError("chemin hors des dossiers autorisés")
        _, id_racine, base = meilleurs[0]
        relatif = cible.resolve().relative_to(base).as_posix() if cible.resolve() != base else ""
        self.o["chemin_autorise"](id_racine, relatif)   # vérifie aussi les blocages (système, secrets)
        return id_racine, relatif, cible.resolve()

    # ------------------------------------------------------------------ outils de lecture
    def lister_dossier(self, chemin):
        _, _, d = self.resoudre(chemin)
        _, ignorer = self.o["racines"]()
        lignes = []
        for e in sorted(d.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))[:200]:
            if e.name in ignorer or self.o["est_bloque"](e):
                continue
            lignes.append(("📁 " if e.is_dir() else "📄 ") + e.name + ("" if e.is_dir() else f"  ({e.stat().st_size // 1024 + 1} Ko)"))
        return f"Contenu de {d} :\n" + ("\n".join(lignes) or "(vide)")

    def chercher_fichiers(self, dossier, nom="", texte=""):
        _, _, d = self.resoudre(dossier)
        _, ignorer = self.o["racines"]()
        nom, texte = (nom or "").lower(), (texte or "").lower()
        trouves, fin = [], time.time() + 8
        for f in d.rglob("*"):
            if time.time() > fin or len(trouves) >= 40:
                break
            if any(p in ignorer or p.startswith(".") for p in f.relative_to(d).parts) or not f.is_file() or self.o["est_bloque"](f):
                continue
            if nom and nom not in f.name.lower():
                continue
            if texte:
                if f.suffix.lower() not in (".md", ".txt", ".js", ".ts", ".tsx", ".jsx", ".py", ".json", ".css", ".html", ".csv", ".sql", ".gs", ".yml"):
                    continue
                try:
                    if f.stat().st_size > 400_000 or texte not in f.read_text(encoding="utf-8", errors="ignore").lower():
                        continue
                except OSError:
                    continue
            trouves.append(str(f))
        return "\n".join(trouves) or "Aucun fichier trouvé."

    def lire_fichier(self, chemin):
        _, _, f = self.resoudre(chemin)
        maxi = self.conf["lecture_max_caracteres"]
        if self.o["lecteurs"] and f.suffix.lower() in self.o["lecteurs"].DOCUMENTS:
            texte = self.o["lecteurs"].lire_document(f)["texte"]
        else:
            texte = self.o["lire_texte"](f)
        coupe = f"\n[… fichier coupé : {len(texte)} caractères au total]" if len(texte) > maxi else ""
        return texte[:maxi] + coupe

    def chercher_internet(self, requete):
        pages = self.o["recherche"].lire_pages(self.o["recherche"].chercher(requete))
        with self.verrou:
            self.sources += [{"titre": p["titre"], "url": p["url"]} for p in pages if p["url"] not in {s["url"] for s in self.sources}]
        return "\n\n".join(f"### {p['titre']} — {p['url']}\n{p['texte']}" for p in pages) or "Aucun résultat utile."

    def lire_page_web(self, url):
        page = self.o["recherche"]._lire({"titre": url, "url": url, "extrait": ""})
        with self.verrou:
            self.sources.append({"titre": url, "url": url})
        return page["texte"] or "Page illisible."

    # ------------------------------------------------------------------ outils qui agissent (validation)
    def valider(self, demande):
        qui = {"commande": "analyste", "mcp": "eclaireur", "outil": "archiviste"}.get(demande.get("action"), "redactrice")
        self.etat(qui, "bureau", "attend ta validation", demande.get("nom") or demande.get("commande") or demande.get("outil") or "")
        ident = uuid.uuid4().hex[:10]
        evenement = threading.Event()
        VALIDATIONS[ident] = {"evenement": evenement, "accepte": False}
        self.emettre({"type": "validation", "id": ident, **demande})
        accepte = self.attendre_reponse(ident, evenement).get("accepte", False)
        self.emettre({"type": "validation_fin", "id": ident, "accepte": accepte})
        return accepte

    def remplacer_texte(self, chemin, ancien, nouveau):
        id_racine, rel, f = self.resoudre(chemin)
        self.o["ecriture_autorisee"](id_racine, rel)
        contenu = self.o["lire_texte"](f).replace("\r\n", "\n")
        ancien_n = ancien.replace("\r\n", "\n")
        n = contenu.count(ancien_n)
        if n == 0:
            return "ÉCHEC : le passage 'ancien' n'existe pas tel quel dans le fichier. Relis le fichier et recopie-le exactement."
        if n > 1:
            return f"ÉCHEC : le passage apparaît {n} fois. Ajoute du texte autour pour qu'il soit unique."
        resultat = contenu.replace(ancien_n, nouveau.replace("\r\n", "\n"), 1)
        if self.permissions["remplacer_texte"] == "libre":
            pass
        elif not self.valider({"action": "modifier", "racine": id_racine, "chemin": rel, "nom": f.name,
                             "ancien": contenu, "nouveau": resultat}):
            return "REFUSÉ par l'utilisateur : le fichier n'a pas été modifié. Demande-lui ce qu'il préfère ou propose autre chose."
        r = self.o["ecrire"](id_racine, rel, resultat)
        return f"Modification enregistrée dans {f} (copie de secours : {r['sauvegarde']})."

    def ecrire_fichier(self, chemin, contenu):
        id_racine, rel, f = self.resoudre(chemin) if Path(chemin).exists() else self.resoudre_nouveau(chemin)
        self.o["ecriture_autorisee"](id_racine, rel)
        ancien = self.o["lire_texte"](f).replace("\r\n", "\n") if f.exists() else ""
        if self.permissions["ecrire_fichier"] == "libre":
            pass
        elif not self.valider({"action": "modifier" if ancien else "creer", "racine": id_racine, "chemin": rel, "nom": f.name,
                             "ancien": ancien, "nouveau": contenu}):
            return "REFUSÉ par l'utilisateur : rien n'a été écrit."
        r = self.o["ecrire"](id_racine, rel, contenu)
        return f"Fichier enregistré : {f}" + (f" (copie de secours : {r['sauvegarde']})" if r.get("sauvegarde") else "")

    def resoudre_nouveau(self, chemin):
        cible = Path(chemin.strip().strip('"'))
        parent = cible.parent
        while not parent.exists() and parent != parent.parent:
            parent = parent.parent
        id_racine, rel_parent, base_parent = self.resoudre(str(parent))
        rel = (Path(rel_parent) / cible.resolve().relative_to(base_parent)).as_posix() if rel_parent else \
            cible.resolve().relative_to(base_parent).as_posix()
        return id_racine, rel, cible.resolve()

    def executer_commande(self, commande, dossier):
        _, _, d = self.resoudre(dossier)
        if COMMANDES_INTERDITES.search(commande):
            return "REFUSÉ automatiquement : commande jugée dangereuse (système, suppression massive, registre, réseau). Propose autre chose."
        if not self.valider({"action": "commande", "commande": commande, "dossier": str(d)}):
            return "REFUSÉ par l'utilisateur : la commande n'a pas été lancée."
        self.etat("analyste", "terminal", "lance la commande", commande)
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", commande], cwd=d,
                               capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=self.conf["commande_delai_max_s"], creationflags=0x08000000)
            sortie = (r.stdout + ("\n[erreurs]\n" + r.stderr if r.stderr.strip() else ""))[-4000:]
            return f"Code de sortie {r.returncode}\n{sortie or '(aucune sortie)'}"
        except subprocess.TimeoutExpired:
            return f"La commande a dépassé {self.conf['commande_delai_max_s']} s et a été arrêtée."

    # ------------------------------------------------------------------ exécution d'un appel d'outil
    def executer(self, appel):
        nom = appel["function"]["name"]
        args = appel["function"].get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {}
        if nom in self.mcp_index:
            return self.executer_mcp(nom, args)
        if self.permissions.get(nom) == "jamais":
            return {"role": "tool", "tool_name": nom, "content": "REFUSÉ : cet outil est désactivé par l'utilisateur."}
        agent, lieu, action = PERSONNAGE.get(nom, ("capitaine", "bureau", nom))
        if nom in LECTURE and self.permissions.get(nom) == "accord":
            resume = json.dumps(args, ensure_ascii=False)[:600]
            if not self.valider({"action": "outil", "outil": nom.replace("_", " "), "arguments": resume}):
                return {"role": "tool", "tool_name": nom, "content": "REFUSÉ par l'utilisateur. Ne réessaie pas le même appel."}
        detail = args.get("chemin") or args.get("dossier") or args.get("requete") or args.get("url") or args.get("commande") or ""
        self.etat(agent, lieu, action, Path(detail).name if ("\\" in str(detail) or "/" in str(detail)) and nom != "executer_commande" else detail)
        try:
            resultat = getattr(self, nom)(**{k: v for k, v in args.items() if k in
                                             OUTIL_ARGS.get(nom, ())})
        except PermissionError as e:
            resultat = f"REFUSÉ : {e}"
        except Exception as e:
            resultat = f"ERREUR : {e.__class__.__name__} : {e}"
        self.emettre({"type": "outil", "agent": agent, "outil": nom, "detail": str(detail)[:200],
                      "resultat": resultat[:300]})
        self.etat(agent, "bureau" if agent != "capitaine" else "bureau", "rapporte", f"{nom.replace('_', ' ')} : fait")
        return {"role": "tool", "tool_name": nom, "content": resultat}

    def executer_mcp(self, nom, args):
        """Outil d'un connecteur MCP : Nova s'en occupe ; accord de l'utilisateur demandé (sauf si coupé pour ce connecteur)."""
        serveur, outil, accord = self.mcp_index[nom]
        self.etat("eclaireur", "internet", "utilise un connecteur", f"{serveur} · {outil}")
        if accord and not self.valider({"action": "mcp", "serveur": serveur, "outil": outil,
                                        "arguments": json.dumps(args, ensure_ascii=False, indent=1)[:3000]}):
            resultat = "REFUSÉ par l'utilisateur. Ne réessaie pas le même appel."
        else:
            try:
                resultat = self.o["connecteurs"].client(serveur).appeler(outil, args)[: self.conf["lecture_max_caracteres"]]
            except Exception as e:
                resultat = f"ERREUR : {e}"
        self.emettre({"type": "outil", "agent": "eclaireur", "outil": f"{serveur} · {outil}", "detail": "",
                      "resultat": resultat[:300]})
        self.etat("eclaireur", "bureau", "rapporte", f"{serveur} : fait")
        return {"role": "tool", "tool_name": nom, "content": resultat}

    # ------------------------------------------------------------------ boucle principale
    def systeme(self):
        tout, _ = self.o["racines"]()
        dossiers = "\n".join(f"- {v['nom']} : {v['chemin']}" for v in tout.values())
        return (
            f"Nous sommes le {self.o['aujourd_hui']()}. " + (self.o["presentation"](self.conf["modele"], agent=True) if self.o.get("presentation") else "")
            + "Tu es un agent qui travaille sur le PC Windows de l'utilisateur, "
            "comme un assistant développeur. Tu agis avec des outils, étape par étape, jusqu'à ce que la tâche soit FINIE.\n"
            "Règles :\n"
            "1. Explore et lis AVANT de modifier : trouve les bons fichiers (lister_dossier, chercher_fichiers), lis-les (lire_fichier).\n"
            "2. Pour changer un fichier existant, utilise remplacer_texte avec un passage copié EXACTEMENT du fichier lu. "
            "Une modification à la fois. Pour un nouveau fichier : ecrire_fichier.\n"
            "3. Toute écriture et toute commande est montrée à l'utilisateur, qui accepte ou refuse. Si c'est refusé, ne réessaie pas la même chose.\n"
            "4. N'invente jamais un chemin, un nom de fichier ni un contenu : tout ce que tu dis du PC doit venir d'un outil utilisé "
            "dans cette tâche (sinon, ouvre d'abord). N'écris jamais dans un fichier *_VISION.md.\n"
            "5. Utilise chercher_internet seulement si l'information n'est pas sur le PC ou doit être à jour.\n"
            "6. Quand c'est fini, réponds en français, court et clair : ce que tu as fait, ce qui a été modifié, ce qui reste éventuellement.\n"
            f"Dossiers accessibles :\n{dossiers}\n"
            "Ce que tu sais de l'utilisateur :\n" + self.o["memoire"]()[:2500])

    def tour(self, messages, outils):
        """Un passage de l'IA : texte diffusé au fil de l'eau + éventuels appels d'outils."""
        conf = self.conf
        contenu, appels = "", []
        corps = {"model": conf["modele"], "messages": messages, "stream": True, "think": conf["reflexion"],
                 "keep_alive": "30m", "options": {"num_ctx": conf["contexte"], "temperature": 0.2}}
        if outils:
            corps["tools"] = outils
        flux = self.o["ollama"]("/api/chat", corps, flux=True)
        for ligne in flux:
            if not ligne.strip():
                continue
            m = json.loads(ligne).get("message", {})
            if m.get("thinking"):
                self.emettre({"type": "pensee", "texte": m["thinking"]})
            if m.get("content"):
                contenu += m["content"]
                self.emettre({"type": "brouillon", "texte": m["content"]})
            if m.get("tool_calls"):
                appels += m["tool_calls"]
            morceau = json.loads(ligne)
            if morceau.get("done"):
                self.jetons["entree"] += morceau.get("prompt_eval_count", 0)
                self.jetons["sortie"] += morceau.get("eval_count", 0)
        messages.append({"role": "assistant", "content": contenu, "tool_calls": appels} if appels
                        else {"role": "assistant", "content": contenu})
        return contenu, appels

    def reponse_non_verifiee(self, messages):
        """Garde-fou : la tâche parle de dossiers ou de fichiers du PC, mais l'agent répond sans en avoir ouvert un seul
        (il invente alors noms et contenus). On refuse cette réponse une fois et on lui demande de regarder d'abord."""
        if self.outils_utilises or self.deja_relance or not PARLE_DU_PC.search(self.tache):
            return False
        self.deja_relance = True
        messages.append({"role": "user", "content": "Tu n'as ouvert aucun dossier ni fichier : ta réponse n'est pas vérifiée et peut être "
                                                    "inventée. Utilise MAINTENANT les outils (lister_dossier, chercher_fichiers, lire_fichier) "
                                                    "puis réponds uniquement d'après ce qu'ils montrent."})
        self.emettre({"type": "narration", "texte": "🔎 Je vérifie sur le PC avant de répondre."})
        self.etat("capitaine", "bureau", "vérifie sur le PC", "")
        return True

    def outils_du_tour(self, appels):
        self.outils_utilises += len(appels)
        lectures = [a for a in appels if a["function"]["name"] in LECTURE]
        actions = [a for a in appels if a["function"]["name"] not in LECTURE]
        with ThreadPoolExecutor(max_workers=self.conf["outils_paralleles"]) as pool:   # lectures en parallèle
            resultats = list(pool.map(self.executer, lectures))
        return resultats + [self.executer(a) for a in actions]                        # écritures une par une

    def terminer(self):
        if self.sources:
            self.emettre({"type": "sources", "sources": self.sources[:8]})
        self.etat("redactrice", "atelier", "a terminé", "réponse écrite")
        self.etat("capitaine", "bureau", "mission accomplie", "✔")
        self.emettre({"type": "final"})

    def preparer(self, messages):
        """Phase de préparation (comme le « plan » de Claude Code) : l'agent explore en LECTURE SEULE,
        puis propose un plan que l'utilisateur valide, corrige ou refuse. Une simple question reçoit directement sa réponse.
        Renvoie "fini" (déjà répondu ou annulé) ou "go" (plan validé, à exécuter)."""
        messages.append({"role": "user", "content": CONSIGNE_PLAN})
        # lecture + connecteurs MCP (chaque appel de connecteur reste soumis à l'accord de l'utilisateur, s'il l'a demandé)
        outils_lecture = [o for o in self.outils if o["function"]["name"] in LECTURE or o["function"]["name"] in self.mcp_index]
        contenu = ""
        for etape in range(self.conf.get("plan_etapes_max", 6)):
            self.prendre_precisions(messages)
            self.etat("capitaine", "bureau", "prépare le plan", f"repérage {etape + 1}")
            contenu, appels = self.tour(messages, outils_lecture)
            if not appels:
                if self.prendre_precisions(messages):   # arrivée pendant qu'il écrivait : il revoit sa copie
                    self.emettre({"type": "narration", "texte": contenu})
                    continue
                if self.reponse_non_verifiee(messages):
                    continue
                break
            self.emettre({"type": "narration", "texte": contenu})
            messages += self.outils_du_tour(appels)
        else:
            messages.append({"role": "user", "content": "Assez exploré : écris maintenant ton PLAN (ligne « PLAN », puis les étapes numérotées)."})
            contenu, _ = self.tour(messages, None)
        if not re.match(r"\W*plan\b", contenu.strip(), re.I):
            self.terminer()          # pas de plan : c'était une simple question, la réponse est déjà écrite
            return "fini"
        plan = re.sub(r"^\W*plan\W*", "", contenu.strip(), count=1, flags=re.I).strip()
        self.etat("capitaine", "bureau", "attend ta validation", "le plan")
        accepte, corrige = self.valider_plan(plan)
        if not accepte:
            self.etat("capitaine", "bureau", "a terminé", "plan refusé")
            self.emettre({"type": "brouillon", "texte": "D'accord, je ne fais rien pour l'instant. Le plan reste dans la conversation : "
                                                        "écris « vas-y » pour le lancer plus tard, ou dis-moi ce qu'il faut changer."})
            self.emettre({"type": "final"})
            return "fini"
        if corrige and corrige.strip() != plan:
            messages.append({"role": "user", "content": "J'ai corrigé ton plan. Suis EXACTEMENT celui-ci :\n" + corrige.strip()
                                                        + "\nExécute-le maintenant, étape par étape, avec les outils."})
        else:
            messages.append({"role": "user", "content": "Plan validé. Exécute-le maintenant, étape par étape, avec les outils."})
        self.etat("capitaine", "bureau", "confie une mission", "plan validé")
        return "go"

    def valider_plan(self, plan):
        ident = uuid.uuid4().hex[:10]
        evenement = threading.Event()
        VALIDATIONS[ident] = {"evenement": evenement, "accepte": False}
        self.emettre({"type": "validation", "id": ident, "action": "plan", "plan": plan})
        v = self.attendre_reponse(ident, evenement)
        self.emettre({"type": "validation_fin", "id": ident, "accepte": v.get("accepte", False)})
        return v.get("accepte", False), v.get("texte")

    def lancer(self, tache, historique=None):
        conf = self.conf
        self.tache, self.outils_utilises, self.deja_relance = tache, 0, False
        self.emettre({"type": "equipe", "agents": [{"id": k, **v} for k, v in AGENTS.items()], "modele": conf["modele"],
                      "mission": self.mission})
        connecteurs = self.o.get("connecteurs")
        if connecteurs and connecteurs.lire_config()["serveurs"]:
            self.etat("eclaireur", "bureau", "branche les connecteurs", "")
            outils_mcp, self.mcp_index = connecteurs.outils_pour_agent(conf.get("mcp_outils_max", 24))
            self.outils = self.outils + outils_mcp
            if outils_mcp:
                self.emettre({"type": "narration", "texte": f"🔌 {len(outils_mcp)} outil(s) de connecteurs disponibles."})
        messages = [{"role": "system", "content": self.systeme()}] + self.historique_utile(historique) + [{"role": "user", "content": tache}]
        if conf.get("plan_avant", True) and self.preparer(messages) == "fini":
            return
        for etape in range(conf["max_etapes"]):
            self.prendre_precisions(messages)
            self.etat("capitaine", "bureau", "réfléchit", f"étape {etape + 1}")
            contenu, appels = self.tour(messages, self.outils)
            if not appels:
                if self.prendre_precisions(messages):   # arrivée pendant la réponse finale : il la reprend
                    self.emettre({"type": "narration", "texte": contenu})
                    continue
                if self.reponse_non_verifiee(messages):
                    continue
                self.terminer()
                return
            self.emettre({"type": "narration", "texte": contenu})
            messages += self.outils_du_tour(appels)
        # trop d'étapes : on demande une conclusion sans outil
        self.prendre_precisions(messages)
        messages.append({"role": "user", "content": "Tu as atteint le nombre maximum d'étapes. Conclus maintenant : "
                                                    "ce qui est fait, ce qui reste à faire."})
        self.etat("redactrice", "atelier", "écrit la réponse", "")
        r = self.o["ollama"]("/api/chat", {"model": conf["modele"], "messages": messages, "stream": False, "think": False,
                                           "options": {"num_ctx": conf["contexte"]}}, timeout=600)
        self.jetons["entree"] += r.get("prompt_eval_count", 0)
        self.jetons["sortie"] += r.get("eval_count", 0)
        self.emettre({"type": "brouillon", "texte": r["message"]["content"]})
        self.emettre({"type": "final"})


OUTIL_ARGS = {o["function"]["name"]: tuple(o["function"]["parameters"]["properties"]) for o in OUTILS}
