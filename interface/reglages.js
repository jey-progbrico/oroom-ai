// Oroom — barre de menus (en haut), fenêtre Paramètres (bouton ⚙ en bas à gauche), statistiques de jetons.
// Préférences d'affichage : gardées dans le navigateur (localStorage). Réglages de l'agent et connecteurs : côté serveur.

// ================================================================== préférences d'affichage
const PREFS_DEFAUT = { prenom: "", theme: "gris", taille: 14, arrondis: "doux", entree: "entree" };
function prefs() { return { ...PREFS_DEFAUT, ...JSON.parse(localStorage.getItem("atelier_prefs") || "{}") }; }
function changerPref(cle, valeur) {
  localStorage.setItem("atelier_prefs", JSON.stringify({ ...prefs(), [cle]: valeur }));
  appliquerPrefs();
}
function appliquerPrefs() {
  const p = prefs();
  document.body.dataset.theme = p.theme;
  document.documentElement.style.setProperty("--taille-texte", p.taille + "px");
  document.documentElement.style.setProperty("--rayon", { net: "4px", normal: "7px", doux: "10px" }[p.arrondis] || "10px");
  document.body.dataset.arrondis = p.arrondis;
  const h = document.querySelector("#accueil h2");
  if (h) h.textContent = `Bonjour ${p.prenom || ""}`.trim();
}
appliquerPrefs();

// ================================================================== jetons (utilisation)
// Un « jeton » ≈ ¾ de mot. Entrée = ce que l'IA lit (question, historique, fichiers) ; sortie = ce qu'elle écrit.
function lireUsage() { return JSON.parse(localStorage.getItem("atelier_usage") || '{"jours":{},"modeles":{}}'); }
function compterJetons(conv, j, modele) {
  if (!j || !(j.entree || j.sortie)) return;
  const e = j.entree || 0, s = j.sortie || 0;
  if (conv) {
    conv.jetons = conv.jetons || { entree: 0, sortie: 0, reponses: 0 };
    conv.jetons.entree += e; conv.jetons.sortie += s; conv.jetons.reponses++;
    sauver();
  }
  const u = lireUsage(), jour = new Date().toISOString().slice(0, 10);
  for (const [table, cle] of [[u.jours, jour], [u.modeles, modele || "?"]]) {
    table[cle] = table[cle] || { entree: 0, sortie: 0, reponses: 0 };
    table[cle].entree += e; table[cle].sortie += s; table[cle].reponses++;
  }
  localStorage.setItem("atelier_usage", JSON.stringify(u));
}
// « mimo-v2.6:9b » → « Mimo V 2.6 · 9B » ; la bulle explique ce que veut dire 9B.
function nomIA(id) {
  if (!id) return "—";
  const [famille, taille = ""] = id.split(":");
  const nom = famille.replace(/-/g, " ").replace(/(\d)/, " $1").replace(/\s+/g, " ").trim().replace(/\b\w/g, (c) => c.toUpperCase());
  return taille && taille !== "latest" ? `${nom} · ${taille.toUpperCase()}` : nom;
}
const AIDE_TAILLE = "Le chiffre suivi de B = milliards de paramètres : plus il est grand, plus l'IA est intelligente, mais plus elle est lourde et lente. « E4B » = taille effective 4B, « 35B-A3B » = 35B dont seulement 3B travaillent à la fois (rapide).";
const nb = (n) => n >= 1e6 ? (n / 1e6).toFixed(1).replace(".", ",") + " M" : n >= 1e3 ? (n / 1e3).toFixed(1).replace(".", ",") + " k" : String(n);

// ================================================================== petites actions communes
// Fenêtre Windows « Choisir un dossier / un fichier » (ouverte par le serveur) ; renvoie "" si annulé.
async function parcourir(genre, titre) {
  toast("La fenêtre de choix s'ouvre…");
  try { return (await posterJson("/api/choisir", { genre, titre })).chemin; }
  catch (e) { toast(e.message); return ""; }
}

async function posterJson(url, corps) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corps) });
  const j = await r.json();
  if (!r.ok) throw new Error(j.erreur || "erreur");
  return j;
}
function toast(texte) {
  const t = document.createElement("div");
  t.className = "toast";
  t.textContent = texte;
  document.body.appendChild(t);
  setTimeout(() => t.classList.add("parti"), 2600);
  setTimeout(() => t.remove(), 3200);
}
function emplacementCourant() {
  if (etat.fichier) return { racine: etat.fichier.racine, chemin: etat.fichier.chemin };
  return { racine: etat.racineEcriture || "brouillons", chemin: "" };
}
async function ouvrirTerminal(ou) {
  try { const r = await posterJson("/api/terminal", ou || emplacementCourant()); toast("Terminal ouvert dans " + r.dossier); }
  catch (e) { toast("Terminal impossible : " + e.message); }
}
async function ouvrirExplorateurWindows() {
  if (!etat.fichier) return toast("Ouvre d'abord un fichier dans l'explorateur de gauche.");
  try { await posterJson("/api/explorateur", { racine: etat.fichier.racine, chemin: etat.fichier.chemin }); }
  catch (e) { toast(e.message); }
}
function basculerPanneau(cote) {
  const panneau = cote === "gauche" ? $("#gauche") : $("#droite");
  const cache = !panneau.hidden;
  panneau.hidden = cache;
  document.querySelector(`.poignee[data-cote="${cote}"]`).hidden = cache;
}
function vue(nom) { document.querySelector(`#activite button[data-vue="${nom}"]`)?.click(); if ($("#gauche").hidden) basculerPanneau("gauche"); }

// ================================================================== barre de menus
const MENUS = [
  ["Fichier", [
    ["Nouvelle conversation", () => nouvelleConversation()],
    ["Nouvelle tâche d'équipe", () => $("#bouton-equipe").click()],
    "-",
    ["Montrer le fichier dans l'Explorateur Windows", ouvrirExplorateurWindows],
    ["Copier le chemin du fichier", () => {
      if (!etat.fichier) return toast("Aucun fichier ouvert.");
      navigator.clipboard.writeText(etat.fichier.chemin); toast("Chemin copié");
    }],
    "-",
    ["Paramètres…", () => ouvrirReglages(), "Ctrl+,"],
  ]],
  ["Affichage", [
    ["Explorateur de fichiers", () => vue("fichiers")],
    ["Conversations", () => vue("historique")],
    ["Les IA", () => vue("ia")],
    ["Mémoire", () => $("#bouton-memoire").click()],
    "-",
    ["Afficher / masquer le panneau de gauche", () => basculerPanneau("gauche"), "Ctrl+B"],
    ["Afficher / masquer la discussion", () => basculerPanneau("droite"), "Ctrl+J"],
    "-",
    ["Texte plus grand", () => changerPref("taille", Math.min(18, prefs().taille + 1))],
    ["Texte plus petit", () => changerPref("taille", Math.max(12, prefs().taille - 1))],
    ["Taille normale", () => changerPref("taille", 14)],
    ["Apparence…", () => ouvrirReglages("apparence")],
  ]],
  ["Outils", [
    ["Terminal (dossier du fichier ouvert)", () => Console.ouvrir(), "Ctrl+Alt+T"],
    ["Terminal dans une fenêtre séparée", () => ouvrirTerminal()],
    "-",
    ["Mode équipe (agent)", () => $("#bouton-equipe").click()],
    ["Les IA (rôles, installer)…", () => ouvrirReglages("ia")],
    ["Dossiers lus par l'IA…", () => ouvrirReglages("dossiers")],
    ["Connecteurs (MCP)…", () => ouvrirReglages("connecteurs")],
    ["Utilisation (jetons)…", () => ouvrirReglages("utilisation")],
    "-",
    ["Libérer la mémoire (carte graphique)", async () => { await posterJson("/api/liberer", {}); toast("IA déchargées : carte graphique libre"); actualiserEtat(); }],
  ]],
  ["Aide", [
    ["Raccourcis clavier", () => ouvrirReglages("raccourcis")],
    ["Ce que sait faire l'agent", () => ouvrirReglages("agent")],
    ["Première configuration…", () => ouvrirAssistant()],
    ["À propos d'Oroom AI", () => ouvrirReglages("apropos")],
  ]],
];

function construireMenus() {
  const barre = $("#menus");
  barre.innerHTML = `<span class="logo-menus" title="Oroom"></span>` +
    MENUS.map(([titre], i) => `<button class="menu-titre" data-i="${i}">${titre}</button>`).join("") +
    `<span class="titre-fenetre">Oroom</span>`;
  let ouvert = null;
  const fermer = () => { document.querySelector(".menu-deroulant")?.remove(); barre.querySelectorAll(".menu-titre").forEach((b) => b.classList.remove("ouvert")); ouvert = null; };
  const ouvrir = (bouton) => {
    fermer();
    ouvert = bouton;
    bouton.classList.add("ouvert");
    const [, items] = MENUS[bouton.dataset.i];
    const d = document.createElement("div");
    d.className = "menu-deroulant";
    items.forEach((it) => {
      if (it === "-") { d.insertAdjacentHTML("beforeend", "<hr>"); return; }
      const b = document.createElement("button");
      b.innerHTML = `<span>${it[0]}</span>${it[2] ? `<kbd>${it[2]}</kbd>` : ""}`;
      b.onclick = () => { fermer(); it[1](); };
      d.appendChild(b);
    });
    document.body.appendChild(d);
    const r = bouton.getBoundingClientRect();
    d.style.left = r.left + "px";
    d.style.top = r.bottom + 2 + "px";
  };
  barre.querySelectorAll(".menu-titre").forEach((b) => {
    b.onclick = (e) => { e.stopPropagation(); ouvert === b ? fermer() : ouvrir(b); };
    b.onmouseenter = () => { if (ouvert && ouvert !== b) ouvrir(b); };
  });
  document.addEventListener("mousedown", (e) => { if (ouvert && !e.target.closest(".menu-deroulant, .menu-titre")) fermer(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") fermer(); });
}
construireMenus();

// raccourcis clavier
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.key === ",") { e.preventDefault(); ouvrirReglages(); }
  else if (e.ctrlKey && !e.altKey && (e.key === "b" || e.key === "B")) { e.preventDefault(); basculerPanneau("gauche"); }
  else if (e.ctrlKey && !e.altKey && (e.key === "j" || e.key === "J")) { e.preventDefault(); basculerPanneau("droite"); }
  else if (e.ctrlKey && e.altKey && (e.key === "t" || e.key === "T")) { e.preventDefault(); Console.actif() ? Console.fermer() : Console.ouvrir(); }
});

// ================================================================== fenêtre Paramètres
const ONGLETS = [
  ["general", "⚙️", "Général"], ["apparence", "🎨", "Apparence"], ["confidentialite", "🔒", "Confidentialité"], ["utilisation", "📊", "Utilisation"],
  ["ia", "🤖", "Les IA"], ["agent", "👥", "Agent"], ["dossiers", "📁", "Dossiers"], ["jeux", "🎮", "Jeux"],
  ["connecteurs", "🔌", "Connecteurs"], ["avance", "🛠", "Avancé"],
  ["raccourcis", "⌨️", "Raccourcis"], ["apropos", "ℹ️", "À propos"],
];
let reglagesServeur = null;

async function ouvrirReglages(onglet = "general") {
  document.querySelector(".voile-reglages")?.remove();
  const voile = document.createElement("div");
  voile.className = "voile-reglages";
  voile.innerHTML = `<div class="fenetre-reglages" role="dialog" aria-label="Paramètres">
      <nav class="onglets-reglages"><div class="titre-reglages">Paramètres</div>
        ${ONGLETS.map(([id, ic, nom]) => `<button data-onglet="${id}"><span>${ic}</span>${nom}</button>`).join("")}
      </nav>
      <section class="contenu-reglages"></section>
      <button class="fermer-reglages" title="Fermer (Échap)">✕</button>
    </div>`;
  document.body.appendChild(voile);
  const fermer = () => { voile.remove(); document.removeEventListener("keydown", echap); };
  const echap = (e) => { if (e.key === "Escape" && !document.querySelector(".menu-deroulant")) fermer(); };
  document.addEventListener("keydown", echap);
  voile.onmousedown = (e) => { if (e.target === voile) fermer(); };
  voile.querySelector(".fermer-reglages").onclick = fermer;
  voile.querySelectorAll(".onglets-reglages button").forEach((b) => (b.onclick = () => afficherOnglet(b.dataset.onglet)));
  afficherOnglet(onglet);
  try { reglagesServeur = await (await fetch("/api/reglages")).json(); } catch { reglagesServeur = null; }
  if (voile.isConnected) afficherOnglet(voile.querySelector(".onglets-reglages button.actif")?.dataset.onglet || onglet);
}

function afficherOnglet(id) {
  document.querySelectorAll(".onglets-reglages button").forEach((b) => b.classList.toggle("actif", b.dataset.onglet === id));
  const zone = document.querySelector(".contenu-reglages");
  if (!zone) return;
  zone.innerHTML = "";
  zone.scrollTop = 0;
  ({ general, apparence, confidentialite, utilisation, ia: trouverIA, agent: ongletAgent, dossiers: ongletDossiers, jeux: ongletJeux,
     connecteurs: ongletConnecteurs, avance: ongletAvance, raccourcis, apropos }[id])(zone);
}

