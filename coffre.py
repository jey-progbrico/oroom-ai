"""Coffre des secrets (mots de passe d'application, liens privés d'agenda).

Chiffrés avec la protection de Windows (DPAPI) : seul CE compte Windows, sur CE PC, peut les relire.
Copier le fichier ailleurs ou l'ouvrir depuis un autre compte ne donne qu'une suite d'octets illisible.
Rien n'est jamais envoyé à l'auteur d'Oroom ni à personne : le secret ne sert qu'à se connecter au service choisi.
"""
import base64
import ctypes
from ctypes import wintypes

_ENTROPIE = b"Oroom - coffre des connecteurs"


class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(octets):
    tampon = ctypes.create_string_buffer(octets, len(octets))
    return _BLOB(len(octets), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char))), tampon


def _appel(fonction, octets):
    entree, _t1 = _blob(octets)
    entropie, _t2 = _blob(_ENTROPIE)
    sortie = _BLOB()
    if not fonction(ctypes.byref(entree), None, ctypes.byref(entropie), None, None, 0x01, ctypes.byref(sortie)):
        raise OSError("le coffre de Windows refuse (secret enregistré par un autre compte ou un autre PC ?)")
    try:
        return ctypes.string_at(sortie.pbData, sortie.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(sortie.pbData)


def chiffrer(texte):
    """Texte → chaîne base64 illisible, liée au compte Windows."""
    crypt32 = ctypes.windll.crypt32
    return base64.b64encode(_appel(crypt32.CryptProtectData, texte.encode("utf-8"))).decode("ascii")


def dechiffrer(chaine):
    crypt32 = ctypes.windll.crypt32
    return _appel(crypt32.CryptUnprotectData, base64.b64decode(chaine)).decode("utf-8")
