"""Dossiers rattachés à la mémoire (ex. un « second cerveau ») : Oroom y retrouve LUI-MÊME les passages utiles.

Un dossier de notes est souvent cent fois trop gros pour être lu d'un coup par une IA locale. À chaque question, ce module
découpe les notes en passages (par titre, puis par paragraphes), garde en cache ce qui a déjà été lu, et choisit les
quelques passages qui parlent le plus du sujet (recherche par mots, façon moteur de recherche). Seuls ces passages
sont donnés à l'IA : rapide, sans calcul lourd, identique sur tous les PC.

Lecture seule : ce module ne modifie jamais les notes.
"""
import math
import os
import re
import threading
import time
import unicodedata
from collections import Counter
from pathlib import Path

EXTENSIONS = {".md", ".markdown", ".txt"}
MAX_FICHIERS = 3000            # par dossier
MAX_OCTETS_FICHIER = 2_000_000
TAILLE_PASSAGE = 1200          # caractères
LISTE_VALIDE_S = 60            # la liste des fichiers d'un dossier est relue au plus une fois par minute
IGNORES = {".git", ".obsidian", ".trash", "node_modules", "__pycache__", ".venv"}
MOTS_VIDES = set("""le la les un une des du de d l au aux et ou mais donc or ni car que qu qui quoi dont ou ce cet cette ces
mon ma mes ton ta tes son sa ses notre nos votre vos leur leurs je tu il elle on nous vous ils elles me te se moi toi lui
en y ne pas plus moins tres tout tous toute toutes est sont etre avoir ai as a avons avez ont fait faire fais peut peux
pour par avec sans sur sous dans chez entre vers comme si alors aussi bien encore deja quand comment pourquoi combien
quel quelle quels quelles ca cela ceci c j m n s t est-ce voila vais va vont veux veut dois doit the and of to in is for
salut bonjour merci stp svp""".split())

VIEILLE_COPIE = re.compile(r"(avant|backup|sauvegarde|ancien|old|copie)|\d{4}-\d{2}-\d{2}", re.I)
_verrou = threading.Lock()
_fichiers = {}      # chemin → (mtime, taille, [passages]) ; passage = (titre, texte, Counter des termes)
_listes = {}        # dossier → (instant, [chemins])


def normaliser(t):
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def termes(t):
    """Mots utiles, sans accents, réduits à leurs 6 premières lettres (« projets » et « projet » se retrouvent)."""
    return [m[:6] for m in re.findall(r"[a-z0-9]{3,}", normaliser(t)) if m not in MOTS_VIDES]


def decouper(texte):
    """Passages : une section par titre Markdown ; une longue section est coupée entre deux paragraphes."""
    passages, chemin_titres = [], []
    for bloc in re.split(r"(?m)^(?=#{1,6}\s)", texte.replace("\r\n", "\n")):
        m = re.match(r"(#{1,6})\s+(.*)", bloc)
        if m:
            niveau = len(m.group(1))
            chemin_titres = chemin_titres[:niveau - 1] + [m.group(2).strip()]
        titre = " › ".join(chemin_titres)
        courant = ""
        for para in re.split(r"\n\s*\n", bloc):
            if courant and len(courant) + len(para) > TAILLE_PASSAGE:
                passages.append((titre, courant.strip()))
                courant = ""
            courant += para + "\n\n"
            while len(courant) > TAILLE_PASSAGE * 2:          # paragraphe énorme : coupé net
                passages.append((titre, courant[:TAILLE_PASSAGE].strip()))
                courant = courant[TAILLE_PASSAGE:]
        if courant.strip():
            passages.append((titre, courant.strip()))
    return [(t, x) for t, x in passages if len(x) > 20]


def lister(dossier):
    d = Path(dossier)
    with _verrou:
        deja = _listes.get(str(d))
    if deja and time.time() - deja[0] < LISTE_VALIDE_S:
        return deja[1]
    trouves = []
    if d.is_file():
        trouves = [d]
    elif d.is_dir():
        for base, sous, noms in os.walk(d):
            sous[:] = [s for s in sous if s.lower() not in IGNORES and not s.startswith(".")]
            trouves += [Path(base) / n for n in noms if Path(n).suffix.lower() in EXTENSIONS]
            if len(trouves) >= MAX_FICHIERS:
                break
    with _verrou:
        _listes[str(d)] = (time.time(), trouves[:MAX_FICHIERS])
    return trouves[:MAX_FICHIERS]