const interrupteur = (actif) => `<span class="interrupteur ${actif ? "on" : ""}"><span></span></span>`;
function ligneReglage(titre, aide, controle) {
  return `<div class="ligne-reglage"><div><div class="nom-reglage">${titre}</div>${aide ? `<div class="aide-reglage">${aide}</div>` : ""}</div><div class="controle">${controle}</div></div>`;
}
function segments(nom, options, valeur) {
  return `<div class="segments" data-nom="${nom}">${options.map(([v, l]) => `<button data-v="${v}" class="${String(v) === String(valeur) ? "actif" : ""}">${l}</button>`).join("")}</div>`;
}
function brancherSegments(zone, action) {
  zone.querySelectorAll(".segments").forEach((s) => s.querySelectorAll("button").forEach((b) => (b.onclick = () => {
    s.querySelectorAll("button").forEach((x) => x.classList.toggle("actif", x === b));
    action(s.dataset.nom, b.dataset.v);
  })));
}

// ---------------------------------------------------------------- Général
function general(zone) {
  const p = prefs();
  zone.innerHTML = `<h2>Général</h2>
    <h3>Toi</h3>
    ${ligneReglage("Ton prénom", "", `<input class="champ" id="r-prenom" value="${echapper(p.prenom)}" maxlength="30">`)}
    ${ligneReglage("Envoyer un message avec", "Avec « Ctrl + Entrée », la touche Entrée seule va à la ligne.",
                   segments("entree", [["entree", "Entrée"], ["ctrl", "Ctrl + Entrée"]], p.entree))}
    <h3>Ce que les IA savent de toi</h3>
    ${ligneReglage("Questionnaire", "Ton activité, tes usages, comment te répondre… Tes réponses remplissent la mémoire que les IA lisent à chaque question. Tu peux le compléter ou le modifier quand tu veux : le reste de la mémoire est gardé.",
                   `<button class="bouton-secondaire" id="r-questionnaire">Répondre / modifier</button>`)}
    ${ligneReglage("Mémoire", "Tout ce que les IA savent de toi : tes réponses, ce que tu as écrit, et ce qu'elles ont appris toutes seules.",
                   `<button class="bouton-secondaire" id="r-memoire">Ouvrir la mémoire</button>`)}
    <div id="r-rattaches"></div>
    <h3>Derniers changements de réglages</h3>
    <div id="r-historique"><p class="aide-reglage">Chargement…</p></div>`;
  zone.querySelector("#r-questionnaire").onclick = () => questionnaireReglages(zone);
  blocMemoireRattachee(zone.querySelector("#r-rattaches"));
  zone.querySelector("#r-memoire").onclick = () => { document.querySelector(".voile-reglages")?.remove(); $("#bouton-memoire").click(); };
  zone.querySelector("#r-prenom").onchange = (e) => { changerPref("prenom", e.target.value.trim()); posterJson("/api/profil", { prenom: e.target.value.trim() }).catch(() => {}); };
  afficherHistorique(zone);
  brancherSegments(zone, (nom, v) => changerPref(nom, v));
}

async function questionnaireReglages(zone) {
  zone.innerHTML = `<h2>Ce que les IA savent de toi</h2>
    <p class="aide-reglage">Tout est facultatif. Tes réponses remplacent seulement celles du questionnaire dans la mémoire : ce que tu y as écrit toi-même et ce que les IA ont appris restent.</p>
    <div id="q-zone"></div>
    <div class="pied-assistant"><button class="bouton-secondaire" id="q-annuler">Annuler</button><button class="bouton-principal" id="q-ok">Enregistrer</button></div>`;
  const lire = await formulaireQuestionnaire(zone.querySelector("#q-zone"));
  zone.querySelector("#q-annuler").onclick = () => general(zone);
  zone.querySelector("#q-ok").onclick = async (e) => {
    e.target.disabled = true;
    try { await enregistrerQuestionnaire(lire()); toast("Mémoire mise à jour"); general(zone); }
    catch (err) { toast(err.message); e.target.disabled = false; }
  };
}

// ---------------------------------------------------------------- Confidentialité (tout ce qui passe par Internet)
function confidentialite(zone) {
  zone.innerHTML = `<h2>Confidentialité</h2>
    <p class="aide-reglage">Tes questions, tes fichiers et tes conversations restent sur ce PC : les IA tournent ici. Oroom AI ne se connecte à Internet que pour ce qui suit, et n'envoie aucune statistique à son auteur.</p>
    <div id="r-confidentialite"><p class="aide-reglage">Chargement…</p></div>
    <h3>Les autres connexions</h3>
    <ul class="liste-dossiers">
      <li><b>Télécharger une IA</b><span>seulement quand tu le demandes, depuis la bibliothèque officielle d'Ollama</span></li>
      <li><b>Dictée (micro)</b><span>seulement quand tu cliques le micro : la voix est traitée par le service de Microsoft Edge</span></li>
      <li><b>Connecteurs</b><span>seulement ceux que tu branches (Mail, Agenda, Notion, GitHub) : Paramètres › Connecteurs</span></li>
    </ul>`;
  afficherConfidentialite(zone);
}

async function lireAtelier() { const r = await fetch("/api/atelier"); if (!r.ok) throw new Error("serveur à redémarrer"); return r.json(); }
async function changerAtelier(cle, valeur) { const r = await posterJson("/api/atelier", { cle, valeur }); toast("Enregistré"); return r; }

async function afficherConfidentialite(zone) {
  const boite = zone.querySelector("#r-confidentialite");
  let a;
  try { a = await lireAtelier(); } catch { if (boite) boite.innerHTML = `<p class="erreur">Ferme et rouvre Oroom pour ce réglage.</p>`; return; }
  boite.innerHTML = `${ligneReglage("Recherche sur Internet", "Quand une question demande une info récente (prix, actualité, météo…), Oroom AI envoie une courte recherche à DuckDuckGo et lit les pages trouvées. Coupé : les IA répondent seulement avec ce qu'elles savent.",
                       `<button class="bascule" id="r-internet">${interrupteur(a.recherche_internet)}</button>`)}
    ${ligneReglage("Vérifier les mises à jour", "À l'ouverture puis tous les quarts d'heure, Oroom demande à GitHub s'il existe une version plus récente (rien d'autre n'est envoyé) et te prévient.",
                       `<button class="bascule" id="r-maj">${interrupteur(a.verifier_mises_a_jour)}</button>`)}
    ${ligneReglage("Sujets privés", "Mots jamais envoyés au moteur de recherche (noms de projets, de clients…), séparés par des virgules.",
                   `<input class="champ large-champ" id="r-sujets" value="${echapper(a.sujets_prives.join(", "))}">`)}`;
  boite.querySelector("#r-internet").onclick = async (e) => {
    const r = await changerAtelier("recherche_internet", !a.recherche_internet); a.recherche_internet = r.recherche_internet;
    e.currentTarget.innerHTML = interrupteur(a.recherche_internet);
  };
  boite.querySelector("#r-maj").onclick = async (e) => {
    const r = await changerAtelier("verifier_mises_a_jour", !a.verifier_mises_a_jour); a.verifier_mises_a_jour = r.verifier_mises_a_jour;
    e.currentTarget.innerHTML = interrupteur(a.verifier_mises_a_jour);
  };
  boite.querySelector("#r-sujets").onchange = (e) => changerAtelier("sujets_prives", e.target.value.split(",")).catch((x) => toast(x.message));
}

async function afficherHistorique(zone) {
  const boite = zone.querySelector("#r-historique");
  let h;
  try { const r = await fetch("/api/historique"); if (!r.ok) throw 0; h = await r.json(); } catch { if (boite) boite.innerHTML = ""; return; }
  if (!boite) return;
  if (!h.length) { boite.innerHTML = `<p class="aide-reglage">Aucun changement pour l'instant.</p>`; return; }
  boite.innerHTML = `<table class="tableau">${h.slice(0, 12).map((x) => `<tr><td class="doux petit">${x.quand}</td><td>${echapper(x.quoi)}</td>
      <td class="actions-ia">${x.annulable ? `<button class="bouton-secondaire" data-id="${x.id}">Annuler</button>` : ""}</td></tr>`).join("")}</table>`;
  boite.querySelectorAll("button[data-id]").forEach((b) => (b.onclick = async () => {
    try {
      const r = await posterJson("/api/annuler", { id: b.dataset.id });
      toast("Annulé : " + r.annule);
      reglagesServeur = await (await fetch("/api/reglages")).json();
      etat.catalogue = await (await fetch("/api/catalogue")).json(); afficherIA(); chargerRacines();
      afficherHistorique(zone);
    } catch (e) { toast(e.message); }
  }));
}

// ---------------------------------------------------------------- Apparence
function apparence(zone) {
  const p = prefs();
  const themes = [["gris", "Gris", "Le gris façon VS Code"], ["anthracite", "Anthracite", "Plus sombre, contrasté"], ["noir", "Noir profond", "Presque noir, reposant la nuit"],
    ["blanc", "Blanc", "Clair et lumineux, pour la journée"], ["gris-clair", "Gris clair", "Clair mais doux pour les yeux"], ["beige", "Beige", "Chaud, façon papier"]];
  zone.innerHTML = `<h2>Apparence</h2>
    <h3>Thème</h3>
    <div class="themes">${themes.map(([id, nom, aide]) => `<button class="carte-theme ${p.theme === id ? "actif" : ""}" data-theme="${id}">
        <span class="apercu-theme t-${id}"><i></i><i></i><i></i></span><b>${nom}</b><small>${aide}</small></button>`).join("")}</div>
    <h3>Lecture</h3>
    ${ligneReglage("Taille du texte", "S'applique à toute la fenêtre.",
                   `<input type="range" min="12" max="18" step="1" value="${p.taille}" id="r-taille"><span class="valeur" id="r-taille-v">${p.taille} px</span>`)}
    ${ligneReglage("Angles", "Boutons, cartes et fenêtres.", segments("arrondis", [["net", "Nets"], ["normal", "Normaux"], ["doux", "Doux"]], p.arrondis))}`;
  zone.querySelectorAll(".carte-theme").forEach((b) => (b.onclick = () => {
    changerPref("theme", b.dataset.theme);
    zone.querySelectorAll(".carte-theme").forEach((x) => x.classList.toggle("actif", x === b));
  }));
  zone.querySelector("#r-taille").oninput = (e) => { changerPref("taille", Number(e.target.value)); zone.querySelector("#r-taille-v").textContent = e.target.value + " px"; };
  brancherSegments(zone, (nom, v) => changerPref(nom, v));
}

