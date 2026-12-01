# =============================================================================
# DADES DE L'INE PER A LA TdG DADES — La TdG · 01.12.2026
# dades/ine.json, amb un apartat per bloc:
#   renda      Atlas de Distribució de la Renta dels Llars (ADRH): renda, Gini,
#              P80/P20, pobresa relativa (mediana estatal), fonts d'ingressos i
#              seccions censals. Taules 30824, 37677, 30829, 30825 i 30832 (població);
#              Catalunya i Espanya, 53689, 53688, 53694 i 53687.
#   estudis    Cens anual de població: nivell de formació assolit (15 anys i més),
#              taules provincials 66637…66841 (cada 4).
#   habitatges Cens de població i habitatges 2021: habitatges segons el consum
#              elèctric (59531) i principals o no principals (59525).
#   empreses   DIRCE: empreses per municipi i activitat principal (4721).
#   nuclis     Nomenclàtor: població per unitat poblacional (formulari nomen2).
# La posició de cada municipi es calcula entre tots els municipis de Catalunya i
# d'Espanya amb dada. Cada apartat va per separat: si un falla, es manté el de la
# revisió anterior. Cada dilluns; també a mà.
# =============================================================================
import csv
import io
import json
import os
import re
import time
import traceback
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import requests

ARREL = Path(__file__).resolve().parent.parent
SORTIDA = ARREL / "dades" / "ine.json"
REGISTRE = ARREL / "ine" / "registre.txt"
TMP = Path("/tmp/ine")
TMP.mkdir(exist_ok=True)
UA = {"User-Agent": "LaTdG-redaccio (https://latdg.github.io/redaccio/)"}
MUNS = ["17022", "17902", "17057", "17901", "17205"]
CAT = ("08", "17", "25", "43")
T3 = "https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{}.csv"
TPX = "https://www.ine.es/jaxi/files/tpx/es/csv_bdsc/{}.csv"
FITXA = "https://www.ine.es/jaxiT3/Tabla.htm?t={}"
log = []
POBL = {}   # població de l'ADRH (darrer any), per a les empreses per 1.000 habitants


