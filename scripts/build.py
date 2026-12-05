#!/usr/bin/env python3
"""Fabrique le site statique (dist/) à partir de data/."""
import datetime as dt
import html
import json
import pathlib
import re
import urllib.parse
from zoneinfo import ZoneInfo

RACINE = pathlib.Path(__file__).resolve().parent.parent
DIST = RACINE / "dist"
PARIS = ZoneInfo("Europe/Paris")
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
MOTIF = re.compile(r"(violences?[\s  \"'«»“”‘’]{1,4}inou[iï]es?)", re.I)


def e(texte):
    return html.escape(texte, quote=True)


def nombre(n):
    return f"{n:,}".replace(",", " ")


def jour(d):
    return f"{d.day}{'er' if d.day == 1 else ''} {MOIS[d.month - 1]}"


def titre_html(titre):
    morceaux = MOTIF.split(titre)
    return "".join(
        f"<mark>{e(m)}</mark>" if i % 2 else e(m) for i, m in enumerate(morceaux)
    )


def courbe(ngram):
    valeurs, debut, fin = ngram["valeurs"], ngram["debut"], ngram["fin"]
    largeur, hauteur, haut, bas = 720, 220, 16, 28
    maxi = max(valeurs)
    pas = largeur / (len(valeurs) - 1)

    def y(v):
        return haut + (hauteur - haut - bas) * (1 - v / maxi)

    points = " ".join(f"{i * pas:.1f},{y(v):.1f}" for i, v in enumerate(valeurs))
    base = hauteur - bas
    reperes = "".join(
        f'<line x1="{(a - debut) * pas:.1f}" y1="{base}" x2="{(a - debut) * pas:.1f}" y2="{base + 5}"/>'
        f'<text x="{(a - debut) * pas:.1f}" y="{hauteur - 6}" text-anchor="{ancre}">{a}</text>'
        for a, ancre in [(1800, "start"), (1850, "middle"), (1900, "middle"),
                         (1950, "middle"), (2000, "middle"), (fin, "end")]
    )
    return (
        f'<svg viewBox="0 0 {largeur} {hauteur}" role="img" '
        f'aria-label="Fréquence de l’expression dans les livres en français, de {debut} à {fin} : la courbe monte presque sans interruption.">'
        f'<polygon class="aire" points="0,{base} {points} {largeur},{base}"/>'
        f'<polyline class="trait" points="{points}"/>'
        f'<line class="sol" x1="0" y1="{base}" x2="{largeur}" y2="{base}"/>'
        f'<g class="reperes">{reperes}</g></svg>'
    )


def main():
    titres = json.loads((RACINE / "data" / "titres.json").read_text("utf-8"))
    citations = json.loads((RACINE / "data" / "citations.json").read_text("utf-8"))
    ngram = json.loads((RACINE / "data" / "ngram.json").read_text("utf-8"))
    gabarit = (RACINE / "site" / "index.html").read_text("utf-8")

    for t in titres:
        t["quand"] = dt.datetime.strptime(t["date"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=dt.timezone.utc).astimezone(PARIS)
    titres.sort(key=lambda t: t["quand"], reverse=True)
    maintenant = dt.datetime.now(PARIS)
    dernier = titres[0]["quand"]

    # Liste : une section par année, l'année en cours dépliée
    annees = {}
    for t in titres:
        annees.setdefault(t["quand"].year, []).append(t)
    blocs = []
    for annee in sorted(annees, reverse=True):
        lignes, mois_courant = [], None
        for t in annees[annee]:
            q = t["quand"]
            if q.month != mois_courant:
                if mois_courant is not None:
                    lignes.append("</ol>")
                mois_courant = q.month
                lignes.append(f'<h3>{MOIS[q.month - 1].capitalize()}</h3><ol>')
            lignes.append(
                f'<li><time datetime="{q.date().isoformat()}">{jour(q)}</time>'
                f'<a href="{e(t.get("url") or t["lien"])}" rel="noopener" target="_blank">{titre_html(t["titre"])}</a>'
                f'<span class="source">{e(t["source"])}</span></li>'
            )
        lignes.append("</ol>")
        n = len(annees[annee])
        blocs.append(
            f'<details{" open" if annee == maintenant.year else ""}>'
            f'<summary><span class="an">{annee}</span>'
            f'<span class="nb">{nombre(n)} titre{"s" if n > 1 else ""}</span></summary>'
            + "".join(lignes) + "</details>"
        )

    autrefois = "".join(
        f'<li><span class="an">{c["annee"]}</span><blockquote>« {titre_html(c["texte"])} »</blockquote>'
        f'<a class="source" href="https://fr.wikisource.org/wiki/{urllib.parse.quote(c["page"].replace(" ", "_"))}" '
        f'rel="noopener" target="_blank">{e(c["reference"])}</a></li>'
        for c in citations
    )

    remplacements = {
        "{{TOTAL}}": nombre(len(titres)),
        "{{PREMIERE_ANNEE}}": str(min(annees)),
        "{{DERNIER_ISO}}": dernier.isoformat(),
        "{{DERNIER_JOUR}}": f"{jour(dernier)} {dernier.year}",
        "{{JOURS_SANS}}": str(max(0, (maintenant.date() - dernier.date()).days)),
        "{{MAJ}}": f"{jour(maintenant)} {maintenant.year} à {maintenant:%H h %M}",
        "{{LISTE}}": "".join(blocs),
        "{{AUTREFOIS}}": autrefois,
        "{{COURBE}}": courbe(ngram),
        "{{NGRAM_DEBUT}}": str(ngram["debut"]),
        "{{NGRAM_FIN}}": str(ngram["fin"]),
    }
    page = gabarit
    for balise, valeur in remplacements.items():
        page = page.replace(balise, valeur)

    DIST.mkdir(exist_ok=True)
    (DIST / "index.html").write_text(page, encoding="utf-8")
    (DIST / "titres.json").write_text(
        json.dumps([{"titre": t["titre"], "source": t["source"],
                     "lien": t.get("url") or t["lien"], "date": t["date"]} for t in titres],
                   ensure_ascii=False), encoding="utf-8")
    cname = RACINE / "site" / "CNAME"
    if cname.exists():
        (DIST / "CNAME").write_text(cname.read_text())
    (DIST / ".nojekyll").write_text("")
    print(f"dist/index.html : {len(titres)} titres, {len(page) // 1024} Ko")


if __name__ == "__main__":
    main()
