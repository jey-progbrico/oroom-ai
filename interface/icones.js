// Oroom — pictos monochromes (trait fin, un seul style) à la place des emojis de l'interface.
// Un observateur remplace tout seul chaque emoji connu par son picto, partout dans l'interface,
// SAUF dans la scène pixel art des personnages et dans les réponses écrites par l'IA.

const TRACES = {
  cadenas: '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  crayon: '<path d="M4 20l4.5-1 10-10a2.1 2.1 0 0 0-3-3l-10 10L4 20z"/><path d="M14 7l3 3"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trombone: '<path d="M20 11.5l-7.8 7.8a5 5 0 0 1-7.1-7.1l8.2-8.2a3.3 3.3 0 0 1 4.7 4.7l-8.2 8.2a1.7 1.7 0 0 1-2.4-2.4l7.4-7.4"/>',
  horloge: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  equipe: '<circle cx="9" cy="8.5" r="3"/><path d="M3.5 19a5.5 5.5 0 0 1 11 0"/><circle cx="17" cy="9.5" r="2.4"/><path d="M15.5 14.3A4.5 4.5 0 0 1 21 18.5"/>',
  croix: '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
  alerte: '<path d="M12 4l9 15.5H3L12 4z"/><path d="M12 10v4M12 17h.01"/>',
  coche: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  globe: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.5 2.7 3.5 5.6 3.5 8.5s-1 5.8-3.5 8.5c-2.5-2.7-3.5-5.6-3.5-8.5s1-5.8 3.5-8.5z"/>',
  plan: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1M8.5 10h7M8.5 13.5h7M8.5 17h4"/>',
  main: '<path d="M8 13V6.5a1.5 1.5 0 0 1 3 0V12M11 11V4.5a1.5 1.5 0 0 1 3 0V11M14 11V5.5a1.5 1.5 0 0 1 3 0V13M17 9.5a1.5 1.5 0 0 1 3 0V14a7 7 0 0 1-7 7h-1a6.5 6.5 0 0 1-5.3-2.8L4 14.6a1.6 1.6 0 0 1 2.6-1.8L8 15"/>',
  cerveau: '<path d="M9.5 4.5A2.5 2.5 0 0 0 7 7a2.7 2.7 0 0 0-2 4.5A3 3 0 0 0 7 17a2.5 2.5 0 0 0 5 .5V6a1.8 1.8 0 0 0-2.5-1.5zM14.5 4.5A2.5 2.5 0 0 1 17 7a2.7 2.7 0 0 1 2 4.5 3 3 0 0 1-2 5.5 2.5 2.5 0 0 1-5 .5"/>',
  bulle: '<path d="M5 5.5h14a1.5 1.5 0 0 1 1.5 1.5v8.5A1.5 1.5 0 0 1 19 17h-8l-4.5 3.5V17H5a1.5 1.5 0 0 1-1.5-1.5V7A1.5 1.5 0 0 1 5 5.5z"/>',
  dossier: '<path d="M3.5 7A1.5 1.5 0 0 1 5 5.5h4l2 2h8A1.5 1.5 0 0 1 20.5 9v8.5A1.5 1.5 0 0 1 19 19H5a1.5 1.5 0 0 1-1.5-1.5z"/>',
  image: '<rect x="3.5" y="5" width="17" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M20.5 16l-5-5L6 19"/>',
  note: '<path d="M6 3.5h8l4 4V20a.5.5 0 0 1-.5.5h-11A.5.5 0 0 1 6 20z"/><path d="M14 3.5V8h4M9 12h6M9 15.5h6"/>',
  fichier: '<path d="M6 3.5h8l4 4V20a.5.5 0 0 1-.5.5h-11A.5.5 0 0 1 6 20z"/><path d="M14 3.5V8h4"/>',
  enregistrer: '<path d="M5 4h11l3 3v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1z"/><path d="M8 4v5h7V4M8 20v-6h8v6"/>',
  pause: '<path d="M9 6v12M15 6v12"/>',
  corbeille: '<path d="M4.5 7h15M10 4h4M6.5 7l1 12.5a1 1 0 0 0 1 .9h7a1 1 0 0 0 1-.9l1-12.5M10 11v6M14 11v6"/>',
  photo: '<path d="M4 8.5A1.5 1.5 0 0 1 5.5 7h2l1.5-2h6l1.5 2h2A1.5 1.5 0 0 1 20 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5z"/><circle cx="12" cy="12.5" r="3.3"/>',
  reglages: '<circle cx="12" cy="12" r="3"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M5.5 18.5l1.7-1.7M16.8 7.2l1.7-1.7"/>',
  outils: '<path d="M14.5 6.5a4 4 0 0 0 5 5L12 19a2.1 2.1 0 0 1-3-3l7.5-7.5"/><path d="M14.5 6.5L17 4l3 3-2.5 2.5"/>',
  etoile: '<path d="M12 4l2.4 5 5.4.7-4 3.8 1 5.4L12 16.3 7.2 18.9l1-5.4-4-3.8 5.4-.7z"/>',
  oeil: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
  ampoule: '<path d="M9 17.5h6M10 21h4M8.5 14.5a6 6 0 1 1 7 0c-.8.6-1 1.4-1 2.5v.5h-5V17c0-1.1-.2-1.9-1-2.5z"/>',
  palette: '<path d="M12 3.5a8.5 8.5 0 0 0 0 17c1.2 0 1.8-.8 1.8-1.7 0-1.2-1-1.6-1-2.6 0-.9.7-1.7 1.7-1.7H17a3.5 3.5 0 0 0 3.5-3.5c0-4.2-3.8-7.5-8.5-7.5z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7.5" r="1"/><circle cx="14.5" cy="7.5" r="1"/>',
  graphique: '<path d="M4 20h16M7 16v-4M11.5 16V8M16 16v-6.5"/>',
  puce: '<rect x="6.5" y="6.5" width="11" height="11" rx="2"/><path d="M9.5 3.5v3M14.5 3.5v3M9.5 17.5v3M14.5 17.5v3M3.5 9.5h3M3.5 14.5h3M17.5 9.5h3M17.5 14.5h3"/>',
  manette: '<path d="M7 8h10a4 4 0 0 1 3.9 4.8l-.8 3.6a2.3 2.3 0 0 1-4 1L14.5 16h-5l-1.6 1.4a2.3 2.3 0 0 1-4-1l-.8-3.6A4 4 0 0 1 7 8z"/><path d="M8 10.5v3M6.5 12h3M15.5 11h.01M17.5 13h.01"/>',
  prise: '<path d="M9 3.5v4M15 3.5v4M6.5 7.5h11V11a5.5 5.5 0 0 1-11 0zM12 16.5V20.5"/>',
  son: '<path d="M4.5 9.5h3l4.5-4v13l-4.5-4h-3z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>',
  clavier: '<rect x="3" y="6.5" width="18" height="11" rx="2"/><path d="M7 10h.01M10.5 10h.01M14 10h.01M17.5 10h.01M8 14h8"/>',
  info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8h.01"/>',
  ejecter: '<path d="M12 5l7 8H5zM5 18h14"/>',
  envoi: '<path d="M4 12l16-7-6.5 16-2.5-6.5z"/>',
  appareil: '<rect x="4" y="4" width="16" height="16" rx="4"/><path d="M9 10h.01M15 10h.01M9 15h6"/>',
}

