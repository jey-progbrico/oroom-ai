// Oroom — logique de la page.
// Conversations gardées dans le navigateur (localStorage). Fichiers : lecture seule, liste blanche côté serveur.

const $ = (s) => document.querySelector(s);

const etat = {
  catalogue: null,
  charges: [],
  conversations: JSON.parse(localStorage.getItem("atelier_conversations") || "[]"),
  active: null,
  enCours: null,
  fichier: null,          // fichier ouvert au centre {racine, chemin, nom, contenu, type}
  joint: null,            // fichier joint à la discussion {racine, chemin, nom, modifier}
  brut: false,
  racineEcriture: null,   // dossier où l'IA peut écrire (Brouillons)
  proposition: null,      // modification proposée, en attente de « Accepter »
  photos: [],             // photos collées / glissées, en attente d'envoi (data URL)
  file: [],               // messages tapés pendant une réponse : envoyés à la suite {texte, conv}
  mission: null,          // mission d'équipe en cours (id) : on peut lui ajouter des précisions
  arrete: false,          // « Arrêter » cliqué : la file revient dans la saisie au lieu de partir
};
const VITESSES = { tres_rapide: "très rapide", rapide: "rapide", correcte: "correcte", lente: "lente" };
const ia = (id) => etat.catalogue.modeles.find((m) => m.id === id);
const echapper = (t) => t.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ================================================================== démarrage
async function demarrer() {
  etat.catalogue = await (await fetch("/api/catalogue")).json();
  localStorage.removeItem("atelier_mode");      // ancien mode manuel, supprimé
  localStorage.removeItem("atelier_choisie");
  restaurerLargeurs();
  nouvelleConversation();
  chargerRacines();
  actualiserEtat();
  setInterval(actualiserEtat, 4000);
}

// ================================================================== vues de gauche
// Bouton « Mémoire » : ouvre le fichier mémoire au centre (modifiable à la main dans le Drive).
$("#bouton-memoire").onclick = async () => {
  const m = await (await fetch("/api/memoire")).json();
  etat.memoire = m;                                  // reconnu dans l'aperçu : on y montre les dossiers de mémoire
  ouvrirFichier(m.racine, m.chemin, m.chemin.split("/").pop());
};
document.querySelectorAll("#activite button[data-vue]").forEach((b) => (b.onclick = () => {
  document.querySelectorAll("#activite button[data-vue]").forEach((x) => x.classList.toggle("actif", x === b));
  document.querySelectorAll("#gauche section").forEach((s) => (s.hidden = s.dataset.vue !== b.dataset.vue));
}));

// ================================================================== explorateur
async function chargerRacines() {
  const racines = await (await fetch("/api/racines")).json();
  const arbre = $("#arbre");
  arbre.innerHTML = "";
  etat.racineEcriture = racines.find((r) => r.brouillons)?.id || null;
  for (const r of racines) arbre.appendChild(noeudDossier(r.id, "", r.nom, true));
  if (!racines.length) arbre.innerHTML = `<p class="aide">Aucun dossier autorisé n'est accessible.</p>`;
}

function noeudDossier(racine, chemin, nom, estRacine = false, profondeur = 0, protege = false) {
  const bloc = document.createElement("div");
  const ligne = document.createElement("div");
  ligne.className = "noeud" + (estRacine ? " racine" : "");
  ligne.style.paddingLeft = 8 + profondeur * 12 + "px";
  if (protege) ligne.title = "Protégé : l'IA peut lire mais jamais modifier ce dossier";
  ligne.innerHTML = `<span class="fleche">▶</span><span class="icone">${estRacine ? "" : protege ? "🔒" : "📁"}</span><span>${echapper(nom)}</span>`;
  const enfants = document.createElement("div");
  enfants.className = "enfants";
  let charge = false;
  ligne.onclick = async () => {
    const deplie = enfants.classList.toggle("deplie");
    ligne.querySelector(".fleche").textContent = deplie ? "▼" : "▶";
    if (deplie && !charge) {
      charge = true;
      const r = await fetch(`/api/liste?racine=${racine}&chemin=${encodeURIComponent(chemin)}`);
      const elements = await r.json();
      if (!r.ok) { enfants.innerHTML = `<div class="noeud grise">${echapper(elements.erreur)}</div>`; return; }
      for (const e of elements) {
        const sous = chemin ? `${chemin}/${e.nom}` : e.nom;
        enfants.appendChild(e.dossier ? noeudDossier(racine, sous, e.nom, false, profondeur + 1, e.protege)
                                      : noeudFichier(racine, sous, e.nom, profondeur + 1));
      }
      if (!elements.length) enfants.innerHTML = `<div class="noeud grise" style="padding-left:${20 + profondeur * 12}px">(vide)</div>`;
    }
  };
  bloc.append(ligne, enfants);
  if (estRacine && (racine === "cerveau" || racine === etat.racineEcriture)) setTimeout(() => ligne.click(), 0);  // déplié par défaut
  return bloc;
}

function iconeFichier(nom) {
  const ext = nom.split(".").pop().toLowerCase();
  if (["png", "jpg", "jpeg", "gif", "webp", "svg"].includes(ext)) return "🖼";
  if (["md", "txt"].includes(ext)) return "📝";
  if (["js", "ts", "tsx", "jsx", "py", "json", "sql", "css", "html"].includes(ext)) return "⟨⟩";
  return "📄";
}

function noeudFichier(racine, chemin, nom, profondeur) {
  const ligne = document.createElement("div");
  ligne.className = "noeud";
  ligne.style.paddingLeft = 8 + profondeur * 12 + "px";
  ligne.dataset.cle = racine + ":" + chemin;
  ligne.innerHTML = `<span class="fleche"></span><span class="icone">${iconeFichier(nom)}</span><span>${echapper(nom)}</span>`;
  ligne.title = chemin;
  ligne.onclick = () => ouvrirFichier(racine, chemin, nom);
  return ligne;
}

// ================================================================== aperçu central
async function ouvrirFichier(racine, chemin, nom) {
  document.querySelectorAll(".noeud.ouvert-centre").forEach((n) => n.classList.remove("ouvert-centre"));
  document.querySelector(`.noeud[data-cle="${CSS.escape(racine + ":" + chemin)}"]`)?.classList.add("ouvert-centre");
  const r = await (await fetch(`/api/fichier?racine=${racine}&chemin=${encodeURIComponent(chemin)}`)).json();
  etat.fichier = { racine, chemin, nom, ...r };
  etat.brut = false;
  etat.proposition = null;
  $("#fil-ariane").textContent = chemin.split("/").join("  ›  ") +
    (r.type === "texte" && !r.modifiable && r.protection ? `   🔒 ${r.protection}` : "");
  $("#outils-fichier").hidden = false;
  $("#bascule-brut").hidden = !((r.type === "texte" && /\.md$/i.test(nom)) || (r.type === "document" && /\.pdf$/i.test(nom)));
  $("#joindre").hidden = !["texte", "document", "image"].includes(r.type);
  $("#modifier").hidden = !(r.type === "texte" && r.modifiable);
  $("#versions").hidden = true;
  majBoutonJoindre();
  afficherApercu();
  if (r.type === "texte" && r.modifiable) {
    const v = await (await fetch(`/api/versions?racine=${racine}&chemin=${encodeURIComponent(chemin)}`)).json();
    if (Array.isArray(v) && v.length && etat.fichier.chemin === chemin) {
      $("#versions").hidden = false;
      $("#versions").textContent = `🕘 Versions (${v.length})`;
    }
  }
}