def p(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    log.append(s)


def baixa(url, nom):
    desti = TMP / nom
    for intent in range(4):
        try:
            with requests.get(url, headers=UA, timeout=900, stream=True) as r:
                r.raise_for_status()
                with open(desti, "wb") as f:
                    for ch in r.iter_content(1 << 20):
                        f.write(ch)
            if desti.stat().st_size > 100:
                return desti
        except Exception as e:
            p(f"  {nom}: intent {intent + 1} fallit ({e})")
            time.sleep(20 * (intent + 1))
    raise RuntimeError(f"no s'ha pogut baixar {url}")


def files(url, nom):
    """Files del CSV de l'INE com a diccionaris (capçalera -> valor)."""
    with open(baixa(url, nom), encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            yield r


def num(s):
    s = (s or "").strip().strip('"')
    if s in ("", ".", "..", "-"):
        return None
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def codi(s):
    m = re.match(r"\s*(\d{5})\b", s or "")
    return m.group(1) if m else None


def posicio(valors, c, ambit):
    """Posició (1 = el valor més alt) entre els municipis de l'àmbit amb dada."""
    v = valors.get(c)
    if v is None:
        return None
    llista = [x for k, x in valors.items() if x is not None and (ambit == "esp" or k[:2] in CAT)]
    return [1 + sum(1 for x in llista if x > v), len(llista)]


def posicions(valors, codis=MUNS):
    return {c: {"cat": posicio(valors, c, "cat"), "esp": posicio(valors, c, "esp")} for c in codis if valors.get(c) is not None}


def arrod(v, d=1):
    return None if v is None else round(v, d)


# -----------------------------------------------------------------------------
# RENDA (ADRH)
# -----------------------------------------------------------------------------
IND_RENDA = {"Renta neta media por persona": "persona", "Renta neta media por hogar": "llar",
             "Mediana de la renta por unidad de consumo": "medianaUC", "Media de la renta por unidad de consumo": "mitjanaUC"}
IND_DESIG = {"Índice de Gini": "gini", "Distribución de la renta P80/P20": "p80p20"}
IND_LLIND = {"por debajo 40%": "sota40", "por debajo 50%": "sota50", "por debajo 60%": "sota60",
             "por encima 140%": "sobre140", "por encima 160%": "sobre160", "por encima 200%": "sobre200"}
FONTS = {"salario": "salaris", "pensiones": "pensions", "prestaciones por desempleo": "atur",
         "otras prestaciones": "altresPrestacions", "otros ingresos": "altresIngressos"}


def llindar(t):
    for k, v in IND_LLIND.items():
        if k in t:
            return v
    return None


def font(t):
    t = t.replace("Fuente de ingreso:", "").strip().lower()
    return FONTS.get(t)


def renda():
    mun = defaultdict(lambda: defaultdict(dict))      # c -> indicador -> any -> valor
    seccions = defaultdict(lambda: defaultdict(dict))  # c -> secció -> indicador -> valor (darrer any)
    tots = defaultdict(lambda: defaultdict(dict))     # indicador -> any -> c -> valor (tots els municipis)
    noms = {}

    def llegeix(taula, col_ind, clau, filtre=None):
        darrer = 0
        for r in files(T3.format(taula), f"{taula}.csv"):
            if filtre and not filtre(r):
                continue
            k = clau(r[col_ind])
            if not k:
                continue
            c = codi(r["Municipios"])
            if not c:
                continue
            any_ = int(r["Periodo"])
            v = num(r["Total"])
            if r["Distritos"] or r["Secciones"]:
                if r["Secciones"] and c in MUNS:
                    seccions[c][r["Secciones"].strip()].setdefault(k, {})[any_] = v
                continue
            noms[c] = r["Municipios"][6:].strip()
            tots[k][any_][c] = v
            if c in MUNS:
                mun[c][k][any_] = v
            darrer = max(darrer, any_)
        p(f"  ADRH {taula}: darrer any {darrer}")

    llegeix(30824, "Indicadores de renta media", lambda t: IND_RENDA.get(t.strip()))
    llegeix(37677, "Indicadores de renta media", lambda t: IND_DESIG.get(t.strip()))
    llegeix(30829, "Distribución de la renta por unidad de consumo", llindar, lambda r: r["Sexo"] == "Total")
    llegeix(30825, "Distribución por fuente de ingresos", font)
    llegeix(30832, "Indicadores demográficos", lambda t: "poblacio" if t.strip() == "Población" else None)

    darrer = max(tots["persona"])
    # Agregats (Catalunya i Espanya)
    ref = {"cat": {}, "esp": {}}

    def agregat(taula, col_ind, clau, filtre=None):
        for r in files(T3.format(taula), f"{taula}.csv"):
            if filtre and not filtre(r):
                continue
            k = clau(r[col_ind])
            if not k or int(r["Periodo"]) != darrer or r["Provincias"] or r["Islas"]:
                continue
            ccaa = r["Comunidades y Ciudades Autónomas"].strip()
            if not ccaa:
                ref["esp"][k] = num(r["Total"])
            elif "Cataluña" in ccaa:
                ref["cat"][k] = num(r["Total"])

    agregat(53689, "Indicadores de renta media", lambda t: IND_RENDA.get(t.strip()))
    agregat(53688, "Indicadores de renta media", lambda t: IND_DESIG.get(t.strip()))
    agregat(53694, "Distribución de la renta por unidad de consumo", llindar, lambda r: r["Sexo"] == "Total")
    agregat(53687, "Distribución por fuente de ingresos", font)

    sortida = {}
    for c in MUNS:
        d = mun.get(c, {})
        if not d:
            continue
        ult = {k: s.get(darrer) for k, s in d.items()}
        serie = {k: [[a, s[a]] for a in sorted(s)] for k, s in d.items()}
        sec = []
        for nom, ind in seccions.get(c, {}).items():
            fila = {"nom": nom}
            for k in ("persona", "sota60", "gini"):
                if k in ind and darrer in ind[k]:
                    fila[k] = ind[k][darrer]
            if len(fila) > 1:
                sec.append(fila)
        sec.sort(key=lambda x: x["nom"])
        sortida[c] = {"nom": noms.get(c), "darrer": ult, "serie": serie, "seccions": sec}
    rank = {k: posicions(tots[k][darrer]) for k in ("persona", "llar", "medianaUC", "gini", "p80p20", "sota60", "sobre200", "pensions", "salaris")}
    POBL.clear()
    POBL.update({c: v for c, v in tots["poblacio"].get(max(tots["poblacio"]), {}).items() if v})
    p(f"  Renda: {len(sortida)} municipis, any {darrer}")
    return {"poblacio": {c: POBL.get(c) for c in MUNS}, "any": darrer, "municipis": sortida, "posicions": rank, "referencia": ref,
            "fonts": [FITXA.format(t) for t in (30824, 37677, 30829, 30825)]}


# -----------------------------------------------------------------------------
# NIVELL D'ESTUDIS (Cens anual)
# -----------------------------------------------------------------------------
NIVELLS = {"Educación primaria e inferior": "primaria",
           "Primera etapa de Educación Secundaria y similar": "eso",
           "Segunda etapa de Educación Secundaria y Educación Postsecundaria no Superior": "batxFp",
           "Educación superior": "superior", "Total": "total"}


def estudis():
    mun = defaultdict(lambda: defaultdict(dict))    # c -> any -> nivell -> n (Total sexes)
    sexe = defaultdict(lambda: defaultdict(dict))   # c -> sexe -> nivell -> n (darrer any, després)
    prov = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))  # àmbit -> any -> nivell
    sup = defaultdict(dict)                          # any -> c -> % superior
    tot_m = defaultdict(lambda: defaultdict(dict))
    for t in range(66637, 66845, 4):
        try:
            for r in files(T3.format(t), f"{t}.csv"):
                if r["Secciones"]:
                    continue
                n = NIVELLS.get(r["Nivel de formación alcanzado"].strip())
                v = num(r["Total"])
                if not n or v is None:
                    continue
                any_ = int(r["Periodo"])
                pc = r["Provincias"][:2]
                c = codi(r["Municipios"])
                if r["Sexo"] != "Total":
                    if c in MUNS:
                        sexe[c][(any_, r["Sexo"])][n] = v
                    continue
                if c:
                    tot_m[any_][c] = tot_m[any_].get(c) or {}
                    tot_m[any_][c][n] = v
                    if c in MUNS:
                        mun[c][any_][n] = v
                else:
                    prov["esp"][any_][n] += v
                    if pc in CAT:
                        prov["cat"][any_][n] += v
        except Exception as e:
            p(f"  estudis {t}: {e}")
    darrer = max(tot_m)
    for any_, d in tot_m.items():
        for c, x in d.items():
            if x.get("total") and x.get("superior") is not None:
                sup[any_][c] = x["superior"] / x["total"] * 100
    pct = lambda x: {k: arrod(x[k] / x["total"] * 100) for k in ("primaria", "eso", "batxFp", "superior") if x.get("total") and x.get(k) is not None}
    sortida = {}
    for c in MUNS:
        if c not in mun:
            continue
        anys = sorted(mun[c])
        ult = mun[c][darrer]
        sx = {}
        for s, cl in (("Hombres", "homes"), ("Mujeres", "dones")):
            x = sexe[c].get((darrer, s))
            if x and x.get("total") and x.get("superior") is not None:
                sx[cl] = arrod(x["superior"] / x["total"] * 100)
        sortida[c] = {"poblacio15": ult.get("total"), "nombre": {k: ult.get(k) for k in ("primaria", "eso", "batxFp", "superior")},
                      "percent": pct(ult), "superiorSexe": sx,
                      "serieSuperior": [[a, arrod(mun[c][a]["superior"] / mun[c][a]["total"] * 100)] for a in anys if mun[c][a].get("total") and mun[c][a].get("superior") is not None]}
    ref = {k: pct(v[darrer]) for k, v in prov.items()}
    p(f"  Estudis: {len(sortida)} municipis, any {darrer}, {len(tot_m[darrer])} municipis a Espanya")
    return {"any": darrer, "municipis": sortida, "posicions": {"superior": posicions(sup[darrer])}, "referencia": ref,
            "fonts": [FITXA.format(66717)]}


