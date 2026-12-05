#!/usr/bin/env python3
"""Collecte les titres de presse contenant « violence inouïe ».

Sources : flux RSS de recherche de Google Actualités (le plus complet) et de
Bing Actualités (qui donne l'adresse directe des articles).
Les titres retenus sont ajoutés à data/titres.json, jamais retirés.

Usage :
  python3 scripts/collect.py                 collecte courante (derniers titres)
  python3 scripts/collect.py --depuis 2015   rattrapage mois par mois depuis 2015
  python3 scripts/collect.py --bing-seul     Bing seulement
"""
import argparse
import datetime as dt
import email.utils
import json
import pathlib
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

RACINE = pathlib.Path(__file__).resolve().parent.parent
FICHIER = RACINE / "data" / "titres.json"
AGENT = "violenceinouie.com/1.0 (collecte de titres de presse)"

REQUETES = ['intitle:"violence inouïe"', 'intitle:"violences inouïes"']
# (hl, gl, ceid) : éditions francophones de Google Actualités
EDITIONS = [
    ("fr", "FR", "FR:fr"),
    ("fr", "BE", "BE:fr"),
    ("fr", "CH", "CH:fr"),
    ("fr-CA", "CA", "CA:fr"),
]

# « violence inouïe », « violences inouïes », « violence "inouïe" », sans tréma aussi
MOTIF = re.compile(r"violences?[\s  \"'«»“”‘’]{1,4}inou[iï]es?\b", re.I)
EXCLUS = re.compile(r"^\s*commentez sur l.article", re.I)


def normaliser(texte):
    texte = unicodedata.normalize("NFC", texte or "")
    return re.sub(r"\s+", " ", texte).strip()


def cle(titre, source):
    brut = unicodedata.normalize("NFKD", f"{titre}|{source}".lower())
    brut = "".join(c for c in brut if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9|]+", "", brut)


def telecharger(url, attente=90):
    demande = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(demande, timeout=30) as reponse:
            return ET.fromstring(reponse.read())
    except urllib.error.HTTPError as erreur:
        if erreur.code != 429 or not attente:
            raise
        time.sleep(attente)  # le serveur demande de ralentir : une seule nouvelle tentative
        return telecharger(url, attente=0)


def domaine(url):
    hote = urllib.parse.urlparse(url).netloc.lower()
    return hote[4:] if hote.startswith("www.") else hote


def lire_bing(requete):
    """Bing Actualités : moins de titres, mais l'adresse directe de l'article."""
    racine = telecharger("https://www.bing.com/news/search?" + urllib.parse.urlencode(
        {"q": requete, "format": "rss", "setlang": "fr", "cc": "FR",
         "qft": 'sortbydate="1"'}))
    for item in racine.findall("./channel/item"):
        parametres = urllib.parse.parse_qs(
            urllib.parse.urlparse(item.findtext("link") or "").query)
        directe = (parametres.get("url") or [""])[0]
        if not directe.startswith("http"):
            continue
        source = next((normaliser(x.text) for x in item if x.tag.endswith("}Source")), "")
        try:
            date = email.utils.parsedate_to_datetime(item.findtext("pubDate"))
            date = date.astimezone(dt.timezone.utc)
        except (TypeError, ValueError):
            continue
        yield {
            "titre": normaliser(item.findtext("title")),
            "source": source or domaine(directe),
            "site": "https://" + urllib.parse.urlparse(directe).netloc,
            "lien": directe,
            "url": directe,
            "date": date.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }


def lire_flux(requete, edition):
    hl, gl, ceid = edition
    racine = telecharger("https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": requete, "hl": hl, "gl": gl, "ceid": ceid}
    ))
    for item in racine.findall("./channel/item"):
        source_el = item.find("source")
        source = normaliser(source_el.text if source_el is not None else "")
        titre = normaliser(item.findtext("title"))
        if source and titre.endswith(" - " + source):
            titre = titre[: -len(" - " + source)].strip()
        try:
            date = email.utils.parsedate_to_datetime(item.findtext("pubDate"))
            date = date.astimezone(dt.timezone.utc)
        except (TypeError, ValueError):
            continue
        yield {
            "titre": titre,
            "source": source,
            "site": source_el.get("url", "") if source_el is not None else "",
            "lien": normaliser(item.findtext("link")),
            "date": date.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }


def retenir(entree):
    return bool(MOTIF.search(entree["titre"])) and not EXCLUS.search(entree["titre"])


def fenetres_mensuelles(annee_debut):
    aujourd_hui = dt.date.today()
    annee, mois = annee_debut, 1
    while (annee, mois) <= (aujourd_hui.year, aujourd_hui.month):
        debut = dt.date(annee, mois, 1)
        annee, mois = (annee + 1, 1) if mois == 12 else (annee, mois + 1)
        fin = dt.date(annee, mois, 1)
        yield debut, fin


def main():
    analyse = argparse.ArgumentParser()
    analyse.add_argument("--depuis", type=int, help="année de début du rattrapage")
    analyse.add_argument("--bing-seul", action="store_true",
                         help="n'interroger que Bing (quand Google demande de ralentir)")
    options = analyse.parse_args()

    existants = json.loads(FICHIER.read_text("utf-8")) if FICHIER.exists() else []
    connus = {cle(e["titre"], e["source"]) for e in existants}
    vus_le = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if options.depuis:
        appels = [
            (f"{r} after:{debut - dt.timedelta(days=1)} before:{fin}", EDITIONS[0])
            for debut, fin in fenetres_mensuelles(options.depuis)
            for r in REQUETES[:1]
        ]
    else:
        editions = ["bing"] if options.bing_seul else EDITIONS + ["bing"]
        appels = [(r, e) for r in REQUETES for e in editions]

    def cle_site(e):
        return cle(e["titre"], domaine(e.get("site", "")))

    par_site = {cle_site(e): e for e in existants}
    ajoutes, echecs, directs = 0, 0, 0
    google_refuse = False
    for requete, edition in appels:
        if google_refuse and edition != "bing" and not options.depuis:
            echecs += 1  # inutile d'insister pendant ce passage, le suivant réessaiera
            continue
        try:
            entrees = list(lire_bing(requete) if edition == "bing" else lire_flux(requete, edition))
        except Exception as erreur:  # un flux en panne ne doit pas bloquer les autres
            echecs += 1
            print(f"échec {requete} [{edition if edition == 'bing' else edition[2]}] : {erreur}",
                  file=sys.stderr)
            google_refuse = google_refuse or edition != "bing"
            time.sleep(5)
            continue
        nouveaux = 0
        for entree in entrees:
            if not retenir(entree):
                continue
            identifiant = cle(entree["titre"], entree["source"])
            jumeau = par_site.get(cle_site(entree))
            if jumeau is not None:
                if entree.get("url") and not jumeau.get("url"):
                    jumeau["url"] = entree["url"]
                    directs += 1
                continue
            if identifiant in connus:
                continue
            connus.add(identifiant)
            par_site[cle_site(entree)] = entree
            entree["vu_le"] = vus_le
            existants.append(entree)
            nouveaux += 1
        ajoutes += nouveaux
        if options.depuis:
            print(f"{requete.split('after:')[1]} : {len(entrees)} lus, {nouveaux} nouveaux",
                  flush=True)
        time.sleep(10 if options.depuis else 1.5)

    existants.sort(key=lambda e: e["date"], reverse=True)
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    FICHIER.write_text(
        json.dumps(existants, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print(f"{ajoutes} titres ajoutés, {directs} adresses directes trouvées, "
          f"{len(existants)} au total, {echecs} flux en échec")
    if echecs == len(appels):
        sys.exit(1)


if __name__ == "__main__":
    main()