// ================================================================== anciennes versions → Restaurer
$("#versions").onclick = async () => {
  const f = etat.fichier;
  const liste = await (await fetch(`/api/versions?racine=${f.racine}&chemin=${encodeURIComponent(f.chemin)}`)).json();
  const zone = $("#apercu");
  zone.innerHTML = `<div class="liste-versions">
      <h3>Anciennes versions de ${echapper(f.nom)}</h3>
      <p class="doux">Une copie est faite automatiquement avant chaque modification. Clique sur une version pour voir ce qui changerait, puis restaure-la si tu veux.</p>
      <ul>${liste.map((v, k) => `<li data-k="${k}"><span>Version du ${echapper(v.date)}</span><span class="doux">${(v.taille / 1024).toFixed(1)} Ko</span></li>`).join("")}</ul>
      <button class="retour">← Revenir au fichier</button>
    </div>`;
  zone.querySelector(".retour").onclick = () => ouvrirFichier(f.racine, f.chemin, f.nom);
  zone.querySelectorAll("li").forEach((li) => (li.onclick = async () => {
    const v = liste[li.dataset.k];
    const r = await (await fetch(`/api/version?racine=${f.racine}&chemin=${encodeURIComponent(f.chemin)}&version=${encodeURIComponent(v.nom)}`)).json();
    etat.proposition = {
      racine: f.racine, chemin: f.chemin, nom: f.nom, ancien: f.contenu || "", nouveau: r.contenu,
      titre: `Revenir à la version du <b>${echapper(v.date)}</b>`,
      libelleAccepter: "↺ Restaurer cette version", libelleRefuser: "← Annuler",
      note: (t) => {}, restauration: true,
    };
    afficherProposition();
  }));
};

function afficherApercu() {
  afficherApercuFichier();
  const f = etat.fichier, m = etat.memoire;
  if (m && f && !f.erreur && f.racine === m.racine && f.chemin === m.chemin && typeof blocMemoireRattachee === "function") {
    const bandeau = document.createElement("div");
    $("#apercu").prepend(bandeau);
    blocMemoireRattachee(bandeau);
  }
}

function afficherApercuFichier() {
  const f = etat.fichier, zone = $("#apercu");
  if (f.erreur) { zone.innerHTML = `<p class="erreur">${echapper(f.erreur)}</p>`; return; }
  if (f.type === "image") {
    zone.innerHTML = `<img src="/api/brut?racine=${f.racine}&chemin=${encodeURIComponent(f.chemin)}" alt="${echapper(f.nom)}">`;
  } else if (f.type === "texte") {
    zone.innerHTML = /\.md$/i.test(f.nom) && !etat.brut
      ? `<div class="markdown">${rendu(f.contenu)}</div>`
      : `<pre class="brut">${echapper(f.contenu)}</pre>`;
    $("#bascule-brut").textContent = etat.brut ? "Aperçu mis en forme" : "Texte brut";
  } else if (f.type === "document") {
    zone.innerHTML = /\.pdf$/i.test(f.nom) && !etat.brut
      ? `<iframe class="pdf" src="/api/brut?racine=${f.racine}&chemin=${encodeURIComponent(f.chemin)}"></iframe>`
      : `<p class="doux">${echapper(f.info || "")}${f.scanne ? " · PDF scanné : l'IA regardera les premières pages comme des photos" : ""} · ce que l'IA lit :</p>
         <div class="markdown">${rendu(f.contenu || "(aucun texte trouvé)")}</div>`;
    $("#bascule-brut").textContent = etat.brut ? "Voir le PDF" : "Ce que l'IA lit";
  } else if (f.type === "trop_gros") {
    zone.innerHTML = `<div class="vide"><p>Fichier trop volumineux pour l'aperçu (${(f.taille / 1048576).toFixed(1)} Mo).</p></div>`;
  } else {
    zone.innerHTML = `<div class="vide"><p>Aperçu non disponible pour ce type de fichier (${echapper(f.extension || "?")}).</p>
      <p class="doux">${f.erreur_lecture ? "Lecture impossible : " + echapper(f.erreur_lecture)
        : "Oroom lit les textes, le code, les images, les PDF, Excel, Word, PowerPoint et OpenOffice. Les sons et les vidéos ne sont pas encore lus."}</p></div>`;
  }
  zone.scrollTop = 0;
}
$("#bascule-brut").onclick = () => { etat.brut = !etat.brut; afficherApercu(); };

// ================================================================== pièce jointe
function majBoutonJoindre() {
  const f = etat.fichier;
  const estCelui = f && etat.joint && etat.joint.racine === f.racine && etat.joint.chemin === f.chemin;
  const estJoint = estCelui && !etat.joint.modifier, estModif = estCelui && etat.joint.modifier;
  $("#joindre").classList.toggle("joint", !!estJoint);
  $("#joindre").textContent = estJoint ? "📎 Joint à la discussion" : "📎 Joindre à la discussion";
  $("#modifier").classList.toggle("joint", !!estModif);
  $("#modifier").textContent = estModif ? "✏️ Modification demandée" : "✏️ Faire modifier par l'IA";
  const pj = $("#piece-jointe");
  pj.hidden = !etat.joint;
  pj.classList.toggle("modif", !!etat.joint?.modifier);
  if (etat.joint) pj.innerHTML = (etat.joint.modifier
      ? `<span>✏️ ${echapper(etat.joint.nom)} — dis ce qu'il faut changer ; tu valideras avant tout enregistrement</span>`
      : `<span>📎 ${echapper(etat.joint.nom)} — l'IA le lira pour répondre</span>`) + `<button title="Retirer">✕</button>`,
    pj.querySelector("button").onclick = () => { etat.joint = null; majBoutonJoindre(); };
}
function basculerJoint(modifier) {
  const f = etat.fichier;
  const meme = etat.joint && etat.joint.racine === f.racine && etat.joint.chemin === f.chemin && !!etat.joint.modifier === modifier;
  etat.joint = meme ? null : { racine: f.racine, chemin: f.chemin, nom: f.nom, modifier };
  majBoutonJoindre();
  $("#texte").focus();
}
$("#joindre").onclick = () => basculerJoint(false);
$("#modifier").onclick = () => basculerJoint(true);

