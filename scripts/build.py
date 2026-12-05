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
MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août",
               "sept.", "oct.", "nov.", "déc."]
MOTIF = re.compile(r"(violences?[\s  \"'«»“”‘’]{1,4}inou[iï]es?)", re.I)


def e(texte):
    return html.escape(texte, quote=True)


def nombre(n):
    return f"{n:,}".replace(",", " ")


def jour(d):
    return f"{d.day}{'er' if d.day == 1 else ''} {MOIS[d.month - 1]}"


def jour_court(d):
    return f"{d.day}{'er' if d.day == 1 else ''} {MOIS_COURTS[d.month - 1]}"


def ligne(texte, lien, marge, source, complet=None):
    """Une ligne de concordance : le texte est coupé autour de l'expression,
    qui commence toujours au même endroit de la page."""
    avant, expression, apres = MOTIF.split(texte, maxsplit=1)
    return (
        f'<li><a href="{e(lien)}" title="{e(complet or texte)}" rel="noopener" target="_blank">'
        f'<span class="n">{marge}</span>'
        f'<span class="g"><span>{e(avant)}</span></span>'
        f'<span class="d"><mark>{e(expression)}</mark>{e(apres)}</span>'
        f'<span class="m">{source}</span></a></li>'
    )


def courbe(ngram):
    valeurs, debut, fin = ngram["valeurs"], ngram["debut"], ngram["fin"]
    largeur, hauteur, haut, bas = 720, 180, 12, 26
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
    # le numéro d'un titre est son rang dans l'ordre chronologique
    titres.sort(key=lambda t: t["quand"])
    for rang, t in enumerate(titres, start=1):
        t["rang"] = rang
    titres.reverse()
    maintenant = dt.datetime.now(PARIS)
    dernier = titres[0]["quand"]

    annees = {}
    for t in titres:
        annees.setdefault(t["quand"].year, []).append(t)
    blocs = []
    for annee in sorted(annees, reverse=True):
        lignes = "".join(
            ligne(t["titre"], t.get("url") or t["lien"], nombre(t["rang"]),
                  f'{e(t["source"])}, {jour_court(t["quand"])}')
            for t in annees[annee]
        )
        blocs.append(f'<div><h2>{annee}</h2><ol>{lignes}</ol></div>')

    # les citations anciennes prolongent la même liste, au même format
    anciennes = sorted(citations, key=lambda c: c["annee"], reverse=True)
    lignes = "".join(
        ligne(c["texte"],
              "https://fr.wikisource.org/wiki/" + urllib.parse.quote(c["page"].replace(" ", "_")),
              str(c["annee"]), e(c["reference"]),
              complet=f'{c["texte"]} ({c["reference"]}, {c["annee"]})')
        for c in anciennes
    )
    blocs.append(
        f'<div><h2>{anciennes[0]["annee"]} – {anciennes[-1]["annee"]}</h2>'
        f'<ol class="avant">{lignes}</ol></div>'
    )

    # rythme de l'année écoulée, dit en toutes lettres
    an = sum(1 for t in titres if maintenant - t["quand"] <= dt.timedelta(days=365))
    par_semaine = an / (365 / 7)
    chiffres = ["zéro", "une", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix"]
    if par_semaine >= 2:
        rythme = f"plus de {chiffres[min(int(par_semaine), 10)]} fois par semaine"
    elif par_semaine >= 1:
        rythme = "chaque semaine"
    else:
        rythme = f"{an} fois depuis un an"

    remplacements = {
        "{{RYTHME}}": rythme,
        "{{PLUS_ANCIEN}}": str(anciennes[-1]["annee"]),
        "{{TOTAL}}": nombre(len(titres)),
        "{{PREMIERE_ANNEE}}": str(min(annees)),
        "{{DERNIER_ISO}}": dernier.isoformat(),
        "{{DERNIER_JOUR}}": f"{jour(dernier)} {dernier.year}",
        "{{JOURS_SANS}}": str(max(0, (maintenant.date() - dernier.date()).days)),
        "{{MAJ}}": f"{jour(maintenant)} {maintenant.year} à {maintenant:%H h %M}",
        "{{LISTE}}": "".join(blocs),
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
        json.dumps([{"rang": t["rang"], "titre": t["titre"], "source": t["source"],
                     "lien": t.get("url") or t["lien"], "date": t["date"]} for t in titres],
                   ensure_ascii=False), encoding="utf-8")
    (DIST / ".nojekyll").write_text("")
    print(f"dist/index.html : {len(titres)} titres, {len(page) // 1024} Ko")


if __name__ == "__main__":
    main()
