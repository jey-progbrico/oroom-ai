"""Fenêtre Windows « Choisir un dossier » / « Choisir un fichier », au premier plan.

Lancé dans un programme à part par le serveur (python selecteur.py dossier|fichier "titre" "dossier de départ") :
écrit le chemin choisi sur la sortie, ou rien si l'utilisateur annule.
"""
import sys
import tkinter
from tkinter import filedialog

genre, titre, depart = (sys.argv[1:] + ["dossier", "Choisir", ""])[:3]
racine = tkinter.Tk()
racine.withdraw()
racine.attributes("-topmost", True)   # au-dessus de la fenêtre d'Oroom
racine.update()
if genre == "fichier":
    chemin = filedialog.askopenfilename(parent=racine, title=titre, initialdir=depart or None)
else:
    chemin = filedialog.askdirectory(parent=racine, title=titre, initialdir=depart or None, mustexist=True)
racine.destroy()
if chemin:
    sys.stdout.write(chemin.replace("/", "\\"))