// ================================================================== écriture (proposition → Accepter / Refuser)
// Différence ligne par ligne (plus longue sous-suite commune), après avoir écarté le début et la fin identiques.
function difference(a, b) {
  let debut = 0, fin = 0;
  while (debut < a.length && debut < b.length && a[debut] === b[debut]) debut++;
  while (fin < a.length - debut && fin < b.length - debut && a[a.length - 1 - fin] === b[b.length - 1 - fin]) fin++;
  const A = a.slice(debut, a.length - fin), B = b.slice(debut, b.length - fin);
  const n = A.length, m = B.length, T = new Uint32Array((n + 1) * (m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--)
    T[i * (m + 1) + j] = A[i] === B[j] ? T[(i + 1) * (m + 1) + j + 1] + 1 : Math.max(T[(i + 1) * (m + 1) + j], T[i * (m + 1) + j + 1]);
  const milieu = [];
  let i = 0, j = 0;
  while (i < n || j < m) {
    if (i < n && j < m && A[i] === B[j]) { milieu.push(["=", A[i]]); i++; j++; }
    else if (i < n && (j === m || T[(i + 1) * (m + 1) + j] >= T[i * (m + 1) + j + 1])) milieu.push(["-", A[i++]]);
    else milieu.push(["+", B[j++]]);
  }
  return [...a.slice(0, debut).map((l) => ["=", l]), ...milieu, ...a.slice(a.length - fin).map((l) => ["=", l])];
}

function nettoyerProposition(t) {
  const s = t.trim();
  const bloc = s.match(/^```[a-zA-Z]*\n([\s\S]*?)\n```$/);
  return (bloc ? bloc[1] : s) + "\n";
}

function afficherProposition() {
  const p = etat.proposition, zone = $("#apercu");
  const diff = difference(p.ancien.replace(/\r/g, "").split("\n"), p.nouveau.split("\n"));
  const ajouts = diff.filter((d) => d[0] === "+").length, retraits = diff.filter((d) => d[0] === "-").length;
  // On ne montre que les lignes changées, avec 2 lignes autour ; le reste est replié.
  const garder = diff.map((d, k) => diff.slice(Math.max(0, k - 2), k + 3).some((x) => x[0] !== "="));
  let html = "", replie = 0;
  diff.forEach(([t, l], k) => {
    if (!garder[k]) { replie++; return; }
    if (replie) { html += `<div class="d-replie">··· ${replie} ligne${replie > 1 ? "s" : ""} inchangée${replie > 1 ? "s" : ""} ···</div>`; replie = 0; }
    html += `<div class="d-${t === "+" ? "ajout" : t === "-" ? "retrait" : "egal"}"><span>${t === "=" ? " " : t}</span>${echapper(l) || " "}</div>`;
  });
  if (replie) html += `<div class="d-replie">··· ${replie} ligne${replie > 1 ? "s" : ""} inchangée${replie > 1 ? "s" : ""} ···</div>`;
  const alerte = !p.restauration && p.nouveau.length < p.ancien.length * 0.6
    ? `<p class="alerte">⚠ La proposition est beaucoup plus courte que l'original : vérifie que l'IA n'a rien supprimé par erreur.</p>` : "";
  zone.innerHTML = `<div class="proposition">
      <div class="bandeau-prop">
        <span>${p.titre || `Proposition de <b>${echapper(p.ia || "l'IA")}</b>`} · <span class="plus">+${ajouts}</span> <span class="moins">−${retraits}</span> lignes</span>
        <span class="actions">
          <button class="voir">${p.voirResultat ? "Voir les changements" : "Voir le résultat"}</button>
          <button class="refuser">${p.libelleRefuser || "✕ Refuser"}</button>
          <button class="accepter" ${ajouts + retraits ? "" : "disabled"}>${p.libelleAccepter || "✓ Accepter et enregistrer"}</button>
        </span>
      </div>${alerte}
      ${!ajouts && !retraits ? `<p class="doux">${p.restauration ? "Cette version est identique au fichier actuel." : "L'IA n'a rien changé."}</p>` : ""}
      ${p.restauration ? `<p class="doux">En rouge : ce qui disparaîtrait du fichier actuel. En vert : ce qui reviendrait. La version actuelle sera elle-même gardée en copie.</p>` : ""}
      ${p.voirResultat
        ? (/\.md$/i.test(p.nom) ? `<div class="markdown">${rendu(p.nouveau)}</div>` : `<pre class="brut">${echapper(p.nouveau)}</pre>`)
        : `<pre class="diff">${html}</pre>`}
    </div>`;
  zone.querySelector(".voir").onclick = () => { p.voirResultat = !p.voirResultat; afficherProposition(); };
  const note = p.restauration ? () => {} : p.bulle.note;
  zone.querySelector(".refuser").onclick = () => {
    note("✕ Proposition refusée — le fichier n'a pas été touché.");
    ouvrirFichier(p.racine, p.chemin, p.nom);
  };
  zone.querySelector(".accepter").onclick = async () => {
    const r = await fetch("/api/ecrire", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ racine: p.racine, chemin: p.chemin, contenu: p.nouveau }) });
    const res = await r.json();
    if (!r.ok) { if (p.restauration) alert("Écriture refusée : " + res.erreur); else note("⚠ Écriture refusée : " + res.erreur); return; }
    note("✓ Enregistré. L'ancienne version est gardée (bouton 🕘 Versions pour revenir en arrière).");
    ouvrirFichier(p.racine, p.chemin, p.nom);
  };
  zone.scrollTop = 0;
}

// Enregistrer une réponse de l'IA comme nouveau fichier dans Brouillons (nom automatique).
function nomAutomatique(texte) {
  const titre = (texte.match(/^#{1,4} (.+)$/m)?.[1] || texte.split("\n").find((l) => l.trim()) || "reponse")
    .normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "reponse";
  const d = new Date(), z = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}_${titre}.md`;
}
function boutonEnregistrer(b, contenu) {
  if (!etat.racineEcriture || !contenu.trim()) return;
  const titre = etat.active?.titre || contenu;  // nom du fichier = la question qui a lancé la conversation
  const bouton = document.createElement("button");
  bouton.className = "enregistrer";
  bouton.textContent = "💾 Enregistrer dans Brouillons";
  bouton.onclick = async () => {
    bouton.disabled = true;
    const r = await fetch("/api/ecrire", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ racine: etat.racineEcriture, chemin: nomAutomatique(titre), contenu, nouveau: true }) });
    const res = await r.json();
    if (!r.ok) { bouton.disabled = false; b.note("⚠ Écriture refusée : " + res.erreur); return; }
    bouton.textContent = "✓ Enregistré : " + res.chemin;
    await chargerRacines();
    ouvrirFichier(etat.racineEcriture, res.chemin, res.chemin.split("/").pop());
  };
  b.stats.after(bouton);
}

$("#liberer").onclick = async () => {
  $("#liberer").textContent = "Libération…";
  await fetch("/api/liberer", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  $("#liberer").textContent = "⏏ Libérer la mémoire";
  actualiserEtat();
};

// ================================================================== état du moteur et IA
async function actualiserEtat() {
  try {
    const r = await (await fetch("/api/etat")).json();
    etat.charges = r.charges;
    if (Scene.active()) Scene.pause(!!r.pause);
    const prets = r.charges.filter((c) => c.id !== etat.catalogue.aiguilleur.modele).map((c) => (ia(c.id) || { nom: c.id }).nom);
    $("#etat-moteur").textContent = r.pause ? `⏸ En pause : ${r.pause} — carte graphique et mémoire lui sont laissées`
      : !r.moteur ? "⚠ Moteur Ollama arrêté"
      : prets.length ? "● Prête : " + prets.join(", ") : "Moteur prêt · aucune IA chargée · carte et mémoire libres";
    $("#liberer").hidden = !r.charges.length || !!etat.enCours;
  } catch {
    $("#etat-moteur").textContent = "⚠ Serveur d'Oroom injoignable";
  }
  afficherIA();
}

// Panneau « Les IA » : pour information seulement (l'aiguilleur choisit toujours tout seul).
function afficherIA() {
  if (!etat.catalogue) return;
  const ul = $("#liste-ia");
  ul.innerHTML = "";
  for (const m of etat.catalogue.modeles) {
    const li = document.createElement("li");
    const chargee = etat.charges.some((c) => c.id === m.id);
    if (m.jamais_auto) li.classList.add("grisee");
    li.innerHTML = `
      <span class="pastille ${chargee ? "chargee" : ""}" title="${chargee ? "chargée, prête" : "non chargée"}"></span>
      <div class="infos">
        <div class="nom">${m.nom} <span class="vitesse ${m.vitesse === "lente" ? "lente" : ""}">${VITESSES[m.vitesse]}</span></div>
        <div class="pour-toi">${echapper(m.pour_toi || m.role)}</div>
      </div>`;
    ul.appendChild(li);
  }
}

// ================================================================== conversations
function sauver() {
  localStorage.setItem("atelier_conversations", JSON.stringify(etat.conversations.slice(0, 100)));
}
function nouvelleConversation() {
  etat.active = { id: Date.now(), titre: "Nouvelle conversation", messages: [] };
  $("#fil").innerHTML = "";
  $("#fil").appendChild(accueil);
  afficherConversations();
  $("#texte").focus();
}
function afficherConversations() {
  const ul = $("#liste-conv");
  ul.innerHTML = "";
  if (!etat.conversations.length) ul.innerHTML = `<p class="aide">Aucune conversation pour l'instant.</p>`;
  for (const c of etat.conversations) {
    const li = document.createElement("li");
    li.className = c.id === etat.active?.id ? "active" : "";
    li.innerHTML = `<span class="titre-conv">${echapper(c.titre)}</span><button class="options-conv" title="Options">⋯</button>`;
    li.onclick = () => { if (!li.querySelector("input")) ouvrirConversation(c); };
    li.querySelector(".options-conv").onclick = (e) => { e.stopPropagation(); menuConversation(c, li, e.currentTarget); };
    ul.appendChild(li);
  }
}
// Petit menu « ⋯ » d'une conversation : Renommer / Supprimer
function menuConversation(c, li, bouton) {
  document.querySelector(".menu-conv")?.remove();
  const menu = document.createElement("div");
  menu.className = "menu-conv";
  menu.innerHTML = `<button data-a="renommer">✏️ Renommer</button><button data-a="supprimer" class="danger">🗑 Supprimer</button>`;
  document.body.appendChild(menu);
  const r = bouton.getBoundingClientRect();
  menu.style.left = Math.min(r.left, innerWidth - menu.offsetWidth - 8) + "px";
  menu.style.top = (r.bottom + 4) + "px";
  const fermer = () => { menu.remove(); document.removeEventListener("mousedown", dehors, true); };
  const dehors = (e) => { if (!menu.contains(e.target)) fermer(); };
  setTimeout(() => document.addEventListener("mousedown", dehors, true));
  menu.onclick = (e) => {
    const a = e.target.closest("button")?.dataset.a;
    if (!a) return;
    fermer();
    if (a === "renommer") renommerConversation(c, li);
    if (a === "supprimer") {
      if (!confirm("Supprimer cette conversation ?")) return;
      etat.conversations = etat.conversations.filter((x) => x.id !== c.id);
      sauver();
      if (etat.active?.id === c.id) nouvelleConversation(); else afficherConversations();
    }
  };
}
function renommerConversation(c, li) {
  const span = li.querySelector(".titre-conv");
  const champ = document.createElement("input");
  champ.className = "renommer-conv";
  champ.value = c.titre;
  span.replaceWith(champ);
  champ.focus();
  champ.select();
  let fini = false;
  const valider = (garder) => {
    if (fini) return;
    fini = true;
    const nouveau = champ.value.trim();
    if (garder && nouveau) { c.titre = nouveau.slice(0, 80); sauver(); }
    afficherConversations();
  };
  champ.onkeydown = (e) => { if (e.key === "Enter") valider(true); if (e.key === "Escape") valider(false); };
  champ.onblur = () => valider(true);
  champ.onclick = (e) => e.stopPropagation();
}
function ouvrirConversation(c) {
  etat.active = c;
  $("#fil").innerHTML = "";
  for (const m of c.messages) {
    if (m.role === "user") bulleMoi(m.content, m.fichier);
    else {
      const b = bulleIA();
      b.etiquette.innerHTML = etiquette(m.ia_nom, m.raison, m.auto);
      b.reponse.innerHTML = rendu(m.content);
      if (!m.proposition) boutonEnregistrer(b, m.content);
    }
  }
  afficherConversations();
  defiler();
}
$("#nouvelle").onclick = $("#nouvelle2").onclick = () => nouvelleConversation();
const accueil = $("#accueil");

// ================================================================== rendu texte (markdown simple)
function enLigne(t) {
  return t.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>")
          .replace(/`([^`]+)`/g, "<code>$1</code>");
}
function rendu(t) {
  const blocs = echapper(t).split(/```/);
  return blocs.map((b, i) => {
    if (i % 2) return `<pre><code>${b.replace(/^[a-z]*\n/, "")}</code></pre>`;
    return b.split(/\n{2,}/).map((p) => {
      const lignes = p.split("\n").filter((l) => l.trim() !== "");
      if (!lignes.length) return "";
      if (lignes.every((l) => /^\s*\|.*\|\s*$/.test(l)) && lignes.length >= 2) {
        const cellules = (l) => l.trim().slice(1, -1).split("|").map((c) => enLigne(c.trim()));
        const corps = lignes.filter((l, k) => !(k === 1 && /^[\s|:-]+$/.test(l)));
        return "<table>" + corps.map((l, k) => "<tr>" + cellules(l).map((c) => k ? `<td>${c}</td>` : `<th>${c}</th>`).join("") + "</tr>").join("") + "</table>";
      }
      return lignes.map((l) => l).join("\n").split(/\n(?=#{1,4} )/).map((s) => {
        const ls = s.split("\n");
        const titre = ls[0].match(/^(#{1,4}) (.*)$/);
        let html = "";
        if (titre) { html += `<h${titre[1].length}>${enLigne(titre[2])}</h${titre[1].length}>`; ls.shift(); }
        if (!ls.length) return html;
        if (ls.every((l) => /^\s*[-*•] /.test(l))) return html + "<ul>" + ls.map((l) => `<li>${enLigne(l.replace(/^\s*[-*•] /, ""))}</li>`).join("") + "</ul>";
        if (ls.every((l) => /^\s*\d+[.)] /.test(l))) return html + "<ol>" + ls.map((l) => `<li>${enLigne(l.replace(/^\s*\d+[.)] /, ""))}</li>`).join("") + "</ol>";
        if (ls.every((l) => /^&gt; ?/.test(l))) return html + `<blockquote>${ls.map((l) => enLigne(l.replace(/^&gt; ?/, ""))).join("<br>")}</blockquote>`;
        if (ls.length === 1 && /^-{3,}$/.test(ls[0].trim())) return html + "<hr>";
        return html + `<p>${ls.map(enLigne).join("<br>")}</p>`;
      }).join("");
    }).join("");
  }).join("");
}

