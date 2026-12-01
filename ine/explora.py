# Reconeixement de les taules de l'INE per als blocs nous de La TdG dades (01.12.2026, 2a passada).
# Només escriu ine/explora.txt.
import re
import time
from pathlib import Path

import requests

ARREL = Path(__file__).resolve().parent.parent
SORT = ARREL / "ine" / "explora.txt"
UA = {"User-Agent": "LaTdG-redaccio (https://latdg.github.io/redaccio/)"}
MUNS = re.compile(r"(?<!\d)(17022|17057|17902|17901|17205)(?!\d)")
out = []


def p(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    out.append(s)


def cap(url, n=3000):
    try:
        with requests.get(url, headers=UA, timeout=120, stream=True) as r:
            b = b""
            for ch in r.iter_content(1024):
                b += ch
                if len(b) >= n:
                    break
            return r.status_code, b.decode("utf-8-sig", errors="replace")
    except Exception as e:
        return None, str(e)


def flux(url, nom, filtre, maxl=60):
    p(f"== {nom} {url}")
    try:
        with requests.get(url, headers=UA, timeout=900, stream=True) as r:
            p("  status", r.status_code)
            n = tot = 0
            primera = True
            for l in r.iter_lines(decode_unicode=False):
                l = l.decode("utf-8-sig", errors="replace")
                tot += 1
                if primera:
                    p("  CAP:", l[:300]); primera = False; continue
                if filtre(l):
                    p("  M:", l[:300]); n += 1
                    if n >= maxl:
                        break
            p("  línies llegides:", tot)
    except Exception as e:
        p("  error", e)


# Nomenclàtor
for u in ("https://www.ine.es/nomen2/ficheros.do", "https://www.ine.es/nomen2/index.do"):
    st, t = cap(u, 60000)
    p(f"== NOMEN {u} -> {st}")
    for m in sorted(set(re.findall(r'(?:href|action|src)="([^"]+)"', t)))[:120]:
        p("  link:", m)
    for m in re.findall(r"[^\n]*(?:xls|zip|csv|px|descarg|fichero)[^\n]*", t, re.I)[:40]:
        p("  txt:", m.strip()[:250])

# ADRH: fonts d'ingressos i llindars relatius (només el municipi, sense seccions)
mun_sol = lambda l: bool(re.match(r"(17022|17205) [^;]*;;;", l))
flux("https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/30825.csv", "ADRH fonts 30825", mun_sol, 40)
flux("https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/30829.csv", "ADRH relatius 30829", mun_sol, 60)

# DIRCE: grups d'un municipi petit (Ullastret) i de Forallac, l'any més recent
flux("https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/4721.csv", "DIRCE 4721", lambda l: re.search(r";(17205|17902|17057|17901) [^;]*;[^;]*;2025;", l) is not None, 60)

# Estudis: quina taula provincial és la de Girona
for t in range(66637, 66845, 4):
    st, txt = cap(f"https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{t}.csv", 800)
    ls = txt.splitlines()
    p(f"EST {t} {st} | {ls[0][:150] if ls else ''} | {ls[1][:150] if len(ls) > 1 else ''}")
    time.sleep(0.3)
SORT.write_text("\n".join(out) + "\n", encoding="utf-8")
