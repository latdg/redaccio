# =============================================================================
# ACCIDENTS DE TRÀNSIT AMB VÍCTIMES — La TdG · 05.12.2026
# Microdades de la DGT (un registre per accident, anys 2020 en endavant). Desa a
# dades/accidents.json:
#  · la Bisbal d'Empordà: accidents, morts i ferits per any i per mes, separant
#    vies urbanes i interurbanes. La DGT només dona el codi de municipi als que
#    tenen 5.000 habitants o més: Forallac, Corçà, Cruïlles, Monells i Sant
#    Sadurní de l'Heura i Ullastret hi surten com a «municipi de menys de 5.000
#    habitants», sense dir quin.
#  · les carreteres que passen pels nostres municipis (C-66 i C-31, i les GI que
#    hi ha a CARRETERES), dins de la demarcació de Girona, amb el quilòmetre de
#    cada accident, perquè la redacció pugui veure quins són a la nostra zona.
# Es torna a mirar cada mes: la DGT publica un fitxer per any, quan el tanca.
# =============================================================================
import io
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

ARREL = Path(__file__).resolve().parent.parent
SORTIDA = ARREL / "dades" / "accidents.json"
CAP = {"User-Agent": "Mozilla/5.0 (LaTdG-redaccio; https://latdg.github.io/redaccio/)"}
B = "https://www.dgt.es/export/sites/web-DGT/.galleries/downloads/dgt-en-cifras/"
CAMINS = ["24h/", "publicaciones/Ficheros_microdatos_de_accidentalidad_con_victimas/"]
DICCIONARI = B + "24h/Diccionario_Tabla_Accidentes.xlsx"
PROVINCIA = 17
BISBAL = 17022
# Carreteres que passen per la Bisbal d'Empordà, Forallac, Corçà, Cruïlles, Monells i Sant Sadurní de l'Heura i Ullastret.
CARRETERES = ["C-66", "C-31", "GI-642", "GI-643", "GI-644", "GI-651", "GI-652", "GI-653", "GI-660", "GI-662", "GI-664", "GIV-6421", "GIV-6426", "GIV-6541"]
MESOS = ["gener", "febrer", "març", "abril", "maig", "juny", "juliol", "agost", "setembre", "octubre", "novembre", "desembre"]


def baixa(url, timeout=300):
    r = requests.get(url, headers=CAP, timeout=timeout)
    if r.status_code != 200 or len(r.content) < 10000:
        return None
    return r.content


def etiquetes(xl, full):
    """Valor → etiqueta d'un full del diccionari de la DGT."""
    try:
        df = xl[full]
    except KeyError:
        return {}
    res = {}
    for _, f in df.iterrows():
        v, e = f.iloc[0], f.iloc[1]
        if pd.isna(v) or pd.isna(e) or str(v).strip().lower() == "valor":
            continue
        try:
            res[int(float(v))] = str(e).strip()
        except ValueError:
            pass
    return res


def nom_carretera(c):
    c = re.sub(r"\s+", "", str(c or "")).upper()
    return c


def enter(v):
    try:
        return 0 if pd.isna(v) else int(v)
    except (TypeError, ValueError):
        return 0