// ================================================================== messages
function bulleMoi(t, fichier, photos = []) {
  const d = document.createElement("div");
  d.className = "msg moi";
  d.innerHTML = (photos.length ? `<div class="vignettes-msg">${photos.map((p) => `<img src="${p}" alt="photo">`).join("")}</div>` : "")
    + `<div class="bulle">${echapper(t)}</div>` + (fichier ? `<div class="joint-info">📎 ${echapper(fichier)}</div>` : "");
  $("#fil").appendChild(d);
  return d;
}
function bulleIA() {
  const d = document.createElement("div");
  d.className = "msg ia";
  d.innerHTML = `<div class="etiquette">L'aiguilleur réfléchit…</div><div class="attente" hidden></div>
    <details class="pensee" hidden><summary>Réflexion de l'IA</summary><div></div></details>
    <div class="reponse"></div><div class="stats"></div>`;
  $("#fil").appendChild(d);
  const note = (t) => { const n = document.createElement("div"); n.className = "memorise"; n.textContent = t; d.appendChild(n); };
  return { racine: d, etiquette: d.querySelector(".etiquette"), attente: d.querySelector(".attente"), note,
           pensee: d.querySelector(".pensee"), reponse: d.querySelector(".reponse"), stats: d.querySelector(".stats") };
}
function etiquette(nom, raison, auto) {
  return (auto ? "Aiguilleur → " : "") + `<span class="ia">${echapper(nom || "?")}</span>` +
    (raison ? `<span class="raison">· ${echapper(raison)}</span>` : "");
}
function defiler() { const f = $("#fil"); f.scrollTop = f.scrollHeight; }  // seulement à l'ouverture d'une conversation

// Comme Claude : ta question monte en haut, la réponse s'écrit dessous, et rien ne bouge pendant qu'elle s'écrit.
function placerQuestion(moi, b) {
  const fil = $("#fil");
  document.querySelectorAll("#fil .msg.ia").forEach((x) => { if (x !== b.racine) x.style.minHeight = ""; });
  b.racine.style.minHeight = Math.max(0, fil.clientHeight - moi.offsetHeight - 40) + "px";
  fil.scrollTo({ top: moi.offsetTop - 12, behavior: "smooth" });
}

// ================================================================== mode équipe (agents animés au centre)
const EQUIPE_DEFAUT = [
  { id: "capitaine", nom: "Capitaine" }, { id: "archiviste", nom: "Pixel" }, { id: "eclaireur", nom: "Nova" },
  { id: "analyste", nom: "Bolt" }, { id: "redactrice", nom: "Plume" },
];
// Exemples génériques ; les tiens (Paramètres › Avancé) les remplacent.
const EXEMPLES_GENERIQUES = [
  "Lis mes notes dans Brouillons et range les idées dans un plan clair, enregistré dans un nouveau fichier.",
  "Trouve 3 concurrents de mon projet en ligne et compare-les dans un tableau.",
  "Cherche dans mes dossiers les fichiers qui semblent en double et liste-les.",
];
let EXEMPLES_EQUIPE = EXEMPLES_GENERIQUES;
fetch("/api/atelier").then((r) => r.ok ? r.json() : null).then((a) => { if (a?.exemples_equipe?.length) EXEMPLES_EQUIPE = a.exemples_equipe; }).catch(() => {});
function ouvrirSceneEquipe() {
  const exemples = `<div class="exemples-equipe"><b>Essaie par exemple :</b>${EXEMPLES_EQUIPE.map((e) =>
    `<button class="exemple">${echapper(e)}</button>`).join("")}</div>`;
  Scene.ouvrir($("#apercu"), exemples);
  Scene.agents(EQUIPE_DEFAUT);
  $("#fil-ariane").textContent = "👥 L'équipe — Capitaine (chef) · Pixel (fichiers) · Nova (Internet) · Bolt (réflexion) · Plume (rédaction)";
  $("#outils-fichier").hidden = true;
  document.querySelectorAll(".exemple").forEach((b) => (b.onclick = () => { $("#texte").value = b.textContent; ajusterSaisie(); $("#texte").focus(); }));
}
$("#bouton-equipe").onclick = () => {
  etat.equipe = !etat.equipe;
  $("#bouton-equipe").classList.toggle("actif", etat.equipe);
  $("#texte").placeholder = etat.equipe
    ? "Donne une tâche à l'équipe (ex. : fais le point sur un projet et compare avec la concurrence)…"
    : "Écris ta demande, colle une photo (Ctrl+V)…  Entrée pour envoyer, Maj+Entrée pour aller à la ligne";
  if (etat.equipe) ouvrirSceneEquipe();
  else {
    Scene.fermer();
    $("#apercu").innerHTML = `<div class="vide"><p>Ouvre un fichier dans l'explorateur à gauche.</p></div>`;
    $("#fil-ariane").textContent = "Aucun fichier ouvert";
  }
};

