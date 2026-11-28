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

import calcul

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
    "(outils disponibles : lecture, Internet, calcul, et les connecteurs s'il y en a).\n"
    "0. Tu ne connais PAS le contenu du PC. Si la tâche parle d'un dossier, d'un fichier ou de ce qu'il contient, "
    "ouvre-le D'ABORD avec les outils (lister_dossier, chercher_fichiers, lire_fichier) : n'invente jamais un nom de fichier ni un contenu.\n"
    "1. Si la tâche est une simple question, un résumé ou une recherche SANS aucun fichier à modifier ni commande à lancer : "
    "utilise les outils utiles (dont les connecteurs) puis réponds directement, normalement.\n"
    "2. Sinon : explore juste ce qu'il faut pour savoir QUELS fichiers sont concernés (chemins exacts), puis réponds avec un plan, "
    "dans ce format exact :\n"
    "PLAN\n1. … (action concrète, avec le chemin complet du fichier ou la commande)\n2. …\n"
    "3 à 7 étapes maximum, une ligne chacune, en français simple. Rien d'autre après le plan.\n"
    "Fichier qui reprend plusieurs éléments d'autres fichiers (posts, fiches, lignes…) : UNE étape « Créer <fichier> avec "
    "recopier_elements à partir de <source(s)> » suffit, l'outil s'occupe de tout recopier fidèlement.\n"
    "Le plan ne contient JAMAIS le contenu des fichiers à écrire : seulement les actions.\n"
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
                      "chercher_internet": "libre", "lire_page_web": "libre", "calculer": "libre",
                      "remplacer_texte": "accord", "ecrire_fichier": "accord", "recopier_elements": "accord",
                      "executer_commande": "accord"}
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
    outil("lire_fichier", "Lit un fichier : texte, code, Markdown, PDF, Excel, Word, PowerPoint. Un long fichier est donné par "
          "morceaux : pour lire la suite, rappelle l'outil avec a_partir_de = le nombre indiqué à la fin.",
          {"chemin": CHEMIN, "a_partir_de": {"type": "integer", "description": "position (en caractères) où reprendre la lecture"}},
          ["chemin"]),
    outil("chercher_internet", "Cherche sur Internet et renvoie le texte des meilleures pages avec leurs adresses.",
          {"requete": {"type": "string", "description": "3 à 8 mots-clés"}}, ["requete"]),
    outil("lire_page_web", "Lit le texte d'une page web précise.", {"url": {"type": "string"}}, ["url"]),
    outil("calculer", "Calcule EXACTEMENT une expression (syntaxe Python) : ne calcule jamais de tête. Dates : "
          "jour_semaine('2026-12-02'), date_fr('2026-12-02'), jours_entre(a, b), ajouter_jours(d, n), jours_ouvres_entre(a, b), "
          "aujourd_hui(), creneaux(debut, 'mardi, jeudi', '08:30', nombre) (prochaines dates de publication…), "
          "semaine(d, depuis=debut). Nombres : + - * / // % **, round, sum, min, max, moyenne, mediane, sqrt, "
          "listes [x*2 for x in …]. Ex. : round(1250 * 1.2, 2) ; sum([120, 85.5, 40]).",
          {"expression": {"type": "string", "description": "une seule expression, ex. jours_entre('2026-11-28', '2027-01-01')"}},
          ["expression"]),
    outil("remplacer_texte", "Modifie un fichier existant en remplaçant UN passage exact par un nouveau texte. "
          "Lis le fichier avant. 'ancien' doit être copié à l'identique et n'apparaître qu'une fois. "
          "L'utilisateur valide avant l'enregistrement.",
          {"chemin": CHEMIN, "ancien": {"type": "string"}, "nouveau": {"type": "string"}}, ["chemin", "ancien", "nouveau"]),
    outil("ecrire_fichier", "Crée un nouveau fichier texte (ou réécrit entièrement un petit fichier). L'utilisateur valide avant. "
          "GROS FICHIER (long HTML, longue liste…) : écris-le en plusieurs morceaux de taille raisonnable — 1er appel normal, "
          "puis a_la_suite=true pour ajouter chaque morceau suivant à la fin du fichier.",
          {"chemin": CHEMIN, "contenu": {"type": "string"},
           "a_la_suite": {"type": "boolean", "description": "true = ajoute 'contenu' à la fin du fichier existant au lieu de le remplacer"}},
          ["chemin", "contenu"]),
    outil("recopier_elements", "Crée un fichier qui reprend une LISTE d'éléments venant d'un ou plusieurs fichiers (posts, fiches, "
          "articles, lignes…) en les RECOPIANT FIDÈLEMENT un par un. Oroom fait l'inventaire, recopie chaque élément séparément et "
          "vérifie le mot pour mot. À utiliser dès qu'il y a plus de 3 éléments à reprendre (au lieu de ecrire_fichier). "
          "L'utilisateur valide le fichier avant l'enregistrement.",
          {"sources": {"type": "string", "description": "chemin(s) complet(s) du ou des fichiers sources, séparés par ;"},
           "cible": CHEMIN,
           "elements": {"type": "string", "description": "quels éléments reprendre, ex. « les posts LinkedIn »"},
           "format": {"type": "string", "description": "comment écrire CHAQUE élément dans le fichier, ex. « une ligne HTML <tr> avec "
                                                       "<td> date, titre, média, texte complet du post »"},
           "planning": {"type": "array", "description": "OPTIONNEL : pour donner une date de publication à chaque élément, "
                        "dans l'ordre. Oroom calcule lui-même les dates exactes. Une règle par réseau ou par source, ex. "
                        "[{\"pour\": \"LinkedIn\", \"debut\": \"2026-12-02\", \"jours\": \"mardi, jeudi\", \"heure\": \"08:30\"}, "
                        "{\"pour\": \"TikTok\", \"debut\": \"2026-12-02\", \"jours\": \"tous\", \"heure\": \"18:00\"}]. "
                        "« pour » = mot qui se trouve dans le nom du fichier source ou dans l'élément (vide = tous). "
                        "« sauf » (optionnel) = dates à sauter.",
                        "items": {"type": "object", "properties": {
                            "pour": {"type": "string"}, "debut": {"type": "string", "description": "AAAA-MM-JJ"},
                            "jours": {"type": "string"}, "heure": {"type": "string"}, "sauf": {"type": "string"}}}}},
          ["sources", "cible", "elements", "format"]),
    outil("executer_commande", "Lance une commande PowerShell dans un dossier (ex. : git status, npm run build, python script.py). "
          "L'utilisateur valide avant. Jamais de commande destructrice.",
          {"commande": {"type": "string"}, "dossier": CHEMIN}, ["commande", "dossier"]),
]
ECRIT_DANS_PLAN = re.compile(r"\b(cr[ée]er|[ée]crire|[ée]cris|modifier|remplacer|ajouter|enregistrer|g[ée]n[ée]rer|mettre [àa] jour|"
                             r"ecrire_fichier|remplacer_texte|recopier_elements)\b", re.I)