// ---------------------------------------------------------------- Utilisation
function utilisation(zone) {
  const u = lireUsage();
  const aujourdhui = new Date().toISOString().slice(0, 10);
  const jours = [];
  for (let i = 13; i >= 0; i--) { const d = new Date(Date.now() - i * 864e5).toISOString().slice(0, 10); jours.push([d, u.jours[d] || { entree: 0, sortie: 0, reponses: 0 }]); }
  const somme = (liste) => liste.reduce((t, x) => ({ entree: t.entree + x.entree, sortie: t.sortie + x.sortie, reponses: t.reponses + x.reponses }), { entree: 0, sortie: 0, reponses: 0 });
  const total = somme(Object.values(u.jours)), semaine = somme(jours.slice(-7).map((j) => j[1])), jour = u.jours[aujourdhui] || { entree: 0, sortie: 0, reponses: 0 };
  const max = Math.max(1, ...jours.map(([, v]) => v.entree + v.sortie));
  const convs = etat.conversations.filter((c) => c.jetons).sort((a, b) => (b.jetons.entree + b.jetons.sortie) - (a.jetons.entree + a.jetons.sortie)).slice(0, 12);
  const carte = (titre, v) => `<div class="carte-stat"><div class="titre-stat">${titre}</div><div class="chiffre">${nb(v.entree + v.sortie)}</div>
      <div class="detail-stat">${nb(v.entree)} lus · ${nb(v.sortie)} écrits · ${v.reponses} réponse${v.reponses > 1 ? "s" : ""}</div></div>`;
  zone.innerHTML = `<h2>Utilisation</h2>
    <p class="aide-reglage">1 jeton ≈ ¾ de mot. En local c'est gratuit et illimité : ces chiffres montrent ce que tu aurais consommé ailleurs.</p>
    <div class="cartes-stats">${carte("Aujourd'hui", jour)}${carte("7 derniers jours", semaine)}${carte("Depuis le début", total)}</div>
    <h3>14 derniers jours</h3>
    <div class="histogramme">${jours.map(([d, v]) => `<div class="barre-jour" title="${d.split("-").reverse().join("/")} : ${nb(v.entree + v.sortie)} jetons, ${v.reponses} réponse(s)">
        <span style="height:${Math.round(100 * (v.entree + v.sortie) / max)}%"></span><small>${d.slice(8)}</small></div>`).join("")}</div>
    <h3>Par IA</h3>
    <table class="tableau"><tr><th>IA</th><th>Réponses</th><th>Lus</th><th>Écrits</th></tr>
      ${Object.entries(u.modeles).sort((a, b) => (b[1].entree + b[1].sortie) - (a[1].entree + a[1].sortie)).map(([m, v]) =>
        `<tr><td>${echapper(m)}</td><td>${v.reponses}</td><td>${nb(v.entree)}</td><td>${nb(v.sortie)}</td></tr>`).join("") || `<tr><td colspan="4" class="vide-tab">Aucune réponse comptée pour l'instant.</td></tr>`}
    </table>
    <h3>Par conversation</h3>
    <table class="tableau"><tr><th>Conversation</th><th>Réponses</th><th>Jetons</th></tr>
      ${convs.map((c) => `<tr class="cliquable" data-id="${c.id}"><td>${echapper(c.titre)}</td><td>${c.jetons.reponses}</td><td>${nb(c.jetons.entree + c.jetons.sortie)}</td></tr>`).join("")
        || `<tr><td colspan="3" class="vide-tab">Les conversations comptent leurs jetons à partir d'aujourd'hui.</td></tr>`}
    </table>
    <p><button class="bouton-secondaire" id="r-raz">Remettre les statistiques à zéro</button></p>`;
  zone.querySelectorAll("tr.cliquable").forEach((tr) => (tr.onclick = () => {
    const c = etat.conversations.find((x) => x.id === tr.dataset.id);
    if (c) { document.querySelector(".voile-reglages")?.remove(); ouvrirConversation(c); }
  }));
  zone.querySelector("#r-raz").onclick = () => {
    if (!confirm("Remettre toutes les statistiques d'utilisation à zéro ?")) return;
    localStorage.removeItem("atelier_usage");
    etat.conversations.forEach((c) => delete c.jetons);
    sauver();
    utilisation(zone);
  };
}

// ---------------------------------------------------------------- Agent : plan, étapes, permissions des outils
const NIVEAUX = [["libre", "Libre"], ["accord", "✋ Avec mon accord"], ["jamais", "Jamais"]];
async function ongletAgent(zone) {
  if (!reglagesServeur) { zone.innerHTML = `<h2>Agent</h2><p class="aide-reglage">Chargement…</p>`; return; }
  const a = reglagesServeur.agent;
  zone.innerHTML = `<h2>Agent (mode 👥 Équipe)</h2>
    ${ligneReglage("Montrer le plan avant de commencer", "L'agent explore, puis te montre son plan (modifiable) avant toute modification.",
                   `<button class="bascule" data-cle="plan_avant">${interrupteur(a.plan_avant !== false)}</button>`)}
    ${ligneReglage("Nombre maximum d'étapes", "Au-delà, l'agent s'arrête et fait le point.", segments("max_etapes", [[10, "10"], [20, "20"], [30, "30"], [40, "40"]], a.max_etapes))}
    ${ligneReglage("IA utilisée", "Se change dans « Les IA ».", `<span class="valeur">${nomIA(a.modele)}</span>`)}
    <h3>Ce que l'agent a le droit de faire</h3>
    <p class="aide-reglage">Une modification de fichier garde toujours une copie de secours (🕘 Versions), même en « Libre ». Les commandes ne peuvent pas être libres : elles ne se rattrapent pas.</p>
    <div class="liste-outils">${reglagesServeur.outils_agent.map((o) => `<div class="outil ligne-reglage">
        <div><code>${o.nom.replace(/_/g, " ")}</code><p>${echapper(o.description)}</p></div>
        <div class="controle">${segments("perm:" + o.nom, NIVEAUX.filter(([n]) => n !== "libre" || o.peut_etre_libre), o.permission)}</div></div>`).join("")}</div>
`;
  brancherSegments(zone, async (nom, v) => {
    try {
      if (nom.startsWith("perm:")) {
        const r = await posterJson("/api/reglages", { cle: "permission", outil: nom.slice(5), valeur: v });
        reglagesServeur.outils_agent.forEach((o) => (o.permission = r.permissions[o.nom]));
      } else { await posterJson("/api/reglages", { cle: nom, valeur: Number(v) }); a[nom] = Number(v); }
      toast("Enregistré");
    } catch (e) { toast(e.message); ongletAgent(zone); }
  });
  zone.querySelectorAll(".bascule").forEach((b) => (b.onclick = async () => {
    const valeur = !b.querySelector(".interrupteur").classList.contains("on");
    await posterJson("/api/reglages", { cle: b.dataset.cle, valeur });
    a[b.dataset.cle] = valeur;
    b.innerHTML = interrupteur(valeur);
    toast("Enregistré");
  }));
}

// ---------------------------------------------------------------- Dossiers de mémoire (même bloc partout : Mémoire, Général, Dossiers)
// Dossiers de notes (ex. un « second cerveau ») où Oroom cherche lui-même, à chaque question, les passages utiles.
async function blocMemoireRattachee(conteneur) {
  if (!conteneur) return;
  const dessiner = (m) => {
    const liste = [...(m.dossiers || []).map((c) => ["dossier", "📁", c, ""]),
                   ...(m.toujours || []).map((c) => ["fichier", "📄", c, " · toujours lu"])];
    conteneur.innerHTML = `<div class="bloc-memoire">
      <div class="titre-bloc-memoire">📒 Dossiers de mémoire</div>
      <p class="aide-reglage">En plus de cette mémoire, Oroom cherche lui-même dans ces dossiers (ton second cerveau, tes notes…) les passages qui parlent de ta question, et les donne à l'IA. Lecture seule : il ne les modifie jamais.</p>
      ${liste.length ? liste.map(([, i, c, x], k) => `<div class="ligne-bloc-memoire"><code title="${echapper(c)}">${i} ${echapper(c.split("\\").filter(Boolean).slice(-2).join(" › "))}</code><span class="doux petit">${x}</span>
        <button class="bouton-secondaire danger" data-k="${k}">Retirer</button></div>`).join("")
        : `<div class="doux petit">Aucun dossier pour l'instant.</div>`}
      <div class="actions-bloc-memoire"><button class="bouton-secondaire" data-a="dossier">+ Ajouter un dossier mémoire</button>
        <button class="bouton-secondaire" data-a="fichier">+ Fichier toujours lu</button></div></div>`;
    conteneur.querySelectorAll("button[data-k]").forEach((b) => (b.onclick = () => { const [g, , c] = liste[b.dataset.k]; changer(g, "retirer", c); }));
    conteneur.querySelectorAll("button[data-a]").forEach((b) => (b.onclick = () => changer(b.dataset.a, "ajouter")));
  };
  const changer = async (genre, action, chemin) => {
    try {
      if (!chemin) chemin = await parcourir(genre, genre === "fichier" ? "Fichier lu par l'IA à chaque question (.md, .txt)" : "Dossier de notes à rattacher à la mémoire");
      if (!chemin) return;
      dessiner((await posterJson("/api/memoire_rattachee", { genre, action, chemin })).memoire);
      if (action === "ajouter") chargerRacines();      // le dossier apparaît aussi dans l'explorateur
      toast(action === "ajouter" ? "Rattaché à la mémoire" : "Retiré de la mémoire");
    } catch (e) { toast(e.message); }
  };
  try { dessiner(await (await fetch("/api/memoire")).json()); } catch { conteneur.innerHTML = ""; }
}

// ---------------------------------------------------------------- Dossiers lus par l'IA
async function ongletDossiers(zone) {
  zone.innerHTML = `<h2>Dossiers</h2>
    <p class="aide-reglage">Ce que l'IA peut lire (et modifier avec ton accord), dans l'ordre de l'explorateur.</p>
    <div id="d-liste"><p class="aide-reglage">Chargement…</p></div>
    <div id="d-suggestions"></div>
    <h3>Ajouter un dossier</h3>
    <p><button class="bouton-principal" id="d-parcourir">Choisir un dossier…</button></p>
    <h3>Ne jamais modifier</h3>
    <p class="aide-reglage">L'IA peut lire ces dossiers et fichiers, mais ne les modifiera jamais, même avec ton accord.</p>
    <div id="d-proteges"><p class="aide-reglage">Chargement…</p></div>
    <div class="formulaire-mcp">
      <label>Type<select class="champ" id="p-type"><option value="dossier">Un dossier</option><option value="fichier">Un fichier (ou un modèle de nom)</option></select></label>
      <label>Dossier ou fichier<span class="champ-parcourir"><input class="champ" id="p-motif" placeholder="ex. *_contrat.pdf"><button class="bouton-secondaire" id="p-parcourir">Parcourir…</button></span></label>
      <label class="large">Pourquoi (facultatif)<input class="champ" id="p-pourquoi" placeholder="ex. géré par mon logiciel de compta"></label>
      <div class="large actions-mcp"><span></span><button class="bouton-principal" id="p-ajouter">Protéger</button></div>
    </div>
    <p class="aide-reglage">Toujours, sans exception : Windows, programmes, AppData, mots de passe et secrets ne sont jamais lus ; .git et les copies de secours ne sont jamais modifiés.</p>
    <h3>Mémoire</h3>
    ${ligneReglage("Ce que les IA savent de toi", "", `<button class="bouton-secondaire" id="d-memoire">Ouvrir la mémoire</button>`)}
    <div id="d-rattaches"></div>`;
  blocMemoireRattachee(zone.querySelector("#d-rattaches"));
  zone.querySelector("#d-memoire").onclick = () => { document.querySelector(".voile-reglages")?.remove(); $("#bouton-memoire").click(); };
  const dessinerProteges = (liste) => {
    const b = zone.querySelector("#d-proteges");
    b.innerHTML = liste.length ? `<table class="tableau">${liste.map((r, i) => `<tr><td><b>${echapper(r.motif)}</b>
        <div class="doux petit">${r.type === "fichier" ? "fichier" : "dossier"}${r.pourquoi ? " · " + echapper(r.pourquoi) : ""}</div></td>
        <td class="actions-ia"><button class="bouton-secondaire danger" data-i="${i}">Retirer</button></td></tr>`).join("")}</table>`
      : `<div class="vide-mcp">Rien pour l'instant.</div>`;
    b.querySelectorAll("button[data-i]").forEach((x) => (x.onclick = async () => {
      const r = await changerAtelier("ne_jamais_modifier", liste.filter((_, k) => k !== Number(x.dataset.i)));
      dessinerProteges(r.ne_jamais_modifier); chargerRacines();
    }));
  };
  lireAtelier().then((a) => {
    dessinerProteges(a.ne_jamais_modifier);
    zone.querySelector("#p-ajouter").onclick = async () => {
      const motif = zone.querySelector("#p-motif").value.trim();
      if (!motif) return toast("Indique un dossier ou un nom de fichier.");
      const r = await changerAtelier("ne_jamais_modifier", [...a.ne_jamais_modifier, { type: zone.querySelector("#p-type").value, motif,
        pourquoi: zone.querySelector("#p-pourquoi").value.trim() }]);
      a = r; dessinerProteges(r.ne_jamais_modifier); chargerRacines();
      zone.querySelector("#p-motif").value = zone.querySelector("#p-pourquoi").value = "";
    };
  }).catch(() => { zone.querySelector("#d-proteges").innerHTML = `<p class="erreur">Ferme et rouvre Oroom pour ce réglage.</p>`; });
  zone.querySelector("#d-parcourir").onclick = async () => {
    const chemin = await parcourir("dossier", "Dossier que l'IA pourra lire");
    if (!chemin) return;
    const nom = prompt("Nom affiché dans l'explorateur :", chemin.split("\\").filter(Boolean).pop());
    if (nom === null) return;
    try { afficherDossiers(zone, await ajouterDossier(nom, chemin)); chargerRacines(); toast("Dossier ajouté"); }
    catch (e) { toast(e.message); }
  };
  zone.querySelector("#p-parcourir").onclick = async () => {
    const fichier = zone.querySelector("#p-type").value === "fichier";
    const chemin = await parcourir(fichier ? "fichier" : "dossier", fichier ? "Fichier à ne jamais modifier" : "Dossier à ne jamais modifier");
    if (chemin) zone.querySelector("#p-motif").value = fichier ? chemin.split("\\").pop() : chemin;
  };
  try { afficherDossiers(zone, await (await fetch("/api/dossiers")).json()); }
  catch { zone.querySelector("#d-liste").innerHTML = `<p class="erreur">Serveur à redémarrer (ferme et rouvre Oroom).</p>`; }
}
// Dossier des IA : choisi dans la fenêtre Windows, appliqué tout de suite (variable OLLAMA_MODELS + Ollama relancé).
async function changerDossierIA(bouton) {
  const c = await parcourir("dossier", "Dossier où ranger les IA (choisis un disque avec de la place)");
  if (!c) return null;
  const texte = bouton.textContent;
  bouton.disabled = true; bouton.textContent = "Changement…";
  try {
    const r = await posterJson("/api/dossier_ia", { chemin: c });
    toast(`IA rangées dans ${r.dossier} (${r.ia} IA, ${String(r.go).replace(".", ",")} Go)`);
    if (r.ia_ancien) alert(`Tes ${r.ia_ancien} IA déjà téléchargées (${String(r.go_ancien).replace(".", ",")} Go) sont restées dans l'ancien dossier :\n${r.ancien}\n\n`
      + "Pour les garder sans les retélécharger : ferme Oroom, déplace le contenu de cet ancien dossier dans le nouveau, puis rouvre Oroom. Sinon, retélécharge-les depuis Paramètres › Les IA.");
    etat.catalogue = await (await fetch("/api/catalogue")).json();
    return r;
  } catch (e) { toast("Dossier des IA : " + e.message); return null; }
  finally { bouton.disabled = false; bouton.textContent = texte; }
}

