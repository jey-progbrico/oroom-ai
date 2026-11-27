"""Signature d'origine d'Oroom : la page « À propos » ne montre le nom de l'auteur que sur une copie officielle, intacte.

À la fabrication de l'installateur (installateur/construire.py), chaque fichier d'Oroom reçoit son empreinte SHA-256 ;
la liste (integrite.json) est signée avec la clé secrète de l'auteur, qui ne quitte jamais son PC.
Au démarrage, Oroom recalcule les empreintes : un fichier modifié, ajouté ou une liste falsifiée → version « modifiée »,
et la signature de l'auteur disparaît d'elle-même.

C'est un garde-fou, pas un cadenas : le code est lisible, quelqu'un de décidé peut retirer cette vérification.
Il protège le nom de l'auteur des copies bricolées présentées comme officielles.

Signature Ed25519 (RFC 8032) écrite ici en Python pur : aucune bibliothèque à télécharger.
"""
import hashlib
import json
from pathlib import Path

AUTEUR = "Créé par SOBRIK"
# Clé publique de l'auteur (la clé secrète correspondante reste sur son PC, jamais dans Git).
CLE_PUBLIQUE = "b6af461a4d87130c46bf202c996c2bd5fc68de9b68a9d52ed4cc28ca1a4d214c"
FICHIER = "integrite.json"
# Fichiers de code qui ne peuvent pas apparaître sans faire partie de la liste signée.
EXTENSIONS_CODE = {".py", ".pyw", ".js", ".html", ".css"}
DOSSIERS_HORS_LISTE = {"python", "__pycache__", "config", "brouillons", "versions", ".venv", ".git", "installateur", "outils"}

# ------------------------------------------------------------------ Ed25519 (RFC 8032)
_P = 2 ** 255 - 19
_Q = 2 ** 252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, _P - 2, _P) % _P
_I = pow(2, (_P - 1) // 4, _P)


def _retrouver_x(y, signe):
    if y >= _P:
        return None
    x2 = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P)
    if x2 == 0:
        return None if signe else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P:
        x = x * _I % _P
    if (x * x - x2) % _P:
        return None
    if (x & 1) != signe:
        x = _P - x
    return x


_GY = 4 * pow(5, _P - 2, _P) % _P
_GX = _retrouver_x(_GY, 0)
_G = (_GX, _GY, 1, _GX * _GY % _P)


def _ajouter(a, b):
    m = (a[1] - a[0]) * (b[1] - b[0]) % _P
    n = (a[1] + a[0]) * (b[1] + b[0]) % _P
    c = 2 * a[3] * b[3] * _D % _P
    d = 2 * a[2] * b[2] % _P
    e, f, g, h = n - m, d - c, d + c, n + m
    return (e * f % _P, g * h % _P, f * g % _P, e * h % _P)


def _multiplier(s, point):
    r = (0, 1, 1, 0)
    while s:
        if s & 1:
            r = _ajouter(r, point)
        point = _ajouter(point, point)
        s >>= 1
    return r


def _egaux(a, b):
    return not (a[0] * b[2] - b[0] * a[2]) % _P and not (a[1] * b[2] - b[1] * a[2]) % _P


def _compresser(point):
    zi = pow(point[2], _P - 2, _P)
    x, y = point[0] * zi % _P, point[1] * zi % _P
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _decompresser(octets):
    y = int.from_bytes(octets, "little")
    signe, y = y >> 255, y & ((1 << 255) - 1)
    x = _retrouver_x(y, signe)
    return None if x is None else (x, y, 1, x * y % _P)


def _h(octets):
    return int.from_bytes(hashlib.sha512(octets).digest(), "little")


def _deriver(secret):
    h = hashlib.sha512(secret).digest()
    a = int.from_bytes(h[:32], "little") & ((1 << 254) - 8) | (1 << 254)
    return a, h[32:]


def cle_publique(secret):
    return _compresser(_multiplier(_deriver(secret)[0], _G))


def signer(secret, message):
    a, prefixe = _deriver(secret)
    publique = _compresser(_multiplier(a, _G))
    r = _h(prefixe + message) % _Q
    grand_r = _compresser(_multiplier(r, _G))
    s = (r + _h(grand_r + publique + message) % _Q * a) % _Q
    return grand_r + s.to_bytes(32, "little")


def verifier(publique, message, signature):
    if len(publique) != 32 or len(signature) != 64:
        return False
    a, r = _decompresser(publique), _decompresser(signature[:32])
    s = int.from_bytes(signature[32:], "little")
    if not a or not r or s >= _Q:
        return False
    h = _h(signature[:32] + publique + message) % _Q
    return _egaux(_multiplier(s, _G), _ajouter(r, _multiplier(h, a)))


# ------------------------------------------------------------------ liste des fichiers
def empreinte(chemin):
    return hashlib.sha256(Path(chemin).read_bytes()).hexdigest()


def message_signe(fichiers, version):
    return json.dumps({"version": version, "fichiers": fichiers}, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def fabriquer_liste(racine, chemins, version, secret):
    """Appelé par construire.py : empreintes de tous les fichiers livrés + signature de l'auteur."""
    fichiers = {c.replace("\\", "/"): empreinte(Path(racine) / c) for c in chemins}
    signature = signer(secret, message_signe(fichiers, version)).hex()
    return {"version": version, "fichiers": fichiers, "signature": signature}


def etat(racine):
    """{"officielle": bool, "statut": "officielle" | "modifiee" | "developpement", "detail": "..."}"""
    racine = Path(racine)
    f = racine / FICHIER
    if not f.exists():
        return {"officielle": False, "statut": "developpement", "detail": "copie de travail, sans liste signée"}
    try:
        liste = json.loads(f.read_text(encoding="utf-8"))
        ok = CLE_PUBLIQUE and verifier(bytes.fromhex(CLE_PUBLIQUE), message_signe(liste["fichiers"], liste["version"]),
                                       bytes.fromhex(liste["signature"]))
    except (OSError, ValueError, KeyError, TypeError):
        ok = False
    if not ok:
        return {"officielle": False, "statut": "modifiee", "detail": "liste des fichiers non signée par l'auteur"}
    for chemin, attendu in liste["fichiers"].items():
        try:
            if empreinte(racine / chemin) != attendu:
                return {"officielle": False, "statut": "modifiee", "detail": f"fichier modifié : {chemin}"}
        except OSError:
            return {"officielle": False, "statut": "modifiee", "detail": f"fichier manquant : {chemin}"}
    connus = set(liste["fichiers"])
    for p in racine.rglob("*"):
        rel = p.relative_to(racine)
        if p.suffix.lower() in EXTENSIONS_CODE and p.is_file() and not (set(rel.parts[:-1]) & DOSSIERS_HORS_LISTE) \
                and rel.as_posix() not in connus:
            return {"officielle": False, "statut": "modifiee", "detail": f"fichier ajouté : {rel.as_posix()}"}
    return {"officielle": True, "statut": "officielle", "detail": f"version {liste['version']} signée, intacte"}