# -----------------------------------------------------------------------------
# HABITATGES SEGONS EL CONSUM ELÈCTRIC (Cens 2021)
# -----------------------------------------------------------------------------
CONSUM = {"Viviendas totales": "total", "Viviendas vacías": "buits", "Mediana consumo anual": "mediana",
          "Viviendas con bajo consumo": "baixConsum", "Viviendas de uso esporádico": "esporadic"}


def habitatges():
    d = defaultdict(dict)
    ref = {"cat": {}, "esp": {}}
    for r in files(TPX.format(59531), "59531.csv"):
        k = CONSUM.get(r["Consumo eléctrico"].strip())
        if not k:
            continue
        v = num(r["Total"])
        c = codi(r["Municipios"])
        if c:
            d[c][k] = v
        elif not r["Provincias"]:
            if not r["Comunidades y Ciudades Autónomas"]:
                ref["esp"][k] = v
            elif "Cataluña" in r["Comunidades y Ciudades Autónomas"]:
                ref["cat"][k] = v
    princ = defaultdict(dict)
    for r in files(TPX.format(59525), "59525.csv"):
        t = r["Tipo de vivienda (principal o no)"].strip()
        k = {"Total": "total", "Vivienda principal": "principals", "Vivienda no principal": "noPrincipals"}.get(t)
        c = codi(r["Municipios"])
        if k and c:
            princ[c][k] = num(r["Total"])
        elif k and not r["Municipios"].strip():
            ref["esp"]["np_" + k] = num(r["Total"])
    pc = lambda x, k: arrod(x[k] / x["total"] * 100) if x.get("total") and x.get(k) is not None else None
    buits = {c: pc(x, "buits") for c, x in d.items()}
    nopr = {c: pc(x, "noPrincipals") for c, x in princ.items()}
    sortida = {}
    for c in MUNS:
        x, y = d.get(c), princ.get(c)
        if not x and not y:
            continue
        o = {}
        if x:
            o["consum"] = {k: x.get(k) for k in CONSUM.values()}
            o["consum"].update({"pctBuits": pc(x, "buits"), "pctEsporadic": pc(x, "esporadic"), "pctBaix": pc(x, "baixConsum")})
        if y:
            o["principals"] = {**y, "pctNoPrincipals": pc(y, "noPrincipals")}
        sortida[c] = o
    for a in ("cat", "esp"):
        x = ref[a]
        if x.get("total"):
            x.update({"pctBuits": pc(x, "buits"), "pctEsporadic": pc(x, "esporadic")})
    if ref["esp"].get("np_total"):
        ref["esp"]["pctNoPrincipals"] = arrod(ref["esp"]["np_noPrincipals"] / ref["esp"]["np_total"] * 100)
    p(f"  Habitatges: {len(sortida)} municipis; consum per a {len(d)} municipis d'Espanya")
    return {"data": "2021-01-01", "municipis": sortida, "referencia": ref,
            "posicions": {"buits": posicions(buits), "noPrincipals": posicions(nopr)},
            "fonts": ["https://www.ine.es/jaxi/Tabla.htm?tpx=59531", "https://www.ine.es/jaxi/Tabla.htm?tpx=59525"]}