DIT_AVOIR_AGI = re.compile(r"\b(j'ai (cr[ée]{2}|[ée]crit|modifi[ée]|enregistr[ée]|g[ée]n[ée]r[ée])|je vais (cr[ée]er|[ée]crire|modifier)|"
                           r"(fichier|page) (a [ée]t[ée] )?(cr[ée]{2}|enregistr[ée]))", re.I)
MOTS_CONNECTEUR = {"github": r"github|d[ée]p[ôo]t|\brepo|issue|pull request|commit",
                   "notion": r"notion",
                   "mail": r"\bmails?\b|courriels?|e-?mails?|bo[iî]te de r[ée]ception|gmail|outlook",
                   "agenda": r"agenda|rendez-vous|\brdv\b|r[ée]union|calendrier google|planning"}


def connecteur_utile(serveur, texte):
    """Le connecteur `serveur` sert-il pour cette demande ? (son nom, ou un mot de son domaine)"""
    nom = serveur.lower()
    motif = next((m for cle, m in MOTS_CONNECTEUR.items() if cle in nom), None)
    return nom in texte or bool(motif and re.search(motif, texte))


PLUSIEURS_ELEMENTS = re.compile(r"\b(posts?|publications?|articles?|fiches?|[ée]l[ée]ments?|lignes?|entr[ée]es?|produits?|"
                                r"contacts?|tous les|toutes les|chaque|calendrier|catalogue|inventaire|liste)\b", re.I)
# La tâche demande un calcul (date, durée, montant, total…) : le résultat doit venir de l'outil calculer, pas de la tête de l'IA.
DEMANDE_CALCUL = re.compile(r"\b(combien|quel jour|quelle date|jours? de la semaine|jours? ouvr[ée]s|total|somme|moyenne|"
                            r"pourcentage|calcul\w*|ttc|tva|diff[ée]rence|reste-t-il|dans \d+ (jours|semaines|mois)|"
                            r"il y a \d+|[àa] quelle date|quand tombe|tombera|d'ici)\b|\d+\s*%|\d\s*[-+*/x×]\s*\d", re.I)
