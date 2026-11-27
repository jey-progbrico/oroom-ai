"""Banc d'essai des IA locales (Ollama).

Pour chaque modèle installé : le charge, lui pose une question en français,
mesure la vitesse (mots/s approx. = tokens/s), la mémoire prise sur la carte
graphique (VRAM) et dans la RAM, puis le décharge.

Résultat : banc_essai.json, à côté du dossier des IA (réglage « Dossier des IA »)
Ce fichier sert à l'interface pour savoir quelles IA peuvent tourner ensemble.

Lancer :  python banc_essai.py
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bibliotheque import dossier_ia  # noqa: E402

OLLAMA = "http://127.0.0.1:11434"
SORTIE = Path(dossier_ia()).parent / "banc_essai.json"
VRAM_LIBRE_GO = 9.6  # 11 Go moins ~1,4 Go pris par Windows et l'écran
CONTEXTE = 8192  # taille de mémoire de conversation utilisée pour la mesure
QUESTION = (
    "En trois phrases, explique à un jardinier débutant pourquoi "
    "il faut récupérer l'eau de pluie."
)


def appel(chemin, donnees=None, timeout=900):
    req = urllib.request.Request(
        OLLAMA + chemin,
        data=json.dumps(donnees).encode() if donnees is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def go(octets):
    return round(octets / 1024**3, 2)


def vram_utilisee_go():
    """Mémoire réellement occupée sur la carte (Ollama sous-estime Gemma 4)."""
    sortie = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        capture_output=True, text=True,
    ).stdout
    return round(int(sortie.strip()) / 1024, 2)


def mesurer(nom):
    base = vram_utilisee_go()
    debut = time.time()
    rep = appel(
        "/api/generate",
        {
            "model": nom,
            "prompt": QUESTION,
            "stream": False,
            "think": False,
            "options": {"num_ctx": CONTEXTE, "num_predict": 200},
        },
    )
    carte = round(vram_utilisee_go() - base, 2)
    ps = next((m for m in appel("/api/ps")["models"] if m["name"] == nom), {})
    total, vram = ps.get("size", 0), ps.get("size_vram", 0)
    appel("/api/generate", {"model": nom, "keep_alive": 0})  # décharge
    eval_s = rep.get("eval_duration", 1) / 1e9
    return {
        "modele": nom,
        "vitesse_tokens_s": round(rep.get("eval_count", 0) / eval_s, 1),
        "chargement_s": round(rep.get("load_duration", 0) / 1e9, 1),
        "duree_totale_s": round(time.time() - debut, 1),
        "memoire_totale_go": go(total),
        "memoire_carte_go": carte,
        "part_sur_carte_pct": round(100 * vram / total) if total else 0,
        "extrait_reponse": rep.get("response", "")[:300],
    }


def main():
    modeles = sorted(
        m["name"]
        for m in appel("/api/tags")["models"]
        if "embed" not in m["name"]
    )
    resultats = []
    for nom in modeles:
        print(f"Test de {nom} ...", flush=True)
        try:
            r = mesurer(nom)
            print(f"  {r['vitesse_tokens_s']} tok/s, carte {r['memoire_carte_go']} Go "
                  f"({r['part_sur_carte_pct']} %), chargement {r['chargement_s']} s")
        except Exception as e:  # on note l'échec et on continue
            r = {"modele": nom, "erreur": str(e)}
            print("  ECHEC :", e)
        resultats.append(r)

    # Paires compatibles : les deux tiennent ensemble entièrement sur la carte.
    ok = [r for r in resultats if r.get("part_sur_carte_pct") == 100]
    paires = [
        [a["modele"], b["modele"]]
        for i, a in enumerate(ok)
        for b in ok[i + 1:]
        if a["memoire_carte_go"] + b["memoire_carte_go"] <= VRAM_LIBRE_GO
    ]
    SORTIE.write_text(
        json.dumps(
            {
                "date": time.strftime("%Y-%m-%d %H:%M"),
                "carte": "GTX 1080 Ti 11 Go",
                "contexte_mesure": CONTEXTE,
                "modeles": resultats,
                "paires_simultanees_sur_carte": paires,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print("Résultats écrits dans", SORTIE)


if __name__ == "__main__":
    main()