# -----------------------------------------------------------------------------
# EMPRESES PER ACTIVITAT (DIRCE)
# -----------------------------------------------------------------------------
GRUPS = {"Total": "total", "Industria": "industria", "F Construcción": "construccio",
         "Comercio, transporte y hostelería": "comerc", "J Información y comunicaciones": "informacio",
         "K Actividades financieras y de seguros": "financeres", "L Actividades inmobiliarias": "immobiliaries",
         "MN Actividades profesionales y técnicas": "professionals", "Educación, sanidad y servicios sociales": "educacioSanitat",
         "Otros servicios personales": "altresServeis", "Total servicios": "serveis"}


def empreses(pobl):
    mun = defaultdict(lambda: defaultdict(dict))
    tot = defaultdict(dict)       # any -> c -> total
    ref = {"cat": defaultdict(lambda: defaultdict(float)), "esp": defaultdict(dict)}
    for r in files(T3.format(4721), "4721.csv"):
        g = GRUPS.get(r["Grupos CNAE"].strip())
        if not g:
            continue
        v = num(r["Total"])
        any_ = int(r["Periodo"])
        c = codi(r["Municipios"])
        if c:
            if g == "total" and v is not None:
                tot[any_][c] = v
            if c in MUNS:
                mun[c][any_][g] = v
        elif r["Provincias"].strip():
            if r["Provincias"][:2] in CAT and v is not None:
                ref["cat"][any_][g] += v
        else:
            ref["esp"][any_][g] = v
    darrer = max(tot)
    sortida = {}
    for c in MUNS:
        if c not in mun:
            continue
        sortida[c] = {"grups": mun[c][darrer], "serie": [[a, mun[c][a].get("total")] for a in sorted(mun[c]) if mun[c][a].get("total") is not None]}
        if pobl.get(c):
            sortida[c]["per1000"] = arrod(mun[c][darrer]["total"] / pobl[c] * 1000) if mun[c][darrer].get("total") else None
    per1000 = {c: v / pobl[c] * 1000 for c, v in tot[darrer].items() if pobl.get(c)}
    p(f"  Empreses: {len(sortida)} municipis, any {darrer}")
    return {"any": darrer, "municipis": sortida,
            "referencia": {"cat": dict(ref["cat"][darrer]), "esp": dict(ref["esp"][darrer])},
            "posicions": {"per1000": posicions(per1000)}, "fonts": [FITXA.format(4721)]}