// Fenêtre de validation au-dessus de la scène : l'agent attend ton Accepter / Refuser.
function demanderValidation(ev) {
  return new Promise((resoudre) => {
    const voile = document.createElement("div");
    voile.className = "voile-validation";
    let corps;
    const estPlan = ev.action === "plan";
    if (estPlan) {
      corps = `<p>Voici ce que l'agent propose de faire. <b>Tu peux corriger le texte</b> (enlever une étape, préciser un fichier…) avant de lancer.</p>
        <textarea class="plan-edition" spellcheck="false">${echapper(ev.plan)}</textarea>
        <p class="doux">Chaque modification de fichier et chaque commande te sera encore montrée une par une.</p>`;
    } else if (ev.action === "outil") {
      corps = `<p>Pixel veut utiliser <b>${echapper(ev.outil)}</b> avec :</p><pre class="commande">${echapper(ev.arguments || "{}")}</pre>
        <p class="doux">Tu as demandé à être consulté pour cet outil (Paramètres › Agent).</p>`;
    } else if (ev.action === "mcp") {
      corps = `<p>Nova veut utiliser le connecteur <b>${echapper(ev.serveur)}</b> → outil <b>${echapper(ev.outil)}</b> avec :</p>
        <pre class="commande">${echapper(ev.arguments || "{}")}</pre>
        <p class="doux">Un connecteur peut agir en dehors d'Oroom (service en ligne, logiciel…). Tu peux couper cette question dans Paramètres › Connecteurs.</p>`;
    } else if (ev.action === "commande") {
      corps = `<p>Bolt veut lancer cette commande dans <b>${echapper(ev.dossier)}</b> :</p><pre class="commande">${echapper(ev.commande)}</pre>
        <p class="doux">Elle s'exécute sur ton PC avec tes droits. Accepte seulement si tu comprends ce qu'elle fait.</p>`;
    } else {
      const diff = difference((ev.ancien || "").replace(/\r/g, "").split("\n"), ev.nouveau.split("\n"));
      const garder = diff.map((d, k) => diff.slice(Math.max(0, k - 2), k + 3).some((x) => x[0] !== "="));
      let html = "", replie = 0;
      diff.forEach(([t, l], k) => {
        if (!garder[k]) { replie++; return; }
        if (replie) { html += `<div class="d-replie">··· ${replie} ligne(s) inchangée(s) ···</div>`; replie = 0; }
        html += `<div class="d-${t === "+" ? "ajout" : t === "-" ? "retrait" : "egal"}"><span>${t === "=" ? " " : t}</span>${echapper(l) || " "}</div>`;
      });
      if (replie) html += `<div class="d-replie">··· ${replie} ligne(s) inchangée(s) ···</div>`;
      const ajouts = diff.filter((d) => d[0] === "+").length, retraits = diff.filter((d) => d[0] === "-").length;
      corps = `<p>Plume veut ${ev.action === "creer" ? "<b>créer</b>" : "<b>modifier</b>"} <b>${echapper(ev.nom)}</b>
        <span class="plus">+${ajouts}</span> <span class="moins">−${retraits}</span> lignes</p>
        <p class="doux">${echapper(ev.chemin)} — une copie de secours est faite avant.</p><pre class="diff">${html}</pre>`;
    }
    voile.innerHTML = `<div class="carte-validation"><div class="titre-validation">${estPlan ? "📋 Le plan de l'agent" : "✋ L'agent te demande ton accord"}</div>${corps}
      <div class="actions"><button class="refuser">✕ ${estPlan ? "Annuler la tâche" : "Refuser"}</button><button class="accepter">✓ ${estPlan ? "Lancer ce plan" : "Accepter"}</button></div></div>`;
    $("#centre").appendChild(voile);
    const repondre = async (accepte) => {
      const texte = estPlan ? voile.querySelector(".plan-edition").value : undefined;
      if (estPlan) ev.plan = texte;          // c'est le plan corrigé qui reste affiché dans les étapes
      voile.remove();
      await fetch("/api/valider", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: ev.id, accepte, texte }) });
      resoudre(accepte);
    };
    voile.querySelector(".accepter").onclick = () => repondre(true);
    voile.querySelector(".refuser").onclick = () => repondre(false);
    etat.validationEnCours = () => repondre(false);   // « Arrêter » refuse la demande en attente
  });
}