def passages_de(f):
    try:
        st = f.stat()
    except OSError:
        return []
    with _verrou:
        deja = _fichiers.get(str(f))
    if deja and deja[0] == st.st_mtime and deja[1] == st.st_size:
        return deja[2]
    if st.st_size > MAX_OCTETS_FICHIER:
        return []
    try:
        texte = f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    nom = f.stem.replace("_", " ")
    res = [(titre, x, Counter(termes(f"{nom} {titre} {titre} {x}"))) for titre, x in decouper(texte)]
    with _verrou:
        _fichiers[str(f)] = (st.st_mtime, st.st_size, res)
    return res


def chercher(dossiers, question, budget=4000, exclus=(), par_fichier=2):
    """Les passages des notes qui répondent le mieux à `question`, dans la limite de `budget` caractères.
    Renvoie [(fichier, titre, texte)]."""
    q = set(termes(question))
    if not q or budget < 200:
        return []
    exclus = {str(Path(e)) for e in exclus}
    tous = []
    for d in dossiers:
        for f in lister(d):
            if str(f) in exclus:
                continue
            tous += [(f, titre, texte, compte) for titre, texte, compte in passages_de(f)]
    if not tous:
        return []
    n = len(tous)
    presence = Counter(t for *_, compte in tous for t in q if t in compte)
    idf = {t: math.log(1 + (n - presence[t] + 0.5) / (presence[t] + 0.5)) for t in q}
    moyenne = sum(sum(c.values()) for *_, c in tous) / n or 1
    notes = []
    for f, titre, texte, compte in tous:
        longueur = sum(compte.values()) or 1
        score = sum(idf[t] * compte[t] * 2.2 / (compte[t] + 1.2 * (0.25 + 0.75 * longueur / moyenne)) for t in q if t in compte)
        trouves = sum(1 for t in q if t in compte)
        if trouves:
            if VIEILLE_COPIE.search(f.stem):                # ancienne copie datée : la version actuelle passe devant
                score *= 0.4
            notes.append((score * (1 + trouves / len(q)), f, titre, texte))
    notes.sort(key=lambda x: -x[0])
    if not notes:
        return []
    choisis, par_f, place = [], Counter(), budget
    seuil = notes[0][0] * 0.25                          # les passages qui parlent à peine du sujet ne valent pas la place
    for score, f, titre, texte in notes:
        if score < seuil or par_f[f] >= par_fichier:
            continue
        if len(texte) > place:
            if place < 400:
                break
            texte = texte[:place - 20].rsplit(" ", 1)[0] + " […]"
        choisis.append((f, titre, texte))
        par_f[f] += 1
        place -= len(texte) + len(f.name) + len(titre) + 8
        if place < 200:
            break
    return choisis


def bloc(dossiers, toujours, question, budget=4000):
    """Texte prêt à donner à l'IA (fichiers « toujours lus » d'abord, puis les passages trouvés), et la liste des fichiers."""
    morceaux, utilises, place = [], [], budget
    for f in [Path(x) for x in toujours or []]:
        if place < 400 or not f.is_file() or f.stat().st_size > MAX_OCTETS_FICHIER:
            continue
        texte = f.read_text(encoding="utf-8", errors="replace").strip()
        part = min(len(texte), max(400, place // 2))
        morceaux.append(f"[{f.name}]\n{texte[:part]}" + (" […]" if part < len(texte) else ""))
        utilises.append(f.name)
        place -= part + 40
    for f, titre, texte in chercher(dossiers, question, place, exclus=toujours or []):
        morceaux.append(f"[{f.name}{' › ' + titre if titre else ''}]\n{texte}")
        if f.name not in utilises:
            utilises.append(f.name)
    return "\n\n".join(morceaux), utilises
