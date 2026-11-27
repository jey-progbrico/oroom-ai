// Oroom — terminal intégré sous la colonne du milieu (xterm.js + PowerShell côté serveur).
// Ouverture : Outils › Ouvrir un terminal ici (Ctrl+Alt+T). Le dossier est celui du fichier ouvert, sinon Brouillons.

const Console = (() => {
  let term = null, ajusteur = null, ident = null, lecteur = null, observateur = null;
  const panneau = () => document.querySelector("#panneau-terminal");

  async function ouvrir(ou) {
    if (typeof Terminal === "undefined") return toast("Terminal intégré indisponible : composant xterm absent.");
    afficher(true);
    if (ident) { term.focus(); return; }
    term = new Terminal({
      fontFamily: "Cascadia Mono, Consolas, monospace", fontSize: 13, cursorBlink: true, scrollback: 4000,
      theme: { background: "#181818", foreground: "#d4d4d4", cursor: "#d4d4d4", selectionBackground: "#3a3d41" },
    });
    ajusteur = new FitAddon.FitAddon();
    term.loadAddon(ajusteur);
    const ecran = document.querySelector("#ecran-terminal");
    ecran.innerHTML = "";
    term.open(ecran);
    ajusteur.fit();
    let r;
    try {
      r = await posterJson("/api/console/ouvrir", { ...(ou || emplacementCourant()), colonnes: term.cols, lignes: term.rows });
    } catch (e) {
      term.writeln("Impossible d'ouvrir le terminal : " + e.message);
      return;
    }
    ident = r.id;
    document.querySelector("#titre-terminal").textContent = "Terminal · " + r.dossier;
    term.onData((d) => fetch("/api/console/ecrire", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: ident, d }) }));
    term.onResize(({ cols, rows }) => ident && fetch("/api/console/taille", { method: "POST", headers: { "Content-Type": "application/json" },
                                                                             body: JSON.stringify({ id: ident, colonnes: cols, lignes: rows }) }));
    observateur = new ResizeObserver(() => { try { ajusteur.fit(); } catch { /* panneau caché */ } });
    observateur.observe(ecran);
    term.focus();
    lire(ident);
  }

  async function lire(id) {
    try {
      const r = await fetch("/api/console/flux?id=" + id);
      lecteur = r.body.getReader();
      const dec = new TextDecoder();
      let reste = "";
      while (true) {
        const { value, done } = await lecteur.read();
        if (done) break;
        reste += dec.decode(value, { stream: true });
        const lignes = reste.split("\n"); reste = lignes.pop();
        for (const l of lignes) {
          if (!l.trim()) continue;
          const ev = JSON.parse(l);
          if (ev.d) term.write(ev.d);
          if (ev.fin) { term.writeln("\r\n[terminal terminé — ＋ pour en ouvrir un autre]"); ident = null; return; }
        }
      }
    } catch { /* fermé */ }
  }

  async function fermer() {
    if (ident) await fetch("/api/console/fermer", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: ident }) }).catch(() => {});
    ident = null;
    lecteur?.cancel().catch(() => {});
    observateur?.disconnect();
    term?.dispose();
    term = null;
    afficher(false);
  }

  async function nouveau() { await fermer(); ouvrir(); }

  function afficher(oui) {
    panneau().hidden = !oui;
    document.querySelector("#poignee-terminal").hidden = !oui;
  }

  // hauteur réglable en tirant la barre du haut
  function brancherPoignee() {
    const p = document.querySelector("#poignee-terminal");
    const h = Number(localStorage.getItem("atelier_hauteur_terminal")) || 260;
    panneau().style.height = h + "px";
    p.onmousedown = (e) => {
      e.preventDefault();
      const depart = e.clientY, hauteur = panneau().offsetHeight;
      const bouger = (ev) => { panneau().style.height = Math.max(120, Math.min(window.innerHeight * 0.75, hauteur - (ev.clientY - depart))) + "px"; };
      const lacher = () => { localStorage.setItem("atelier_hauteur_terminal", panneau().offsetHeight); removeEventListener("mousemove", bouger); removeEventListener("mouseup", lacher); };
      addEventListener("mousemove", bouger); addEventListener("mouseup", lacher);
    };
  }

  document.querySelector("#terminal-fermer").onclick = fermer;
  document.querySelector("#terminal-nouveau").onclick = nouveau;
  document.querySelector("#terminal-externe").onclick = () => ouvrirTerminal();
  brancherPoignee();
  return { ouvrir, fermer, actif: () => !!ident };
})();
