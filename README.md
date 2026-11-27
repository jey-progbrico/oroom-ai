<p align="center"><img src="interface/logo.png" width="96" alt="Oroom"></p>

<h1 align="center">Oroom AI</h1>

<p align="center"><b>Des IA sur ton ordinateur : gratuites, illimitées, et tes fichiers restent chez toi.</b><br>
<i>Free, unlimited AI on your own PC — your files never leave it.</i></p>

---

## 🇫🇷 Présentation

Oroom est une application Windows pour discuter avec des intelligences artificielles qui tournent **sur ton propre PC**, grâce au moteur gratuit [Ollama](https://ollama.com). Pas d'abonnement, pas de limite, et tes questions, tes fichiers et tes conversations ne partent chez aucun service d'IA en ligne.

**Ce que fait Oroom**
- **Choisit tout seul la bonne IA** pour chaque question (rédaction, réflexion, code, images…).
- **Lit tes documents** : PDF (même scannés), Word, Excel, PowerPoint, OpenOffice, photos.
- **Cherche sur Internet** quand la question a besoin d'infos récentes (désactivable, et les sujets que tu déclares privés ne sont jamais envoyés).
- **Mode 👥 Équipe** : un agent qui explore tes dossiers, lit, cherche, te propose un plan, puis modifie des fichiers **seulement après ton accord** (copie de secours à chaque fois).
- **Connecteurs prêts à l'emploi** : Mail (Gmail, Yahoo, iCloud, Orange, Free…), Agenda (Google, Outlook, Apple), Notion, GitHub. Les mots de passe restent sur ton PC, chiffrés par Windows. L'agent prépare des brouillons de mails mais **n'envoie jamais rien** lui-même.
- **Laisse la place aux jeux** : les IA se mettent en pause quand un jeu ou un logiciel lourd tourne.
- **Recommande les IA adaptées à ton PC** (carte graphique, mémoire) et les installe en un clic.

**Installer**
1. Télécharge `Installer-Oroom-AI-<version>.exe` dans les [Releases](../../releases).
2. Lance-le. Windows peut afficher « Windows a protégé votre ordinateur » (l'installateur n'est pas encore signé) : clique « Informations complémentaires » puis « Exécuter quand même ».
3. L'installateur s'occupe de tout, Ollama compris, sans droits administrateur.

Il faut Windows 10 ou 11. Une carte graphique NVIDIA rend les IA bien plus rapides, mais n'est pas obligatoire.

**Vie privée** : Oroom n'envoie aucune statistique ni aucune donnée à son auteur. Le détail de ce qui passe par Internet est dans `installateur/conditions.txt` et dans Paramètres › À propos.

**Version officielle** : la page « À propos » affiche « Créé par SOBRIK » uniquement sur une copie officielle et intacte (liste des fichiers signée). Une copie modifiée l'indique d'elle-même.

## 🇬🇧 Overview

Oroom is a Windows app to chat with AI models running **locally on your PC** through the free [Ollama](https://ollama.com) engine — no subscription, no limits, nothing sent to online AI services. It picks the right model for each question, reads your documents (PDF, Office, OpenOffice, photos), searches the web when needed (optional), and offers a **Team mode** agent that explores your folders, proposes a plan, and only edits files **after you approve**. Built-in connectors: Mail, Calendar, Notion, GitHub (credentials stay on your PC, encrypted by Windows). The interface is in French for now.

Download the installer from [Releases](../../releases). Requires Windows 10/11; an NVIDIA GPU is recommended.

## Développer / Development

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\pythonw lancer.pyw
```

Le rôle de chaque fichier est décrit dans [LISEZMOI.md](LISEZMOI.md). L'installateur se fabrique avec `installateur/construire.py` (Python 3.12.10, Inno Setup 6).

## Licence / License

[MIT](LICENSE) © 2026 SOBRIK. Les IA téléchargées ont chacune leur propre licence (indiquée sur leur page ollama.com). Le nom « Oroom » et la mention SOBRIK désignent la version officielle : une copie modifiée ne doit pas se présenter comme telle.
