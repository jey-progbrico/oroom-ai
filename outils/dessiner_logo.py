"""Dessine le logo d'Oroom (le O fermé avec sa petite porte) en icône Windows et en image.

Même dessin que interface/logo.svg (grille de 64), tracé à 1024 px puis réduit proprement.
Lancer :  python outils/dessiner_logo.py   →  interface/icone.ico + interface/logo.png
"""
from pathlib import Path

from PIL import Image, ImageDraw

RACINE = Path(__file__).resolve().parent.parent
FOND, TRAIT = (0x25, 0x25, 0x26, 255), (0xCD, 0xCD, 0xCD, 255)
S = 16                      # 64 unités × 16 = 1024 px


def u(x):
    return round(x * S)


img = Image.new("RGBA", (u(64), u(64)), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((0, 0, u(64) - 1, u(64) - 1), radius=u(14), fill=FOND)
# l'anneau (le O) : rayon 18, trait 5
r_ext = u(18 + 2.5)
d.ellipse((u(32) - r_ext, u(32) - r_ext, u(32) + r_ext, u(32) + r_ext), outline=TRAIT, width=u(5))
# la porte : bas du O ouvert, de x 27 à 37, haut arrondi (centre 32,39, rayon 5), trait 3,5
d.rectangle((u(27), u(39), u(37), u(50)), fill=FOND)
d.pieslice((u(27), u(34), u(37), u(44)), 180, 360, fill=FOND)
demi = u(3.5) / 2
d.line([(u(27), u(39)), (u(27), u(50))], fill=TRAIT, width=u(3.5))
d.line([(u(37), u(39)), (u(37), u(50))], fill=TRAIT, width=u(3.5))
r_arc = u(5) + demi
d.arc((u(32) - r_arc, u(39) - r_arc, u(32) + r_arc, u(39) + r_arc), 180, 360, fill=TRAIT, width=u(3.5))
for x in (u(27), u(37)):    # jonctions arrondies arc / montants
    d.ellipse((x - demi, u(39) - demi, x + demi, u(39) + demi), fill=TRAIT)

img.resize((512, 512), Image.LANCZOS).save(RACINE / "interface" / "logo.png")
img.save(RACINE / "interface" / "icone.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("ok")