async function envoyerEquipe(texte, conv) {
  if (!Scene.active()) ouvrirSceneEquipe();
  document.querySelector(".exemples-equipe")?.remove();
  const moi = bulleMoi(texte, "👥 tâche confiée à l'agent");
  const b = bulleIA();
  placerQuestion(moi, b);
  b.etiquette.innerHTML = `<span class="ia">👥 L'équipe</span><span class="raison">· le Capitaine réfléchit…</span>`;
  const etapes = document.createElement("details");
  etapes.className = "pensee";
  etapes.hidden = true;
  etapes.innerHTML = "<summary>Étapes de l'agent</summary><div></div>";
  b.reponse.before(etapes);
  const ajouterEtape = (html) => { etapes.hidden = false; etapes.querySelector("div").insertAdjacentHTML("beforeend", html); };
  etat.enCours = new AbortController();
  majBoutonEnvoyer();
  let brouillon = "", noms = {}, modifs = 0, plan = null, carnet = "";
  const faits = [];   // ce que l'agent a regardé ou fait : gardé dans la conversation pour qu'il ne perde pas le fil
  // Le plan et les étapes des tâches précédentes repartent avec l'historique (champ « contexte », non affiché).
  const historique = conv.messages.slice(0, -1).map(({ role, content, contexte }) =>
    ({ role, content: contexte ? `${content || ""}\n\n${contexte}`.trim() : content }));
  try {
    const r = await fetch("/api/equipe", { method: "POST", headers: { "Content-Type": "application/json" },
                                           body: JSON.stringify({ tache: texte, historique }), signal: etat.enCours.signal });
    const lecteur = r.body.getReader(), dec = new TextDecoder();
    let reste = "";
    while (true) {
      const { value, done } = await lecteur.read();
      if (done) break;
      reste += dec.decode(value, { stream: true });
      const lignes = reste.split("\n");
      reste = lignes.pop();
      for (const l of lignes) {
        if (!l.trim()) continue;
        const ev = JSON.parse(l);
        if (ev.type === "equipe") { Scene.agents(ev.agents); ev.agents.forEach((a) => (noms[a.id] = a.nom)); Scene.journal(`🧠 IA de l'agent : ${ev.modele}`); etat.mission = ev.mission || null; }
        else if (ev.type === "carnet") { carnet = ev.texte; }
        else if (ev.type === "precision_lue") {
          ev.textes.forEach((t) => ajouterEtape(`<p>➕ <b>Ta précision est prise en compte</b> : ${echapper(t)}</p>`));
          Scene.journal("➕ lit ta précision", "capitaine");
          document.querySelectorAll("#fil .msg.moi.precision.attendue").forEach((x) => { x.classList.remove("attendue"); x.querySelector(".joint-info").textContent = "➕ précision lue par l'agent"; });
        } else if (ev.type === "precisions_non_lues") {
          etat.file.unshift(...ev.textes.map((texte) => ({ texte, conv })));   // arrivées trop tard : envoyées juste après
          document.querySelectorAll("#fil .msg.moi.precision.attendue").forEach((x) => x.remove());
          afficherFile();
        }
        else if (ev.type === "etat") {
          Scene.etat(ev);
          b.etiquette.innerHTML = `<span class="ia">👥 L'équipe</span><span class="raison">· ${echapper(noms[ev.agent] || "")} ${echapper(ev.action)}</span>`;
        } else if (ev.type === "brouillon") {
          brouillon += ev.texte;
          b.reponse.innerHTML = rendu(brouillon);
        } else if (ev.type === "narration") {
          if (ev.texte.trim()) { ajouterEtape(`<p>💬 ${echapper(ev.texte.trim())}</p>`); Scene.journal("💬 " + ev.texte.trim().slice(0, 140), "capitaine"); }
          brouillon = "";
          b.reponse.innerHTML = "";
        } else if (ev.type === "outil") {
          ajouterEtape(`<p><b>${echapper(noms[ev.agent] || ev.agent)}</b> · ${echapper(ev.outil.replace(/_/g, " "))} <i>${echapper(ev.detail)}</i><br><span class="doux">→ ${echapper(ev.resultat.slice(0, 160))}</span></p>`);
          if (faits.length < 15) faits.push(`- ${ev.outil.replace(/_/g, " ")} ${String(ev.detail || "").slice(0, 120)}`);
        } else if (ev.type === "validation" && ev.action === "plan") {
          brouillon = "";                       // le plan s'est écrit dans la réponse : il passe dans la fenêtre
          b.reponse.innerHTML = "";
          b.etiquette.innerHTML = `<span class="ia">👥 L'équipe</span><span class="raison">· attend que tu valides le plan</span>`;
          Scene.journal("📋 propose un plan, attend ta validation", "capitaine");
          const ok = await demanderValidation(ev);
          plan = { texte: ev.plan, lance: ok };
          ajouterEtape(`<p>📋 <b>Plan ${ok ? "lancé" : "annulé"}</b></p><pre class="plan-retenu">${echapper(ev.plan)}</pre>`);
        } else if (ev.type === "validation") {
          const quoi = ev.action === "commande" ? ev.commande : ev.action === "mcp" ? `${ev.serveur} · ${ev.outil}` : ev.action === "outil" ? ev.outil : ev.nom;
          Scene.journal(`✋ demande ton accord : ${quoi}`, { commande: "analyste", mcp: "eclaireur", outil: "archiviste" }[ev.action] || "redactrice");
          const ok = await demanderValidation(ev);
          if (ok && !["commande", "mcp", "outil"].includes(ev.action)) modifs++;
          ajouterEtape(`<p>${ok ? "✓ Accepté" : "✕ Refusé"} : ${echapper(quoi)}</p>`);
        } else if (ev.type === "sources") {
          const s = document.createElement("div");
          s.className = "sources";
          s.innerHTML = "🌐 Sources : " + ev.sources.map((x, i) =>
            `<a href="${echapper(x.url)}" target="_blank" rel="noopener" title="${echapper(x.url)}">[${i + 1}] ${echapper(x.titre.slice(0, 50))}</a>`).join(" ");
          b.stats.before(s);
        } else if (ev.type === "fin") {
          b.stats.textContent = `Terminé en ${ev.duree} s` + (modifs ? ` · ${modifs} fichier(s) modifié(s), anciennes versions gardées (🕘)` : "")
            + (ev.jetons ? ` · ${nb(ev.jetons.entree + ev.jetons.sortie)} jetons` : "");
          compterJetons(conv, ev.jetons, "👥 Agent");
        } else if (ev.type === "erreur") {
          b.reponse.innerHTML += `<p class="erreur">${echapper(ev.texte)}</p>`;
        }
      }
    }
  } catch (e) {
    if (e.name !== "AbortError") b.reponse.innerHTML += `<p class="erreur">Erreur : ${echapper(String(e))}</p>`;
    else b.stats.textContent = "Travail arrêté.";
  }
  document.querySelector(".voile-validation")?.remove();
  etat.validationEnCours = null;
  if (Scene.active()) Scene.terminer();
  if (brouillon.trim()) boutonEnregistrer(b, brouillon);
  const contexte = [
    plan ? `[Plan que j'ai proposé (${plan.lance ? "validé et lancé" : "pas encore lancé"}) :\n${plan.texte}]` : "",
    carnet ? `[Mon carnet de chantier :\n${carnet.slice(-3000)}]` : faits.length ? `[Ce que j'ai regardé ou fait :\n${faits.join("\n")}]` : "",
  ].filter(Boolean).join("\n");
  conv.messages.push({ role: "assistant", content: brouillon, contexte, ia_nom: "👥 L'équipe", raison: "agent", auto: false });
  sauver();
  etat.enCours = null;
  etat.mission = null;
  majBoutonEnvoyer();
  lancerSuivant();
}

// ================================================================== file d'attente
// Pendant qu'une réponse s'écrit, Entrée met le message en file : il part tout seul à la suite.
// En mode équipe, il est donné à l'agent comme précision, lue dès son étape suivante.
function majBoutonEnvoyer() {
  const b = $("#envoyer"), ecrit = !!$("#texte").value.trim();
  b.classList.toggle("stop", !!etat.enCours && !ecrit);
  b.title = !etat.enCours ? "Envoyer (Entrée)" : ecrit ? (etat.mission ? "Ajouter cette précision pour l'agent (Entrée)"
    : "Envoyer à la suite (Entrée)") : "Arrêter (Échap)";
}
function afficherFile() {
  const zone = $("#file-attente");
  zone.hidden = !etat.file.length;
  zone.innerHTML = etat.file.map((m, i) => `<span class="en-file"><span class="doux">À la suite :</span> ${echapper(m.texte.slice(0, 90))}${m.texte.length > 90 ? "…" : ""}<button type="button" data-i="${i}" title="Retirer de la file">✕</button></span>`).join("");
  zone.querySelectorAll("button").forEach((b) => (b.onclick = () => { etat.file.splice(+b.dataset.i, 1); afficherFile(); }));
}
async function mettreEnFile(texte) {
  $("#texte").value = "";
  ajusterSaisie();
  majBoutonEnvoyer();
  const conv = etat.active;
  if (etat.mission) {   // mode équipe en cours : l'agent la lit à sa prochaine étape
    const moi = bulleMoi(texte, "➕ précision, lue à la prochaine étape de l'agent");
    moi.classList.add("precision", "attendue");
    $("#fil").scrollTo({ top: $("#fil").scrollHeight, behavior: "smooth" });
    try {
      const r = await posterJson("/api/precision", { mission: etat.mission, texte });
      if (!r.erreur) {
        conv.messages.push({ role: "user", content: texte, fichier: "➕ précision pendant la tâche" });
        sauver();
        return;
      }
    } catch { /* mission terminée entre-temps */ }
    moi.remove();
  }
  etat.file.push({ texte, conv });
  afficherFile();
}
function lancerSuivant() {
  if (!etat.file.length) return;
  if (etat.arrete) {    // après « Arrêter » : rien ne part tout seul, la file revient dans la saisie
    etat.arrete = false;
    const t = $("#texte");
    t.value = [...etat.file.map((m) => m.texte), t.value].filter((x) => x.trim()).join("\n\n");
    etat.file = [];
    afficherFile(); ajusterSaisie(); majBoutonEnvoyer();
    return;
  }
  const suivant = etat.file.shift();
  afficherFile();
  if (suivant.conv !== etat.active) { etat.file = []; afficherFile(); return; }   // autre conversation ouverte : on n'envoie rien
  setTimeout(() => envoyer(suivant.texte), 300);
}

