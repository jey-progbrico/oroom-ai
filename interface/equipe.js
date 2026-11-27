// Oroom — scène animée du mode « équipe » (pixel art 16 bits, personnages originaux).
// Les personnages sont dessinés pixel par pixel ici même (aucune image externe).
// API : Scene.ouvrir(zone), Scene.agents(liste), Scene.etat(ev), Scene.journal(texte, agent), Scene.fermer()

const Scene = (() => {
  const T = 16;                 // taille d'une case en pixels
  const L = 24, H = 14;         // carte : 24 × 14 cases
  let canvas, ctx, couche, journalEl, agents = {}, debut = 0, anim = null, tic = 0;

  // ------------------------------------------------------------------ personnages (16×16, dessinés à la main)
  // k contour · s peau · S peau ombrée · h cheveux · H cheveux sombres · c habit · C habit sombre
  // p pantalon · b bottes · e yeux · w blanc · a accessoire · A accessoire sombre · g lunettes
  const FACE = [
    "................",
    ".....kkkkkk.....",
    "....khhhhhhk....",
    "...khhhhhhhhk...",
    "...khHhhhhHhk...",
    "...khsssssshk...",
    "...ksseswessk...",
    "...ksssssssk....",
    "....kssSSsk.....",
    "....kkcckkk.....",
    "...kscccccCsk...",
    "...kscccccCsk...",
    "....kCcccCCk....",
    "....kppkkppk....",
    "....kbbk.kbbk...",
    "....kkk...kkk...",
  ];
  const DOS = FACE.slice();
  DOS[5] = "...khhhhhhhhk...";
  DOS[6] = "...khHhhhhhHk...";
  DOS[7] = "...khhhhhhhk....";
  DOS[8] = "....kssssssk....";
  // pas de marche : jambes alternées
  const PAS = [
    ["....kppkkppk....", "....kbbk.kbbk...", "....kkk...kkk..."],
    ["....kppk.kppk...", "...kbbk...kbbk..", "...kkk.....kkk.."],
    ["....kppkkppk....", "....kbbkkbbk....", "....kkkkkkkk...."],
  ];
  // accessoires propres à chaque agent (x, y, couleur)
  const ACCESSOIRES = {
    capitaine: [ // casquette de capitaine
      ...[4, 5, 6, 7, 8, 9, 10, 11].map((x) => [x, 1, "a"]), ...[3, 4, 5, 6, 7, 8, 9, 10, 11, 12].map((x) => [x, 2, "a"]),
      ...[3, 4, 5, 6, 7, 8, 9, 10, 11, 12].map((x) => [x, 3, "A"]), [7, 1, "w"], [8, 1, "w"]],
    archiviste: [[4, 6, "g"], [5, 6, "g"], [6, 6, "g"], [8, 6, "g"], [9, 6, "g"], [10, 6, "g"], [7, 6, "g"]], // lunettes rondes
    eclaireur: [[7, 0, "a"], [8, 0, "a"], [7, -1 + 1, "a"], ...[3, 12].map((x) => [x, 4, "a"]), [12, 3, "A"], [13, 2, "a"]], // antenne-casque
    analyste: [[5, 0, "h"], [7, 0, "h"], [9, 0, "h"], [6, 0, "H"], [10, 1, "h"], [4, 1, "h"]], // cheveux en pétard
    redactrice: [[11, 1, "a"], [12, 0, "a"], [13, 0, "A"], [12, 1, "A"]], // plume dans les cheveux
  };
  const PALETTES = {
    capitaine: { s: "#f1c9a0", S: "#d9a77c", h: "#3a2a1e", H: "#261a12", c: "#5d6878", C: "#434c59", p: "#2b2d33", b: "#1b1c20", a: "#efe3c8", A: "#2a2c31" },
    archiviste: { s: "#e8b98c", S: "#c9966b", h: "#7a4a2a", H: "#5a341c", c: "#8fa58a", C: "#6d8268", p: "#4a3a2e", b: "#2a1d14", g: "#1b1b26" },
    eclaireur: { s: "#c88e66", S: "#a8704c", h: "#1e1e2a", H: "#111118", c: "#c66e4e", C: "#9e5139", p: "#34343e", b: "#1b1b22", a: "#7fd3e6", A: "#4e9fb3" },
    analyste: { s: "#f3cfae", S: "#dbae86", h: "#d9a648", H: "#b3862f", c: "#3a3d44", C: "#2a2c31", p: "#5d6878", b: "#22222a" },
    redactrice: { s: "#efc19a", S: "#d39f76", h: "#9e5139", H: "#7c3a26", c: "#efe3c8", C: "#cfc2a3", p: "#6d8268", b: "#2a2230", a: "#efe3c8", A: "#8fa58a" },
  };

  const sprites = {};
  function dessinerSprite(id, lignes, accessoires) {
    const cv = document.createElement("canvas");
    cv.width = cv.height = T;
    const g = cv.getContext("2d");
    const pal = { k: "#1b1b26", e: "#1b1b26", w: "#ffffff", ...PALETTES[id] };
    const grille = lignes.map((l) => l.split(""));
    for (const [x, y, code] of accessoires) if (y >= 0 && y < 16 && x >= 0 && x < 16) grille[y][x] = code;
    grille.forEach((ligne, y) => ligne.forEach((code, x) => {
      if (code === "." || !pal[code]) return;
      g.fillStyle = pal[code];
      g.fillRect(x, y, 1, 1);
    }));
    return cv;
  }
  function preparerSprites(id) {
    const acc = ACCESSOIRES[id] || [];
    const variantes = (base) => PAS.map((p) => dessinerSprite(id, [...base.slice(0, 13), ...p], acc));
    sprites[id] = { face: variantes(FACE), dos: variantes(DOS.map((l, y) => l)).map((cv, i) => cv) };
    // de dos : pas d'yeux ni de lunettes
    const accDos = acc.filter(([, y, code]) => code !== "g" && y < 5);
    sprites[id].dos = PAS.map((p) => dessinerSprite(id, [...DOS.slice(0, 13), ...p], accDos));
  }

  // ------------------------------------------------------------------ décor : open space moderne au crépuscule
  // Lumière qui vient des fenêtres (en haut) : ombres portées vers le bas-droite, reflets en haut-gauche.
  const C = {
    // murs et ciel
    mur: "#2a2c31", murClair: "#34373d", plinthe: "#1d1f23", cadre: "#16171a",
    ciel: ["#f3b37a", "#e8915f", "#c96b55", "#8f5466", "#53455f"], immeuble: "#3b3446", immeubleSombre: "#2c2735", lumiere: "#ffd796",
    // sol en chêne clair
    chene: "#c49a6c", cheneB: "#bb9163", cheneJoint: "#a37a50", cheneReflet: "#d1aa7d",
    // mobilier
    noyer: "#6a4630", noyerClair: "#86593d", noyerSombre: "#4b3022", blanc: "#ebe6dc", blancOmbre: "#c9c2b5", gris: "#4a4d55",
    noir: "#1b1c20", alu: "#c3c7cd", aluSombre: "#8d9299", ecran: "#20242b", ombre: "rgba(20,14,10,.28)",
    // accents de la maison : sauge, terracotta, moutarde, ardoise
    sauge: "#8fa58a", saugeSombre: "#6d8268", terracotta: "#c66e4e", terracottaSombre: "#9e5139", moutarde: "#d9a648",
    ardoise: "#5d6878", creme: "#efe3c8", feuille: "#4f8a55", feuilleClair: "#6fae6a", feuilleSombre: "#356b40",
    led: ["#7be0a8", "#f2c14e", "#7fd3e6"],
  };

  function px(x, y, w, h, c) { ctx.fillStyle = c; ctx.fillRect(x, y, w, h); }
  let fond = null;   // décor fixe dessiné une seule fois

  function decor() {
    if (!fond) {
      fond = document.createElement("canvas");
      fond.width = L * T; fond.height = H * T;
      const vrai = ctx;
      ctx = fond.getContext("2d");
      decorFixe();
      ctx = vrai;
    }
    ctx.drawImage(fond, 0, 0);
  }

  function decorFixe() {
    // --- sol : lames de chêne décalées, reflets près des fenêtres
    for (let y = 2 * T; y < H * T; y += 4) {
      const rang = (y / 4) | 0;
      px(0, y, L * T, 4, rang % 2 ? C.chene : C.cheneB);
      px(0, y + 3, L * T, 1, C.cheneJoint);
      for (let x = (rang * 23) % 40; x < L * T; x += 40) px(x, y, 1, 3, C.cheneJoint);
    }
    for (let i = 0; i < 6; i++) { ctx.globalAlpha = 0.07; px(6 * T + i * 30, 2 * T, 22, 5 * T, C.cheneReflet); }  // lumière des baies
    ctx.globalAlpha = 1;
    // --- mur, plinthe
    px(0, 0, L * T, 2 * T, C.mur);
    px(0, 0, L * T, 2, C.murClair);
    px(0, 2 * T - 3, L * T, 3, C.plinthe);
    // --- grande baie vitrée : ville au crépuscule
    const bx = 6 * T, bw = 12 * T, by = 3, bh = 2 * T - 7;
    C.ciel.forEach((c, i) => px(bx, by + i * (bh / C.ciel.length), bw, Math.ceil(bh / C.ciel.length), c));
    px(bx + 150, by + 6, 7, 7, "#ffe2b0");   // soleil couchant
    const immeubles = [[0, 12, 9], [10, 18, 7], [18, 9, 10], [29, 15, 8], [38, 20, 6], [45, 11, 9], [55, 16, 7], [63, 8, 11],
                       [75, 14, 8], [84, 19, 7], [92, 10, 9], [102, 17, 8], [111, 13, 10], [122, 21, 7], [130, 9, 9],
                       [140, 15, 8], [149, 18, 9], [159, 11, 8], [168, 16, 10], [179, 12, 8]];
    for (const [ix, ih, iw] of immeubles) {
      px(bx + ix, by + bh - ih, iw, ih, ix % 3 ? C.immeuble : C.immeubleSombre);
      for (let wy = by + bh - ih + 2; wy < by + bh - 2; wy += 3)
        for (let wx = bx + ix + 1; wx < bx + ix + iw - 1; wx += 2)
          if ((wx * 7 + wy * 3) % 5 === 0) px(wx, wy, 1, 1, C.lumiere);
    }
    for (let m = 0; m <= 4; m++) px(bx + m * (bw / 4) - (m === 4 ? 2 : 0), by, 2, bh, C.cadre);   // montants
    px(bx, by, bw, 2, C.cadre); px(bx, by + bh - 1, bw, 2, C.cadre);
    // --- tableau et enseigne sur le mur gauche, écran mural à droite
    px(1 * T + 4, 6, 3 * T - 4, 18, C.cadre);
    px(1 * T + 6, 8, 3 * T - 8, 14, C.creme);
    px(1 * T + 9, 12, 10, 7, C.terracotta); px(1 * T + 18, 10, 12, 9, C.sauge); px(1 * T + 28, 14, 8, 5, C.moutarde);
    // --- tapis du bureau (laine sauge, bordure)
    tapis(8 * T + 4, 4 * T + 10, 8 * T - 8, 3 * T + 4);
    // --- ARCHIVES : étagères blanches modernes
    for (const ey of [2, 6]) etagere(0, ey);
    // --- BUREAU du Capitaine : bureau en noyer, ordinateur portable, lampe, fauteuil
    bureauChef(9 * T + 10, 3 * T + 4);
    // --- WEB : baie de serveurs + mur d'écrans + 2 postes doubles écrans
    baieServeurs(21 * T + 2, 2 * T + 2);
    ecranMural(17 * T + 10, 4);
    posteDouble(18 * T + 4, 9 * T + 8);
    posteDouble(21 * T + 4, 9 * T + 8);
    // --- ATELIER : grande table commune
    tableCommune(8 * T + 2, 11 * T + 4, 8 * T + 12);
    // --- coin café en bas à gauche
    coinCafe(0 * T + 6, 11 * T + 6);
    salon(18 * T + 6, 11 * T + 10);
    // --- plantes
    plante(5 * T + 6, 2 * T + 6, true);
    plante(16 * T + 8, 2 * T + 6, false);
    plante(16 * T + 14, 12 * T + 4, true);
    plante(5 * T + 4, 12 * T + 6, false);
    // --- étiquettes de zones

  }

  function tapis(X, Y, w, h) {
    px(X, Y, w, h, C.saugeSombre);
    px(X + 2, Y + 2, w - 4, h - 4, C.sauge);
    for (let x = X + 6; x < X + w - 6; x += 6) px(x, Y + 4, 2, h - 8, "#9db398");
    px(X + 2, Y + h - 3, w - 4, 1, C.saugeSombre);
  }
  function etagere(x, y) {
    const X = x * T + 3, Y = y * T + 2, w = 3 * T + 6, h = 3 * T + 8;
    px(X + 3, Y + h, w, 3, C.ombre);
    px(X, Y, w, h, C.blancOmbre);
    px(X + 1, Y + 1, w - 2, h - 2, C.blanc);
    const couleurs = [C.sauge, C.terracotta, C.moutarde, C.ardoise, C.creme, C.saugeSombre];
    for (let r = 0; r < 3; r++) {
      const ry = Y + 3 + r * 17;
      px(X + 1, ry + 14, w - 2, 2, C.blancOmbre);      // tablette
      let cx = X + 4, n = 0;
      while (cx < X + w - 8) {
        if ((n + r + y) % 7 === 3) {                     // boîte de rangement
          px(cx, ry + 6, 10, 8, C.noyerClair); px(cx, ry + 6, 10, 2, C.noyer); px(cx + 3, ry + 9, 4, 2, C.noyerSombre);
          cx += 12;
        } else {                                         // classeur avec étiquette
          const c = couleurs[(n * 5 + r * 3 + y) % couleurs.length];
          px(cx, ry + 1, 4, 13, c); px(cx, ry + 1, 1, 13, "rgba(255,255,255,.25)"); px(cx + 1, ry + 9, 2, 3, C.blanc);
          cx += 5;
        }
        n++;
      }
    }
  }
  function bureauChef(X, Y) {
    // fauteuil
    px(X + 26, Y - 12, 18, 14, C.noir); px(X + 28, Y - 10, 14, 10, C.gris);
    // plateau en noyer + pieds
    px(X + 4, Y + 18, 70, 4, C.ombre);
    px(X, Y, 72, 4, C.noyerClair); px(X, Y + 4, 72, 12, C.noyer); px(X, Y + 15, 72, 2, C.noyerSombre);
    px(X + 3, Y + 16, 3, 6, C.noyerSombre); px(X + 66, Y + 16, 3, 6, C.noyerSombre);
    // ordinateur portable
    px(X + 28, Y - 9, 18, 11, C.aluSombre); px(X + 29, Y - 8, 16, 9, C.ecran); px(X + 26, Y + 1, 22, 2, C.alu);
    // lampe d'architecte
    px(X + 6, Y - 1, 6, 2, C.noir); px(X + 8, Y - 10, 1, 9, C.noir); px(X + 8, Y - 11, 7, 3, C.moutarde);
    // carnet, mug, plante grasse
    px(X + 54, Y - 1, 10, 4, C.creme); px(X + 54, Y - 1, 2, 4, C.terracotta);
    px(X + 18, Y - 3, 5, 5, C.blanc); px(X + 23, Y - 2, 1, 2, C.blanc);
    px(X + 64, Y - 5, 5, 5, C.terracottaSombre); px(X + 64, Y - 9, 5, 4, C.feuille);
  }
  function baieServeurs(X, Y) {
    px(X + 3, Y + 5 * T - 2, 2 * T + 6, 3, C.ombre);
    px(X, Y, 2 * T + 4, 5 * T - 2, C.noir);
    px(X + 2, Y + 2, 2 * T, 5 * T - 6, "#25282e");
    for (let u = 0; u < 9; u++) { px(X + 3, Y + 4 + u * 8, 2 * T - 2, 6, "#2f333a"); px(X + 3, Y + 9 + u * 8, 2 * T - 2, 1, "#1b1d21"); }
  }
  function ecranMural(X, Y) {
    px(X, Y, 3 * T + 4, 22, C.cadre);
    px(X + 2, Y + 2, 3 * T, 18, "#151a1f");
  }
  function posteDouble(X, Y) {
    px(X + 2, Y + 14, 2 * T + 4, 3, C.ombre);
    px(X, Y + 6, 2 * T + 6, 8, C.blanc); px(X, Y + 13, 2 * T + 6, 2, C.blancOmbre);       // bureau blanc
    for (const dx of [2, 19]) { px(X + dx, Y - 6, 15, 11, C.noir); px(X + dx + 1, Y - 5, 13, 8, C.ecran); px(X + dx + 6, Y + 5, 3, 2, C.aluSombre); }
    px(X + 10, Y + 8, 14, 3, C.alu);  // clavier
  }
  function tableCommune(X, Y, w) {
    px(X + 3, Y + 16, w, 4, C.ombre);
    px(X, Y, w, 3, C.cheneReflet); px(X, Y + 3, w, 11, "#d8b98f"); px(X, Y + 13, w, 2, C.cheneJoint);
    for (const lx of [8, 44, 84]) {   // portables ouverts
      px(X + lx, Y - 8, 18, 10, C.aluSombre); px(X + lx + 1, Y - 7, 16, 8, C.ecran); px(X + lx - 2, Y + 2, 22, 2, C.alu);
    }
    px(X + 30, Y + 4, 9, 6, C.creme); px(X + 30, Y + 4, 2, 6, C.sauge);           // carnet
    px(X + 68, Y + 5, 9, 5, C.blanc); px(X + 70, Y + 6, 5, 3, "#d8d2c4");         // feuilles
    px(X + 108, Y + 3, 5, 5, C.terracotta); px(X + 113, Y + 4, 1, 2, C.terracotta); // mug
    px(X + 118, Y - 2, 6, 6, C.blanc); px(X + 118, Y - 6, 6, 4, C.feuilleClair);   // petite plante
  }
  function coinCafe(X, Y) {
    px(X, Y + 2, 3 * T, 20, C.noyerSombre); px(X, Y, 3 * T, 4, C.noyerClair);     // meuble bas
    px(X + 6, Y - 14, 12, 14, C.noir); px(X + 8, Y - 11, 8, 4, "#3a3d44"); px(X + 9, Y - 4, 6, 3, C.alu);  // machine à café
    px(X + 24, Y - 4, 5, 5, C.blanc); px(X + 31, Y - 4, 5, 5, C.terracotta); px(X + 38, Y - 4, 5, 5, C.sauge);  // tasses
  }
  function plante(X, Y, grande) {
    const h = grande ? 14 : 10;
    px(X - 1, Y + h + 8, 12, 2, C.ombre);
    px(X, Y + h, 10, 9, C.blanc); px(X, Y + h, 10, 2, C.blancOmbre);               // pot blanc
    px(X - 4, Y + 4, 8, 7, C.feuille); px(X + 6, Y + 2, 8, 8, C.feuilleClair);       // feuilles façon monstera
    px(X + 1, Y - 2, 7, 8, C.feuilleSombre); px(X + 3, Y + 6, 2, h - 4, C.feuilleSombre);
    if (grande) { px(X - 6, Y + 9, 6, 5, C.feuilleClair); px(X + 9, Y + 9, 6, 4, C.feuille); }
  }
  function salon(X, Y) {
    px(X + 2, Y + 22, 4 * T + 2, 3, C.ombre);
    px(X, Y, 4 * T, 8, C.terracottaSombre);                      // dossier du canapé
    px(X, Y + 8, 4 * T, 12, C.terracotta);                       // assise
    for (const c of [2, 22, 42]) px(X + c, Y + 9, 19, 2, "#d68262");
    px(X - 4, Y + 4, 6, 16, C.terracottaSombre); px(X + 4 * T - 2, Y + 4, 6, 16, C.terracottaSombre);   // accoudoirs
    px(X + 6, Y + 2, 9, 7, C.moutarde); px(X + 46, Y + 2, 9, 7, C.sauge);                               // coussins
    px(X + 16, Y + 26, 30, 4, C.noyerClair); px(X + 16, Y + 30, 30, 2, C.noyerSombre);                  // table basse
    px(X + 22, Y + 23, 8, 3, C.creme); px(X + 36, Y + 22, 4, 4, C.blanc);
  }
  function etiquette(X, Y, texte, couleur) {
    ctx.font = "bold 6px monospace";
    const w = Math.ceil(ctx.measureText(texte).width) + 8;
    px(X, Y - 7, w, 9, "rgba(22,23,26,.82)");
    px(X, Y - 7, 2, 9, couleur);
    ctx.fillStyle = "#efe9dd";
    ctx.fillText(texte, X + 5, Y);
  }

  // éléments animés (dessinés à chaque image par-dessus le décor fixe)
  function animerDecor() {
    // DEL des serveurs
    const X = 21 * T + 2, Y = 2 * T + 2;
    for (let u = 0; u < 9; u++) for (let d = 0; d < 4; d++) {
      const allume = ((u * 7 + d * 3 + (tic >> 3)) % 5) !== 0;
      px(X + 6 + d * 5, Y + 6 + u * 8, 2, 2, allume ? C.led[(u + d) % 3] : "#30343b");
    }
    // mur d'écrans : courbes qui défilent
    const ex = 17 * T + 12, ey = 6;
    px(ex, ey, 3 * T, 18, "#151a1f");
    for (let i = 0; i < 46; i++) {
      const v = Math.sin((i + tic / 6) / 4) * 4 + Math.sin((i * 1.7 + tic / 9) / 3) * 2;
      px(ex + 1 + i, ey + 9 + Math.round(v), 1, 1, C.led[0]);
      if (i % 6 === 0) px(ex + 1 + i, ey + 14 - ((i * 3 + (tic >> 4)) % 6), 3, 2 + ((i * 3 + (tic >> 4)) % 6), C.moutarde);
    }
    // écrans des postes et des portables : lignes de « code » qui défilent
    const ecrans = [[18 * T + 7, 9 * T + 3], [18 * T + 24, 9 * T + 3], [21 * T + 7, 9 * T + 3], [21 * T + 24, 9 * T + 3],
                    [8 * T + 11, 11 * T - 3], [8 * T + 47, 11 * T - 3], [8 * T + 87, 11 * T - 3], [9 * T + 39, 3 * T - 4]];
    ecrans.forEach(([sx, sy], k) => {
      for (let l = 0; l < 3; l++) {
        const larg = 3 + ((l * 5 + k * 3 + (tic >> 4)) % 8);
        px(sx, sy + l * 2, larg, 1, [C.led[2], C.moutarde, C.sauge][(l + k) % 3]);
      }
    });
    // vapeur du café
    for (let v = 0; v < 3; v++) {
      const vy = 11 * T - 6 - ((tic / 3 + v * 4) % 12);
      ctx.globalAlpha = 0.35 * (1 - ((tic / 3 + v * 4) % 12) / 12);
      px(0 * T + 17 + Math.round(Math.sin((tic + v * 9) / 8)), vy - 6, 2, 2, "#ffffff");
    }
    ctx.globalAlpha = 1;
    // lueur chaude du coucher de soleil sur la pièce + léger vignettage
    ctx.globalAlpha = 0.06; px(0, 0, L * T, H * T, "#ffb37a"); ctx.globalAlpha = 1;
  }

  // ------------------------------------------------------------------ places dans chaque zone
  const PLACES = {
    bureau: { capitaine: [11.5, 2.6], autres: [[9.2, 6.2], [10.7, 6.6], [12.3, 6.2], [13.8, 6.6]] },
    archives: [[4.2, 4.0], [4.2, 7.0], [4.2, 10.0]],
    internet: [[18.6, 5.6], [18.6, 7.4], [19.4, 10.4]],
    atelier: [[9.0, 10.3], [12.0, 10.3], [15.0, 10.3]],
    terminal: [[19.4, 10.6], [22.4, 10.6]],
    cafe: [[4.1, 12.0], [2.6, 13.7], [4.1, 13.6]],
    salon: [[19.0, 12.5], [20.0, 12.5], [21.0, 12.5], [22.0, 12.5], [17.4, 12.9]],
  };
  const ICONES = { "réfléchit": "💭", "fouille": "🔎", "lit": "📖", "cherche": "🌐", "rédige son rapport": "✍️",
                   "écrit la réponse finale": "✍️", "remet son rapport": "📨", "confie une mission": "📋",
                   "part en mission": "🏃", "attend les rapports": "⏳", "transmet": "📨", "ne trouve rien": "🤷",
                   "a terminé": "✅", "mission accomplie": "🏆", "explore": "🗂️", "lit une page": "📰",
                   "prépare une modification": "✏️", "prépare un fichier": "📝", "prépare une commande": "⌨️",
                   "attend ta validation": "✋", "lance la commande": "⚙️", "rapporte": "📨",
                   "prépare le plan": "📋", "prend un café": "☕", "te laisse la place": "🎮", "souffle un peu": "🛋️" };

  function place(id, lieu) {
    if (lieu === "salon") return PLACES.salon[{ archiviste: 0, eclaireur: 1, analyste: 2, redactrice: 3, capitaine: 4 }[id] ?? 4];
    if (lieu === "cafe") {   // première place libre devant le comptoir
      const prises = Object.values(agents).filter((b) => b.id !== id && b.lieu === "cafe").map((b) => b.cible);
      return PLACES.cafe.find((p) => !prises.includes(p)) || PLACES.cafe[0];
    }
    if (lieu === "bureau") {
      if (id === "capitaine") return PLACES.bureau.capitaine;
      const ordre = ["archiviste", "eclaireur", "analyste", "redactrice"].indexOf(id);
      return PLACES.bureau.autres[Math.max(0, ordre)];
    }
    const liste = PLACES[lieu] || PLACES.atelier;
    const ordre = { archiviste: 0, eclaireur: 0, analyste: 1, redactrice: 2, capitaine: 1 }[id] ?? 0;
    return liste[ordre % liste.length];
  }

  // ------------------------------------------------------------------ agents
  function creerAgent(a) {
    preparerSprites(a.id);
    const [x, y] = place(a.id, "bureau");
    const nom = document.createElement("div");
    nom.className = "pnj-nom";
    nom.textContent = a.nom;
    const bulle = document.createElement("div");
    bulle.className = "pnj-bulle";
    bulle.hidden = true;
    couche.append(nom, bulle);
    agents[a.id] = { ...a, x, y, cible: [x, y], dos: false, pas: 0, nomEl: nom, bulleEl: bulle, file: [], arrive: 0,
                     lieu: "bureau", derniere: Date.now() };
  }

  // Ambiance de la pièce : « attente » (rien à faire), « travail » (une tâche tourne),
  // « fini » (tâche terminée → tout le monde au salon), « pause » (jeu lancé → salon, la place est laissée au jeu).
  let ambiance = "attente";
  const INACTIF_CAFE_MS = 7000;
  function changerAmbiance(nouvelle) {
    if (nouvelle === ambiance) return;
    const avant = ambiance;
    ambiance = nouvelle;
    if (nouvelle === "pause") journal("🎮 Un jeu ou un gros logiciel tourne : l'équipe lui laisse la place et attend au salon.");
    if (avant === "pause") {
      journal("▶ La place est libre : retour au bureau.");
      for (const a of Object.values(agents)) { a.file = []; appliquer(a, { lieu: "bureau", action: "rapporte" }); }
    }
  }
  function ambianceAgent(a, maintenant) {
    const arrete = !a.file.length && a.arrive !== null;
    if (ambiance === "pause") {
      if (a.lieu !== "salon") { a.file = []; appliquer(a, { lieu: "salon", action: "te laisse la place" }); }
    } else if (ambiance === "fini") {
      if (arrete && a.lieu !== "salon" && maintenant - a.arrive >= SEJOUR_MS) appliquer(a, { lieu: "salon", action: "souffle un peu" });
    } else if (ambiance === "travail") {
      if (arrete && a.id !== "capitaine" && a.lieu === "bureau" && maintenant - a.derniere > INACTIF_CAFE_MS) appliquer(a, { lieu: "cafe", action: "prend un café" });
    }
  }

  // Chaque personnage a sa file d'actions : il marche jusqu'au bon endroit, y reste un moment, puis passe à la suite.
  // (Sans ça, une lecture de fichier qui dure 1/100 s le renverrait au bureau avant même qu'il ait fait un pas.)
  const SEJOUR_MS = 1400, SEJOUR_PRESSE_MS = 450, FILE_MAX = 8;
  function etat(ev) {
    const a = agents[ev.agent];
    if (!a) return;
    if (ambiance !== "pause") ambiance = "travail";
    a.file.push(ev);
    if (a.file.length > FILE_MAX) a.file.splice(0, a.file.length - FILE_MAX);   // trop de retard : on saute les plus anciennes
    journal(`${ICONES[ev.action] || "•"} ${ev.action}${ev.detail ? " — " + ev.detail : ""}`, ev.agent);
  }
  function appliquer(a, ev) {
    a.lieu = ev.lieu in PLACES ? ev.lieu : "atelier";
    a.cible = place(a.id, ev.lieu);
    a.arrive = null;
    a.derniere = Date.now();
    const icone = ICONES[ev.action] || "•";
    a.bulleEl.hidden = false;
    a.bulleEl.innerHTML = `<b>${icone}</b> ${echapperTxt(ev.action)}${ev.detail ? ` <i>${echapperTxt(ev.detail.slice(0, 46))}${ev.detail.length > 46 ? "…" : ""}</i>` : ""}`;
    a.bulleEl.classList.toggle("fini", /terminé|accomplie/.test(ev.action));
    a.bulleEl.style.opacity = 1;
    clearTimeout(a.minuteur);
    // les bulles « de passage » s'effacent seules pour ne pas s'empiler devant le bureau
    if (/remet son rapport|confie une mission|transmet|a terminé|part en mission|rapporte|café|souffle|la place/.test(ev.action)) {
      a.minuteur = setTimeout(() => { a.bulleEl.style.opacity = 0; }, 3500);
    }
  }

  function journal(texte, agent) {
    if (!journalEl) return;
    const a = agents[agent];
    const li = document.createElement("div");
    li.className = "ligne-journal";
    const s = Math.round((Date.now() - debut) / 1000);
    li.innerHTML = `<span class="t">${s}s</span>${a ? `<span class="qui" style="color:${PALETTES[agent].c}">${echapperTxt(a.nom)}</span>` : ""}<span>${echapperTxt(texte)}</span>`;
    journalEl.prepend(li);
  }

  function echapperTxt(t) { return String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

  // ------------------------------------------------------------------ boucle d'animation
  function boucle() {
    tic++;
    decor();
    animerDecor();
    // vitesse liée au temps et non au nombre d'images : 5 cases/s même si le PC est chargé et l'animation saccade
    const maintenant = Date.now();
    const vitesse = 5 * Math.min(maintenant - (boucle.avant || maintenant), 150) / 1000;
    boucle.avant = maintenant;
    const liste = Object.values(agents).sort((p, q) => p.y - q.y);   // profondeur : ceux du bas devant
    for (const a of liste) {
      const sejour = a.file.length > 2 ? SEJOUR_PRESSE_MS : SEJOUR_MS;
      if (a.file.length && ambiance !== "pause" && (a.arrive !== null && maintenant - a.arrive >= sejour)) appliquer(a, a.file.shift());
      ambianceAgent(a, maintenant);
      const [cx, cy] = a.cible;
      let bouge = false;
      // déplacement façon RPG : d'abord à l'horizontale, puis à la verticale
      if (Math.abs(a.x - cx) > 0.02) { a.x += Math.sign(cx - a.x) * Math.min(vitesse, Math.abs(cx - a.x)); bouge = true; }
      else if (Math.abs(a.y - cy) > 0.02) { a.dos = cy < a.y; a.y += Math.sign(cy - a.y) * Math.min(vitesse, Math.abs(cy - a.y)); bouge = true; }
      else a.dos = a.id === "capitaine" ? false : a.dos && false;
      if (bouge) a.pas = Math.floor(tic / 7) % 2; else a.pas = 2;
      if (!bouge && a.arrive === null) a.arrive = maintenant;
      const X = Math.round(a.x * T - T / 2), Y = Math.round(a.y * T - T + 2);
      const rebond = bouge && tic % 14 < 7 ? -1 : 0;
      px(X + 3, Y + T - 1, 10, 3, C.ombre);
      ctx.drawImage(sprites[a.id][a.dos ? "dos" : "face"][a.pas], X, Y + rebond);
      // étiquettes HTML au-dessus de la tête (en % pour suivre la mise à l'échelle)
      a.nomEl.style.left = (a.x / L * 100) + "%";
      a.nomEl.style.top = ((a.y - 1.15) / H * 100) + "%";
      a.bulleEl.style.left = (a.x / L * 100) + "%";
      a.bulleEl.style.top = ((a.y - 1.25) / H * 100) + "%";
    }
    anim = requestAnimationFrame(boucle);
  }

  // ------------------------------------------------------------------ API
  function ouvrir(zone, accueil) {
    fermer();
    zone.innerHTML = `<div class="scene-equipe">
        <div class="scene-cadre"><canvas width="${L * T}" height="${H * T}"></canvas><div class="scene-couche"></div></div>
        <div class="scene-bas">${accueil || ""}<div class="scene-journal"></div></div>
      </div>`;
    canvas = zone.querySelector("canvas");
    ctx = canvas.getContext("2d");
    ctx.imageSmoothingEnabled = false;
    couche = zone.querySelector(".scene-couche");
    zone.querySelector(".scene-cadre").insertAdjacentHTML("beforeend", [
      ["ARCHIVES", 1.0, 10.3, "#8fa58a"], ["BUREAU", 7.2, 4.0, "#d9a648"], ["WEB", 20.6, 8.0, "#7fd3e6"],
      ["ATELIER", 11.2, 13.1, "#c66e4e"], ["CAFÉ", 0.6, 13.3, "#efe3c8"], ["SALON", 19.6, 13.4, "#c66e4e"],
    ].map(([t, x, y, c]) => `<span class="zone-nom" style="left:${x / L * 100}%;top:${y / H * 100}%;--c:${c}">${t}</span>`).join(""));
    journalEl = zone.querySelector(".scene-journal");
    agents = {};
    fond = null;
    debut = Date.now();
    boucle();
  }
  function definirAgents(liste) {
    const anciens = agents;
    couche.innerHTML = "";
    agents = {};
    liste.forEach(creerAgent);
    // une nouvelle tâche : ceux qui étaient au salon ou au café repartent de là où ils sont (pas de téléportation)
    for (const a of Object.values(agents)) {
      const v = anciens[a.id];
      if (v) Object.assign(a, { x: v.x, y: v.y, cible: v.cible, lieu: v.lieu });
      if (a.lieu !== "bureau" && ambiance !== "pause") a.file.push({ lieu: "bureau", action: "rapporte" });
    }
    if (ambiance === "fini") ambiance = "attente";
    debut = Date.now();
  }
  function fermer() { if (anim) cancelAnimationFrame(anim); anim = null; agents = {}; ambiance = "attente"; }
  function active() { return !!anim && document.body.contains(canvas); }
  function terminer() { if (ambiance !== "pause") ambiance = "fini"; }
  function pause(oui) { changerAmbiance(oui ? "pause" : (Object.values(agents).some((a) => a.file.length) ? "travail" : "attente")); }

  return { ouvrir, agents: definirAgents, etat, journal, fermer, active, terminer, pause };
})();
