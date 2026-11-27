"""Recherche Internet d'Oroom (déclenchée automatiquement par l'aiguilleur quand la question en a besoin).

chercher(requete) -> [{"titre", "url", "extrait"}]   : résultats du moteur (DuckDuckGo, version HTML)
lire_pages(resultats) -> [{"titre", "url", "texte"}] : texte utile des meilleures pages, lues en parallèle

Seule la REQUÊTE part sur Internet (vers le moteur, puis les sites lus). L'IA, elle, reste sur le PC.
Le texte des pages est fourni à l'IA comme simple information : elle n'a aucun moyen d'agir sur le PC.
"""
import html
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

ENTETES = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.6",
}
MAX_PAGE_OCTETS = 1_500_000
MAX_TEXTE_PAGE = 2500
SITES_IGNORES = ("youtube.com", "facebook.com", "instagram.com", "tiktok.com", "x.com", "twitter.com", "pinterest.")


def _get(url, timeout=8):
    req = urllib.request.Request(url, headers=ENTETES)
    with urllib.request.urlopen(req, timeout=timeout) as rep:
        type_ = rep.headers.get("Content-Type", "")
        if "html" not in type_ and "text" not in type_:
            return ""
        brut = rep.read(MAX_PAGE_OCTETS)
        enc = rep.headers.get_content_charset() or "utf-8"
        return brut.decode(enc, errors="replace")


def chercher(requete, nombre=6):
    page = _get("https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": requete, "kl": "fr-fr"}))
    resultats = []
    for m in re.finditer(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=<a[^>]+class="result__a"|$)',
                         page, re.S):
        lien, titre, reste = m.groups()
        lien = html.unescape(lien)
        if "uddg=" in lien:  # lien de redirection DuckDuckGo → vraie adresse
            lien = urllib.parse.unquote(urllib.parse.parse_qs(urllib.parse.urlparse(lien).query).get("uddg", [""])[0])
        if not lien.startswith("http") or "duckduckgo.com/y.js" in lien or any(s in lien for s in SITES_IGNORES):
            continue
        extrait = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', reste, re.S)
        nettoyer = lambda t: html.unescape(re.sub(r"<[^>]+>", "", t)).strip()
        resultats.append({"titre": nettoyer(titre), "url": lien, "extrait": nettoyer(extrait.group(1)) if extrait else ""})
        if len(resultats) >= nombre:
            break
    return resultats


class _Texte(HTMLParser):
    """Garde le texte lisible d'une page (sans menus, scripts, pieds de page)."""
    IGNORER = {"script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg", "button", "iframe"}
    BLOCS = {"p", "li", "h1", "h2", "h3", "h4", "tr", "br", "div", "section", "article", "td", "th"}

    def __init__(self):
        super().__init__()
        self.profondeur_ignoree = 0
        self.morceaux = []

    def handle_starttag(self, tag, attrs):
        if tag in self.IGNORER:
            self.profondeur_ignoree += 1
        elif tag in self.BLOCS:
            self.morceaux.append("\n")

    def handle_endtag(self, tag):
        if tag in self.IGNORER and self.profondeur_ignoree:
            self.profondeur_ignoree -= 1

    def handle_data(self, data):
        if not self.profondeur_ignoree:
            self.morceaux.append(data)

    def texte(self):
        lignes = [re.sub(r"\s+", " ", l).strip() for l in "".join(self.morceaux).split("\n")]
        return "\n".join(l for l in lignes if len(l) > 30)  # écarte les bouts de menus


def _lire(resultat):
    try:
        p = _Texte()
        p.feed(_get(resultat["url"], timeout=7))
        texte = p.texte()
    except Exception:
        texte = ""
    texte = texte or resultat["extrait"]
    return {"titre": resultat["titre"], "url": resultat["url"], "texte": texte[:MAX_TEXTE_PAGE]}


def lire_pages(resultats, nombre=4):
    with ThreadPoolExecutor(max_workers=6) as pool:
        pages = list(pool.map(_lire, resultats[: nombre + 2]))
    pages = [p for p in pages if len(p["texte"]) > 120]
    return pages[:nombre]