// Ajout d'un dossier ; s'il est dans AppData (exception possible), avertissement puis confirmation.
async function ajouterDossier(nom, chemin) {
  try { return await posterJson("/api/dossiers", { action: "ajouter", nom, chemin }); }
  catch (e) {
    if (!e.message.startsWith("APPDATA|")) throw e;
    if (!confirm("⚠ " + e.message.slice(8) + "\n\nAutoriser ce dossier ?")) throw new Error("Dossier non ajouté.");
    return posterJson("/api/dossiers", { action: "ajouter", nom, chemin, confirme_appdata: true });
  }
}
function afficherDossiers(zone, d) {
  const boite = zone.querySelector("#d-liste");
  if (!boite) return;
  const sug = zone.querySelector("#d-suggestions");
  if (sug) {
    sug.innerHTML = d.suggestions?.length ? `<div class="exemples-mcp" style="margin-top:10px">${d.suggestions.map((x) =>
      `<button class="puce" data-chemin="${echapper(x.chemin)}" data-nom="${echapper(x.nom)}">＋ ${echapper(x.nom)}</button>`).join("")}</div>` : "";
    sug.querySelectorAll(".puce").forEach((b) => (b.onclick = async () => {
      try { afficherDossiers(zone, await posterJson("/api/dossiers", { action: "ajouter", nom: b.dataset.nom, chemin: b.dataset.chemin })); chargerRacines(); }
      catch (e) { toast(e.message); }
    }));
  }
  boite.innerHTML = `<table class="tableau">${d.racines.map((r, i) => `<tr data-id="${r.id}">
      <td><b class="nom-dossier">${echapper(r.nom)}</b><div class="doux petit">${echapper(r.chemin)}${r.trouve ? "" : " — ⚠ introuvable sur ce PC"}${r.appdata ? " — exception AppData autorisée par toi" : ""}</div></td>
      <td class="actions-ia">${i ? `<button class="bouton-secondaire" data-a="monter" title="Monter">↑</button>` : ""}
        <button class="bouton-secondaire" data-a="renommer">Renommer</button>
        ${r.fixe ? "" : `<button class="bouton-secondaire danger" data-a="supprimer">Retirer</button>`}</td></tr>`).join("")}</table>`;
  boite.querySelectorAll("button[data-a]").forEach((b) => (b.onclick = async () => {
    const id = b.closest("tr").dataset.id, a = b.dataset.a;
    const corps = { action: a, id };
    if (a === "renommer") { const n = prompt("Nouveau nom :", b.closest("tr").querySelector(".nom-dossier").textContent); if (!n) return; corps.nom = n; }
    if (a === "supprimer" && !confirm("Retirer ce dossier d'Oroom ? (rien n'est supprimé sur le disque : l'IA ne le verra simplement plus)")) return;
    try { afficherDossiers(zone, await posterJson("/api/dossiers", corps)); chargerRacines(); } catch (e) { toast(e.message); }
  }));
}

// ---------------------------------------------------------------- Connecteurs
// Cartes prêtes à l'emploi (Mail, Agenda… codés dans Oroom : integres.py) ; le formulaire MCP brut reste dans « Avancé ».
const PRIVE = "🔒 Reste sur ce PC, chiffré par Windows. Oroom ne s'en sert que pour se connecter à ton service : personne d'autre, pas même l'auteur d'Oroom, ne peut le voir.";
let guideCo = null;
async function ongletConnecteurs(zone) {
  zone.innerHTML = `<h2>Connecteurs</h2>
    <p class="aide-reglage">Ils donnent à l'agent (mode 👥 Équipe) accès à tes services : tes mails, ton agenda… Il te montre toujours ce qu'il prépare avant de l'enregistrer.</p>
    <div class="cartes-co" id="cartes-co"><p class="aide-reglage">Chargement…</p></div>
    <div id="liste-mcp"></div>
    <details class="avance-mcp"><summary>Avancé : ajouter un autre connecteur MCP à la main</summary>
      <p class="aide-reglage">Pour les personnes qui savent ce qu'est un serveur MCP. Le premier « Tester » télécharge le connecteur (npm / PyPI) : n'ajoute que des connecteurs de sources sûres. Il faut Node.js (npx) ou uv (uvx) sur le PC.</p>
      <div class="formulaire-mcp">
        <label>Nom<input class="champ" id="m-nom" placeholder="ex. notion"></label>
        <label>Commande<input class="champ" id="m-commande" placeholder="npx, uvx, ou chemin d'un programme"></label>
        <label class="large">Arguments<input class="champ" id="m-arguments" placeholder="-y @organisation/serveur-mcp"></label>
        <label class="large">Variables (une par ligne, NOM=valeur — ex. clé d'accès)<textarea class="champ" id="m-env" rows="2" placeholder="API_KEY=…"></textarea></label>
        <label class="large">Description<input class="champ" id="m-description" placeholder="À quoi il sert"></label>
        <div class="large actions-mcp"><span></span><button class="bouton-principal" id="m-ajouter">Ajouter et tester</button></div>
      </div>
    </details>`;
  zone.querySelector("#m-ajouter").onclick = async (e) => {
    const env = {};
    zone.querySelector("#m-env").value.split("\n").forEach((l) => { const i = l.indexOf("="); if (i > 0) env[l.slice(0, i).trim()] = l.slice(i + 1).trim(); });
    const nom = zone.querySelector("#m-nom").value;
    e.target.disabled = true; e.target.textContent = "Test en cours…";
    try {
      await posterJson("/api/connecteurs", { action: "ajouter", nom, commande: zone.querySelector("#m-commande").value,
        arguments: zone.querySelector("#m-arguments").value, env, description: zone.querySelector("#m-description").value });
      const r = await posterJson("/api/connecteurs", { action: "tester", nom });
      afficherConnecteurs(zone, r.connecteurs);
      zone.querySelectorAll(".formulaire-mcp .champ").forEach((c) => (c.value = ""));
    } catch (err) { toast(err.message); }
    e.target.disabled = false; e.target.textContent = "Ajouter et tester";
  };
  try {
    guideCo = guideCo || await (await fetch("/api/connecteurs/guide")).json();
    afficherConnecteurs(zone, await (await fetch("/api/connecteurs")).json());
  } catch { zone.querySelector("#cartes-co").innerHTML = `<p class="erreur">Ferme et rouvre Oroom pour voir les connecteurs.</p>`; }
}

function carteConnectee(c, icone, titre, quoi, accord) {
  return `<div class="carte-co connecte" data-nom="${c.nom}">
    <div class="titre-co"><span class="icone-co">${icone}</span><b>${titre}</b><span class="badge-co ${c.erreur ? "erreur" : ""}">${c.erreur ? "⚠ à reconnecter" : "✓ connecté"}</span></div>
    <p class="compte-co">${echapper(c.compte || "")}</p>
    ${c.erreur ? `<p class="erreur petit">${echapper(c.erreur)}</p>` : ""}
    <p class="doux petit">${quoi}</p>
    <div class="pied-mcp">
      ${accord ? `<label class="bascule-mcp" data-champ="demander_accord">${interrupteur(c.demander_accord)} ${accord}</label>` : ""}
      <span class="espace"></span>
      <button class="bouton-secondaire" data-action="tester">Vérifier</button>
      <button class="bouton-secondaire danger" data-action="supprimer">Déconnecter</button>
    </div></div>`;
}

function dessinerCartes(zone, liste) {
  const boite = zone.querySelector("#cartes-co");
  const mail = liste.find((c) => c.integre === "mail"), agenda = liste.find((c) => c.integre === "agenda");
  const notion = liste.find((c) => c.integre === "notion"), github = liste.find((c) => c.integre === "github");
  boite.innerHTML =
    (mail ? carteConnectee(mail, "✉️", "Mail", "L'agent peut chercher et lire tes mails, et te préparer des réponses en brouillon. Il n'envoie jamais rien : tu relis et tu envoies toi-même depuis ta messagerie.",
                           "Me montrer chaque brouillon avant de l'enregistrer")
      : `<div class="carte-co" data-co="mail">
      <div class="titre-co"><span class="icone-co">✉️</span><b>Mail</b><span class="doux petit">Gmail, Yahoo, iCloud, Orange, Free, SFR, La Poste…</span></div>
      <p class="doux petit">L'agent pourra chercher et lire tes mails, et te préparer des réponses en brouillon. Il n'envoie jamais rien : tu relis et tu envoies toi-même.</p>
      <button class="bouton-principal" data-ouvrir>Connecter ma boîte mail</button>
      <div class="formulaire-co" hidden>
        <label class="etape-co"><span>1. Ton adresse mail</span><input class="champ" type="email" id="co-adresse" placeholder="prenom.nom@gmail.com" autocomplete="off" spellcheck="false"></label>
        <div id="co-guide"></div>
        <label class="etape-co" id="co-bloc-mdp" hidden><span id="co-label-mdp">2. Mot de passe</span>
          <span class="champ-mdp"><input class="champ" type="password" id="co-mdp" autocomplete="off" spellcheck="false"><button type="button" class="bouton-secondaire" id="co-voir" title="Afficher / masquer">👁</button></span></label>
        <details class="petit" id="co-serveur" hidden><summary>Réglages du serveur (rarement utile)</summary>
          <div class="formulaire-mcp"><label>Serveur IMAP<input class="champ" id="co-imap"></label><label>Port<input class="champ" id="co-port" value="993"></label></div></details>
        <p class="rassure-co">${PRIVE}</p>
        <div class="actions-mcp"><span class="petit" id="co-msg"></span><button class="bouton-principal" id="co-connecter" disabled>Connecter</button></div>
      </div></div>`)
    + (agenda ? carteConnectee(agenda, "📅", "Agenda", "L'agent peut voir tes rendez-vous pour organiser tes journées. Lecture seule : il ne peut rien ajouter ni modifier.", "")
      : `<div class="carte-co" data-co="agenda">
      <div class="titre-co"><span class="icone-co">📅</span><b>Agenda</b><span class="doux petit">Google Agenda, Outlook, Apple</span></div>
      <p class="doux petit">L'agent pourra voir tes rendez-vous pour organiser tes journées. Lecture seule : il ne peut rien ajouter ni modifier.</p>
      <button class="bouton-principal" data-ouvrir>Connecter mon agenda</button>
      <div class="formulaire-co" hidden>
        <div class="etape-co"><span>1. Ton agenda est chez :</span>
          <div class="exemples-mcp">${Object.entries(guideCo.agendas).map(([k, a]) => `<button class="puce" data-agenda="${k}">${a.nom}</button>`).join("")}</div></div>
        <div id="co-guide-agenda"></div>
        <label class="etape-co" id="co-bloc-lien" hidden><span>Colle ici l'adresse secrète de ton agenda</span>
          <input class="champ" id="co-lien" placeholder="https://…" autocomplete="off" spellcheck="false"></label>
        <p class="rassure-co">🔒 Cette adresse permet de lire ton agenda : Oroom la garde chiffrée par Windows sur ce PC et ne s'en sert que pour lire tes rendez-vous. Personne d'autre, pas même l'auteur d'Oroom, ne peut la voir.</p>
        <div class="actions-mcp"><span class="petit" id="co-msg-agenda"></span><button class="bouton-principal" id="co-connecter-agenda" disabled>Connecter</button></div>
      </div></div>`)
    + (notion ? carteConnectee(notion, "📝", "Notion", "L'agent peut chercher et lire tes pages Notion. Chaque création ou modification t'est montrée avant d'être faite.",
                               "Me montrer chaque modification avant de la faire")
      : `<div class="carte-co" data-co="notion">
      <div class="titre-co"><span class="icone-co">📝</span><b>Notion</b></div>
      <p class="doux petit">L'agent pourra chercher, lire et compléter tes pages Notion. Chaque création ou modification t'est montrée avant.</p>
      <p class="doux petit">Aucun mot de passe à donner à Oroom : tu te connectes sur le site de Notion lui-même, et tu choisis à quelles pages Oroom a accès.</p>
      <div class="actions-mcp"><span class="petit" id="co-msg-notion"></span><button class="bouton-principal" id="co-notion">Se connecter à Notion</button></div></div>`)
    + (github ? carteConnectee(github, "🐙", "GitHub", "L'agent peut consulter tes projets, tickets et demandes de modification. Chaque action (commentaire, ticket, modification) t'est montrée avant.",
                               "Me montrer chaque action avant de la faire")
      : `<div class="carte-co" data-co="github">
      <div class="titre-co"><span class="icone-co">🐙</span><b>GitHub</b></div>
      <p class="doux petit">L'agent pourra consulter tes projets, tickets et demandes de modification. Chaque action t'est montrée avant.</p>
      <p class="doux petit">Aucun mot de passe à donner à Oroom : GitHub te montrera une page où recopier un petit code, puis « Autoriser ».</p>
      <div class="code-co" id="co-code-github" hidden></div>
      <div class="actions-mcp"><span class="petit" id="co-msg-github"></span><button class="bouton-principal" id="co-github">Se connecter à GitHub</button></div></div>`);

  boite.querySelectorAll("[data-ouvrir]").forEach((b) => (b.onclick = () => {
    b.hidden = true;
    const f = b.parentNode.querySelector(".formulaire-co");
    f.hidden = false;
    f.querySelector("input")?.focus();
  }));
  brancherMail(zone, boite);
  brancherEnLigne(zone, boite, "notion", "Notion");
  brancherParCode(zone, boite, "github", "GitHub");
  brancherAgenda(zone, boite);
  boite.querySelectorAll(".carte-co.connecte").forEach((carte) => brancherCarteConnectee(zone, carte));
}

