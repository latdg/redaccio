# =============================================================================
# LOGOTIPS DE LES INSTITUCIONS — La TdG · 07.12.2026
# Baixa de Wikimedia Commons els emblemes dels títols de La TdG redacció i els desa a
# escuts/inst-<clau>.svg, amb l'autor i la llicència a escuts/credits.json (claus «inst-…»).
# Per a cada institució es proven uns noms de fitxer coneguts i, si no hi són, una cerca;
# a credits.json hi queden també els resultats de la cerca, per poder-ne triar un altre a mà.
# =============================================================================
import json, re
from pathlib import Path
import requests

CARPETA = Path(__file__).resolve().parent
API = "https://commons.wikimedia.org/w/api.php"
H = {"User-Agent": "LaTdG-redaccio/1.0 (https://latdg.github.io/redaccio/; latdg@laguait.cat)"}
INSTITUCIONS = {
    "ue": (["Flag of Europe.svg"], "Flag of Europe", ["europe"]),
    "espanya": (["Coat of arms of Spain.svg"], "Coat of arms of Spain", ["spain", "españa"]),
    "diputacio": (["Logotip de la Diputació de Girona.svg", "Diputació de Girona logo.svg", "Logo Diputació de Girona.svg"],
                  "Diputació de Girona logo", ["girona"]),
    "parlament": (["Logotip del Parlament de Catalunya.svg", "Logo Parlament de Catalunya.svg", "Parlament de Catalunya logo.svg"],
                  "Parlament de Catalunya logo", ["parlament"]),
    "congres": (["Logo Congreso de los Diputados.svg", "Congreso de los Diputados logo.svg",
                 "Emblem of the Congress of Deputies of Spain.svg"], "Congreso de los Diputados logo emblema", ["congreso", "congress"]),
    "senat": (["Logo del Senado de España.svg", "Senado de España logo.svg", "Logo Senado de España.svg"],
              "Senado de España logo", ["senado", "senate"]),
}


def info(titol):
    r = requests.get(API, params={"action": "query", "format": "json", "prop": "imageinfo", "titles": "File:" + titol,
                                  "iiprop": "url|extmetadata", "iiextmetadatafilter": "LicenseShortName|Artist"},
                     headers=H, timeout=60)
    r.raise_for_status()
    p = next(iter(r.json()["query"]["pages"].values()))
    return None if "missing" in p or "imageinfo" not in p else p["imageinfo"][0]


def cerca(text):
    r = requests.get(API, params={"action": "query", "format": "json", "list": "search", "srnamespace": 6,
                                  "srsearch": text + " filetype:drawing", "srlimit": 15}, headers=H, timeout=60)
    r.raise_for_status()
    return [x["title"].removeprefix("File:") for x in r.json()["query"]["search"]]


def main():
    cf = CARPETA / "credits.json"
    credits = json.loads(cf.read_text(encoding="utf-8")) if cf.exists() else {}
    for clau, (titols, consulta, paraules) in INSTITUCIONS.items():
        k = "inst-" + clau
        if (CARPETA / f"{k}.svg").exists() and k in credits:
            continue
        trobats = cerca(consulta)
        credits["_cercat_" + k] = trobats
        candidats = titols + [t for t in trobats if t.lower().endswith(".svg") and any(p in t.lower() for p in paraules)]
        for t in candidats:
            ii = info(t)
            if not ii:
                continue
            svg = requests.get(ii["url"], headers=H, timeout=60)
            svg.raise_for_status()
            (CARPETA / f"{k}.svg").write_bytes(svg.content)
            meta = ii.get("extmetadata", {})
            credits[k] = {"fitxer": t, "pagina": ii.get("descriptionurl"),
                          "autor": re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip(),
                          "llicencia": meta.get("LicenseShortName", {}).get("value", "")}
            print(f"{clau}: {t}")
            break
        else:
            print(f"{clau}: no trobat (cerca: {trobats[:5]})")
    cf.write_text(json.dumps(credits, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
