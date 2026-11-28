# Nouveautés d'Oroom

Chaque version a sa section `## <version>`. Le texte de la section est affiché dans Oroom (« Quoi de neuf ? ») et sur la
page de la version GitHub. Écrire pour l'utilisateur : ce qui change pour lui, en phrases simples.

## 2026.11.10

- Les dossiers de mémoire sont maintenant là où on les cherche : en ouvrant la Mémoire (bouton à gauche), un encadré « 📒 Dossiers de mémoire » en haut permet d'ajouter ou de retirer un dossier de notes (ton second cerveau, par exemple) ou un fichier toujours lu. Le même encadré est aussi dans Paramètres › Dossiers et Paramètres › Général.

## 2026.11.9

- Nouveau en mode équipe : l'outil « calculer ». Une IA locale devine les calculs et se trompe souvent sans le dire (jour de la semaine d'une date, nombre de jours, totaux, pourcentages). Maintenant, elle écrit le calcul et c'est Oroom qui le fait, exactement. Un seul outil couvre les dates, les montants, les comptages et les listes.
- Dates de publication automatiques : dans une recopie élément par élément (par exemple un calendrier de posts), tu donnes ta règle (« à partir du 2 décembre, mardi et jeudi à 8 h 30 pour LinkedIn ») et Oroom attribue lui-même une date exacte à chaque post, sans doublon ni jour inventé.
- Nouveau : des dossiers rattachés à la mémoire (Paramètres › Général). Ajoute ton dossier de notes (un « second cerveau », par exemple) : à chaque question, Oroom y cherche lui-même les passages qui parlent du sujet et les donne à l'IA, même si le dossier est cent fois trop gros pour elle. La ligne « 📒 Notes utilisées » montre où il a trouvé l'information. Tu peux aussi choisir un ou deux fichiers toujours lus. Oroom ne modifie jamais ces notes.
- Correction : la page Réglages › Agent ne s'ouvrait plus depuis la 2026.11.8.

## 2026.11.8

- Nouveau en mode équipe : la recopie fidèle, élément par élément. Quand tu demandes un fichier qui reprend plusieurs éléments d'autres fichiers (par exemple un calendrier avec tous les posts d'un kit), Oroom fait l'inventaire, recopie chaque élément séparément avec son texte sous les yeux de l'IA, vérifie que c'est bien du mot pour mot, puis assemble le fichier. Même une petite IA va jusqu'au bout sans résumer ni inventer ; un élément douteux est signalé « à vérifier ».
- L'agent choisit cette méthode tout seul quand il le faut.

## 2026.11.7

- Les outils des connecteurs (GitHub, Notion, Mail, Agenda) ne sont chargés que si ta demande en parle. Avant, ceux de GitHub occupaient à eux seuls près de la moitié de la mémoire de travail de l'agent, même pour une tâche sans rapport : l'agent est maintenant bien plus rapide et perd beaucoup moins le fil.
- Mode équipe : l'agent ne tourne plus en rond à te redemander « je le fais ? ». Quand le plan validé prévoit d'écrire un fichier, il passe à l'écriture ; s'il n'y arrive vraiment pas (fichier trop gros pour l'IA), il te le dit franchement.
- Rien n'est écrit ni lancé avant que tu aies validé le plan, même si l'IA essaie.
- Les longs fichiers sont lus par morceaux (avant, l'agent ne voyait que le début).
- Un long fichier peut s'écrire en plusieurs fois : demande par exemple « ajoute à la suite les éléments 4 à 6 ». Pendant une même tâche, l'agent ne peut plus écraser par erreur ce qu'il vient d'écrire.
- L'agent garde ses consignes même quand sa mémoire de travail se remplit, et a pour consigne de recopier un texte seulement s'il l'a sous les yeux (une petite IA peut encore reformuler : vérifie les longs fichiers qu'il produit).
- Les réglages s'adaptent à la mémoire de l'IA : une IA plus puissante lit de plus gros morceaux d'un coup.

## 2026.11.6