function brancherMail(zone, boite) {
  const adresse = boite.querySelector("#co-adresse");
  if (!adresse) return;
  const guide = boite.querySelector("#co-guide"), mdp = boite.querySelector("#co-mdp"), bouton = boite.querySelector("#co-connecter");
  const domaineDe = (a) => (a.split("@")[1] || "").trim().toLowerCase();
  const trouver = (d) => Object.values(guideCo.fournisseurs).find((f) => f.domaines.includes(d));
  const majGuide = () => {
    const d = domaineDe(adresse.value), f = trouver(d);
    const pret = /^[^@\s]+@[^@\s]+\.[a-z]{2,}$/i.test(adresse.value.trim());
    boite.querySelector("#co-bloc-mdp").hidden = !pret || f?.mdp === "impossible";
    boite.querySelector("#co-serveur").hidden = !pret || !!f;
    if (pret && !f) boite.querySelector("#co-imap").value ||= "imap." + d;
    if (!pret) { guide.innerHTML = ""; bouton.disabled = true; return; }
    if (f?.mdp === "impossible") {
      guide.innerHTML = `<p class="avertissement-co">Microsoft (${f.nom}) n'autorise plus cette connexion simple. La connexion « Se connecter avec Microsoft » arrive bientôt dans Oroom.</p>`;
      bouton.disabled = true; return;
    }
    if (f?.mdp === "application") {
      guide.innerHTML = `<div class="guide-co"><p><b>Attention : ce n'est PAS ton mot de passe ${f.nom} habituel.</b> ${f.nom} demande un code spécial, créé juste pour Oroom (tu pourras le supprimer quand tu veux, sans toucher à ton vrai mot de passe). Pour l'obtenir :</p>
        <ol>${f.etapes.map((e) => `<li>${echapper(e)}</li>`).join("")}</ol>
        <div class="exemples-mcp"><a class="bouton-secondaire" href="${f.page}" target="_blank" rel="noopener">Ouvrir la page ${f.nom} ↗</a>
        ${f.prerequis ? `<a class="bouton-secondaire" href="${f.prerequis}" target="_blank" rel="noopener">Activer la validation en deux étapes ↗</a>` : ""}</div>
        ${f.si_absent ? `<p class="doux petit">${echapper(f.si_absent)}</p>` : ""}</div>`;
      boite.querySelector("#co-label-mdp").textContent = `2. Colle ici le code donné par ${f.nom}` + (f.nom === "Gmail" ? " (16 lettres)" : "");
      mdp.placeholder = f.nom === "Gmail" ? "abcd efgh ijkl mnop" : "le code copié";
    } else {
      const nom = f ? f.nom : d;
      guide.innerHTML = `<div class="guide-co"><p>Ici, c'est bien <b>le mot de passe de ta boîte mail ${echapper(nom)}</b> : celui que tu tapes pour lire tes mails sur le site de ${echapper(nom)}.</p>
        ${f ? "" : `<p class="doux petit">Si la connexion est refusée alors que le mot de passe est bon, ton fournisseur demande sans doute un « mot de passe d'application » : cherche ces mots dans son aide.</p>`}</div>`;
      boite.querySelector("#co-label-mdp").textContent = `2. Le mot de passe de ta boîte mail ${nom}`;
      mdp.placeholder = "";
    }
    bouton.disabled = !mdp.value.trim();
  };
  adresse.oninput = majGuide;
  mdp.oninput = () => (bouton.disabled = !mdp.value.trim() || !adresse.value.includes("@"));
  boite.querySelector("#co-voir").onclick = () => (mdp.type = mdp.type === "password" ? "text" : "password");
  bouton.onclick = async () => {
    const msg = boite.querySelector("#co-msg");
    bouton.disabled = true; bouton.textContent = "Connexion…"; msg.className = "petit doux"; msg.textContent = "Oroom vérifie la connexion avec ta messagerie…";
    try {
      const r = await posterJson("/api/connecteurs", { action: "integrer", type: "mail", nom: "mail", adresse: adresse.value.trim(), secret: mdp.value,
        serveur: boite.querySelector("#co-serveur").hidden ? "" : boite.querySelector("#co-imap").value, port: boite.querySelector("#co-port").value });
      mdp.value = "";
      afficherConnecteurs(zone, r.connecteurs);
      toast("Boîte mail connectée");
    } catch (e) { msg.className = "petit erreur"; msg.textContent = e.message; bouton.disabled = false; }
    bouton.textContent = "Connecter";
  };
}

function brancherEnLigne(zone, boite, type, nom) {
  const bouton = boite.querySelector("#co-" + type);
  if (!bouton) return;
  bouton.onclick = async () => {
    const msg = boite.querySelector("#co-msg-" + type);
    bouton.disabled = true; bouton.textContent = "En attente…";
    msg.className = "petit doux";
    msg.innerHTML = `Une page ${nom} vient de s'ouvrir dans ton navigateur : connecte-toi si besoin, choisis ton espace, puis clique <b>« Autoriser »</b>. Reviens ensuite ici.`;
    try {
      const r = await posterJson("/api/connecteurs", { action: "integrer", type, nom: type });
      afficherConnecteurs(zone, r.connecteurs);
      toast(`${nom} connecté`);
    } catch (e) { msg.className = "petit erreur"; msg.textContent = e.message; bouton.disabled = false; bouton.textContent = `Se connecter à ${nom}`; }
  };
}

function brancherParCode(zone, boite, type, nom) {
  const bouton = boite.querySelector("#co-" + type);
  if (!bouton) return;
  bouton.onclick = async () => {
    const msg = boite.querySelector("#co-msg-" + type), cadre = boite.querySelector("#co-code-" + type);
    bouton.disabled = true; bouton.textContent = "Un instant…"; msg.className = "petit doux"; msg.textContent = "";
    try {
      const d = await posterJson("/api/connecteurs", { action: "integrer", type, nom: type, etape: "code" });
      cadre.hidden = false;
      cadre.innerHTML = `<p>1. Une page ${nom} vient de s'ouvrir dans ton navigateur (sinon : <a href="${d.adresse}" target="_blank" rel="noopener">${d.adresse}</a>).</p>
        <p>2. Recopie-y ce code :</p>
        <div class="code-grand"><b>${echapper(d.code)}</b><button type="button" class="bouton-secondaire" id="co-copier-${type}">Copier</button></div>
        <p>3. Clique « Continue » puis <b>« Authorize »</b>. Oroom se connecte tout seul ensuite.</p>`;
      cadre.querySelector("#co-copier-" + type).onclick = () => { navigator.clipboard?.writeText(d.code); toast("Code copié"); };
      bouton.textContent = "En attente de ton autorisation…";
      const r = await posterJson("/api/connecteurs", { action: "integrer", type, nom: type });
      afficherConnecteurs(zone, r.connecteurs);
      toast(`${nom} connecté`);
    } catch (e) {
      cadre.hidden = true; msg.className = "petit erreur"; msg.textContent = e.message;
      bouton.disabled = false; bouton.textContent = `Se connecter à ${nom}`;
    }
  };
}