// ================================================================== envoi
async function envoyer(depuisFile) {
  const saisie = depuisFile === undefined;
  const texte = (saisie ? $("#texte").value : depuisFile).trim();
  if (!texte) return;
  if (etat.enCours) return mettreEnFile(texte);
  etat.arrete = false;
  arreterMicro();
  const viderSaisie = () => { if (saisie) { $("#texte").value = ""; ajusterSaisie(); } };
  if (etat.equipe) {
    viderSaisie();
    if (accueil.parentNode) accueil.remove();
    const conv = etat.active;
    if (!conv.messages.length) { conv.titre = "👥 " + texte.slice(0, 44); etat.conversations.unshift(conv); }
    conv.messages.push({ role: "user", content: texte, fichier: "👥 tâche confiée à l'agent" });
    sauver();
    afficherConversations();
    return envoyerEquipe(texte, conv);
  }
  viderSaisie();
  if (accueil.parentNode) accueil.remove();
  const conv = etat.active;
  if (!conv.messages.length) {
    conv.titre = texte.slice(0, 48);
    etat.conversations.unshift(conv);
  }
  const joint = etat.joint, modif = !!joint?.modifier;
  const photos = etat.photos;
  etat.photos = [];
  afficherVignettes();
  const libelle = [joint ? (modif ? "✏️ à modifier : " : "") + joint.nom : "",
                   photos.length ? `📷 ${photos.length} photo${photos.length > 1 ? "s" : ""}` : ""].filter(Boolean).join(" · ") || null;
  conv.messages.push({ role: "user", content: texte, fichier: libelle });
  sauver();
  afficherConversations();
  arreterMicro();
  const moi = bulleMoi(texte, libelle, photos);

  const b = bulleIA();
  placerQuestion(moi, b);
  const corps = {
    messages: conv.messages.map(({ role, content }) => ({ role, content })),
    fichier: joint ? { racine: joint.racine, chemin: joint.chemin } : null,
    modifier: modif,
    images: photos,
  };
  etat.enCours = new AbortController();
  majBoutonEnvoyer();

  let reponse = "", pensee = "", info = {}, debut = Date.now(), minuteur;
  try {
    const r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" },
                                          body: JSON.stringify(corps), signal: etat.enCours.signal });
    const lecteur = r.body.getReader();
    const dec = new TextDecoder();
    let reste = "";
    while (true) {
      const { value, done } = await lecteur.read();
      if (done) break;
      reste += dec.decode(value, { stream: true });
      const lignes = reste.split("\n");
      reste = lignes.pop();
      for (const l of lignes) {
        if (!l.trim()) continue;
        const ev = JSON.parse(l);
        if (ev.type === "choix") {
          info = ev;
          b.etiquette.innerHTML = etiquette(ev.nom, ev.raison, ev.auto);
        } else if (ev.type === "recherche") {
          b.attente.hidden = false;
          b.attente.textContent = `🌐 Recherche sur Internet : « ${ev.requete} »…`;
        } else if (ev.type === "sources") {
          b.attente.textContent = `🌐 ${ev.sources.length} page${ev.sources.length > 1 ? "s" : ""} lue${ev.sources.length > 1 ? "s" : ""} sur Internet`;
          const s = document.createElement("div");
          s.className = "sources";
          s.innerHTML = "🌐 Sources : " + ev.sources.map((x, i) =>
            `<a href="${echapper(x.url)}" target="_blank" rel="noopener" title="${echapper(x.url)}">[${i + 1}] ${echapper(x.titre.slice(0, 60))}</a>`).join(" ");
          b.stats.before(s);
          info.sources = ev.sources;
        } else if (ev.type === "recherche_vide") {
          b.attente.textContent = "🌐 Recherche Internet sans résultat utile : réponse avec les connaissances de l'IA";
        } else if (ev.type === "fichier") {
          if (ev.coupe) b.stats.textContent = "Fichier long : seul le début a été lu par l'IA.";
        } else if (ev.type === "chargement") {
          b.attente.hidden = false;
          const maj = () => (b.attente.textContent = `Chargement de ${info.nom} sur la carte… ${Math.round((Date.now() - debut) / 1000)} s (20 à 80 s la première fois)`);
          maj(); minuteur = setInterval(maj, 1000);
        } else if (ev.type === "pensee") {
          clearInterval(minuteur);
          if (!reponse) { b.attente.hidden = false; b.attente.textContent = `${info.nom} réfléchit avant de répondre… (clique sur « Réflexion de l'IA » pour suivre)`; }
          pensee += ev.texte;
          b.pensee.hidden = false;
          b.pensee.querySelector("div").textContent = pensee;
        } else if (ev.type === "texte") {
          b.attente.hidden = true; clearInterval(minuteur);
          reponse += ev.texte;
          b.reponse.innerHTML = modif
            ? `<p class="doux">✏️ Rédaction de la proposition… ${reponse.split("\n").length} lignes</p>`
            : rendu(reponse);
        } else if (ev.type === "fin") {
          b.stats.textContent = (b.stats.textContent ? b.stats.textContent + " · " : "") +
            `${ev.vitesse} jetons/s · ${Math.round((Date.now() - debut) / 1000)} s au total` +
            (ev.jetons ? ` · ${nb(ev.jetons.entree + ev.jetons.sortie)} jetons` : "");
          compterJetons(conv, ev.jetons, info.nom);
        } else if (ev.type === "notes") {
          const n = document.createElement("div");
          n.className = "sources";
          n.textContent = "📒 Notes utilisées : " + ev.fichiers.join(" · ");
          n.title = "Passages trouvés par Oroom dans les dossiers rattachés à ta mémoire (Paramètres › Général)";
          b.stats.after(n);
        } else if (ev.type === "memoire") {
          const n = document.createElement("div");
          n.className = "memorise";
          n.textContent = "🧠 Retenu : " + ev.faits.join(" · ");
          n.title = "Ajouté automatiquement à ta mémoire (icône cerveau à gauche pour la voir ou la corriger)";
          b.stats.after(n);
          if (etat.fichier && /MEMOIRE\.md$/i.test(etat.fichier.nom)) ouvrirFichier(etat.fichier.racine, etat.fichier.chemin, etat.fichier.nom);
        } else if (ev.type === "erreur") {
          b.reponse.innerHTML += `<p class="erreur">Erreur : ${echapper(ev.texte)}</p>`;
        }
      }
    }
  } catch (e) {
    if (e.name !== "AbortError") b.reponse.innerHTML += `<p class="erreur">Erreur : ${echapper(String(e))}</p>`;
    else b.stats.textContent = "Réponse arrêtée.";
  }
  clearInterval(minuteur);
  b.attente.hidden = true;
  let aGarder = reponse;
  if (modif && reponse.trim()) {
    // La proposition s'affiche au centre ; rien n'est écrit avant « Accepter ».
    await ouvrirFichier(joint.racine, joint.chemin, joint.nom);
    etat.proposition = { ...joint, ancien: etat.fichier.contenu || "", nouveau: nettoyerProposition(reponse), ia: info.nom, bulle: b };
    afficherProposition();
    b.reponse.innerHTML = `<p>✏️ Proposition prête pour <b>${echapper(joint.nom)}</b> : regarde au centre, puis <b>Accepter</b> ou <b>Refuser</b>.</p>`;
    aGarder = `(J'ai proposé une nouvelle version de ${joint.nom}.)`;
  } else if (reponse.trim()) {
    boutonEnregistrer(b, reponse);
  }
  conv.messages.push({ role: "assistant", content: aGarder, proposition: modif, ia: info.modele, ia_nom: info.nom, raison: info.raison, auto: info.auto });
  sauver();
  etat.enCours = null;
  majBoutonEnvoyer();
  actualiserEtat();
  lancerSuivant();
}
// ================================================================== photos (coller / glisser)
const MAX_PHOTOS = 6;
function ajouterPhotos(fichiers) {
  for (const f of fichiers) {
    if (!f.type.startsWith("image/") || etat.photos.length >= MAX_PHOTOS) continue;
    const lecteur = new FileReader();
    lecteur.onload = () => { etat.photos.push(lecteur.result); afficherVignettes(); };
    lecteur.readAsDataURL(f);
  }
}
function afficherVignettes() {
  const zone = $("#vignettes");
  zone.hidden = !etat.photos.length;
  zone.innerHTML = etat.photos.map((p, i) => `<span class="vignette"><img src="${p}" alt="photo"><button data-i="${i}" title="Retirer">✕</button></span>`).join("")
    + (etat.photos.length ? `<span class="doux">L'IA regardera ${etat.photos.length > 1 ? "ces photos" : "cette photo"} avec ta question</span>` : "");
  zone.querySelectorAll("button").forEach((b) => (b.onclick = () => { etat.photos.splice(+b.dataset.i, 1); afficherVignettes(); }));
}
document.addEventListener("paste", (e) => {
  const fichiers = [...(e.clipboardData?.files || [])].filter((f) => f.type.startsWith("image/"));
  if (fichiers.length) { e.preventDefault(); ajouterPhotos(fichiers); $("#texte").focus(); }
});
const droite = $("#droite");
["dragenter", "dragover"].forEach((t) => droite.addEventListener(t, (e) => {
  if ([...e.dataTransfer.items].some((i) => i.type.startsWith("image/"))) { e.preventDefault(); droite.classList.add("depot"); }
}));
["dragleave", "drop"].forEach((t) => droite.addEventListener(t, (e) => {
  if (t === "dragleave" && droite.contains(e.relatedTarget)) return;
  droite.classList.remove("depot");
}));
droite.addEventListener("drop", (e) => { e.preventDefault(); ajouterPhotos(e.dataTransfer.files); $("#texte").focus(); });