# -----------------------------------------------------------------------------
# NOMENCLÀTOR: població per unitat poblacional (formulari de nomen2, cerca avançada)
# -----------------------------------------------------------------------------
TIPUS_UP = {"M": "municipi", "EC": "entitat col·lectiva", "ES": "entitat singular", "NUC": "nucli", "DIS": "disseminat"}


def neteja(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()


MINUSC = {"de", "del", "dels", "la", "les", "el", "els", "i", "d'", "l'", "a", "en"}


def nom_ca(nom):
    """«BORDETA (LA)» -> «La Bordeta»; «*DISEMINADO* X» -> disseminat; accents que l'INE perd."""
    nom = nom.replace("*DISEMINADO*", "").strip()
    nom = re.sub(r"\bCRUILLES\b", "CRUÏLLES", nom)
    art = ""
    m = re.match(r"^(.*?)\s*\((LA|EL|LES|ELS|L'|DE LA|DE LES|DEL|DELS|DE L')\)$", nom)
    if m:
        nom, art = m.group(1), m.group(2)
    paraules = []
    for i, w in enumerate(re.split(r"(\s+|(?<=')|-)", nom.lower())):
        if not w or w.isspace() or w == "-":
            paraules.append(w)
            continue
        paraules.append(w if (i and w in MINUSC) else w[:1].upper() + w[1:])
    nom = "".join(paraules)
    nom = re.sub(r"\bD'(\w)", lambda x: "d'" + x.group(1).upper(), nom) if not nom.startswith("D'") else nom
    nom = re.sub(r"\(([^)]+)\)", lambda x: "(" + x.group(1)[:1].upper() + x.group(1)[1:] + ")", nom)
    if art:
        a = art.lower()
        nom = (a if a.endswith("'") else a + " ") + nom
        nom = nom[:1].upper() + nom[1:]
    return nom


def taula_nomen(html):
    """Files de la taula del Nomenclàtor: codi, nom, tipus i població per any."""
    i = html.find('id="tablaDatos"')
    if i < 0:
        return [], []
    t = html[i:html.find("</table>", i)]
    anys = re.findall(r'class="cabtab" id="(\d{4})"', t)
    files_ = []
    for tr in re.findall(r"<tr>(.*?)</tr>", t[t.find("<tbody"):], re.S):
        ths = [neteja(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", tr, re.S)]
        tds = [num(neteja(x)) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(ths) < 5 or not tds:
            continue
        pobl = {a: tds[3 * k] for k, a in enumerate(anys) if 3 * k < len(tds)}
        files_.append({"mun": ths[1][:3], "codi": ths[2].replace(" ", ""), "nom": ths[3], "tipus": ths[4], "poblacio": pobl})
    return anys, files_


def nuclis():
    s = requests.Session()
    s.headers.update(UA)
    idx = s.get("https://www.ine.es/nomen2/index.do", timeout=120).text
    sel = re.search(r'<select[^>]*name="poblacion_op".*?</select>', idx, re.S)
    ops = re.findall(r'<option([^>]*)value="([^"]*)"[^>]*>([^<]*)', sel.group(0)) if sel else []
    p(f"  Nomenclàtor: operacions {[(v, t.strip()) for _, v, t in ops]}")
    op = next((v for a, v, _ in ops if "selected" in a), ops[0][1] if ops else "")
    anys_ok = ["2025", "2024"]
    prova = {}
    # Identificador intern de cada municipi (el formulari el demana a municipios.json)
    llista = s.post("https://www.ine.es/nomen2/municipios.json", data={"p": "17"}, timeout=120).json()
    ids = {str(x.get("codprov", "")).zfill(2) + str(x.get("codmuni", "")).zfill(3): x.get("id") for x in llista}
    prova["ids"] = {c: ids.get(c) for c in MUNS}
    p(f"  Nomenclàtor: {len(llista)} municipis de Girona; identificadors {prova['ids']}")
    dades = [("accion", "busquedaAvanzada"), ("entidad_amb", "T"), ("comunidad", "09"), ("provincias", "17"),
             ("desagregacion", "S"), ("poblacion_amb", "T"), ("poblacion_op", op), ("poblacion_txt", ""), ("poblacion_txt_max", "")]
    dades += [("municipios", str(ids[c])) for c in MUNS if ids.get(c) is not None]
    dades += [("anios", a) for a in anys_ok]
    r = s.post("https://www.ine.es/nomen2/tabla.do", data=dades, timeout=180)
    anys, fl = taula_nomen(r.text)
    prova["consulta"] = {"status": r.status_code, "files": len(fl), "mostra": fl[:8]}
    p(f"  Nomenclàtor: {r.status_code}, {len(fl)} files")
    if not (len({f["mun"] for f in fl}) >= 4 and len(fl) > 10):
        # Diagnosi: scripts del formulari i resposta de l'última prova
        idx = s.get("https://www.ine.es/nomen2/index.do", timeout=120).text
        prova["scripts"] = [m[:200] for m in re.findall(r"<script[^>]*src=[\"']([^\"']+)", idx)]
        prova["inline"] = [re.sub(r"\s+", " ", m)[:4000] for m in re.findall(r"<script(?![^>]*src)[^>]*>(.*?)</script>", idx, re.S) if "schema.org" not in m]
        for src in prova["scripts"]:
            if "nomen" in src or src.startswith("js/") or src.startswith("/nomen2"):
                try:
                    prova.setdefault("js", {})[src] = re.sub(r"\s+", " ", s.get(requests.compat.urljoin("https://www.ine.es/nomen2/index.do", src), timeout=60).text)[:12000]
                except Exception as e:
                    prova.setdefault("js", {})[src] = str(e)
        prova["resposta"] = neteja(re.sub(r"<script.*?</script>|<style.*?</style>", "", r.text, flags=re.S))[:3000]
        (ARREL / "ine" / "nomenclator-prova.json").write_text(json.dumps(prova, ensure_ascii=False, indent=1), encoding="utf-8")
        raise RuntimeError("el Nomenclàtor no ha tornat les unitats poblacionals")
    sortida = {}
    for c in MUNS:
        u = [f for f in fl if f["mun"] == c[2:]]
        if u:
            sortida[c] = [{"codi": f["codi"], "nom": nom_ca(f["nom"]), "tipus": f["tipus"], "poblacio": f["poblacio"]} for f in u]
    p(f"  Nuclis: {sum(len(v) for v in sortida.values())} unitats en {len(sortida)} municipis")
    prova_f = ARREL / "ine" / "nomenclator-prova.json"
    if prova_f.exists():
        prova_f.unlink()
    return {"anys": [int(a) for a in anys], "municipis": sortida, "fonts": ["https://www.ine.es/nomen2/index.do"]}


def main():
    try:
        abans = json.loads(SORTIDA.read_text(encoding="utf-8"))
    except Exception:
        abans = {}
    nou = {"generat": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    nomes = [x for x in os.environ.get("NOMES", "").split(",") if x]
    for clau, fun in (("renda", renda), ("estudis", estudis), ("habitatges", habitatges), ("empreses", lambda: empreses(POBL)), ("nuclis", nuclis)):
        if nomes and clau not in nomes:
            if clau in abans:
                nou[clau] = abans[clau]
            continue
        p(f"== {clau}")
        try:
            nou[clau] = fun()
        except Exception as e:
            p(f"  ERROR {clau}: {e}")
            traceback.print_exc()
            if clau in abans:
                nou[clau] = abans[clau]
    SORTIDA.write_text(json.dumps(nou, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    REGISTRE.write_text("\n".join(log) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
