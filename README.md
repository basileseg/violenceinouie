# violenceinouie.com

Relevé des titres de presse qui parlent d'une « violence inouïe », sous la définition du mot « inouï ».

## Fonctionnement

- `scripts/collect.py` interroge les flux RSS de recherche de Google Actualités (éditions France, Belgique, Suisse, Canada), garde les titres qui contiennent « violence inouïe » (singulier ou pluriel, avec ou sans tréma) et les ajoute à `data/titres.json`. Rien n'est jamais retiré.
- `scripts/build.py` fabrique `dist/index.html` à partir de `site/index.html` (gabarit), de `data/titres.json`, de `data/citations.json` (citations anciennes relues sur Wikisource) et de `data/ngram.json` (Google Books Ngram Viewer, relevé le 5 décembre 2026).
- `.github/workflows/releve.yml` lance les deux toutes les trois heures et publie sur GitHub Pages.

Python 3.9 ou plus, aucune dépendance.

## En local

```bash
python3 scripts/collect.py
python3 scripts/build.py
python3 -m http.server 8771 --directory dist
```

Rattrapage des années passées, mois par mois :

```bash
python3 scripts/collect.py --depuis 2008
```

## Retirer un titre

Supprimer l'entrée dans `data/titres.json`. Pour qu'il ne revienne pas au relevé suivant, il faut aussi l'exclure dans `collect.py` (variable `EXCLUS`).
