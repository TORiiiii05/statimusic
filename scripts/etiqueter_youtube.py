"""Fabrique la page d'étiquetage de 200 vidéos de ton historique YouTube (lot 4b, développement).

Lancer depuis la racine du projet :
    .venv\\Scripts\\python scripts\\etiqueter_youtube.py C:\\chemin\\vers\\takeout-xxx.zip

Le script tire 200 vidéos au hasard dans ton historique (une vidéo souvent regardée a plus
de chances de sortir, comme dans tes stats) et fabrique la page mesure/etiquettes_youtube.html.
Ouvre-la dans ton navigateur : pour chaque vidéo, clique « Musique » ou « Pas musique »
(« Je ne sais pas » si tu hésites). Tes réponses restent dans le navigateur, même si tu
fermes la page. À la fin, « Télécharger mes réponses » enregistre etiquettes_youtube.json
dans tes Téléchargements : c'est lui qu'on donne ensuite à scripts\\mesurer_youtube.py.

Le dossier mesure/ n'est jamais envoyé sur GitHub (.gitignore) : la page contient les
titres de tes vidéos. Le chemin de ton export n'est écrit nulle part.
"""

import argparse
import html
import json
import random
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from app.historique import youtube  # noqa: E402

NOMBRE = 200
GRAINE = 2026   # même tirage à chaque fois
SORTIE = RACINE / "mesure" / "etiquettes_youtube.html"

PAGE = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Étiquetage YouTube</title>
<style>
  body {{ font-family: system-ui, sans-serif; max-width: 760px; margin: 0 auto; padding: 16px; background: #111; color: #eee; }}
  h1 {{ font-size: 22px; }}
  .aide {{ color: #aaa; }}
  .barre {{ position: sticky; top: 0; background: #111; padding: 8px 0; border-bottom: 1px solid #333; z-index: 1;
           display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }}
  ol {{ padding-left: 32px; }}
  li {{ padding: 12px 0; border-bottom: 1px solid #222; }}
  .titre {{ font-weight: 600; }}
  .titre a {{ color: #eee; }}
  .infos {{ color: #999; font-size: 14px; margin: 2px 0 8px; }}
  button {{ font: inherit; padding: 6px 12px; border-radius: 6px; border: 1px solid #555; background: #222;
           color: #eee; cursor: pointer; }}
  button.choisi[data-valeur="oui"] {{ background: #1f7a3a; border-color: #1f7a3a; }}
  button.choisi[data-valeur="non"] {{ background: #a33; border-color: #a33; }}
  button.choisi[data-valeur="?"] {{ background: #666; }}
  #telecharger {{ background: #e6007e; border-color: #e6007e; }}
</style></head><body>
<h1>Musique ou pas ? {nombre} vidéos de ton historique</h1>
<p class="aide">« Musique » : tu l'écoutais comme un son (clip, audio, live, mix de sons…). « Pas musique » :
vlog, tuto, podcast, reportage, bande-annonce, réaction… Clique un titre pour revoir la vidéo sur YouTube.
Tes réponses sont gardées dans ce navigateur, même si tu fermes la page.</p>
<div class="barre"><span id="compte"></span><button id="telecharger" type="button">Télécharger mes réponses</button></div>
<ol id="liste">{lignes}</ol>
<script>
  var VIDEOS = {videos};
  var CLE = 'statimusic-etiquettes-youtube';
  var reponses = JSON.parse(localStorage.getItem(CLE) || '{{}}');
  function compter() {{
    var faites = VIDEOS.filter(function (v) {{ return reponses[v.video_id] !== undefined; }}).length;
    document.getElementById('compte').textContent = faites + ' sur ' + VIDEOS.length;
  }}
  function montrer(id) {{
    document.querySelectorAll('li[data-id="' + id + '"] button').forEach(function (b) {{
      b.classList.toggle('choisi', reponses[id] === b.dataset.valeur);
    }});
  }}
  document.getElementById('liste').addEventListener('click', function (e) {{
    var bouton = e.target.closest('button');
    if (!bouton) return;
    var id = bouton.closest('li').dataset.id;
    reponses[id] = bouton.dataset.valeur;
    localStorage.setItem(CLE, JSON.stringify(reponses));
    montrer(id);
    compter();
  }});
  document.getElementById('telecharger').addEventListener('click', function () {{
    var resultat = VIDEOS.map(function (v) {{
      var r = reponses[v.video_id];
      return Object.assign({{}}, v, {{ musique: r === 'oui' ? true : r === 'non' ? false : null }});
    }});
    var lien = document.createElement('a');
    lien.href = URL.createObjectURL(new Blob([JSON.stringify(resultat, null, 1)], {{ type: 'application/json' }}));
    lien.download = 'etiquettes_youtube.json';
    lien.click();
  }});
  VIDEOS.forEach(function (v) {{ montrer(v.video_id); }});
  compter();
</script>
</body></html>
"""

LIGNE = """<li data-id="{id}"><div class="titre"><a href="https://www.youtube.com/watch?v={id}" target="_blank"
rel="noopener noreferrer">{titre}</a></div><div class="infos">{chaine} – {plateforme} – vue {fois} fois</div>
<button type="button" data-valeur="oui">Musique</button> <button type="button" data-valeur="non">Pas musique</button>
<button type="button" data-valeur="?">Je ne sais pas</button></li>"""


def tirer(source: Path, nombre: int = NOMBRE, graine: int = GRAINE) -> list[dict]:
    """200 vidéos distinctes, tirées parmi les écoutes (pondérées par le nombre de vues)."""
    vues, infos = {}, {}
    for _, plateforme, video_id, titre, chaine, garder in youtube.entrees(source):
        if garder:
            vues[video_id] = vues.get(video_id, 0) + 1
            infos.setdefault(video_id, {"video_id": video_id, "titre": titre, "chaine": chaine,
                                        "plateforme": plateforme})
    ecoutes = sorted(v for v, n in vues.items() for _ in range(n))
    hasard = random.Random(graine)
    hasard.shuffle(ecoutes)
    choisies = list(dict.fromkeys(ecoutes))[:nombre]
    return [{**infos[v], "vues": vues[v]} for v in choisies]


def page(videos: list[dict]) -> str:
    lignes = "".join(LIGNE.format(id=html.escape(v["video_id"]), titre=html.escape(v["titre"]),
                                  chaine=html.escape(v["chaine"] or "chaîne inconnue"),
                                  plateforme="YouTube Music" if v["plateforme"] == youtube.PLATEFORME_MUSIC
                                  else "YouTube", fois=v["vues"]) for v in videos)
    # « </ » échappé : un titre ne peut pas fermer la balise <script>.
    donnees = json.dumps(videos, ensure_ascii=False).replace("</", "<\\/")
    return PAGE.format(nombre=len(videos), lignes=lignes, videos=donnees)


def main() -> int:
    parametres = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parametres.add_argument("export", type=Path, help="zip Google Takeout, ou watch-history.html / .json")
    options = parametres.parse_args()
    if not options.export.is_file():
        print("Échec : fichier introuvable.")
        return 1
    videos = tirer(options.export)
    SORTIE.parent.mkdir(exist_ok=True)
    SORTIE.write_text(page(videos), encoding="utf-8")
    print(f"Page fabriquée avec {len(videos)} vidéos : {SORTIE}")
    print("Ouvre-la dans ton navigateur (double-clic sur le fichier).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
