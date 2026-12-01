# Reconeixement de les taules de l'INE per als blocs nous de La TdG dades (01.12.2026, 3a passada).
import re
from pathlib import Path

import requests

ARREL = Path(__file__).resolve().parent.parent
SORT = ARREL / "ine" / "explora.txt"
UA = {"User-Agent": "LaTdG-redaccio (https://latdg.github.io/redaccio/)"}
out = []


def p(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    out.append(s)


def flux(url, nom, filtre, maxl=60):
    p(f"== {nom} {url}")
    try:
        with requests.get(url, headers=UA, timeout=900, stream=True) as r:
            p("  status", r.status_code)
            n = 0
            primera = True
            for l in r.iter_lines():
                l = l.decode("utf-8-sig", errors="replace")
                if primera:
                    p("  CAP:", l[:300]); primera = False; continue
                if filtre(l):
                    p("  M:", l[:300]); n += 1
                    if n >= maxl:
                        break
    except Exception as e:
        p("  error", e)


# Nomenclàtor: formulari
r = requests.get("https://www.ine.es/nomen2/index.do", headers=UA, timeout=120)
t = r.text
for m in re.findall(r"<form[^>]*>", t, re.I):
    p("FORM", m[:300])
for m in re.findall(r"<(?:input|select|option|button)[^>]*>", t, re.I)[:150]:
    p("CAMP", m[:200])
for m in re.findall(r"<script[^>]*>(.*?)</script>", t, re.I | re.S):
    if re.search(r"tabla\.do|submit|ajax|\.do", m):
        p("JS", re.sub(r"\s+", " ", m)[:1500])
p("COOKIES", r.cookies.get_dict())

bis = lambda l: l.startswith("17022 ") and ";;;" in l
flux("https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/30832.csv", "ADRH demo 30832 (2024)", lambda l: bis(l) and ";2024;" in l, 20)
flux("https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/66717.csv", "EST Girona 66717", lambda l: re.match(r"17 Girona;(17022|17205)[^;]*;;Total;", l) is not None, 30)
flux("https://www.ine.es/jaxi/files/tpx/es/csv_bdsc/59531.csv", "CENS VIV 59531 Ullastret/Forallac/Cruïlles", lambda l: re.search(r";(17205|17902|17901) ", l) is not None, 20)
cat = lambda l: ("Cataluña" in l or l.startswith("Total Nacional;;")) and "Girona" not in l and "Barcelona" not in l and "Lleida" not in l and "Tarragona" not in l
for tb in (53689, 53688, 53694, 53687):
    flux(f"https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{tb}.csv", f"ADRH agregats {tb}", lambda l: cat(l) and ";2024;" in l, 25)
SORT.write_text("\n".join(out) + "\n", encoding="utf-8")