function brancherAgenda(zone, boite) {
  const lien = boite.querySelector("#co-lien");
  if (!lien) return;
  const bouton = boite.querySelector("#co-connecter-agenda");
  let choix = "";
  boite.querySelectorAll("[data-agenda]").forEach((b) => (b.onclick = () => {
    choix = b.dataset.agenda;
    boite.querySelectorAll("[data-agenda]").forEach((x) => x.classList.toggle("actif", x === b));
    const a = guideCo.agendas[choix];
    boite.querySelector("#co-guide-agenda").innerHTML = `<div class="guide-co"><p><b>2. Récupère l'adresse secrète de ton agenda</b> (c'est un lien, pas un mot de passe) :</p>
      <ol>${a.etapes.map((e) => `<li>${echapper(e)}</li>`).join("")}</ol>
      <a class="bouton-secondaire" href="${a.page}" target="_blank" rel="noopener">Ouvrir ${a.nom} ↗</a></div>`;
    boite.querySelector("#co-bloc-lien").hidden = false;
    lien.focus();
  }));
  lien.oninput = () => (bouton.disabled = !/^(https|webcal):\/\//i.test(lien.value.trim()));
  bouton.onclick = async () => {
    const msg = boite.querySelector("#co-msg-agenda");
    bouton.disabled = true; bouton.textContent = "Connexion…"; msg.className = "petit doux"; msg.textContent = "Oroom lit ton agenda…";
    try {
      const r = await posterJson("/api/connecteurs", { action: "integrer", type: "agenda", nom: "agenda", secret: lien.value.trim(),
        fournisseur: choix ? guideCo.agendas[choix].nom : "" });
      lien.value = "";
      afficherConnecteurs(zone, r.connecteurs);
      toast("Agenda connecté");
    } catch (e) { msg.className = "petit erreur"; msg.textContent = e.message; bouton.disabled = false; }
    bouton.textContent = "Connecter";
  };
}

function brancherCarteConnectee(zone, carte) {
  const nom = carte.dataset.nom;
  carte.querySelectorAll(".bascule-mcp").forEach((l) => (l.onclick = async () => {
    const valeur = !l.querySelector(".interrupteur").classList.contains("on");
    afficherConnecteurs(zone, (await posterJson("/api/connecteurs", { action: "basculer", nom, champ: l.dataset.champ, valeur })).connecteurs);
  }));
  carte.querySelectorAll("button[data-action]").forEach((b) => (b.onclick = async () => {
    if (b.dataset.action === "supprimer" && !confirm("Déconnecter ? Oroom oublie l'accès (rien n'est supprimé chez ton fournisseur). Pense aussi à supprimer le mot de passe d'application chez lui si tu n'en as plus besoin.")) return;
    b.disabled = true; b.textContent = b.dataset.action === "tester" ? "Vérification…" : "…";
    try { afficherConnecteurs(zone, (await posterJson("/api/connecteurs", { action: b.dataset.action, nom })).connecteurs); }
    catch (err) { toast(err.message); b.disabled = false; }
  }));
}

function afficherConnecteurs(zone, liste) {
  if (zone.querySelector("#cartes-co") && guideCo) dessinerCartes(zone, liste);
  const boite = zone.querySelector("#liste-mcp");
  if (!boite) return;
  liste = liste.filter((c) => !c.integre);
  if (!liste.length) { boite.innerHTML = ""; return; }
  boite.innerHTML = `<h3>Connecteurs ajoutés à la main</h3>` + liste.map((c) => `<div class="carte-mcp" data-nom="${c.nom}">
      <div class="entete-mcp"><span class="statut ${c.erreur ? "erreur" : c.demarre ? "ok" : ""}"></span><b>${echapper(c.nom)}</b>
        <span class="doux">${c.erreur ? "⚠ " + echapper(c.erreur.slice(0, 120)) : c.demarre ? `${c.outils.length} outil(s)` : "arrêté (démarre tout seul quand l'agent en a besoin)"}</span></div>
      ${c.description ? `<p>${echapper(c.description)}</p>` : ""}
      <code class="commande-mcp">${echapper([c.commande, ...c.arguments].join(" "))}${c.variables.length ? `  · variables : ${c.variables.join(", ")}` : ""}</code>
      ${c.outils.length ? `<details><summary>Voir les outils</summary>${c.outils.map((o) => `<div class="outil-mcp"><code>${echapper(o.nom)}</code> ${echapper(o.description)}</div>`).join("")}</details>` : ""}
      <div class="pied-mcp">
        <label class="bascule-mcp" data-champ="actif">${interrupteur(c.actif)} Actif</label>
        <label class="bascule-mcp" data-champ="demander_accord">${interrupteur(c.demander_accord)} Me demander avant chaque utilisation</label>
        <span class="espace"></span>
        <button class="bouton-secondaire" data-action="tester">Tester</button>
        <button class="bouton-secondaire danger" data-action="supprimer">Supprimer</button>
      </div></div>`).join("");
  boite.querySelectorAll(".carte-mcp").forEach((carte) => {
    const nom = carte.dataset.nom;
    carte.querySelectorAll(".bascule-mcp").forEach((l) => (l.onclick = async () => {
      const valeur = !l.querySelector(".interrupteur").classList.contains("on");
      afficherConnecteurs(zone, (await posterJson("/api/connecteurs", { action: "basculer", nom, champ: l.dataset.champ, valeur })).connecteurs);
    }));
    carte.querySelectorAll("button[data-action]").forEach((b) => (b.onclick = async () => {
      if (b.dataset.action === "supprimer" && !confirm(`Supprimer le connecteur « ${nom} » ?`)) return;
      b.disabled = true; b.textContent = b.dataset.action === "tester" ? "Test…" : "…";
      try { afficherConnecteurs(zone, (await posterJson("/api/connecteurs", { action: b.dataset.action, nom })).connecteurs); }
      catch (err) { toast(err.message); b.disabled = false; }
    }));
  });
}

// ---------------------------------------------------------------- Trouver des IA (liste en direct + matériel)
const COMPAT = {
  carte: ["🟢", "Tient sur ta carte graphique : rapide"],
  partage: ["🟠", "Déborde sur la mémoire du PC : plus lente (correcte pour les IA « MoE » comme 35b-a3b)"],
  trop_gros: ["🔴", "Trop grosse pour ce PC"],
};
const FILTRES_IA = [["compatibles", "Compatibles seulement"], ["vision", "👁 Images"], ["tools", "🛠 Outils (agent)"], ["thinking", "💭 Réflexion"], ["code", "⌨️ Code"]];
let etatTrouver = { donnees: null, installees: null, filtres: new Set(["compatibles"]), texte: "" };

async function trouverIA(zone) {
  zone.innerHTML = `<h2>Les IA</h2>
    <div id="t-materiel" class="carte-materiel"><span class="doux">Détection du matériel…</span></div>
    <h3>Rôles <button class="bouton-secondaire" id="t-conseil" style="margin-left:10px">★ Configuration conseillée pour ce PC</button></h3>
    <p class="aide-reglage">Chaque rôle est tenu par une IA. Les rôles marqués « obligatoire » sont nécessaires ; les autres peuvent être désactivés.</p>
    <div id="t-roles"><p class="aide-reglage">Chargement…</p></div>
    <h3>Installées sur ce PC</h3><div id="t-installees"><p class="aide-reglage">Chargement…</p></div>
    <h3>Disponibles en ligne (gratuites) <button class="bouton-secondaire" id="t-actualiser" style="margin-left:10px">↻ Actualiser</button> <span class="doux" id="t-date"></span></h3>
    <div class="barre-filtres"><input class="champ" id="t-texte" placeholder="Chercher (ex. gemma, coder, vision…)" value="${echapper(etatTrouver.texte)}">
      ${FILTRES_IA.map(([f, l]) => `<button class="puce ${etatTrouver.filtres.has(f) ? "actif" : ""}" data-f="${f}">${l}</button>`).join("")}</div>
    <div id="t-liste"><p class="aide-reglage">Lecture de la bibliothèque en ligne… (5 à 10 s la première fois)</p></div>`;
  zone.querySelector("#t-texte").oninput = (e) => { etatTrouver.texte = e.target.value; afficherListeIA(zone); };
  zone.querySelectorAll(".barre-filtres .puce").forEach((b) => (b.onclick = () => {
    etatTrouver.filtres.has(b.dataset.f) ? etatTrouver.filtres.delete(b.dataset.f) : etatTrouver.filtres.add(b.dataset.f);
    b.classList.toggle("actif");
    afficherListeIA(zone);
  }));
  zone.querySelector("#t-actualiser").onclick = () => chargerListeIA(zone, true);
  zone.querySelector("#t-conseil").onclick = () => vueConseil(zone, { retour: () => trouverIA(zone), suite: () => { toast("Configuration appliquée"); trouverIA(zone); }, dansReglages: true });
  if (!etatTrouver.conseil) fetch("/api/conseil").then((r) => r.ok ? r.json() : null).then((c) => { etatTrouver.conseil = c; if (etatTrouver.installees) afficherRoles(zone, etatTrouver.installees); }).catch(() => {});
  chargerInstallees(zone);
  if (etatTrouver.donnees) afficherListeIA(zone); else chargerListeIA(zone, false);
}

async function chargerInstallees(zone) {
  try {
    const rep = await fetch("/api/installees");
    if (!rep.ok) throw new Error();
    etatTrouver.installees = await rep.json();
  } catch {
    for (const id of ["#t-materiel", "#t-roles", "#t-installees"]) {
      const b = zone.querySelector(id);
      if (b) b.innerHTML = `<p class="erreur">Le serveur d'Oroom date d'avant cette fonction : ferme la fenêtre et rouvre Oroom depuis l'icône.</p>`;
    }
    return;
  }
  const r = etatTrouver.installees, m = r.materiel;
  afficherRoles(zone, r);
  const boiteMat = zone.querySelector("#t-materiel");
  if (boiteMat) boiteMat.innerHTML = `
    <div><span class="titre-stat">Carte graphique</span><b>${m.cartes.length ? m.cartes.map((c) => echapper(c.nom)).join(" + ") : "Aucune carte NVIDIA détectée (le processeur fera tout, lentement)"}</b></div>
    <div><span class="titre-stat">Mémoire de la carte</span><b>${m.carte_go} Go</b></div>
    <div><span class="titre-stat">Mémoire du PC</span><b>${m.memoire_pc_go} Go</b></div>
    <div><span class="titre-stat">Place libre pour les IA</span><b>${m.disque_libre_go ?? "?"} Go</b></div>`;
  const boite = zone.querySelector("#t-installees");
  if (!boite) return;
  boite.innerHTML = `<table class="tableau"><tr><th>IA</th><th>Poids</th><th>Sur ce PC</th><th>Rôle dans Oroom</th><th></th></tr>
    ${r.installees.map((x) => {
      const roles = r.roles.filter((o) => o.id === x.id && !o.desactive).map((o) => o.titre);
      const outils = x.capacites.includes("tools");
      return `<tr><td><b title="${AIDE_TAILLE}">${nomIA(x.id)}</b><div class="doux petit">${echapper(x.id)} · ${x.capacites.filter((c) => c !== "completion").join(" · ")}</div></td>
        <td>${String(x.poids_go).replace(".", ",")} Go</td><td title="${COMPAT[x.compatibilite][1]}">${COMPAT[x.compatibilite][0]}</td>
        <td>${roles.join(", ") || '<span class="doux">pas encore utilisée</span>'}</td>
        <td class="actions-ia">${roles.length ? "" : `<button class="bouton-secondaire danger" data-suppr="${x.id}">Supprimer</button>`}</td></tr>`;
    }).join("")}</table>`;
  boite.querySelectorAll("[data-suppr]").forEach((b) => (b.onclick = async () => {
    if (!confirm(`Supprimer ${b.dataset.suppr} du disque ? (tu pourras la réinstaller plus tard)`)) return;
    try { await posterJson("/api/modeles", { action: "supprimer", id: b.dataset.suppr }); toast("Supprimée"); chargerInstallees(zone); etatTrouver.donnees = null; }
    catch (e) { toast(e.message); }
  }));
}

async function chargerListeIA(zone, forcer) {
  const liste = zone.querySelector("#t-liste");
  if (liste) liste.innerHTML = `<p class="aide-reglage">Lecture de la bibliothèque en ligne…</p>`;
  try {
    const r = await fetch("/api/bibliotheque" + (forcer ? "?forcer=1" : ""));
    const j = await r.json();
    if (!r.ok) throw new Error(j.erreur);
    etatTrouver.donnees = j;
  } catch (e) {
    if (liste) liste.innerHTML = `<p class="erreur">Impossible de lire la liste en ligne (${echapper(e.message)}). Vérifie la connexion Internet.</p>`;
    return;
  }
  afficherListeIA(zone);
}

function afficherListeIA(zone) {
  const d = etatTrouver.donnees, liste = zone.querySelector("#t-liste");
  if (!d || !liste) return;
  zone.querySelector("#t-date").textContent = "liste du " + d.actualise;
  const f = etatTrouver.filtres, t = etatTrouver.texte.trim().toLowerCase();
  const modeles = d.modeles.map((m) => ({ ...m, variantes: f.has("compatibles") ? m.variantes.filter((v) => v.compatibilite !== "trop_gros") : m.variantes }))
    .filter((m) => m.variantes.length)
    .filter((m) => ["vision", "tools", "thinking"].every((c) => !f.has(c) || m.capacites.includes(c)))
    .filter((m) => !f.has("code") || /code|coder|devstral|starcoder/.test(m.nom + " " + m.description.toLowerCase()))
    .filter((m) => !t || (m.nom + " " + m.description).toLowerCase().includes(t));
  if (!modeles.length) { liste.innerHTML = `<div class="vide-mcp">Aucune IA ne correspond à ces filtres.</div>`; return; }
  liste.innerHTML = modeles.map((m) => `<div class="carte-ia-en-ligne">
      <div class="entete-mcp"><b>${echapper(m.nom)}</b>${m.capacites.filter((c) => c !== "cloud").map((c) => `<span class="badge">${{ vision: "👁 images", tools: "🛠 outils", thinking: "💭 réflexion", audio: "🔊 audio" }[c] || c}</span>`).join("")}
        <span class="espace"></span><span class="doux petit">${m.telechargements ? m.telechargements + " téléchargements · " : ""}${m.mise_a_jour ? "mise à jour il y a " + echapper(m.mise_a_jour) : ""}</span></div>
      <p>${echapper(m.description)}</p>
      <div class="variantes">${m.variantes.map((v) => `<button class="variante ${v.compatibilite} ${v.installee ? "installee" : ""}" data-id="${v.id}" data-go="${v.poids_go}"
          title="${COMPAT[v.compatibilite][1]}${v.installee ? " — déjà installée" : ""}">${COMPAT[v.compatibilite][0]} ${echapper(v.etiquette)} · ${String(v.poids_go).replace(".", ",")} Go${v.installee ? " ✓" : ""}</button>`).join("")}</div>
      <div class="installation" hidden></div></div>`).join("");
  liste.querySelectorAll(".variante:not(.installee)").forEach((b) => (b.onclick = () => installerIA(zone, b)));
}

async function installerIA(zone, bouton) {
  const id = bouton.dataset.id, go = bouton.dataset.go;
  const libre = etatTrouver.installees?.materiel?.disque_libre_go;
  if (!confirm(`Télécharger ${id} (${go.replace(".", ",")} Go) depuis la bibliothèque officielle d'Ollama ?` +
               (libre ? `\nPlace libre : ${libre} Go.` : "") + (bouton.classList.contains("trop_gros") ? "\n⚠ Elle est trop grosse pour ce PC : elle risque de ne pas fonctionner." : ""))) return;
  const boite = bouton.closest(".carte-ia-en-ligne").querySelector(".installation");
  boite.hidden = false;
  boite.innerHTML = `<div class="progression"><span></span></div><div class="doux petit etape">Préparation…</div>`;
  const barre = boite.querySelector(".progression span"), etape = boite.querySelector(".etape");
  try {
    const r = await fetch("/api/modeles", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "installer", id }) });
    if (!r.ok) throw new Error((await r.json()).erreur);
    const lecteur = r.body.getReader(), dec = new TextDecoder();
    let reste = "", fini = false;
    while (true) {
      const { value, done } = await lecteur.read();
      if (done) break;
      reste += dec.decode(value, { stream: true });
      const lignes = reste.split("\n"); reste = lignes.pop();
      for (const l of lignes) {
        if (!l.trim()) continue;
        const ev = JSON.parse(l);
        if (ev.type === "progression") {
          if (ev.total) { barre.style.width = Math.round(100 * ev.fait / ev.total) + "%"; etape.textContent = `Téléchargement… ${(ev.fait / 1e9).toFixed(1).replace(".", ",")} / ${(ev.total / 1e9).toFixed(1).replace(".", ",")} Go`; }
          else etape.textContent = ev.etape;
        } else if (ev.type === "erreur") throw new Error(ev.texte);
        else if (ev.type === "fin") fini = true;
      }
    }
    if (!fini) throw new Error("téléchargement interrompu");
    barre.style.width = "100%";
    etape.textContent = "✓ Installée. Elle apparaît dans « Installées sur ce PC ».";
    bouton.classList.add("installee"); bouton.textContent += " ✓"; bouton.onclick = null;
    chargerInstallees(zone);
  } catch (e) { etape.textContent = "✕ " + e.message; }
}

function afficherRoles(zone, r) {
  const boite = zone.querySelector("#t-roles");
  if (!boite) return;
  const choix = (role) => r.installees.filter((x) => !x.capacites.includes("embedding") || x.capacites.includes("completion"))
    .filter((x) => !role.outils_requis || x.capacites.includes("tools"));
  const conseil = Object.fromEntries((etatTrouver.conseil?.roles || []).map((c) => [c.role, c]));
  boite.innerHTML = `<table class="tableau">${r.roles.map((role) => {
      const c = conseil[role.role], actuel = role.desactive ? null : role.id;
      const etoile = c && c.id && c.actif && c.id !== actuel ? `<div class="conseil">★ Conseillé pour ce PC : ${nomIA(c.id)} (${String(c.poids_go).replace(".", ",")} Go${c.installee ? "" : ", à télécharger"})</div>` : "";
      return `<tr>
      <td><b>${echapper(role.titre)}</b>${role.obligatoire ? ' <span class="badge">obligatoire</span>' : ""}<div class="doux petit">${echapper(role.pour_toi.replace(/ ?(IA par défaut.*|Obligatoire\.)$/, ""))}</div>${etoile}</td>
      <td class="actions-ia"><select class="champ" data-role="${role.role}" data-titre="${echapper(role.titre)}" title="${AIDE_TAILLE}">
        ${role.obligatoire ? "" : `<option value="" ${role.desactive ? "selected" : ""}>— désactivé —</option>`}
        ${choix(role).map((x) => `<option value="${x.id}" ${!role.desactive && x.id === role.id ? "selected" : ""}>${nomIA(x.id)}${{ partage: " — plus lente", trop_gros: " — trop grosse" }[x.compatibilite] || ""}${c && c.id === x.id ? " (conseillée)" : ""}</option>`).join("")}
        ${role.desactive || r.installees.some((x) => x.id === role.id) ? "" : `<option selected>⚠ ${echapper(role.id)} (pas installée)</option>`}
      </select></td></tr>`; }).join("")}</table>`;
  boite.querySelectorAll("select[data-role]").forEach((sel) => {
    const avant = sel.value;
    sel.onchange = async () => {
      const apres = sel.value ? nomIA(sel.value) : "désactivé";
      if (!confirm(`Rôle « ${sel.dataset.titre} » : ${avant ? nomIA(avant) : "désactivé"} → ${apres}.\n\n` +
                   (sel.value ? "Cette IA sera utilisée à la place pour ce rôle." : "Ce rôle ne sera plus utilisé : l'IA du quotidien répondra à sa place.") +
                   "\nTu pourras annuler dans Paramètres › Général.")) { sel.value = avant; return; }
      try { await posterJson("/api/roles", { role: sel.dataset.role, id: sel.value }); toast("Rôle mis à jour"); etat.catalogue = await (await fetch("/api/catalogue")).json(); afficherIA(); }
      catch (e) { toast(e.message); }
      chargerInstallees(zone);
    };
  });
}

