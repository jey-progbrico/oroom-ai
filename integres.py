"""Connecteurs intégrés à Oroom : rien à installer, une carte à remplir dans Paramètres › Connecteurs.

- Mail : chercher et lire les mails, préparer des BROUILLONS (jamais d'envoi : l'utilisateur relit et envoie lui-même).
  Connexion IMAP chiffrée (TLS) avec l'adresse + un mot de passe d'application ; le mot de passe est rangé dans le coffre
  de Windows (coffre.py) et ne part que vers le serveur du fournisseur de mail.
- Agenda : lecture des rendez-vous depuis l'adresse privée iCal de l'agenda (Google, Outlook, Apple…).

Chaque connecteur a la même forme qu'un client MCP (connecteurs.Client) : outils, erreur, demarrer(), appeler(), vivant(), arreter().
"""
import email
import email.policy
import html
import imaplib
import re
import time
import urllib.request
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

import coffre

# ---------------------------------------------------------------- fournisseurs de mail
# mdp : "application" = mot de passe spécial à créer chez le fournisseur ; "habituel" = celui de la boîte mail.
FOURNISSEURS = {
    "gmail": {"nom": "Gmail", "domaines": ["gmail.com", "googlemail.com"], "imap": "imap.gmail.com", "mdp": "application",
              "page": "https://myaccount.google.com/apppasswords", "prerequis": "https://myaccount.google.com/signinoptions/twosv",
              "etapes": ["Clique « Ouvrir la page Gmail » ci-dessous (connecte-toi si Google le demande).",
                         "Dans « Nom de l'application », écris Oroom puis clique « Créer ».",
                         "Google affiche un code de 16 lettres : copie-le dans la case ci-dessous."],
              "si_absent": "Si Google dit que la page n'est pas disponible, active d'abord la « Validation en deux étapes » "
                           "(bouton ci-dessus), puis recommence."},
    "yahoo": {"nom": "Yahoo", "domaines": ["yahoo.fr", "yahoo.com", "ymail.com"], "imap": "imap.mail.yahoo.com", "mdp": "application",
              "page": "https://login.yahoo.com/myaccount/security/app-password",
              "etapes": ["Clique « Ouvrir la page Yahoo » ci-dessous.", "Donne le nom Oroom et clique « Générer ».",
                         "Copie le code affiché dans la case ci-dessous."]},
    "icloud": {"nom": "iCloud", "domaines": ["icloud.com", "me.com", "mac.com"], "imap": "imap.mail.me.com", "mdp": "application",
               "page": "https://account.apple.com/account/manage",
               "etapes": ["Clique « Ouvrir la page Apple » ci-dessous et connecte-toi.",
                          "Ouvre « Mots de passe pour applications », clique « + » et donne le nom Oroom.",
                          "Copie le mot de passe affiché dans la case ci-dessous."]},
    "orange": {"nom": "Orange", "domaines": ["orange.fr", "wanadoo.fr"], "imap": "imap.orange.fr", "mdp": "habituel"},
    "free": {"nom": "Free", "domaines": ["free.fr"], "imap": "imap.free.fr", "mdp": "habituel"},
    "sfr": {"nom": "SFR", "domaines": ["sfr.fr", "neuf.fr"], "imap": "imap.sfr.fr", "mdp": "habituel"},
    "laposte": {"nom": "La Poste", "domaines": ["laposte.net"], "imap": "imap.laposte.net", "mdp": "habituel"},
    "gmx": {"nom": "GMX", "domaines": ["gmx.fr", "gmx.com", "gmx.net"], "imap": "imap.gmx.com", "mdp": "habituel"},
    # Microsoft n'accepte plus cette connexion simple pour les boîtes personnelles : il faudra « Se connecter avec Microsoft ».
    "microsoft": {"nom": "Outlook / Hotmail", "domaines": ["outlook.com", "outlook.fr", "hotmail.com", "hotmail.fr", "live.com", "live.fr", "msn.com"],
                  "imap": "", "mdp": "impossible"},
}


def fournisseur(adresse):
    domaine = adresse.rsplit("@", 1)[-1].strip().lower()
    for ident, f in FOURNISSEURS.items():
        if domaine in f["domaines"]:
            return ident, f
    return "autre", {"nom": domaine or "autre", "imap": f"imap.{domaine}" if domaine else "", "mdp": "habituel"}


def catalogue():
    """Pour l'écran Paramètres : ce qu'il faut demander, et comment l'expliquer."""
    return {"fournisseurs": FOURNISSEURS, "agendas": AGENDAS}