// ================================================================== micro (dictée)
// Reconnaissance vocale intégrée à Edge (service Microsoft, en ligne). Le texte s'écrit dans la saisie ;
// rien n'est envoyé à l'IA avant que tu cliques « Envoyer ».
const Reconnaissance = window.SpeechRecognition || window.webkitSpeechRecognition;
let dictee = null;
// À l'envoi : on coupe net ET on débranche l'écoute, sinon le dernier morceau reconnu arrive
// une fraction de seconde après et réécrit le texte dans la saisie qu'on vient de vider.
function arreterMicro() {
  if (!dictee) return;
  dictee.onresult = null;
  dictee.abort();
  dictee = null;
  $("#micro").classList.remove("actif");
}
if (!Reconnaissance) $("#micro").hidden = true;
$("#micro").onclick = () => {
  if (dictee) { dictee.stop(); return; }
  const zone = $("#texte");
  const debut = zone.value ? zone.value.replace(/\s*$/, " ") : "";
  dictee = new Reconnaissance();
  dictee.lang = "fr-FR";
  dictee.continuous = true;
  dictee.interimResults = true;
  dictee.onresult = (e) => {
    let dit = "";
    for (let i = 0; i < e.results.length; i++) dit += e.results[i][0].transcript;
    zone.value = debut + dit.trimStart();
    ajusterSaisie();
  };
  dictee.onerror = (e) => {
    $("#micro").title = e.error === "not-allowed" ? "Micro refusé : autorise-le dans les réglages de Windows (Confidentialité › Microphone)"
      : e.error === "no-speech" ? "Je n'ai rien entendu, reclique pour réessayer" : "Dictée indisponible : " + e.error;
  };
  const celleCi = dictee;
  dictee.onend = () => { if (dictee === celleCi) { dictee = null; $("#micro").classList.remove("actif"); zone.focus(); } };
  dictee.start();
  $("#micro").classList.add("actif");
  $("#micro").title = "J'écoute… reclique pour arrêter";
};

function arreter() { if (!etat.enCours) return; etat.arrete = true; etat.validationEnCours?.(); etat.enCours.abort(); }
$("#saisie").onsubmit = (e) => { e.preventDefault(); if (etat.enCours && !$("#texte").value.trim()) arreter(); else envoyer(); };
document.addEventListener("keydown", (e) => {   // Échap : arrête la réponse (sauf si une fenêtre est ouverte par-dessus)
  if (e.key === "Escape" && etat.enCours && !document.querySelector(".voile-validation, .voile, dialog[open]")) arreter();
});
$("#texte").addEventListener("keydown", (e) => {
  if (e.key !== "Enter" || e.shiftKey) return;
  const avecCtrl = typeof prefs === "function" && prefs().entree === "ctrl";
  if (avecCtrl && !e.ctrlKey) return;          // réglage « Ctrl + Entrée » : Entrée seule va à la ligne
  e.preventDefault();
  envoyer();
});
function ajusterSaisie() { const t = $("#texte"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 220) + "px"; }
$("#texte").addEventListener("input", () => { ajusterSaisie(); majBoutonEnvoyer(); });

// ================================================================== colonnes redimensionnables
function restaurerLargeurs() {
  for (const cote of ["gauche", "droite"]) {
    const v = localStorage.getItem("atelier_largeur_" + cote);
    if (v) document.documentElement.style.setProperty(`--largeur-${cote}`, v + "px");
  }
}
document.querySelectorAll(".poignee").forEach((p) => p.addEventListener("mousedown", (e) => {
  e.preventDefault();
  const cote = p.dataset.cote;
  p.classList.add("active");
  const bouger = (ev) => {
    const largeur = cote === "gauche" ? ev.clientX - 48 : window.innerWidth - ev.clientX;
    const borne = Math.max(cote === "gauche" ? 180 : 300, Math.min(largeur, window.innerWidth * 0.5));
    document.documentElement.style.setProperty(`--largeur-${cote}`, borne + "px");
    localStorage.setItem("atelier_largeur_" + cote, Math.round(borne));
  };
  const lacher = () => { p.classList.remove("active"); removeEventListener("mousemove", bouger); removeEventListener("mouseup", lacher); };
  addEventListener("mousemove", bouger);
  addEventListener("mouseup", lacher);
}));

demarrer();
verifierMiseAJour();
setInterval(verifierMiseAJour, 15 * 60 * 1000);   // tous les quarts d'heure tant qu'Oroom est ouvert

// ================================================================== mise à jour disponible
// Bannière discrète en haut : nouveautés, « Mettre à jour » (installateur officiel, réglages gardés) ou « Plus tard ».
async function verifierMiseAJour() {
  let m;
  try { m = await (await fetch("/api/mise_a_jour")).json(); } catch { return; }
  if (!m?.disponible || localStorage.getItem("oroom_maj_plus_tard") === m.version || document.querySelector("#banniere-maj")) return;
  const b = document.createElement("div");
  b.id = "banniere-maj";
  b.innerHTML = `<span>✨ <b>Oroom AI ${echapper(m.version)}</b> est disponible <span class="doux">(tu as la ${echapper(m.actuelle)})</span></span>
    <button class="bouton-secondaire" data-a="notes">Quoi de neuf ?</button>
    <button class="bouton-principal" data-a="installer">${m.installable ? "Mettre à jour" : "Voir sur GitHub"}</button>
    <button class="bouton-secondaire" data-a="plus-tard">Plus tard</button>
    <div class="notes-maj" hidden>${rendu(m.notes || "Pas de détail pour cette version.")}
      <p class="doux petit">Tes conversations, réglages, mémoire, brouillons et connexions sont gardés.</p></div>`;
  document.body.prepend(b);
  b.querySelector('[data-a="notes"]').onclick = () => (b.querySelector(".notes-maj").hidden ^= true);
  b.querySelector('[data-a="plus-tard"]').onclick = () => { localStorage.setItem("oroom_maj_plus_tard", m.version); b.remove(); };
  b.querySelector('[data-a="installer"]').onclick = async (e) => {
    if (!m.installable) { window.open(m.page, "_blank"); return; }
    if (!confirm(`Installer Oroom AI ${m.version} ?\n\nOroom va se fermer quelques secondes puis se rouvrir tout seul. `
                 + "Tes conversations, réglages, mémoire, brouillons et connexions sont gardés.")) return;
    e.target.disabled = true; e.target.textContent = `Téléchargement (${m.taille_mo} Mo)…`;
    try {
      const r = await fetch("/api/mise_a_jour", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      const j = await r.json();
      if (!r.ok) throw new Error(j.erreur || "échec");
      e.target.textContent = "Installation… Oroom va se rouvrir";
    } catch (err) { e.target.disabled = false; e.target.textContent = "Mettre à jour"; toast("Mise à jour impossible : " + err.message); }
  };
}