def main():
    dic = baixa(DICCIONARI)
    xl = pd.read_excel(io.BytesIO(dic), sheet_name=None) if dic else {}
    TIPUS = etiquetes(xl, "TIPO_ACCIDENTE")
    ZONA = etiquetes(xl, "ZONA_AGRUPADA")
    print("zona agrupada:", ZONA)

    anterior = {}
    if SORTIDA.exists():
        try:
            anterior = json.loads(SORTIDA.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            anterior = {}
    anys_vells = {a["any"]: a for a in anterior.get("bisbal", {}).get("anys", [])}

    bisbal_anys, bisbal_mesos, carreteres, llegits = [], {}, {}, []
    any_actual = datetime.now().year
    for a in range(2020, any_actual + 1):
        dades = None
        for cami in CAMINS:
            for ext in ("XLSX", "xlsx"):
                dades = baixa(f"{B}{cami}TABLA_ACCIDENTES_{a % 100:02d}.{ext}")
                if dades:
                    break
            if dades:
                break
        if not dades:
            print(f"· {a}: encara no publicat")
            continue
        df = pd.read_excel(io.BytesIO(dades))
        df.columns = [str(c).strip().upper() for c in df.columns]
        llegits.append(a)
        gi = df[pd.to_numeric(df["COD_PROVINCIA"], errors="coerce") == PROVINCIA]
        mun = pd.to_numeric(gi["COD_MUNICIPIO"], errors="coerce")
        bis = gi[mun == BISBAL]
        zona = pd.to_numeric(bis.get("ZONA_AGRUPADA"), errors="coerce") if "ZONA_AGRUPADA" in bis else None
        etz = {k: v.lower() for k, v in ZONA.items()}
        urb = bis[zona.map(lambda z: "urbana" in etz.get(int(z), "") and "inter" not in etz.get(int(z), "") if pd.notna(z) else False)] if zona is not None else bis.iloc[0:0]
        reg = {
            "any": a,
            "accidents": int(len(bis)),
            "urbans": int(len(urb)),
            "interurbans": int(len(bis) - len(urb)),
            "morts": int(bis["TOTAL_MU30DF"].map(enter).sum()),
            "feritsGreus": int(bis["TOTAL_HG30DF"].map(enter).sum()),
            "feritsLleus": int(bis["TOTAL_HL30DF"].map(enter).sum()),
        }
        bisbal_anys.append(reg)
        for _, f in bis.iterrows():
            k = f"{a}-{enter(f['MES']):02d}"
            bisbal_mesos[k] = bisbal_mesos.get(k, 0) + 1
        # Carreteres de la zona (tota la demarcació, amb el km)
        gi = gi.assign(_c=gi["CARRETERA"].map(nom_carretera))
        for _, f in gi[gi["_c"].isin(CARRETERES)].iterrows():
            km = f.get("KM")
            carreteres.setdefault(f["_c"], []).append({
                "any": a, "mes": enter(f["MES"]),
                "km": None if pd.isna(km) else round(float(km), 1),
                "municipi": "la Bisbal d'Empordà" if enter(f["COD_MUNICIPIO"]) == BISBAL else ("municipi de menys de 5.000 habitants" if enter(f["COD_MUNICIPIO"]) == 0 else str(enter(f["COD_MUNICIPIO"]))),
                "tipus": TIPUS.get(enter(f["TIPO_ACCIDENTE"]), ""),
                "morts": enter(f["TOTAL_MU30DF"]), "greus": enter(f["TOTAL_HG30DF"]), "lleus": enter(f["TOTAL_HL30DF"]),
            })
        print(f"✅ {a}: {len(df)} accidents a Espanya · {len(gi)} a la demarcació · {len(bis)} a la Bisbal")
    if not llegits:
        print("❌ No s'ha pogut llegir cap any de la DGT; es manté el fitxer anterior")
        sys.exit(1)
    # Si un any no s'ha pogut llegir avui però ja el teníem, es conserva.
    fets = {r["any"] for r in bisbal_anys}
    bisbal_anys += [v for k, v in anys_vells.items() if k not in fets]
    bisbal_anys.sort(key=lambda r: r["any"])
    for c in carreteres.values():
        c.sort(key=lambda x: (x["any"], x["mes"], x["km"] or 0), reverse=True)
    sortida = {
        "generat": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "font": "Direcció General de Trànsit, microdades d'accidents amb víctimes",
        "url": "https://www.dgt.es/menusecundario/dgt-en-cifras/dgt-en-cifras-resultados/",
        "nota": "Morts i ferits computats a 30 dies. La DGT només identifica els municipis de 5.000 habitants o més.",
        "anys": sorted(set(llegits) | {r["any"] for r in bisbal_anys}),
        "bisbal": {"anys": bisbal_anys, "mesos": dict(sorted(bisbal_mesos.items()))},
        "carreteres": {k: {"total": len(v), "accidents": v} for k, v in sorted(carreteres.items())},
    }
    SORTIDA.write_text(json.dumps(sortida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"✅ dades/accidents.json: {len(bisbal_anys)} anys de la Bisbal, {sum(len(v) for v in carreteres.values())} accidents a les carreteres de la zona")


if __name__ == "__main__":
    main()