// ---------------------------------------------------------------- Jeux (priorité aux jeux et logiciels lourds)
async function ongletJeux(zone) {
  zone.innerHTML = `<h2>Jeux</h2>
    <p class="aide-reglage">Quand un de ces programmes tourne, les IA libèrent la carte graphique et la mémoire, et Oroom attend sa fermeture.</p>
    <div id="j-contenu"><p class="aide-reglage">Chargement…</p></div>`;
  let p;
  try { const r = await fetch("/api/priorite"); if (!r.ok) throw 0; p = await r.json(); }
  catch { zone.querySelector("#j-contenu").innerHTML = `<p class="erreur">Ferme et rouvre Oroom pour ce réglage.</p>`; return; }
  const enregistrer = async (cle, valeur) => { try { p = await posterJson("/api/priorite", { cle, valeur }); toast("Enregistré"); dessiner(); } catch (e) { toast(e.message); } };
  const lignes = (t) => t.split("\n").map((x) => x.trim()).filter(Boolean);
  const dessiner = () => {
    zone.querySelector("#j-contenu").innerHTML = `
      ${p.en_pause ? `<p class="conseil">⏸ En ce moment : ${echapper(p.en_pause)}</p>` : ""}
      <h3>Plateformes de jeux</h3>
      <div class="exemples-mcp">${p.lanceurs.map((l) => `<button class="puce ${l.present ? "actif" : ""}" data-motif="${echapper(l.motif)}">${l.present ? "✓ " : ""}${echapper(l.nom)}</button>`).join("")}</div>
      ${p.detectes?.length ? `<h3>Trouvés sur ce PC</h3><table class="tableau">${p.detectes.map((d) => `<tr><td><b>${echapper(d.plateforme)}</b>
          <div class="doux petit">${echapper(d.chemin)}</div></td><td class="actions-ia">${d.couvert ? '<span class="badge libre">✓ surveillé</span>'
          : `<button class="bouton-secondaire" data-ajout="${echapper(d.chemin)}">Surveiller</button>`}</td></tr>`).join("")}</table>` : ""}
      <h3>Autres dossiers de jeux <button class="bouton-secondaire" id="j-parcourir" style="margin-left:10px">Choisir un dossier…</button></h3>
      <p class="aide-reglage">Choisis le dossier principal où tes jeux sont installés : tout ce qui est dedans compte comme un jeu. Un par ligne.</p>
      <textarea class="champ zone-liste" id="j-dossiers" rows="4">${echapper(p.dossiers_jeux.filter((d) => !p.lanceurs.some((l) => l.motif === d)).join("\n"))}</textarea>
      <h3>Logiciels lourds</h3>
      <p class="aide-reglage">Un nom de programme par ligne (ex. <code>blender.exe</code>).</p>
      <textarea class="champ zone-liste" id="j-logiciels" rows="4">${echapper(p.logiciels_lourds.join("\n"))}</textarea>
      <h3>Exceptions</h3>
      <p class="aide-reglage">Programmes qui ne déclenchent pas la pause (ex. le lanceur Epic qui reste ouvert).</p>
      <textarea class="champ zone-liste" id="j-sauf" rows="3">${echapper(p.sauf.join("\n"))}</textarea>
      ${ligneReglage("Mémoire libre minimale", "Si un autre programme fait descendre la mémoire libre sous ce seuil, les IA se déchargent aussi.",
                     segments("memoire", [[2, "2 Go"], [3, "3 Go"], [4, "4 Go"], [6, "6 Go"], [8, "8 Go"]], p.memoire_libre_min_go))}`;
    zone.querySelectorAll(".puce[data-motif]").forEach((b) => (b.onclick = () => {
      const m = b.dataset.motif;
      enregistrer("dossiers_jeux", p.dossiers_jeux.includes(m) ? p.dossiers_jeux.filter((x) => x !== m) : [...p.dossiers_jeux, m]);
    }));
    zone.querySelector("#j-dossiers").onchange = (e) => enregistrer("dossiers_jeux",
      [...p.dossiers_jeux.filter((d) => p.lanceurs.some((l) => l.motif === d)), ...lignes(e.target.value)]);
    const ajouterDossierJeux = (chemin) => {
      const motif = chemin.toLowerCase().replace(/\\+$/, "") + "\\";
      if (!p.dossiers_jeux.includes(motif)) enregistrer("dossiers_jeux", [...p.dossiers_jeux, motif]);
    };
    zone.querySelectorAll("[data-ajout]").forEach((b) => (b.onclick = () => ajouterDossierJeux(b.dataset.ajout)));
    zone.querySelector("#j-parcourir").onclick = async () => { const c = await parcourir("dossier", "Dossier où tes jeux sont installés"); if (c) ajouterDossierJeux(c); };
    zone.querySelector("#j-logiciels").onchange = (e) => enregistrer("logiciels_lourds", lignes(e.target.value));
    zone.querySelector("#j-sauf").onchange = (e) => enregistrer("sauf", lignes(e.target.value));
    brancherSegments(zone, (_, v) => enregistrer("memoire_libre_min_go", Number(v)));
  };
  dessiner();
}

// ---------------------------------------------------------------- Avancé
async function ongletAvance(zone) {
  zone.innerHTML = `<h2>Avancé</h2><div id="v-contenu"><p class="aide-reglage">Chargement…</p></div>`;
  let a;
  try { a = await lireAtelier(); } catch { zone.querySelector("#v-contenu").innerHTML = `<p class="erreur">Ferme et rouvre Oroom pour ce réglage.</p>`; return; }
  zone.querySelector("#v-contenu").innerHTML = `
    ${ligneReglage("Une IA reste prête", "Après la dernière question. Plus long = réponses immédiates, mais carte graphique occupée.",
                   segments("garder_charge_min", [[5, "5 min"], [15, "15 min"], [30, "30 min"], [60, "1 h"]], a.garder_charge_min))}
    ${ligneReglage("Mémoire de conversation", "Longueur de discussion que l'IA garde en tête. Plus = plus de mémoire de carte utilisée.",
                   segments("contexte", [[4096, "Courte"], [8192, "Normale"], [16384, "Longue"]], a.contexte))}
    ${ligneReglage("IA en parallèle", "Demandes qu'une même IA traite en même temps (par exemple une discussion pendant une mission d'équipe). "
                   + "Chaque place réserve de la mémoire sur la carte : trop de places et l'IA ralentit. Auto = selon ta carte"
                   + (a.ia_en_parallele_actuel ? ` (en ce moment : ${a.ia_en_parallele_actuel})` : "") + ". Prise en compte au prochain démarrage.",
                   segments("ia_en_parallele", [[0, "Auto"], [1, "1"], [2, "2"], [3, "3"], [4, "4"]], a.ia_en_parallele))}
    ${ligneReglage("Dossier des IA", "Où les IA sont rangées : plusieurs Go chacune. Choisis un disque avec de la place. Pris en compte tout de suite (le moteur Ollama redémarre).",
                   `<span class="champ-parcourir"><span class="valeur petit" id="v-dossier">${echapper(reglagesServeur?.dossier_modeles || a.dossier_ia || "par défaut")}</span><button class="bouton-secondaire" id="v-parcourir">Changer…</button></span>`)}
    <h3>Exemples du mode équipe</h3>
    <p class="aide-reglage">Quand tu ouvres le mode 👥 Équipe, quelques demandes d'exemple s'affichent : un clic les met dans la zone de saisie. Écris ici les tiennes (une par ligne), celles que tu fais souvent, pour les retrouver en un clic.</p>
    <p class="aide-reglage">Un par ligne. Vide = exemples génériques.</p>
    <textarea class="champ zone-liste" id="v-exemples" rows="4">${echapper(a.exemples_equipe.join("\n"))}</textarea>`;
  brancherSegments(zone, (cle, v) => changerAtelier(cle, Number(v)).catch((e) => toast(e.message)));
  zone.querySelector("#v-parcourir").onclick = async (e) => {
    const r = await changerDossierIA(e.target);
    if (r) zone.querySelector("#v-dossier").textContent = r.dossier;
  };
  zone.querySelector("#v-exemples").onchange = (e) => changerAtelier("exemples_equipe", e.target.value.split("\n"))
    .then((r) => { EXEMPLES_EQUIPE = r.exemples_equipe.length ? r.exemples_equipe : EXEMPLES_GENERIQUES; }).catch((x) => toast(x.message));
}

// ---------------------------------------------------------------- Raccourcis
function raccourcis(zone) {
  const liste = [
    ["Entrée", "Envoyer (ou Ctrl + Entrée selon tes réglages)"], ["Maj + Entrée", "Aller à la ligne"],
    ["Ctrl + V", "Coller une photo ou une capture dans la discussion"], ["Ctrl + ,", "Ouvrir les Paramètres"],
    ["Ctrl + B", "Afficher / masquer le panneau de gauche"], ["Ctrl + J", "Afficher / masquer la discussion"],
    ["Ctrl + Alt + T", "Ouvrir / fermer le terminal (dossier du fichier ouvert)"], ["Échap", "Fermer un menu ou cette fenêtre"],
    ["Ctrl + molette", "Zoomer toute la fenêtre"],
  ];
  zone.innerHTML = `<h2>Raccourcis clavier</h2><table class="tableau raccourcis">${liste.map(([k, d]) =>
    `<tr><td>${k.split(" + ").map((x) => `<kbd>${x}</kbd>`).join(" + ")}</td><td>${d}</td></tr>`).join("")}</table>`;
}

// ---------------------------------------------------------------- À propos
const CREDITS = [
  ["Ollama", "moteur qui fait tourner les IA", "MIT"],
  ["Les IA (Gemma, Qwen, Llama…)", "téléchargées depuis la bibliothèque d'Ollama", "licence propre à chaque IA"],
  ["xterm.js", "affichage du terminal", "MIT"],
  ["pywinpty", "terminal Windows", "MIT"],
  ["pypdf, pypdfium2, openpyxl, python-docx, python-pptx, odfpy, Pillow", "lecture des documents et photos", "BSD / MIT / Apache 2.0"],
  ["DuckDuckGo", "recherche Internet", "service en ligne"],
];
function apropos(zone) {
  const r = reglagesServeur, v = r?.version || {};
  zone.innerHTML = `<h2>À propos</h2>
    <div class="apropos"><div class="logo-grand"></div><div><b>Oroom AI</b> <span class="doux">version ${echapper(v.publique || "…")}</span><br>
      <span class="doux">Des IA sur ton ordinateur : gratuites, illimitées, et tes fichiers restent chez toi.</span><br>
      <span class="signature-oroom" title="${echapper(v.origine_detail || "")}">${v.auteur ? echapper(v.auteur)
        : { modifiee: "Version modifiée, non officielle", developpement: "Version de développement" }[v.origine] || ""} · logiciel libre (open source)</span></div></div>
    <h3>Ce qui passe par Internet</h3>
    <ul class="liste-dossiers">
      <li><b>Recherche Internet</b><span>la question reformulée, envoyée à DuckDuckGo (désactivable, sujets privés jamais envoyés)</span></li>
      <li><b>Dictée</b><span>la voix, traitée par le service de reconnaissance de Microsoft Edge</span></li>
      <li><b>Téléchargement des IA</b><span>depuis la bibliothèque officielle d'Ollama</span></li>
    </ul>
    <h3>Composants</h3>
    <table class="tableau">${CREDITS.map(([n, d, l]) => `<tr><td><b>${n}</b><div class="doux petit">${d}</div></td><td class="doux petit">${l}</td></tr>`).join("")}</table>
    <details class="details-tech"><summary>Détails techniques</summary>
      ${ligneReglage("Build", "", `<span class="valeur">${echapper(v.build || "—")}</span>`)}
      ${ligneReglage("Dossier d'Oroom", "", `<span class="valeur petit">${echapper(r?.dossier_atelier || "…")}</span>`)}
      ${ligneReglage("Dossier des IA", "", `<span class="valeur petit">${echapper(r?.dossier_modeles || "…")}</span>`)}
      ${ligneReglage("Terminal intégré", "", `<span class="valeur">${r?.terminal_integre ? "disponible" : "absent (fenêtre séparée)"}</span>`)}
    </details>`;
}

// bouton ⚙ en bas à gauche
$("#bouton-reglages").onclick = () => ouvrirReglages();


// ================================================================== questionnaire (« Ce que les IA savent de toi »)
// Le même à la 1re ouverture et dans Paramètres › Général ; pré-rempli avec les dernières réponses.
const USAGES_Q = ["Écrire (mails, posts, courriers)", "Résumer des documents", "Apprendre, réviser", "Chercher des infos",
                  "Organiser mon travail", "Coder", "Créer (idées, histoires)", "Traduire"];
