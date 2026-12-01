# Reconeixement de les taules de l'INE per als blocs nous de La TdG dades (01.12.2026).
# Només escriu ine/explora.txt: capçaleres, mides i files dels cinc municipis.
import io
import json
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


def get(url, timeout=300):
    for i in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=timeout)
            return r
        except Exception as e:
            p("  error", e)
            time.sleep(5)
    return None


def operacions():
    r = get("https://servicios.ine.es/wstempus/js/ES/OPERACIONES_DISPONIBLES")
    if not r or r.status_code != 200:
        p("OPERACIONES:", r.status_code if r else None); return
    for o in r.json():
        n = o.get("Nombre", "")
        if re.search(r"Atlas|Nomencl|Censo|Directorio Central|Padr", n, re.I):
            p("OP", o.get("Id"), o.get("Cod_IOE"), o.get("Codigo"), n)


def taules(op, filtre=None, max_=400):
    r = get(f"https://servicios.ine.es/wstempus/js/ES/TABLAS_OPERACION/{op}")
    if not r or r.status_code != 200:
        p(f"TABLAS {op}:", r.status_code if r else None); return
    t = r.json()
    p(f"TABLAS {op}: {len(t)}")
    n = 0
    for x in t:
        s = f"{x.get('Id')} | {x.get('Codigo')} | {x.get('Nombre')}"
        if filtre and not re.search(filtre, s, re.I):
            continue
        p("  T", s); n += 1
        if n >= max_:
            break


def csv(url, nom, maxl=40):
    r = get(url, timeout=600)
    if not r:
        p(nom, "sense resposta"); return
    p(f"== {nom} {url} -> {r.status_code} {len(r.content)} bytes")
    if r.status_code != 200:
        return
    txt = r.content.decode("utf-8-sig", errors="replace")
    ls = txt.splitlines()
    p("  CAP:", ls[0][:400] if ls else "")
    for l in ls[1:4]:
        p("  L:", l[:300])
    n = 0
    for l in ls:
        if MUNS.search(l) or re.search(r"Bisbal d'Empord|Ullastret", l):
            p("  M:", l[:300]); n += 1
            if n >= maxl:
                break
    p("  files:", len(ls))


operacions()
taules(353)                                            # ADRH
taules(463, r"Girona|17 |estudios", 80)                # Cens anual
taules(189)                                            # Nomenclàtor
for t in (30824, 37677, 30832):
    csv(f"https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{t}.csv", f"ADRH {t}", 30)
csv("https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/4721.csv", "DIRCE 4721", 30)
for t in (59531, 59525):
    csv(f"https://www.ine.es/jaxi/files/tpx/es/csv_bdsc/{t}.csv", f"CENS VIV {t}", 20)
SORT.write_text("\n".join(out) + "\n", encoding="utf-8")