const EMOJIS = {
  "🔒": "cadenas", "✏": "crayon", "＋": "plus", "📎": "trombone", "🕘": "horloge", "👥": "equipe", "✕": "croix",
  "⚠": "alerte", "✓": "coche", "🌐": "globe", "📋": "plan", "✋": "main", "🧠": "cerveau", "💬": "bulle", "📁": "dossier",
  "🖼": "image", "📝": "note", "📄": "fichier", "💾": "enregistrer", "⏸": "pause", "🗑": "corbeille", "📷": "photo",
  "⚙": "reglages", "🛠": "outils", "★": "etoile", "👁": "oeil", "💭": "ampoule", "🎨": "palette", "📊": "graphique",
  "🤖": "puce", "🎮": "manette", "🔌": "prise", "🔊": "son", "⌨": "clavier", "ℹ": "info", "⏏": "ejecter", "📥": "envoi",
}
// pastilles de compatibilité : un rond plein, de couleur sobre
const PASTILLES = { "🟢": "ok", "🟠": "moyen", "🔴": "non" };

function ico(nom) {
  return `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${TRACES[nom] || ""}</svg>`;
}

(() => {
  const motif = new RegExp(`(${[...Object.keys(EMOJIS), ...Object.keys(PASTILLES)].join("|")})\\uFE0F?`, "g");
  const EXCLU = ".scene-equipe, .reponse, .pensee, .bulle, textarea, input, option, select, script, style, .xterm";

  function remplacer(noeud) {
    const parent = noeud.parentElement;
    if (!parent || parent.closest(EXCLU) || !motif.test(noeud.nodeValue)) { motif.lastIndex = 0; return; }
    motif.lastIndex = 0;
    const morceau = document.createElement("span");
    morceau.className = "avec-ico";
    morceau.innerHTML = noeud.nodeValue.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]))
      .replace(motif, (_, e) => PASTILLES[e] ? `<span class="pastille-compat ${PASTILLES[e]}"></span>` : ico(EMOJIS[e]));
    parent.replaceChild(morceau, noeud);
    // un seul niveau : le span hérite simplement du style du texte
    while (morceau.firstChild) parent.insertBefore(morceau.firstChild, morceau);
    morceau.remove();
  }

  function parcourir(racine) {
    if (racine.nodeType === 3) return remplacer(racine);
    if (racine.nodeType !== 1 || racine.closest?.(EXCLU)) return;
    const marcheur = document.createTreeWalker(racine, NodeFilter.SHOW_TEXT);
    const textes = [];
    while (marcheur.nextNode()) textes.push(marcheur.currentNode);
    textes.forEach(remplacer);
    // les infobulles (title) restent du texte : on y retire juste les emojis
    racine.querySelectorAll?.("[title]").forEach((el) => { const t = el.getAttribute("title"); if (motif.test(t)) el.setAttribute("title", t.replace(motif, "").trim()); motif.lastIndex = 0; });
  }

  // les listes déroulantes ne peuvent pas contenir de dessin : on enlève l'emoji, simplement
  function nettoyerOptions(racine) {
    racine.querySelectorAll?.("option").forEach((o) => { if (motif.test(o.textContent)) o.textContent = o.textContent.replace(motif, "").trim(); motif.lastIndex = 0; });
  }

  const observateur = new MutationObserver((changements) => {
    for (const c of changements) {
      if (c.type === "characterData") remplacer(c.target);
      else c.addedNodes.forEach((n) => { parcourir(n); if (n.nodeType === 1) nettoyerOptions(n); });
    }
  });
  parcourir(document.body);
  nettoyerOptions(document.body);
  observateur.observe(document.body, { childList: true, subtree: true, characterData: true });
})();