LECTURE = {"lister_dossier", "chercher_fichiers", "lire_fichier", "chercher_internet", "lire_page_web", "calculer"}
PERSONNAGE = {"lister_dossier": ("archiviste", "archives", "explore"), "chercher_fichiers": ("archiviste", "archives", "fouille"),
              "lire_fichier": ("archiviste", "archives", "lit"), "chercher_internet": ("eclaireur", "internet", "cherche"),
              "lire_page_web": ("eclaireur", "internet", "lit une page"), "calculer": ("analyste", "terminal", "calcule"), "remplacer_texte": ("redactrice", "atelier", "prépare une modification"),
              "ecrire_fichier": ("redactrice", "atelier", "prépare un fichier"),
              "recopier_elements": ("redactrice", "atelier", "recopie élément par élément"), "executer_commande": ("analyste", "terminal", "prépare une commande")}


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
        budget = int(self.conf.get("contexte", 16384)) // 2   # ≈ ⅛ de la mémoire de travail : le reste sert à la mission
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

    def lire_fichier(self, chemin, a_partir_de=0):
        _, _, f = self.resoudre(chemin)
        self.lus.add(str(f))
        maxi = self.lecture_max()
        if self.o["lecteurs"] and f.suffix.lower() in self.o["lecteurs"].DOCUMENTS:
            texte = self.o["lecteurs"].lire_document(f)["texte"]
        else:
            texte = self.o["lire_texte"](f)
        try:
            debut = max(0, min(int(a_partir_de or 0), len(texte)))
        except (TypeError, ValueError):
            debut = 0
        fin = debut + maxi
        entete = f"[suite du fichier, à partir du caractère {debut}]\n" if debut else ""
        coupe = (f"\n[… fichier coupé : {len(texte)} caractères au total. Pour lire la suite : lire_fichier avec "
                 f"a_partir_de={fin}]") if len(texte) > fin else ""
        return entete + texte[debut:fin] + coupe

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
        self.ecritures += 1
        return f"Modification enregistrée dans {f} (copie de secours : {r['sauvegarde']})."

    def ecrire_fichier(self, chemin, contenu, a_la_suite=False):
        if (len(contenu) > 3000 and self.lus and not self.oriente_recopie and a_la_suite not in (True, "true", "True", 1)
                and PLUSIEURS_ELEMENTS.search(self.tache)):
            self.oriente_recopie = True
            return ("PAS ENREGISTRÉ : ce fichier reprend plusieurs éléments de fichiers lus. Pour qu'ils soient recopiés FIDÈLEMENT "
                    "(sans résumé ni oubli), utilise plutôt l'outil recopier_elements avec sources = "
                    + " ; ".join(sorted(self.lus)) + f", cible = {chemin}, elements = ce qu'il faut reprendre, "
                    "format = comment écrire chaque élément.")
        id_racine, rel, f = self.resoudre(chemin) if Path(chemin).exists() else self.resoudre_nouveau(chemin)
        self.o["ecriture_autorisee"](id_racine, rel)
        ancien = self.o["lire_texte"](f).replace("\r\n", "\n") if f.exists() else ""
        suite = a_la_suite in (True, "true", "True", 1)
        # Fichier déjà écrit pendant CETTE mission sans a_la_suite : les petites IA oublient souvent l'option et effaceraient
        # le morceau précédent. Si le nouveau texte ne recommence pas comme le fichier (pas une réécriture complète),
        # c'est la suite : Oroom l'ajoute à la fin.
        note = ""
        if ancien and not suite and str(f) in self.fichiers_ecrits:
            debut = lambda t: re.sub(r"\s+", " ", t.strip())[:120]
            if debut(contenu) != debut(ancien):
                suite, note = True, " — ajouté À LA SUITE du morceau déjà écrit (rien n'a été effacé)"
        if suite and ancien:
            contenu = ancien + ("" if ancien.endswith("\n") else "\n") + contenu
        if self.permissions["ecrire_fichier"] == "libre":
            pass
        elif not self.valider({"action": "modifier" if ancien else "creer", "racine": id_racine, "chemin": rel, "nom": f.name,
                             "ancien": ancien, "nouveau": contenu}):
            return "REFUSÉ par l'utilisateur : rien n'a été écrit."
        r = self.o["ecrire"](id_racine, rel, contenu)
        self.ecritures += 1
        self.fichiers_ecrits.add(str(f))
        return f"Fichier enregistré : {f} ({len(contenu)} caractères){note}" + (f" (copie de secours : {r['sauvegarde']})" if r.get("sauvegarde") else "")

    # ------------------------------------------------------------------ recopie fidèle, élément par élément
    def calculer(self, expression):
        self.calculs += 1
        return calcul.calculer(expression)

    def calcul_non_verifie(self, messages, contenu):
        """Garde-fou : la tâche demande un calcul et la réponse donne un résultat chiffré sans avoir utilisé calculer
        (une IA locale « devine » et se trompe sans le dire). On refuse cette réponse une fois."""
        if self.calculs or self.calcul_relance or not DEMANDE_CALCUL.search(self.tache) or not re.search(r"\d|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche", contenu or "", re.I):
            return False
        self.calcul_relance = True
        messages.append({"role": "user", "content": "Tu as donné un résultat calculé de tête : il peut être faux. Utilise MAINTENANT "
                                                    "l'outil calculer pour chaque calcul (dates, jours, montants…), puis réponds "
                                                    "uniquement avec ses résultats."})
        self.emettre({"type": "narration", "texte": "🧮 Je vérifie le calcul avant de répondre."})
        self.etat("analyste", "terminal", "vérifie le calcul", "")
        return True

    def _planning(self, planning, nombre):
        """Règles de planning → pour chaque règle, la liste exacte de ses créneaux (calculés par le programme)."""
        if isinstance(planning, str):
            try:
                planning = json.loads(planning) if planning.strip() else []
            except ValueError:
                raise ValueError("planning illisible : donne une liste de règles {pour, debut, jours, heure}") from None
        if isinstance(planning, dict):
            planning = [planning]
        regles = []
        for r in planning or []:
            if not isinstance(r, dict) or not r.get("debut"):
                continue
            regles.append({"pour": self._normal(str(r.get("pour") or "")),
                           "dates": calcul.creneaux(r["debut"], r.get("jours") or "tous", r.get("heure") or "09:00",
                                                    max(1, min(1000, nombre)), r.get("sauf")),
                           "debut": r["debut"], "pris": 0})
        return regles

    def _ia(self, consigne, max_sortie=None):
        """Un petit appel à l'IA, sans outil ni historique : une seule tâche minuscule à la fois."""
        options = {"num_ctx": self.conf["contexte"], "temperature": 0}
        if max_sortie:
            options["num_predict"] = max_sortie
        r = self.o["ollama"]("/api/chat", {"model": self.conf["modele"], "messages": [{"role": "user", "content": consigne}],
                                           "stream": False, "think": False, "options": options}, timeout=600)
        self.jetons["entree"] += r.get("prompt_eval_count", 0)
        self.jetons["sortie"] += r.get("eval_count", 0)
        texte = (r.get("message", {}).get("content") or "").strip()
        return re.sub(r"^```[\w-]*\n|\n```$", "", texte).strip()      # sans les ``` qu'ajoutent certaines IA

    def recopier_elements(self, sources, cible, elements, format, planning=None):
        """C'est le PROGRAMME qui tient le fil, pas l'IA : il lit les sources en entier, fait lister les éléments morceau par
        morceau, puis fait écrire CHAQUE élément séparément avec son extrait sous les yeux, vérifie que les textes sont bien
        recopiés (pas reformulés), et assemble le fichier. Chaque appel à l'IA est minuscule : rien ne déborde."""
        textes, noms_sources = [], []
        for chemin in [c.strip().strip('"') for c in re.split(r"[;\n]", str(sources)) if c.strip()]:
            _, _, f = self.resoudre(chemin)
            if self.o["lecteurs"] and f.suffix.lower() in self.o["lecteurs"].DOCUMENTS:
                t = self.o["lecteurs"].lire_document(f)["texte"]
            else:
                t = self.o["lire_texte"](f)
            textes.append(re.sub(r"(?is)<(style|script)\b.*?</\1>", "", t))   # le style d'une page n'est pas un élément
            noms_sources.append(f.name)
        source = "\n\n".join(textes)
        bornes, x = [], 0                           # où commence chaque source dans le texte assemblé
        for t, nom in zip(textes, noms_sources):
            bornes.append((x, self._normal(nom)))
            x += len(t) + 2
        if not source.strip():
            return "ÉCHEC : sources vides ou illisibles."
        taille = self.lecture_max()

        # 1. inventaire : quels éléments, dans quel ordre (titres EXACTS, retrouvés dans la source par le programme)
        titres, pos_titres = [], []
        pas = max(2000, taille - 1500)
        for debut in range(0, len(source), pas):
            morceau = source[debut:debut + taille]
            self.etat("archiviste", "archives", "fait l'inventaire", f"{debut // pas + 1}/{(len(source) - 1) // pas + 1}")
            liste = self._ia(f"Voici un extrait d'un fichier.\n<<<\n{morceau}\n>>>\n\nListe {elements} qui apparaissent dans cet "
                             "extrait, dans l'ordre. Pour chacun, recopie son TITRE (ou sa première phrase) EXACTEMENT comme dans "
                             "l'extrait, un par ligne, sans numéro ajouté, sans rien d'autre. S'il n'y en a aucun, réponds AUCUN.",
                             max_sortie=600)
            for ligne in liste.splitlines():
                t = re.sub(r"^\s*([-*•]|\d+[.)])\s+", "", ligne).strip().strip("*").strip()
                if len(t) < 6 or t.upper().startswith("AUCUN"):
                    continue
                k = self.trouver(source, t)
                if k is not None and all(abs(k - x) > 40 for x in pos_titres):
                    titres.append(t)
                    pos_titres.append(k)
        if not titres:
            return f"ÉCHEC : je n'ai trouvé aucun élément ({elements}) dans les sources."
        ordre = sorted(range(len(titres)), key=lambda i: pos_titres[i])
        titres, pos_titres = [titres[i] for i in ordre], [pos_titres[i] for i in ordre]
        titres, pos_titres = self.completer_inventaire(source, titres, pos_titres)
        self.emettre({"type": "narration", "texte": f"📋 {len(titres)} élément(s) trouvé(s) : " + " · ".join(t[:50] for t in titres)})

        try:
            regles = self._planning(planning, len(titres))
        except ValueError as e:
            return f"ÉCHEC : {e}"
        debut_planning = min((r["dates"][0] for r in regles if r["dates"]), default=None)
        dates_donnees = []

        # 2. chaque élément, un par un, avec SON extrait sous les yeux
        morceaux, a_verifier = [], []
        deja = ""
        for i, (titre, k) in enumerate(zip(titres, pos_titres)):
            if self._normal(titre)[:60] in deja:
                continue                            # c'était le début du texte de l'élément précédent, déjà recopié
            avant = pos_titres[i - 1] + 40 if i else 0
            # pas coupé au « suivant » : un élément trouvé peut n'être que le début du texte de celui-ci
            extrait = source[max(avant, k - 800):k + taille]
            self.etat("redactrice", "atelier", "recopie", f"{i + 1}/{len(titres)} · {titre[:40]}")
            self.emettre({"type": "narration", "texte": f"📄 {len(morceaux) + 1} : {titre[:80]}"})
            quand = ""
            if regles:
                nom_src = next((n for b, n in reversed(bornes) if b <= k), "")
                fin_el = pos_titres[i + 1] if i + 1 < len(pos_titres) else len(source)
                propre = self._normal(source[k:fin_el])
                regle = (next((r for r in regles if r["pour"] and r["pour"] in nom_src and r["pris"] < len(r["dates"])), None)
                         or next((r for r in regles if r["pour"] and r["pour"] in propre and r["pris"] < len(r["dates"])), None)
                         or next((r for r in regles if not r["pour"] and r["pris"] < len(r["dates"])), None))
                if regle:
                    dt = regle["dates"][regle["pris"]]
                    regle["pris"] += 1
                    quand = calcul.date_fr(dt)
                    dates_donnees.append((titre, quand, dt))
                    num_semaine = f"semaine {calcul.semaine(dt, depuis=debut_planning)}"
                    quand = ("DATE : là où le format demande la date, le jour, l'heure ou la semaine de publication, écris "
                             "EXACTEMENT le repère [[DATE]] (Oroom le remplacera par la vraie date calculée) et, si le format "
                             "demande la semaine, [[SEMAINE]]. N'utilise PAS les dates, jours ou semaines écrits dans l'extrait.\n")
            consigne = (f"Extrait d'un fichier :\n<<<\n{extrait}\n>>>\n\nÉlément à traiter : « {titre} ».\n{quand}"
                        f"Écris UNIQUEMENT cet élément, au format suivant : {format}\n"
                        "Recopie les textes MOT POUR MOT depuis l'extrait (ponctuation et retours à la ligne compris) : ne résume pas, "
                        "ne reformule pas, n'ajoute rien. Pas d'explication, pas d'autre élément, pas de ```.")
            bout = self._ia(consigne)
            if quand and "[[DATE]]" not in bout:
                bout = self._ia(consigne + "\nATTENTION : le repère [[DATE]] manquait. Écris-le là où va la date.")
            fidele = self.fidelite(bout, extrait)
            if fidele < 0.8:                       # reformulé : on recommence une fois, plus strictement
                bout2 = self._ia(consigne + "\nATTENTION : ta première version avait reformulé le texte. Recopie-le EXACTEMENT.")
                if self.fidelite(bout2, extrait) > fidele and (not quand or "[[DATE]]" in bout2):
                    bout, fidele = bout2, self.fidelite(bout2, extrait)
            if fidele < 0.8:
                a_verifier.append(f"« {titre[:60]} »")
            if quand:
                if "[[DATE]]" in bout:
                    bout = bout.replace("[[DATE]]", dates_donnees[-1][1]).replace("[[SEMAINE]]", num_semaine)
                else:
                    a_verifier.append(f"« {titre[:60]} » (date à ajouter : {dates_donnees[-1][1]})")
            morceaux.append(bout)
            deja += " " + self._normal(bout)

        # 3. début et fin du fichier, puis enregistrement (une seule validation pour tout)
        self.etat("redactrice", "atelier", "assemble le fichier", Path(cible).name)
        exemple = morceaux[0][:1500]
        entete = self._ia(f"On assemble le fichier {Path(cible).name} qui contient {elements} ; chaque élément ressemble à :\n"
                          f"<<<\n{exemple}\n>>>\nÉcris UNIQUEMENT le DÉBUT du fichier, celui qui vient AVANT le premier élément "
                          "(ex. pour du HTML : doctype, head avec un style simple et lisible, titre, ouverture du tableau ou de la "
                          "liste). Aucun élément dedans. Rien d'autre que ce début. Si ce type de fichier n'a pas besoin de début, réponds VIDE.",
                          max_sortie=1500)
        pied = self._ia(f"Voici le début d'un fichier :\n<<<\n{entete}\n>>>\nÉcris UNIQUEMENT la FIN qui referme proprement "
                        "ce qui a été ouvert (balises…), après le dernier élément. Rien d'autre. Si rien n'est à refermer, réponds VIDE.",
                        max_sortie=400)
        nettoie = lambda t: "" if t.strip().upper() == "VIDE" else t.strip()
        contenu = "\n".join(x for x in [nettoie(entete), *morceaux, nettoie(pied)] if x) + "\n"
        id_racine, rel, f = self.resoudre(cible) if Path(cible).exists() else self.resoudre_nouveau(cible)
        self.o["ecriture_autorisee"](id_racine, rel)
        ancien = self.o["lire_texte"](f).replace("\r\n", "\n") if f.exists() else ""
        if self.permissions.get("recopier_elements") != "libre" and not self.valider(
                {"action": "modifier" if ancien else "creer", "racine": id_racine, "chemin": rel, "nom": f.name,
                 "ancien": ancien, "nouveau": contenu}):
            return "REFUSÉ par l'utilisateur : rien n'a été écrit."
        r = self.o["ecrire"](id_racine, rel, contenu)
        self.ecritures += 1
        self.fichiers_ecrits.add(str(f))
        bilan = f"Fichier enregistré : {f} — {len(morceaux)} élément(s) recopié(s) un par un"
        if a_verifier:
            bilan += " ; À VÉRIFIER (le texte n'a peut-être pas été recopié mot pour mot) : " + ", ".join(a_verifier)
        else:
            bilan += " ; textes vérifiés : recopiés fidèlement depuis la source"
        if dates_donnees:
            bilan += (f" ; dates calculées par Oroom pour {len(dates_donnees)} élément(s), du {dates_donnees[0][1]} "
                      f"au {max(dates_donnees, key=lambda d: d[2])[1]}")
        elif regles:
            bilan += " ; AUCUNE règle de planning ne correspondait aux éléments (vérifie « pour »)"
        return bilan + (f" (copie de secours : {r['sauvegarde']})" if r.get("sauvegarde") else "")

    @staticmethod
    def _balise(source, k):
        """(balise, classe) qui ouvre juste avant la position k, si le texte commence là (sinon None)."""
        d = source.rfind("<", max(0, k - 400), k + 1)
        m = re.match(r"<(\w+)([^>]*)>", source[d:]) if d >= 0 else None
        if not m or not re.fullmatch(r"[\s\d.)#-]{0,12}", source[d + m.end():k]):
            return None
        c = re.search(r'class\s*=\s*"([^"]*)"', m.group(2))
        return m.group(1).lower(), (c.group(1).strip() if c else "")

    def completer_inventaire(self, source, titres, pos):
        """Si la plupart des titres trouvés par l'IA sont dans la MÊME balise (ex. <div class="title">), ce sont les titres
        des éléments : le programme reprend alors toutes les balises de ce genre (un titre oublié par l'IA est rattrapé,
        une phrase de texte prise pour un titre est écartée)."""
        import html as _h
        from collections import Counter
        cles = [self._balise(source, k) for k in pos]
        compte = Counter(c for c in cles if c)
        if not compte:
            return titres, pos
        (balise, classe), n = compte.most_common(1)[0]
        if n < 2 or n < len(titres) / 2:
            return titres, pos
        motif = (rf'<{balise}\b[^>]*class\s*=\s*"\s*{re.escape(classe)}\s*"[^>]*>' if classe
                 else rf"<{balise}\s*>")
        nouveaux, positions = [], []
        for m in re.finditer(motif, source, re.I):
            fin = source.find("<", m.end())
            brut = source[m.end():fin if fin >= 0 else len(source)]
            texte = re.sub(r"\s+", " ", _h.unescape(brut)).strip()
            if 6 <= len(texte) <= 300:
                nouveaux.append(texte)
                positions.append(m.end() + len(brut) - len(brut.lstrip()))
        return (nouveaux, positions) if len(nouveaux) >= n else (titres, pos)

    @staticmethod
    def _normal(t):
        import html as _h
        t = _h.unescape(re.sub(r"<[^>]+>", " ", t))
        return re.sub(r"\s+", " ", t).strip().lower()

    def trouver(self, source, titre):
        """Position du titre dans la source (exacte, sinon sur ses premiers mots), ou None."""
        k = source.find(titre)
        if k >= 0:
            return k
        mots = re.findall(r"\w+", titre)
        for n in (8, 6, 4):
            if len(mots) >= n:
                m = re.search(r"\W+".join(map(re.escape, mots[:n])), source, re.I)
                if m:
                    return m.start()
        return None

    def fidelite(self, bout, extrait):
        """Part des phrases du texte écrit qu'on retrouve telles quelles dans l'extrait (1.0 = tout est recopié)."""
        src = self._normal(extrait)
        bout = re.sub(r"\[\[(DATE|SEMAINE)\]\]", "\n", bout)
        # chaque cellule / ligne / phrase à part : deux cellules voisines ne sont pas forcément voisines dans la source
        phrases = [x for x in (self._normal(m) for m in re.split(r"<[^>]+>|\n|(?<=[.!?])\s", bout)) if len(x) >= 25]
        if not phrases:
            return 1.0
        return sum(1 for x in phrases if x in src) / len(phrases)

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
        detail = args.get("chemin") or args.get("cible") or args.get("dossier") or args.get("requete") or args.get("url") or args.get("commande") or ""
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
                resultat = self.o["connecteurs"].client(serveur).appeler(outil, args)[: self.lecture_max()]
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
            "Une modification à la fois. Pour un nouveau fichier : ecrire_fichier. Pour un fichier qui reprend PLUSIEURS éléments "
            "d'autres fichiers (posts, fiches, lignes…) : recopier_elements, qui les recopie fidèlement un par un.\n"
            "3. Toute écriture et toute commande est montrée à l'utilisateur, qui accepte ou refuse. Si c'est refusé, ne réessaie pas la même chose.\n"
            "4. N'invente jamais un chemin, un nom de fichier ni un contenu : tout ce que tu dis du PC doit venir d'un outil utilisé "
            "dans cette tâche (sinon, ouvre d'abord). N'écris jamais dans un fichier *_VISION.md.\n"
            "5. Utilise chercher_internet seulement si l'information n'est pas sur le PC ou doit être à jour.\n"
            "Tout calcul (date, jour de la semaine, nombre de jours, montant, total, pourcentage, comptage) : utilise calculer, "
            "JAMAIS de tête. Dates de publication de plusieurs éléments : le paramètre planning de recopier_elements.\n"
            "Recopier un texte (post, paragraphe, citation) : il doit être SOUS TES YEUX, mot pour mot, dans un résultat d'outil "
            "récent ; sinon relis le morceau du fichier (a_partir_de) juste avant. Ne recopie jamais de mémoire, n'invente jamais un contenu.\n"
            "6. Quand c'est fini, réponds en français, court et clair : ce que tu as fait, ce qui a été modifié, ce qui reste éventuellement.\n"
            f"Dossiers accessibles :\n{dossiers}\n"
            "Ce que tu sais de l'utilisateur :\n" + self.o["memoire"]()[:2500] + self.notes_systeme())

    def notes_systeme(self):
        """Dossiers rattachés à la mémoire : où ils sont, et les passages qui parlent de la tâche (cherchés par Oroom)."""
        if not self.o.get("notes") or not self.o.get("memoire_rattachee"):
            return ""
        dossiers, toujours = self.o["memoire_rattachee"]()
        if not (dossiers or toujours):
            return ""
        texte, _ = self.o["notes"](getattr(self, "tache", "") or "", max(1500, min(5000, int(self.conf["contexte"] * 0.3))))
        return ("\nNotes de l'utilisateur (dossiers de mémoire, à ouvrir avec chercher_fichiers / lire_fichier si la tâche "
                "en a besoin) : " + " ; ".join(dossiers + toujours)
                + (f"\nPassages de ces notes qui parlent de la tâche :\n<<<\n{texte}\n>>>" if texte else ""))

    def alleger(self, messages):
        """La mémoire de travail de l'IA (contexte) est limitée : si la conversation de la mission approche de la limite,
        Ollama coupe le DÉBUT sans prévenir — consignes et plan validé compris — et l'agent perd le fil. On raccourcit donc
        d'abord les anciens résultats d'outils (fichiers lus, listes), en gardant les 2 derniers en entier."""
        limite = int(self.conf["contexte"]) * 2.0          # ≈ 2 caractères par jeton (prudent : HTML et code en prennent plus)
        place_outils = len(json.dumps(self.outils, ensure_ascii=False))
        taille = lambda: sum(len(str(m.get("content") or "")) for m in messages) + place_outils + 1500   # + la réponse
        for m in messages[:-2]:
            for a in m.get("tool_calls") or []:
                args = a.get("function", {}).get("arguments")
                if isinstance(args, dict) and len(str(args.get("contenu", ""))) > 400:
                    args["contenu"] = "[contenu déjà écrit dans le fichier, retiré pour garder de la place]"
        outils_msgs = [m for m in messages if m.get("role") == "tool"]
        for m in outils_msgs[:-1] if taille() > limite * 0.85 else outils_msgs[:-2]:
            if taille() <= limite * 0.7:
                return
            if len(m["content"]) > 600 and not m["content"].startswith("[déjà lu"):
                m["content"] = "[déjà lu plus haut, raccourci pour garder de la place] " + m["content"][:500] + " […]"
        if taille() > limite * 0.85 and len(messages) > 4:   # toujours trop : on retire les plus vieux échanges de l'historique
            for i in range(1, len(messages) - 3):
                if taille() <= limite * 0.7:
                    break
                if messages[i].get("role") in ("user", "assistant") and not messages[i].get("tool_calls") and \
                        "Plan validé" not in str(messages[i].get("content")) and "J'ai corrigé ton plan" not in str(messages[i].get("content")) \
                        and "[Plan que j'ai proposé" not in str(messages[i].get("content")) \
                        and messages[i] is not self.message_tache:
                    messages[i]["content"] = "[ancien message retiré pour garder de la place]"

    def tour(self, messages, outils):
        """Un passage de l'IA : texte diffusé au fil de l'eau + éventuels appels d'outils."""
        conf = self.conf
        self.alleger(messages)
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

    def chantier(self, etapes):
        """Exécution du plan validé ÉTAPE PAR ÉTAPE. Chaque étape repart d'une mémoire de travail propre (consignes,
        mission, plan) + le CARNET DE CHANTIER : les notes que l'agent a laissées aux étapes précédentes (données extraites,
        chemins, ce qui reste). Ainsi une grosse tâche ne fait plus déborder la mémoire de l'IA et elle ne perd plus le fil."""
        conf, carnet, etapes = self.conf, [], list(etapes)
        budget_carnet = int(conf["contexte"]) * 0.7               # ≈ ⅓ de la mémoire de travail, en caractères
        ajoutees, i = 0, 0
        while i < len(etapes):
            etape = etapes[i]
            i += 1
            n = len(etapes)
            self.emettre({"type": "narration", "texte": f"🧱 Étape {i}/{n} : {etape}"})
            self.etat("capitaine", "bureau", f"étape {i}/{n}", etape[:60])
            while carnet and sum(map(len, carnet)) > budget_carnet:   # carnet trop gros : on résume les plus vieilles notes
                j = next((k for k, c in enumerate(carnet) if len(c) > 900), None)
                if j is None:
                    break
                carnet[j] = carnet[j][:800] + " […]"
            notes = "\n\n".join(carnet) or "(vide : c'est la première étape)"
            messages = [{"role": "system", "content": self.systeme() + "\n\n=== CHANTIER EN COURS ===\n"
                         f"MISSION : {self.tache}\n\nPLAN VALIDÉ PAR L'UTILISATEUR :\n" + "\n".join(f"{k}. {e}" for k, e in enumerate(etapes, 1))
                         + f"\n\nCARNET DE CHANTIER (tes notes des étapes déjà faites) :\n{notes}\n\n"
                         f"Fais MAINTENANT uniquement l'étape {i} : {etape}\n"
                         "Utilise les outils. Ne redemande pas confirmation, ne pose pas de question. Fichier long à lire : lis-le "
                         "par morceaux (a_partir_de). Fichier long à écrire : écris-le en plusieurs morceaux (a_la_suite=true).\n"
                         + ("Prends les données dans le carnet si elles y sont EN ENTIER. S'il en manque, relis la source (par "
                            "morceaux) juste pour les éléments de cette étape. N'INVENTE JAMAIS un contenu : tout texte écrit doit "
                            "venir mot pour mot du carnet ou d'un fichier lu.\n" if ECRIT_DANS_PLAN.search(etape) and carnet else "")
                         + "Quand l'étape est faite, réponds par une NOTE pour le carnet : ce que tu as fait, et TOUTES les informations "
                         "dont les étapes suivantes auront besoin (données extraites en entier et MOT POUR MOT, chemins exacts, ce qui reste "
                         "à faire). Si tout ne tient pas, dis précisément quels éléments manquent dans la note."},
                        {"role": "user", "content": f"Fais maintenant l'étape {i} : {etape}"}]
            self.message_tache = messages[1]
            ecrit_avant, relance, note = self.ecritures, False, ""
            for _ in range(conf.get("chantier_tours_par_etape", 10)):
                self.prendre_precisions(messages)
                note, appels = self.tour(messages, self.outils)
                if appels:
                    self.emettre({"type": "narration", "texte": note})
                    messages += self.outils_du_tour(appels)
                    continue
                if self.prendre_precisions(messages):
                    continue
                if not relance and ECRIT_DANS_PLAN.search(etape) and self.ecritures == ecrit_avant:
                    relance = True               # étape d'écriture terminée sans rien écrire : on insiste une fois
                    self.emettre({"type": "narration", "texte": "✍️ Cette étape demande d'écrire : je passe à l'écriture."})
                    messages.append({"role": "user", "content": "Cette étape n'est pas faite : rien n'a été écrit. Appelle MAINTENANT "
                                     "ecrire_fichier ou remplacer_texte (en plusieurs morceaux avec a_la_suite=true si c'est long)."})
                    continue
                break
            self.emettre({"type": "narration", "texte": note})
            carnet.append(f"Étape {i} ({etape[:90]}) :\n{note.strip()[:8000]}")
            self.emettre({"type": "carnet", "texte": "\n\n".join(carnet)[-6000:]})
            if i == len(etapes) and ajoutees < conf.get("chantier_etapes_sup", 2):
                suite = self.reste_a_faire(carnet)       # plan fini : la mission l'est-elle vraiment ?
                if suite:
                    ajoutees += 1
                    etapes.append(suite)
                    self.emettre({"type": "narration", "texte": f"➕ Il reste du travail : j'ajoute une étape."})
        # réponse finale, courte, à partir du carnet
        self.etat("redactrice", "atelier", "écrit la réponse", "")
        fin = [{"role": "system", "content": self.systeme()},
               {"role": "user", "content": f"MISSION : {self.tache}\n\nCARNET DE CHANTIER :\n" + "\n\n".join(c[:1500] for c in carnet)
                + "\n\nLe chantier est fini. Réponds à l'utilisateur en français, court et clair : ce qui a été fait, les fichiers "
                  "créés ou modifiés (chemins), et ce qui reste éventuellement. N'invente rien qui ne soit pas dans le carnet."}]
        self.tour(fin, None)
        self.terminer()

    def reste_a_faire(self, carnet):
        """Relecture du carnet à la fin du plan : si la mission n'est pas entièrement faite (ex. seulement 4 posts sur 8
        écrits), l'IA propose UNE étape de plus. Renvoie le texte de l'étape, ou "" si tout est fait."""
        q = [{"role": "user", "content":
              f"MISSION : {self.tache}\n\nCARNET DE CHANTIER :\n" + "\n\n".join(c[-2500:] for c in carnet[-3:])
              + "\n\nLa MISSION est-elle ENTIÈREMENT faite (tous les éléments demandés, rien de coupé ni d'oublié) ? "
                "Réponds sur UNE ligne : soit « FINI », soit « RESTE : <la prochaine étape concrète à faire, par ex. Ajouter "
                "à la suite du fichier X les éléments 5 à 8> »."}]
        r = self.o["ollama"]("/api/chat", {"model": self.conf["modele"], "messages": q, "stream": False, "think": False,
                                           "options": {"num_ctx": self.conf["contexte"], "temperature": 0}}, timeout=300)
        self.jetons["entree"] += r.get("prompt_eval_count", 0)
        self.jetons["sortie"] += r.get("eval_count", 0)
        texte = (r.get("message", {}).get("content") or "").strip()
        m = re.search(r"RESTE\s*:\s*(.+)", texte, re.I)
        return m.group(1).strip().splitlines()[0][:300] if m else ""

    def lecture_max(self):
        """Taille d'un morceau de fichier lu, proportionnelle à la mémoire de travail de l'IA (16 000 jetons → ~7 000 caractères ;
        64 000 → ~29 000) : deux morceaux lus d'affilée ne la font plus déborder."""
        return max(3000, int(int(self.conf["contexte"]) * 0.45))

    def chantier_actif(self):
        """EXPÉRIMENTAL, coupé par défaut (pas encore fiable avec une IA de 12 milliards de paramètres).
        « auto » : chantier découpé seulement quand la mémoire de travail est petite (≤ 32 000 jetons) ; true : toujours."""
        v = self.conf.get("chantier_decoupe", False)
        if v == "auto":
            return int(self.conf["contexte"]) <= 32768
        return v in (True, "true", "oui", 1)

    def plan_pas_fini(self, messages, contenu):
        """Le plan validé prévoyait d'écrire ou de modifier un fichier, mais l'agent conclut (ou redemande « je le fais ? »)
        sans avoir rien écrit. On le relance 2 fois ; ensuite on dit honnêtement ce qui bloque au lieu de tourner en rond."""
        if not self.plan_valide or self.ecritures or not ECRIT_DANS_PLAN.search(self.plan_valide):
            return False
        if self.relances_plan >= 2:
            self.emettre({"type": "narration", "texte": contenu})
            self.emettre({"type": "brouillon", "texte":
                          "Je n'arrive pas à écrire ce fichier : il est sans doute trop gros pour ce que je peux produire d'un coup "
                          "avec la mémoire de cette IA. Le plus simple : découpe la demande (par exemple une marque ou un mois à la "
                          "fois, en ajoutant à la suite du même fichier), ou demande un fichier plus court."})
            return False
        self.relances_plan += 1
        self.emettre({"type": "narration", "texte": contenu})
        self.emettre({"type": "narration", "texte": "✍️ Le plan n'est pas fini : je passe à l'écriture."})
        self.etat("redactrice", "atelier", "reprend le plan", "écriture")
        messages.append({"role": "user", "content":
                         "Le plan validé n'est PAS terminé : aucun fichier n'a encore été écrit. Ne résume pas, ne pose pas de question : "
                         "appelle MAINTENANT l'outil d'écriture (ecrire_fichier ou remplacer_texte). Si le fichier est long, écris une "
                         "première partie maintenant puis ajoute la suite avec a_la_suite=true.\nRappel du plan :\n" + self.plan_valide})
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
        contenu, voulait_agir = "", False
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
                if self.calcul_non_verifie(messages, contenu):
                    continue
                break
            self.emettre({"type": "narration", "texte": contenu})
            permis = {o["function"]["name"] for o in outils_lecture}
            hors_phase = [a for a in appels if a["function"]["name"] not in permis]
            voulait_agir = voulait_agir or bool(hors_phase)
            messages += self.outils_du_tour([a for a in appels if a["function"]["name"] in permis])
            messages += [{"role": "tool", "tool_name": a["function"]["name"], "content":
                          "PAS ENCORE : on est en phase de préparation, rien ne s'écrit ni ne se lance avant que l'utilisateur ait "
                          "validé ton PLAN. Mets cette action dans le plan."} for a in hors_phase]
        else:
            messages.append({"role": "user", "content": "Assez exploré : écris maintenant ton PLAN (ligne « PLAN », puis les étapes numérotées)."})
            contenu, _ = self.tour(messages, None)
        if not re.match(r"\W*plan\b", contenu.strip(), re.I) and (voulait_agir or DIT_AVOIR_AGI.search(contenu)):
            # il a voulu écrire (ou prétend l'avoir fait) : il faut un plan, pas une réponse
            self.emettre({"type": "narration", "texte": contenu})
            messages.append({"role": "user", "content": "Cette tâche demande d'écrire ou de modifier : rien n'a encore été fait. "
                                                        "Écris maintenant ton PLAN (ligne « PLAN », puis les étapes numérotées)."})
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
            messages.append({"role": "user", "content": "Plan validé. Exécute-le maintenant, étape par étape, avec les outils. "
                                                        "Ne redemande PAS confirmation : l'utilisateur a déjà dit oui."})
        self.plan_valide = corrige.strip() if corrige and corrige.strip() else plan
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
        self.calculs, self.calcul_relance = 0, False
        self.plan_valide, self.ecritures, self.relances_plan, self.fichiers_ecrits = "", 0, 0, set()
        self.lus, self.oriente_recopie = set(), False
        self.emettre({"type": "equipe", "agents": [{"id": k, **v} for k, v in AGENTS.items()], "modele": conf["modele"],
                      "mission": self.mission})
        connecteurs = self.o.get("connecteurs")
        if connecteurs and connecteurs.lire_config()["serveurs"]:
            self.etat("eclaireur", "bureau", "branche les connecteurs", "")
            outils_mcp, self.mcp_index = connecteurs.outils_pour_agent(conf.get("mcp_outils_max", 24))
            # Les descriptions d'outils prennent beaucoup de mémoire de travail (GitHub seul : ~7 000 jetons). On ne charge
            # donc que les connecteurs dont la demande (ou la fin de la conversation) parle.
            texte = " ".join([tache] + [str(m.get("content") or "") for m in (historique or [])[-2:]]).lower()
            utiles = {serv for serv, _, _ in self.mcp_index.values() if connecteur_utile(serv, texte)}
            outils_mcp = [o for o in outils_mcp if self.mcp_index[o["function"]["name"]][0] in utiles]
            self.mcp_index = {k: v for k, v in self.mcp_index.items() if v[0] in utiles}
            self.outils = self.outils + outils_mcp
            if outils_mcp:
                self.emettre({"type": "narration", "texte": f"🔌 {len(outils_mcp)} outil(s) de connecteurs disponibles."})
        self.message_tache = {"role": "user", "content": tache}
        messages = [{"role": "system", "content": self.systeme()}] + self.historique_utile(historique) + [self.message_tache]
        if conf.get("plan_avant", True) and self.preparer(messages) == "fini":
            return
        etapes_plan = [e.strip() for e in re.findall(r"(?m)^\s*\d+\s*[.)-]\s*(.+)$", self.plan_valide or "")]
        if self.chantier_actif() and len(etapes_plan) >= 2:
            return self.chantier(etapes_plan)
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
                if self.calcul_non_verifie(messages, contenu):
                    continue
                if self.plan_pas_fini(messages, contenu):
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