- Mode équipe : l'agent attend ta validation aussi longtemps qu'il faut. Tu peux faire autre chose et revenir valider le plan plus tard : il n'est plus annulé tout seul au bout de 15 minutes.
- L'agent ne perd plus le fil : le plan qu'il a proposé et ce qu'il a déjà regardé restent dans la conversation. Si tu as annulé un plan, écris simplement « vas-y » pour le relancer.
- L'agent relit maintenant une bien plus grande partie de la conversation (avant : seulement les 6 derniers messages).

## 2026.11.5

- Nouveau dans Paramètres › Général : « Ce que les IA savent de toi ». Tu peux remplir, compléter ou modifier le questionnaire à tout moment (activité, usages, tutoiement, longueur des réponses, niveau…), avec tes réponses précédentes déjà remplies.
- Tes réponses remplacent seulement celles du questionnaire dans la mémoire : ce que tu y as écrit toi-même et ce que les IA ont appris restent.

## 2026.11.4

- L'installation te laisse choisir où installer Oroom AI (par exemple sur le disque E:) ; le moteur Ollama s'installe alors à côté.
- Nouvelle étape « Où ranger les IA ? » à l'installation, et le dossier s'affiche avant le premier téléchargement (bouton « Changer de dossier… »). Dans Paramètres › Avancé, changer le dossier des IA s'applique tout de suite.
- Correction : le paragraphe d'explication des exemples du mode Équipe s'affichait 4 fois.
- Paramètres › Dossiers : tu peux autoriser un sous-dossier précis d'AppData (sauvegardes d'un jeu, mods, réglages d'un logiciel), après un avertissement. Navigateurs, messageries et gestionnaires de mots de passe restent toujours interdits, comme les fichiers de secrets.
- L'IA sait maintenant où elle est : elle connaît Oroom AI et ses fonctions, et peut te guider dans l'application.
- Oroom vérifie les nouvelles versions tous les quarts d'heure tant qu'il est ouvert : plus besoin de le fermer et le rouvrir pour voir la mise à jour.

## 2026.11.3

- Correction : la mémoire des IA (🧠) et le dossier Brouillons étaient inaccessibles dans la version installée (« dossier système bloqué »). Ils sont désormais toujours accessibles.
- À la première ouverture, quelques questions facultatives (activité, usages, tutoiement, longueur des réponses, niveau en informatique…) remplissent la mémoire : les IA te connaissent dès le départ. Pour le refaire : Aide › Première configuration.

## 2026.11.2

- Oroom s'appelle désormais Oroom AI partout (fenêtre, raccourcis, À propos).
- Trois thèmes clairs : Blanc, Gris clair et Beige (Paramètres › Apparence).
- Nouvel onglet Paramètres › Confidentialité : tout ce qui passe par Internet, au même endroit, avec les interrupteurs.
- L'installation demande si tu veux la recherche sur Internet et l'avertissement des nouvelles versions.
- « Configuration conseillée pour ce PC » s'affiche maintenant directement dans l'onglet Les IA.
- À la première ouverture, l'étape Dossiers permet d'ajouter et de retirer des dossiers.
- Explication des exemples du mode Équipe dans Paramètres › Avancé.

## 2026.11.1

Première version publique d'Oroom AI.

- Discute avec des IA qui tournent sur ton PC : gratuites, illimitées, privées. Oroom choisit tout seul la bonne IA.
- Lit tes documents : PDF (même scannés), Word, Excel, PowerPoint, OpenOffice, photos.
- Recherche sur Internet quand la question en a besoin (désactivable).
- Mode 👥 Équipe : un agent explore tes dossiers, te propose un plan et ne modifie rien sans ton accord. Tu peux lui ajouter des précisions pendant qu'il travaille.
- Connecteurs prêts à l'emploi : Mail, Agenda, Notion, GitHub. Les mots de passe restent sur ton PC, chiffrés par Windows.
- Les messages tapés pendant une réponse partent à la suite.
- Oroom te prévient quand une nouvelle version est disponible et se met à jour en un clic, en gardant tes réglages.
