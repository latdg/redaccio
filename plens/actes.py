# =============================================================================
# ACTES DELS PLENS DELS AJUNTAMENTS — La TdG redacció · 23.12.2026
#
# Desa a plens/actes.json les darreres actes del Ple dels ajuntaments de la
# llista, per a la línia «Actes del Ple» de la seva fitxa (Administracions
# locals > Premsa). La pàgina de seu-e.cat carrega les actes del conjunt obert
# de l'AOC (Dades obertes dels ens locals); aquí es llegeixen directament d'allà,
# com ja es fa amb les del Consell Comarcal (Apps Script, projecte Correu).
# Si un ens falla, es manté el que ja hi havia.
# El Consorci de les Gavarres no publica les actes al conjunt obert (0 registres,
# 23.12.2026), només a la seva pàgina: a la fitxa hi va l'enllaç a totes les actes.
# Si algun dia hi entren, l'última acta sortirà sola.
# =============================================================================
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

API = "https://dadesobertes.seu-e.cat/api/3/action/datastore_search"
RECURS = "b5d370d0-7916-48b6-8a69-3c7fa62a1467"
WEB = ("https://seu-e.cat/ca/web/{seu}/govern-obert-i-transparencia/accio-de-govern-i-normativa/"
       "accio-de-govern-i-grups-politics/actes-de-ple")
# (codi INE, codi de l'ens, nom, nom a l'adreça de la seu)
ENS = [("17057", "1705770005", "Ajuntament de Corçà", "corca"),
       ("17901", "1790110007", "Ajuntament de Cruïlles, Monells i Sant Sadurní de l'Heura", "cruillesmonellsisantsadurnidelheura"),
       ("17205", "1720570005", "Ajuntament d'Ullastret", "ullastret"),
       ("gavarres", "9813510007", "Consorci de les Gavarres", "consorcigavarres")]
FITXER = Path(__file__).resolve().parent / "actes.json"
CAPCALERES = {"User-Agent": "Mozilla/5.0 (LaTdG-redaccio; latdg@laguait.cat)", "Accept": "application/json"}
SESSIONS = 6


def data_iso(v):
    t = str(v or "").strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return "-".join(m.groups())
    m = re.match(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", t)
    return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}" if m else ""


def consulta(**params):
    r = requests.get(API, params={"resource_id": RECURS, **params}, headers=CAPCALERES, timeout=60)
    r.raise_for_status()
    d = r.json()
    if not d.get("success"):
        raise RuntimeError("resposta inesperada")
    return d["result"]


def llegeix(codi, nom):
    res = consulta(filters=json.dumps({"CODI_ENS": codi}), limit=1000)
    camps = [c["id"] for c in res.get("fields", [])]
    registres = res.get("records", [])
    print(f"{nom} ({codi}): {res.get('total')} registres; camps: {camps}")
    camp_data = next((c for c in camps if c != "_id" and re.search("data", c, re.I)), None)
    registres.sort(key=lambda x: data_iso(x.get(camp_data)), reverse=True)
    for x in registres[:3]:
        print("  mostra:", json.dumps(x, ensure_ascii=False)[:900])
    if not registres:
        q = consulta(q=re.split(r" d(?:e |.)", nom, maxsplit=1)[-1].split(",")[0], limit=3)
        print("  cerca pel nom:", json.dumps(q.get("records", []), ensure_ascii=False)[:1500])
    actes, vistes = [], set()
    for x in registres:
        data = data_iso(x.get(camp_data))
        url = next((str(v).strip() for v in x.values() if re.match(r"https?://", str(v or "").strip())), "")
        # Hi pot haver més d'un ple el mateix dia: es distingeixen per l'enllaç de l'acta.
        if not data or not url or url in vistes:
            continue
        vistes.add(url)
        tipus = str(x.get("TIPUS") or "").strip()
        actes.append({"data": data, "tipus": tipus, "url": url})
    return actes[:SESSIONS]


def main():
    try:
        vell = json.loads(FITXER.read_text(encoding="utf-8"))
    except Exception:
        vell = {}
    ens, errors = {}, 0
    for ine, codi, nom, seu in ENS:
        abans = (vell.get("ens") or {}).get(ine) or {}
        try:
            actes = llegeix(codi, nom)
        except Exception as e:
            errors += 1
            actes = []
            print(f"{nom}: error: {e}")
        ens[ine] = {"nom": nom, "font": WEB.format(seu=seu), "actes": actes or abans.get("actes") or []}
        print(f"  actes: {[(a['data'], a['tipus']) for a in ens[ine]['actes']]}")
    if ens != vell.get("ens"):
        FITXER.write_text(json.dumps({"generat": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ens": ens},
                                     ensure_ascii=False, indent=1), encoding="utf-8")
    if errors == len(ENS):
        sys.exit(1)


if __name__ == "__main__":
    main()