def _texte_html(contenu):
    contenu = re.sub(r"(?is)<(script|style).*?</\1>", " ", contenu)
    contenu = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", contenu)
    return re.sub(r"[ \t]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", contenu))).strip()


def _guillemets(texte):
    return '"' + texte.replace("\\", "\\\\").replace('"', '\\"') + '"'


class ClientMail:
    sans_accord = {"mail_chercher", "mail_lire"}   # lire : sans demander ; le brouillon est toujours montré avant
    outils = [
        {"name": "mail_chercher", "description": "Cherche des mails dans la boîte de l'utilisateur (les plus récents d'abord). "
                                                  "Renvoie pour chacun : id, date, expéditeur, sujet. Lis-en un avec mail_lire.",
         "inputSchema": {"type": "object", "properties": {
             "texte": {"type": "string", "description": "mots à chercher dans le mail (vide = tous)"},
             "expediteur": {"type": "string", "description": "adresse ou nom de l'expéditeur (facultatif)"},
             "jours": {"type": "integer", "description": "chercher dans les N derniers jours (défaut 30)"},
             "dossier": {"type": "string", "description": "dossier de la boîte (défaut INBOX = boîte de réception)"}}}},
        {"name": "mail_lire", "description": "Lit un mail en entier (expéditeur, destinataires, date, sujet, texte, pièces jointes). "
                                             "Ne le marque pas comme lu.",
         "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}, "dossier": {"type": "string"}}, "required": ["id"]}},
        {"name": "mail_brouillon", "description": "Prépare un BROUILLON dans la boîte mail de l'utilisateur (il ne part PAS) : "
                                                  "l'utilisateur le relira et l'enverra lui-même. Pour répondre à un mail, donne son id.",
         "inputSchema": {"type": "object", "properties": {
             "a": {"type": "string", "description": "destinataire(s), séparés par des virgules (facultatif si en_reponse_a)"},
             "sujet": {"type": "string"}, "texte": {"type": "string", "description": "corps du mail"},
             "en_reponse_a": {"type": "string", "description": "id du mail auquel on répond (facultatif)"}}, "required": ["texte"]}},
    ]

    def __init__(self, nom, conf):
        self.nom, self.conf, self.erreur, self.pret = nom, conf, None, False

    # -------------------------------------------------- connexion
    def _connexion(self):
        c = self.conf["compte"]
        try:
            imap = imaplib.IMAP4_SSL(c["serveur"], int(c.get("port", 993)), timeout=20)
        except OSError as e:
            raise RuntimeError(f"serveur de mail injoignable ({c['serveur']}) : vérifie Internet ou l'adresse du serveur") from e
        try:
            imap.login(c["adresse"], coffre.dechiffrer(self.conf["secret"]))
        except imaplib.IMAP4.error as e:
            imap.shutdown()
            message = str(e)
            if "Application-specific password required" in message or "app password" in message.lower():
                raise RuntimeError("ce fournisseur exige un mot de passe d'APPLICATION, pas ton mot de passe habituel") from e
            raise RuntimeError("mot de passe refusé : vérifie que tu as copié le bon mot de passe "
                               + ("d'application (16 lettres), pas ton mot de passe habituel"
                                  if fournisseur(c["adresse"])[1].get("mdp") == "application" else "de ta boîte mail")) from e
        return imap

    def demarrer(self):
        imap = self._connexion()
        imap.logout()
        self.pret = True
        return self.outils

    def vivant(self):
        return self.pret

    def arreter(self):
        self.pret = False

    def appeler(self, outil, args, delai=120):
        try:
            return {"mail_chercher": self.chercher, "mail_lire": self.lire, "mail_brouillon": self.brouillon}[outil](**(args or {}))
        except TypeError as e:
            return f"ERREUR : paramètres incorrects ({e})"
        except Exception as e:
            return f"ERREUR : {e}"

    # -------------------------------------------------- outils
    def chercher(self, texte="", expediteur="", jours=30, dossier="INBOX", **_):
        jours = max(1, min(int(jours or 30), 3650))
        imap = self._connexion()
        try:
            imap.select(_guillemets(dossier or "INBOX"), readonly=True)
            criteres = ["SINCE", (date.today() - timedelta(days=jours)).strftime("%d-%b-%Y")]
            if expediteur:
                criteres += ["FROM", _guillemets(expediteur.encode("ascii", "ignore").decode())]
            if texte.strip():
                imap.literal = texte.strip().encode("utf-8")
                typ, donnees = imap.uid("SEARCH", "CHARSET", "UTF-8", *criteres, "TEXT")
            else:
                typ, donnees = imap.uid("SEARCH", *criteres)
            ids = (donnees[0] or b"").split()[-15:][::-1]
            if not ids:
                return "Aucun mail trouvé."
            lignes = []
            typ, reponse = imap.uid("FETCH", b",".join(ids), "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            for morceau in reponse:
                if not isinstance(morceau, tuple):
                    continue
                uid = re.search(rb"UID (\d+)", morceau[0])
                m = email.message_from_bytes(morceau[1], policy=email.policy.default)
                lignes.append((int(uid.group(1)) if uid else 0, f"id={uid.group(1).decode() if uid else '?'} | {m.get('Date', '')[:25]} | "
                                                                  f"de {m.get('From', '')} | {m.get('Subject', '(sans sujet)')}"))
            return "\n".join(l for _, l in sorted(lignes, reverse=True))
        finally:
            imap.logout()

    def _message(self, imap, ident, dossier):
        imap.select(_guillemets(dossier or "INBOX"), readonly=True)
        typ, reponse = imap.uid("FETCH", str(ident).encode(), "(BODY.PEEK[])")
        brut = next((m[1] for m in reponse if isinstance(m, tuple)), None)
        if not brut:
            raise RuntimeError(f"mail {ident} introuvable dans {dossier or 'INBOX'}")
        return email.message_from_bytes(brut, policy=email.policy.default)

    def lire(self, id, dossier="INBOX", **_):
        imap = self._connexion()
        try:
            m = self._message(imap, id, dossier)
        finally:
            imap.logout()
        corps = m.get_body(preferencelist=("plain", "html"))
        texte = ""
        if corps:
            texte = corps.get_content()
            if corps.get_content_type() == "text/html":
                texte = _texte_html(texte)
        pieces = [p.get_filename() for p in m.iter_attachments() if p.get_filename()]
        entete = "\n".join(f"{k} : {m.get(k)}" for k in ("From", "To", "Cc", "Date", "Subject") if m.get(k))
        return (entete + (f"\nPièces jointes : {', '.join(pieces)}" if pieces else "") + "\n\n" + texte.strip())[:12000]

    def _dossier_brouillons(self, imap):
        typ, lignes = imap.list()
        for l in lignes or []:
            l = l.decode("utf-8", "replace") if isinstance(l, bytes) else str(l)
            if "\\Drafts" in l:
                nom = re.search(r'"([^"]+)"\s*$', l) or re.search(r"(\S+)\s*$", l)
                return nom.group(1)
        return "Drafts"

    def brouillon(self, texte, a="", sujet="", en_reponse_a="", **_):
        c = self.conf["compte"]
        imap = self._connexion()
        try:
            m = EmailMessage()
            if en_reponse_a:
                original = self._message(imap, en_reponse_a, "INBOX")
                a = a or original.get("Reply-To") or original.get("From", "")
                sujet = sujet or ("Re: " + re.sub(r"^(re|tr|fwd?)\s*:\s*", "", original.get("Subject", ""), flags=re.I))
                if original.get("Message-ID"):
                    m["In-Reply-To"] = original["Message-ID"]
                    m["References"] = (original.get("References", "") + " " + original["Message-ID"]).strip()
            if not a:
                return "ERREUR : il manque le destinataire."
            m["From"], m["To"], m["Subject"] = c["adresse"], a, sujet or "(sans sujet)"
            m["Date"], m["Message-ID"] = formatdate(localtime=True), make_msgid(domain=c["adresse"].rsplit("@", 1)[-1])
            m.set_content(texte)
            dossier = self._dossier_brouillons(imap)
            typ, reponse = imap.append(_guillemets(dossier), "(\\Draft)", imaplib.Time2Internaldate(time.time()),
                                       m.as_bytes(policy=email.policy.SMTP))
            if typ != "OK":
                raise RuntimeError(f"le serveur refuse le brouillon ({reponse})")
        finally:
            imap.logout()
        return (f"Brouillon enregistré dans « {dossier} » (à : {parseaddr(a)[1] or a}, sujet : {m['Subject']}). "
                "Il n'est PAS envoyé : l'utilisateur doit l'ouvrir dans sa messagerie, le relire et l'envoyer lui-même.")


# ---------------------------------------------------------------- agenda (adresse privée iCal)
AGENDAS = {
    "google": {"nom": "Google Agenda", "page": "https://calendar.google.com/calendar/u/0/r/settings",
               "etapes": ["Clique « Ouvrir Google Agenda » ci-dessous.",
                          "À gauche, sous « Paramètres de mes agendas », clique sur ton agenda (ton nom).",
                          "Descends jusqu'à « Adresse secrète au format iCal » et clique l'icône copier.",
                          "Colle-la dans la case ci-dessous (elle commence par https://calendar.google.com)."]},
    "outlook": {"nom": "Outlook", "page": "https://outlook.live.com/calendar/0/options/calendar/SharedCalendars",
                "etapes": ["Clique « Ouvrir Outlook » ci-dessous.",
                           "Dans « Publier un calendrier », choisis ton calendrier et « Peut afficher tous les détails », puis « Publier ».",
                           "Copie le lien ICS qui apparaît et colle-le dans la case ci-dessous."]},
    "apple": {"nom": "Apple (iCloud)", "page": "https://www.icloud.com/calendar/",
              "etapes": ["Clique « Ouvrir iCloud » ci-dessous.",
                         "À côté de ton calendrier, clique l'icône de partage et coche « Calendrier public ».",
                         "Copie le lien (webcal://…) et colle-le dans la case ci-dessous."]},
}
JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
JOURS_ICS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def _date_ics(valeur, params):
    """→ (datetime local naïf, journée entière ?). Heures UTC (Z) converties en heure du PC ; avec TZID : prises telles quelles."""
    v = valeur.strip()
    if "VALUE=DATE" in params or re.fullmatch(r"\d{8}", v):
        return datetime.strptime(v[:8], "%Y%m%d"), True
    d = datetime.strptime(v.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
    if v.endswith("Z"):
        d = d.replace(tzinfo=__import__("datetime").timezone.utc).astimezone().replace(tzinfo=None)
    return d, False


def lire_ics(texte):
    lignes = re.sub(r"\r?\n[ \t]", "", texte).splitlines()
    evenements, ev = [], None
    for l in lignes:
        if l == "BEGIN:VEVENT":
            ev = {"exdates": set()}
        elif l == "END:VEVENT" and ev is not None:
            if "debut" in ev:
                evenements.append(ev)
            ev = None
        elif ev is not None and ":" in l:
            cle, valeur = l.split(":", 1)
            nom, _, params = cle.partition(";")
            if nom in ("DTSTART", "DTEND"):
                ev["debut" if nom == "DTSTART" else "fin"], ev["journee"] = _date_ics(valeur, params)
            elif nom in ("SUMMARY", "LOCATION", "DESCRIPTION", "UID"):
                ev[nom.lower()] = valeur.replace("\\n", " ").replace("\\,", ",").replace("\\;", ";").strip()
            elif nom == "RRULE":
                ev["rrule"] = dict(p.split("=", 1) for p in valeur.split(";") if "=" in p)
            elif nom == "EXDATE":
                for x in valeur.split(","):
                    ev["exdates"].add(_date_ics(x, params)[0])
            elif nom == "RECURRENCE-ID":
                ev["remplace"] = _date_ics(valeur, params)[0]
            elif nom == "STATUS":
                ev["annule"] = valeur.strip().upper() == "CANCELLED"
    return evenements


def occurrences(ev, debut, fin):
    """Dates de début d'un événement (répétitions comprises) qui tombent dans [debut, fin[."""
    d0, r = ev["debut"], ev.get("rrule")
    if not r:
        return [d0] if debut <= d0 < fin or (ev.get("fin") and d0 < debut < ev["fin"]) else []
    freq, pas = r.get("FREQ"), int(r.get("INTERVAL", 1))
    compte = int(r["COUNT"]) if "COUNT" in r else None
    jusqua = _date_ics(r["UNTIL"], "")[0] if "UNTIL" in r else None
    jours = [JOURS_ICS[j[-2:]] for j in r.get("BYDAY", "").split(",") if j[-2:] in JOURS_ICS] if freq == "WEEKLY" else []
    sortie, n, courant = [], 0, d0
    for _ in range(5000):
        candidats = ([courant - timedelta(days=courant.weekday()) + timedelta(days=j) for j in sorted(jours)]
                     if jours else [courant])
        for c in candidats:
            if c < d0:
                continue
            if (jusqua and c > jusqua) or (compte is not None and n >= compte) or c >= fin:
                return sortie
            n += 1
            if c >= debut and c not in ev["exdates"]:
                sortie.append(c)
        if freq == "DAILY":
            courant += timedelta(days=pas)
        elif freq == "WEEKLY":
            courant += timedelta(weeks=pas)
        elif freq == "MONTHLY":
            m = courant.month - 1 + pas
            try:
                courant = courant.replace(year=courant.year + m // 12, month=m % 12 + 1)
            except ValueError:   # 31 du mois : mois suivant sans 31
                courant = courant.replace(day=28, year=courant.year + m // 12, month=m % 12 + 1)
        elif freq == "YEARLY":
            courant = courant.replace(year=courant.year + pas)
        else:
            return sortie
    return sortie


class ClientAgenda:
    sans_accord = {"agenda_evenements"}
    outils = [{"name": "agenda_evenements",
               "description": "Rendez-vous de l'agenda de l'utilisateur sur une période (lecture seule). Dates au format AAAA-MM-JJ.",
               "inputSchema": {"type": "object", "properties": {
                   "debut": {"type": "string", "description": "premier jour (défaut : aujourd'hui)"},
                   "jours": {"type": "integer", "description": "nombre de jours à couvrir (défaut 7, max 62)"},
                   "texte": {"type": "string", "description": "ne garder que les rendez-vous contenant ce mot (facultatif)"}}}}]

    def __init__(self, nom, conf):
        self.nom, self.conf, self.erreur, self.pret = nom, conf, None, False
        self.cache = (0, [])

    def _evenements(self):
        if time.time() - self.cache[0] < 300:
            return self.cache[1]
        lien = coffre.dechiffrer(self.conf["secret"]).strip()
        lien = re.sub(r"^webcal://", "https://", lien, flags=re.I)
        try:
            r = urllib.request.urlopen(urllib.request.Request(lien, headers={"User-Agent": "Oroom"}), timeout=20)
            texte = r.read(20_000_000).decode("utf-8", "replace")
        except Exception as e:
            raise RuntimeError("agenda injoignable : vérifie le lien (il a peut-être été réinitialisé) et Internet") from e
        if "BEGIN:VCALENDAR" not in texte:
            raise RuntimeError("ce lien n'est pas un agenda iCal (il doit finir par .ics ou venir de « Adresse secrète au format iCal »)")
        self.cache = (time.time(), lire_ics(texte))
        return self.cache[1]

    def demarrer(self):
        self.cache = (0, [])
        self._evenements()
        self.pret = True
        return self.outils

    def vivant(self):
        return self.pret

    def arreter(self):
        self.pret = False

    def appeler(self, outil, args, delai=120):
        try:
            return self.evenements(**(args or {}))
        except Exception as e:
            return f"ERREUR : {e}"

    def evenements(self, debut="", jours=7, texte="", **_):
        try:
            d = datetime.strptime(debut[:10], "%Y-%m-%d") if debut else datetime.combine(date.today(), datetime.min.time())
        except ValueError:
            return "ERREUR : date de début au format AAAA-MM-JJ"
        f = d + timedelta(days=max(1, min(int(jours or 7), 62)))
        tous = self._evenements()
        remplaces = {(e.get("uid"), e["remplace"]) for e in tous if "remplace" in e}
        lignes = []
        for e in tous:
            if e.get("annule") or (texte and texte.lower() not in (e.get("summary", "") + " " + e.get("location", "")).lower()):
                continue
            duree = (e["fin"] - e["debut"]) if e.get("fin") else timedelta(hours=0 if e.get("journee") else 1)
            for o in occurrences(e, d, f):
                if "remplace" not in e and (e.get("uid"), o) in remplaces:
                    continue   # cette occurrence a été déplacée / modifiée : sa nouvelle version est listée à part
                quand = f"{JOURS[o.weekday()]} {o.day} {MOIS[o.month - 1]}"
                quand += " (toute la journée)" if e.get("journee") else f" {o:%H:%M}–{o + duree:%H:%M}"
                lignes.append((o, f"{quand} · {e.get('summary', '(sans titre)')}" + (f" · {e['location']}" if e.get("location") else "")))
        if not lignes:
            return f"Aucun rendez-vous du {d:%d/%m/%Y} au {f - timedelta(days=1):%d/%m/%Y}."
        return "\n".join(l for _, l in sorted(lignes)[:80])


def creer(nom, conf):
    return {"mail": ClientMail, "agenda": ClientAgenda}[conf["integre"]](nom, conf)