async function formulaireQuestionnaire(zone, defaut = {}) {
  let v = {};
  try { v = await (await fetch("/api/questionnaire")).json(); } catch { /* première fois */ }
  v = { adresse: "tu", longueur: "court", niveau: "moyen", usages: [], ...defaut, ...v };
  if (!v.prenom) v.prenom = defaut.prenom || prefs().prenom || "";
  zone.innerHTML = `
    <label class="champ-assistant">Ton prénom<input class="champ" id="q-prenom" maxlength="30" value="${echapper(v.prenom || "")}"></label>
    <label class="champ-assistant">Ce que tu fais (métier, activité, études…)<input class="champ" id="q-activite" maxlength="200" value="${echapper(v.activite || "")}" placeholder="ex. artisan menuisier, étudiante en droit, retraité passionné de jardinage"></label>
    <div class="champ-assistant">Tu veux surtout utiliser Oroom AI pour…
      <div class="exemples-mcp" id="q-usages">${USAGES_Q.map((u) => `<button type="button" class="puce ${(v.usages || []).includes(u) ? "actif" : ""}" data-u="${echapper(u)}">${echapper(u)}</button>`).join("")}</div></div>
    <div class="champ-assistant">Les IA te parlent…${segments("adresse", [["tu", "En te tutoyant"], ["vous", "En te vouvoyant"]], v.adresse)}</div>
    <div class="champ-assistant">Tes réponses, plutôt…${segments("longueur", [["court", "Courtes"], ["detaille", "Détaillées"]], v.longueur)}</div>
    <div class="champ-assistant">Avec l'informatique, tu es…${segments("niveau", [["debutant", "Débutant"], ["moyen", "À l'aise"], ["avance", "Expert"]], v.niveau)}</div>
    <label class="champ-assistant">Autre chose que les IA doivent savoir ? (une info par ligne)<textarea class="champ" id="q-libre" rows="3" placeholder="ex. j'habite à Lyon&#10;j'ai deux enfants&#10;je prépare l'ouverture de ma boutique en ligne">${echapper(v.libre || "")}</textarea></label>`;
  zone.querySelector("#q-prenom").focus();
  const choix = { adresse: v.adresse, longueur: v.longueur, niveau: v.niveau };
  brancherSegments(zone, (nom, x) => (choix[nom] = x));
  zone.querySelectorAll("#q-usages .puce").forEach((b) => (b.onclick = () => b.classList.toggle("actif")));
  return () => ({ prenom: zone.querySelector("#q-prenom").value.trim(), activite: zone.querySelector("#q-activite").value,
    libre: zone.querySelector("#q-libre").value, usages: [...zone.querySelectorAll("#q-usages .puce.actif")].map((b) => b.dataset.u), ...choix });
}
async function enregistrerQuestionnaire(r) {
  if (r.prenom) { changerPref("prenom", r.prenom); await posterJson("/api/profil", { prenom: r.prenom }).catch(() => {}); }
  return posterJson("/api/memoire_depart", r);
}

// ================================================================== première ouverture (assistant)
// S'ouvre tout seul tant que la première configuration n'est pas faite ; relançable par Aide › Première configuration.
async function ouvrirAssistant(etape = 1) {
  document.querySelector(".voile-assistant")?.remove();
  const voile = document.createElement("div");
  voile.className = "voile-reglages voile-assistant";
  voile.innerHTML = `<div class="fenetre-assistant"><div class="etapes-assistant">${["Toi", "Les IA", "Dossiers", "Prêt"].map((t, i) =>
      `<span data-e="${i + 1}">${i + 1}. ${t}</span>`).join("")}</div><section class="corps-assistant"></section></div>`;
  document.body.appendChild(voile);
  const corps = voile.querySelector(".corps-assistant");
  let profilServeur = { prenom: "" };
  try { profilServeur = await (await fetch("/api/profil")).json(); } catch { /* serveur ancien */ }
  const fini = async () => {
    await posterJson("/api/profil", { configure: true }).catch(() => {});
    voile.remove();
  };
  const aller = (n) => {
    voile.querySelectorAll(".etapes-assistant span").forEach((x) => x.classList.toggle("actif", Number(x.dataset.e) === n));
    ({ 1: etapeToi, 2: etapeIA, 3: etapeDossiers, 4: etapePret })[n]();
  };
  async function etapeToi() {
    corps.innerHTML = `<h2>Bienvenue dans Oroom AI</h2>
      <p class="aide-reglage">Des IA qui tournent sur ton ordinateur : gratuites, illimitées, et tes fichiers ne partent pas sur Internet. Quelques questions pour que les IA te connaissent dès le départ (tout est facultatif, et modifiable ensuite dans Paramètres › Général).</p>
      <div id="q-zone"></div>
      <div class="pied-assistant"><button class="bouton-secondaire" id="a-passer">Passer</button><button class="bouton-principal" id="a-suite">Continuer</button></div>`;
    const lire = await formulaireQuestionnaire(corps.querySelector("#q-zone"), { prenom: profilServeur.prenom || prefs().prenom || "" });
    corps.querySelector("#a-passer").onclick = fini;
    corps.querySelector("#a-suite").onclick = async () => { await enregistrerQuestionnaire(lire()).catch(() => {}); aller(2); };
  }
  const etapeIA = () => vueConseil(corps, { retour: () => aller(1), suite: () => aller(3) });
  async function etapeDossiers() {
    corps.innerHTML = `<h2>Les dossiers que l'IA peut lire</h2>
      <p class="aide-reglage">L'IA ne lit <b>que</b> ces dossiers : rien d'autre sur ton PC. Elle ne modifie rien sans ton accord, et Windows, les programmes et les mots de passe restent toujours interdits. Ajoute ou retire ce que tu veux ; tu pourras changer ça à tout moment dans Paramètres › Dossiers.</p>
      <div id="d-liste"><p class="aide-reglage">Chargement…</p></div>
      <div id="d-suggestions"></div>
      <p><button class="bouton-secondaire" id="d-parcourir">Choisir un autre dossier…</button></p>
      <div class="pied-assistant"><button class="bouton-secondaire" id="a-retour">Retour</button><button class="bouton-principal" id="a-suite">Continuer</button></div>`;
    corps.querySelector("#a-retour").onclick = () => aller(2);
    corps.querySelector("#a-suite").onclick = () => aller(4);
    corps.querySelector("#d-parcourir").onclick = async () => {
      const chemin = await parcourir("dossier", "Dossier que l'IA pourra lire");
      if (!chemin) return;
      const nom = prompt("Nom affiché dans l'explorateur :", chemin.split("\\").filter(Boolean).pop());
      if (nom === null) return;
      try { afficherDossiers(corps, await ajouterDossier(nom, chemin)); chargerRacines(); } catch (e) { toast(e.message); }
    };
    try { afficherDossiers(corps, await (await fetch("/api/dossiers")).json()); }
    catch { corps.querySelector("#d-liste").innerHTML = `<p class="erreur">Liste indisponible : règle-la plus tard dans Paramètres › Dossiers.</p>`; }
  }
  function etapePret() {
    corps.innerHTML = `<h2>C'est prêt${prefs().prenom ? ", " + echapper(prefs().prenom) : ""}</h2>
      <ul class="astuces">
        <li><b>Pose ta question</b> en bas à droite : Oroom choisit tout seul la bonne IA.</li>
        <li><b>👥 Équipe</b> : l'agent fait une tâche dans tes fichiers et te demande avant de modifier.</li>
        <li><b>Colle une photo</b> (Ctrl+V) ou un PDF, Excel, Word : l'IA les lit.</li>
        <li><b>⚙ en bas à gauche</b> : tous les réglages.</li>
      </ul>
      <div class="pied-assistant"><button class="bouton-principal" id="a-fin">Commencer</button></div>`;
    corps.querySelector("#a-fin").onclick = fini;
  }
  aller(etape);
}

// Configuration conseillée pour ce PC : dans l'assistant (1re ouverture) ou dans Paramètres › Les IA.
async function vueConseil(corps, { retour, suite, dansReglages = false }) {
  corps.innerHTML = `<h2>${dansReglages ? "Configuration conseillée pour ce PC" : "Les IA pour ton ordinateur"}</h2><p class="aide-reglage">Détection du matériel et lecture de la liste des IA gratuites…</p>`;
  let c;
  try { const r = await fetch("/api/conseil"); c = await r.json(); if (!r.ok) throw new Error(c.erreur); }
  catch (e) { corps.innerHTML = `<h2>${dansReglages ? "Configuration conseillée pour ce PC" : "Les IA"}</h2><p class="erreur">Liste en ligne inaccessible (${echapper(e.message)}). Vérifie Internet${dansReglages ? "" : ", ou passe cette étape : tu pourras le faire plus tard dans Paramètres › Les IA"}.</p>
    <div class="pied-assistant"><button class="bouton-secondaire" id="a-retour">Retour</button>${dansReglages ? "" : `<button class="bouton-principal" id="a-suite">Passer</button>`}</div>`;
    corps.querySelector("#a-retour").onclick = retour; if (corps.querySelector("#a-suite")) corps.querySelector("#a-suite").onclick = suite; return; }
  const m = c.materiel, actifs = c.roles.filter((x) => x.actif);
  let roles = [];
  try { roles = (await (await fetch("/api/installees")).json()).roles; } catch { /* rien */ }
  const actuel = Object.fromEntries(roles.filter((x) => !x.desactive).map((x) => [x.role, x.id]));
  const dejaBon = ["aiguilleur", "redaction", "agent"].every((r) => actuel[r] && !c.a_telecharger.includes(actuel[r]));
  corps.innerHTML = `<h2>${dansReglages ? "Configuration conseillée pour ce PC" : "Les IA pour ton ordinateur"}</h2>
    <div class="carte-materiel"><div><span class="titre-stat">Carte graphique</span><b>${m.cartes.length ? m.cartes.map((x) => echapper(x.nom)).join(" + ") : "Aucune (le processeur fera le travail, plus lentement)"}</b></div>
      <div><span class="titre-stat">Mémoire de la carte</span><b>${m.carte_go} Go</b></div><div><span class="titre-stat">Mémoire du PC</span><b>${m.memoire_pc_go} Go</b></div>
      <div><span class="titre-stat">Place libre</span><b>${m.disque_libre_go ?? "?"} Go</b></div></div>
      <p class="aide-reglage">Les IA seront rangées dans <b>${echapper(m.dossier_ia || "")}</b> (${m.disque_libre_go ?? "?"} Go libres sur ce disque).
        <button class="bouton-secondaire" id="a-dossier-ia">Changer de dossier…</button></p>
    <h3>Configuration conseillée</h3>
    <table class="tableau">${actifs.map((x) => `<tr><td><b>${echapper(x.titre)}</b><div class="doux petit">${echapper(x.pourquoi)}</div></td>
        <td title="${AIDE_TAILLE}">${nomIA(x.id)}</td><td>${String(x.poids_go).replace(".", ",")} Go</td>
        <td>${x.installee ? '<span class="badge libre">✓ installée</span>' : '<span class="badge">à télécharger</span>'}</td></tr>`).join("")}</table>
    <p class="aide-reglage">${c.a_telecharger.length ? `À télécharger : <b>${String(c.a_telecharger_go).replace(".", ",")} Go</b> depuis la bibliothèque officielle d'Ollama (une seule fois).` : "Tout est déjà installé."}
      ${dansReglages ? "Les autres rôles (rédaction longue, code…) se règlent juste en dessous, dans la liste des rôles." : "Les autres rôles (rédaction longue, code…) s'activent plus tard dans Paramètres › Les IA."}</p>
    <div id="a-progression"></div>
    <div class="pied-assistant"><button class="bouton-secondaire" id="a-retour">${dansReglages ? "Annuler" : "Retour"}</button>
      ${dejaBon ? `<button class="bouton-secondaire" id="a-garder">Garder ma configuration actuelle</button>` : ""}
      <button class="bouton-principal" id="a-appliquer">${c.a_telecharger.length ? "Télécharger et utiliser" : "Utiliser cette configuration"}</button></div>`;
  corps.querySelector("#a-retour").onclick = retour;
  corps.querySelector("#a-garder")?.addEventListener("click", suite);
  corps.querySelector("#a-dossier-ia").onclick = async (e) => { if (await changerDossierIA(e.target)) vueConseil(corps, { retour, suite, dansReglages }); };
  corps.querySelector("#a-appliquer").onclick = async (e) => {
    e.target.disabled = true;
    const prog = corps.querySelector("#a-progression");
    for (const id of c.a_telecharger) {
      prog.innerHTML = `<div class="doux petit">Téléchargement de ${nomIA(id)}…</div><div class="progression"><span></span></div>`;
      const ok = await telecharger(id, (fait, total) => { prog.querySelector("span").style.width = Math.round(100 * fait / total) + "%";
        prog.querySelector("div").textContent = `Téléchargement de ${nomIA(id)} : ${(fait / 1e9).toFixed(1).replace(".", ",")} / ${(total / 1e9).toFixed(1).replace(".", ",")} Go`; });
      if (!ok) { prog.innerHTML = `<p class="erreur">Téléchargement de ${nomIA(id)} interrompu. Réessaie, ou passe à la suite.</p>`; e.target.disabled = false; return; }
    }
    for (const x of c.roles) {   // rôles conseillés actifs ; les autres sont désactivés (sauf les obligatoires)
      if (!x.actif && x.obligatoire) continue;
      if (!x.actif && !roles.some((r) => r.role === x.role)) continue;
      if (x.actif && actuel[x.role] === x.id) continue;
      await posterJson("/api/roles", { role: x.role, id: x.actif ? x.id : "" }).catch(() => {});
    }
    etat.catalogue = await (await fetch("/api/catalogue")).json();
    afficherIA();
    suite();
  };
}

// Téléchargement d'une IA avec progression ; renvoie true si c'est terminé.
async function telecharger(id, progression) {
  try {
    const r = await fetch("/api/modeles", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "installer", id }) });
    if (!r.ok) return false;
    const lecteur = r.body.getReader(), dec = new TextDecoder();
    let reste = "", fini = false;
    while (true) {
      const { value, done } = await lecteur.read();
      if (done) break;
      reste += dec.decode(value, { stream: true });
      const lignes = reste.split("\n"); reste = lignes.pop();
      for (const l of lignes) {
        if (!l.trim()) continue;
        const ev = JSON.parse(l);
        if (ev.type === "progression" && ev.total) progression(ev.fait, ev.total);
        else if (ev.type === "erreur") return false;
        else if (ev.type === "fin") fini = true;
      }
    }
    return fini;
  } catch { return false; }
}

// au démarrage : prénom du profil, et assistant si la première configuration n'est pas faite
fetch("/api/profil").then((r) => r.ok ? r.json() : null).then((p) => {
  if (!p) return;
  if (p.prenom && p.prenom !== prefs().prenom) changerPref("prenom", p.prenom);
  if (!p.configure) ouvrirAssistant();
}).catch(() => {});
