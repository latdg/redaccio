# OpenInfraES per a La TdG dades — La TdG · 21.12.2026
# Llegeix les capes publicades per OpenInfraES (github.com/Ntizar/OpenInfraES,
# datos abiertos sense clau) i en desa a dades/openinfra.json només el que toca
# els cinc municipis de referència:
#   nitrats als pous, depuradora i abocaments, risc d'inundació del Daró,
#   emissions i generació de la indústria, cobertura de 100 Mbps, intensitat
#   de trànsit, parc de vehicles i conductors, contractes laborals i incendis.
# Cada capa porta l'organisme que produeix la dada (no l'agregador), la data i
# la llicència. Si una capa no es pot baixar, es conserva la de l'última vegada.
# Per provar-ho amb una còpia local del repo d'OpenInfraES:
#   OPENINFRA_LOCAL=/camí/OpenInfraES/datos python openinfra/openinfra.py
import html
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ARREL = Path(__file__).resolve().parent.parent
SORTIDA = ARREL / "dades" / "openinfra.json"
BASE = "https://raw.githubusercontent.com/Ntizar/OpenInfraES/main/datos/"
LOCAL = os.environ.get("OPENINFRA_LOCAL")

MUNS = ["17022", "17902", "17057", "17901", "17205"]


def net(t):
    t = html.unescape(str(t or ""))
    t = unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def codi(nom):
    """Codi INE d'un nom de municipi tal com l'escriuen les fonts."""
    n = net(nom)
    if not n:
        return None
    if "bisbal" in n and ("emporda" in n):
        return "17022"
    if n.startswith("corca") or n == "corca":
        return "17057"
    if "forallac" in n:
        return "17902"
    if "cruilles" in n:
        return "17901"
    if "ullastret" in n:
        return "17205"
    return None


def llegeix(fitxer):
    if LOCAL:
        p = Path(LOCAL) / fitxer
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    import requests
    r = requests.get(BASE + fitxer, timeout=180, headers={"User-Agent": "LaTdG-dades"})
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


def recibo(capa):
    try:
        return llegeix(capa + "_recibo.json") or {}
    except Exception:
        return {}


def props(capa):
    d = llegeix(capa + ".geojson")
    if not d or "features" not in d:
        raise RuntimeError(f"{capa}: sense objectes")
    return [f.get("properties") or {} for f in d["features"]]


def num(v):
    try:
        if v is None or str(v).strip() == "":
            return None
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def ent(v):
    x = num(v)
    return None if x is None else int(round(x))


def info(capa, organisme, nota=""):
    r = recibo(capa)
    # Quan es va consultar la font (no el període de la dada, que va a cada fitxa).
    data = next((str(r[k]) for k in ("descargado", "fecha", "sellado") if re.match(r"\d{4}-\d{2}-\d{2}", str(r.get(k) or ""))), "")
    return {"organisme": organisme, "llicencia": r.get("licencia", ""), "data": str(data)[:10], "nota": nota}


# --- Cada bloc ---------------------------------------------------------------

NOMS_POUS = {
    "POU VULPELLAC - AJMT LA BISBAL I FORALLAC": "Pou de Vulpellac (Ajuntaments de la Bisbal d'Empordà i de Forallac)",
}


def nom_pou(t):
    t = str(t or "").strip()
    return NOMS_POUS.get(t) or llera_ca(t)[:1].upper() + llera_ca(t)[1:]


def nitrats():
    m = {c: [] for c in MUNS}
    for p in props("nitratos_aguasubterraneas"):
        c = codi(p.get("municipio"))
        if not c:
            continue
        m[c].append({
            "nom": nom_pou(p.get("nombre")), "masa": p.get("masa"), "mitjana": num(p.get("nitratos_mg_l")),
            "maxim": num(p.get("maximo_mg_l")), "tendencia": num(p.get("tendencia")),
            "profunditat": num(p.get("profundidad_m")), "vulnerable": bool(p.get("zona_vulnerable")),
            "abastament": bool(p.get("abastecimiento")),
        })
    return {"municipis": m, "font": info("nitratos_aguasubterraneas", "MITECO, Direcció General de l'Aigua",
                                         "Mitjanes del 2023 de la xarxa de control de nitrats.")}


# Titulars que són empreses o administracions: la resta (persones) no es publica amb nom.
RX_ENTITAT = re.compile(r"(\b(S\.?L\.?U?|S\.?A\.?U?|SCCL|SAT|SLL)\b|\b(AJUNTAMENT|AYUNTAMIENTO|CONSELL|CONSORCI|OFICINA|DIRECCI|"
                        r"DEPARTAMENT|GENERALITAT|ASSOCIACI|FUNDACI|COMUNITAT|AG[EÈ]NCIA|MANCOMUNITAT|COOPERATIVA|EMPRESA))", re.I)


def titular(t):
    t = str(t or "").strip()
    return t if t and RX_ENTITAT.search(t) else "Persona física"


ACTIVITAT_CA = {
    "Fabricación de productos cerámicos refractarios": "Fabricació de productes ceràmics refractaris",
    "Fabricación de ladrillos, tejas y productos de tierras cocidas para la construcción": "Fabricació de maons, teules i productes de terra cuita per a la construcció",
    "Fabricación de artículos cerámicos de uso doméstico y ornamental": "Fabricació d'articles ceràmics d'ús domèstic i ornamental",
    "Explotación de caballos y otros equinos": "Explotació de cavalls i altres equins",
}
MINUS = {"de", "d", "del", "dels", "en", "la", "les", "el", "els", "i"}


def llera_ca(t):
    t = str(t or "").replace("´", "'").strip()
    if not t or t in ("OTRO",):
        return ""
    paraules = re.split(r"(\s+|')", t.lower())
    out = []
    for i, w in enumerate(paraules):
        out.append(w if (w in MINUS or i == 0 or not w.strip() or w == "'") else w.capitalize())
    r = "".join(out)
    return r.replace("Daro", "Daró")


TIPUS_CA = {"URBANO": "Urbà", "INDUSTRIAL": "Industrial"}
CARAC_CA = {
    "< 250 h.e.": "menys de 250 habitants equivalents",
    "Sin h.e. asociados": "sense habitants equivalents associats",
    "Clase 1 (riesgo contaminante bajo)": "classe 1 (risc contaminant baix)",
    "Con sustancias peligrosas": "amb substàncies perilloses",
}


def depuracio():
    edar = None
    for p in props("irewater_hib_edar"):
        if codi(p.get("municipio")) == "17022":
            edar = {
                "codi": p.get("codigo"), "capacitat": ent(p.get("capacidad")), "carrega": ent(p.get("qentrada_he")),
                "impacte": {"Impacto Nulo": "nul", "Bajo Impacto": "baix", "Impacto Moderado": "moderat", "Alto Impacto": "alt"}.get(
                    p.get("indice_impacto_hidrologico"), p.get("indice_impacto_hidrologico")), "volumReutilitzable": ent(p.get("volumen_reutilizable_m3")),
                "superficieAbastible": num(p.get("superficie_abastecible_ha")), "superficieRegable": num(p.get("superficie_pot_regable_ha")),
            }
    punts = {c: [] for c in MUNS}
    for p in props("vertidos"):
        c = codi(p.get("municipio"))
        if c:
            nom = str(p.get("nombre") or "")
            nom = re.sub(r"^PUNTO DE VERTIDO DE LA EDAR DE ", "", nom, flags=re.I)
            nom = nom.replace("BISBAL D'EMPORDA (LA)", "la Bisbal d'Empordà").replace("PERATALLADA", "Peratallada")
            punts[c].append({"edar": nom, "medi": "riu o riera" if "dulce" in str(p.get("masa", "")).lower() else p.get("masa")})
    autor = {c: {} for c in MUNS}
    for p in props("censo-vertidos"):
        c = codi(p.get("municipio"))
        if not c or str(p.get("provincia", "")).lower() != "girona":
            continue
        k = p.get("cod_pv") or ""
        if k in autor[c]:
            continue          # la font repeteix el mateix permís amb coordenades diferents
        cnae = str(p.get("nom_cnae") or "").strip()
        llera = str(p.get("cauce_princ") or "").strip()
        autor[c][k] = {
            "titular": titular(p.get("razon_social")), "tipus": TIPUS_CA.get(p.get("tipo_vertido"), p.get("tipo_vertido")),
            "caracteristiques": CARAC_CA.get(p.get("caracteristicas"), p.get("caracteristicas")),
            "volum": num(p.get("volumen_anual")), "activitat": "" if cnae in ("", "Otros") else ACTIVITAT_CA.get(cnae, cnae),
            "llera": llera_ca(llera),
            "medi": "subterrani" if "Subterr" in str(p.get("tipo_medrec")) else "superficial",
            "autoritzacio": "Autorització ambiental integrada" if "integrada" in str(p.get("tipo_autor")) else "Autorització d'abocament",
        }
    return {
        "edar": edar, "punts": punts, "autoritzacions": {c: list(v.values()) for c, v in autor.items()},
        "font": {
            "edar": info("irewater_hib_edar", "I-ReWater HUB (projecte Interreg)", "Potencial de reutilització de l'aigua depurada."),
            "punts": info("vertidos", "MITECO, Direcció General de l'Aigua", "Cens del 2019 dels abocaments de depuradores."),
            "autoritzacions": info("censo-vertidos", "MITECO i Agència Catalana de l'Aigua (Cens Nacional d'Abocaments)"),
        },
    }


def inundacio():
    trams = []
    for p in props("miteco-agua-zi-arpsi"):
        ext = str(p.get("extension") or "")
        cods = sorted({codi(x) for x in re.split(r",", ext) if codi(x)}, key=MUNS.index)
        if not cods:
            continue
        trams.append({
            "nom": str(p.get("nombre_sub") or "").replace("Tramo final del riu Daró desde la Bisbal d'Empordà hasta la confluencia con el riu Ter",
                                                         "Tram final del riu Daró, de la Bisbal d'Empordà fins al Ter"),
            "codi": p.get("codigo_sub"), "km": num(p.get("longitud_s")), "inundacions": ent(p.get("num_inun")),
            "extensio": ext.replace("’", "'").replace("La Bisbal", "la Bisbal"), "municipis": cods, "origen": "fluvial" if "Fluvial" in str(p.get("origen_inu")) else p.get("origen_inu"),
            "consequencies": [n for k, n in (("cons_salud", "salut"), ("cons_ma", "medi ambient"), ("cons_pcult", "patrimoni cultural"),
                                               ("cons_econo", "activitat econòmica")) if p.get(k) == "SI"],
        })
    sensibles = []
    for p in props("miteco-agua-zonas-sensibles-q2023-a"):
        if "bisbal d'empord" in str(p.get("nombre", "")).lower():
            sensibles.append({"nom": "el Daró des de la Bisbal d'Empordà fins al mar (amb les basses d'en Coll, el Rissec, la Riera Nova i la Riera Grossa)",
                              "desde": str(p.get("datedesig") or "")[:10]})
    return {"trams": trams, "sensibles": sensibles, "font": {
        "trams": info("miteco-agua-zi-arpsi", "MITECO i Agència Catalana de l'Aigua (àrees de risc potencial significatiu d'inundació)"),
        "sensibles": info("miteco-agua-zonas-sensibles-q2023-a", "MITECO (zones sensibles, 2023)")}}


def emissions():
    inst = {c: [] for c in MUNS}
    for p in props("instalaciones-emision"):
        c = codi(p.get("localidad"))
        if not c:
            continue
        serie = [[a, ent(p.get(f"f{a}"))] for a in range(2005, 2031) if ent(p.get(f"f{a}")) is not None]
        inst[c].append({"nom": p.get("nombre_instalacion"), "adreca": p.get("direccion"), "serie": serie,
                        "fase4": "exclosa" if "Excluida" in str(p.get("excl_fase_iv_2021_2025", "")) else ""})
    plantes = {c: [] for c in MUNS}
    TEC = {"cogeneration": "Cogeneració", "solar_pv": "Fotovoltaica", "wind": "Eòlica", "hydro": "Hidràulica", "biomass": "Biomassa"}
    for p in props("plantas"):
        c = codi(p.get("municipality"))
        if c:
            plantes[c].append({"nom": p.get("name"), "tecnologia": TEC.get(p.get("technology_normalized"), p.get("technology_ree")),
                               "mw": num(p.get("installed_capacity_mw")), "registre": p.get("minetur")})
    return {"installacions": inst, "plantes": plantes, "font": {
        "emissions": info("instalaciones-emision", "MITECO (comerç de drets d'emissió, tones de CO₂ verificades)"),
        "plantes": info("plantas", "Red Eléctrica (REE), registre d'instal·lacions de producció")}}


def cobertura():
    m = {}
    for p in props("perfil_municipal"):
        c = str(p.get("cod_ine") or "")
        if c in MUNS:
            m[c] = {"pct": num(p.get("cobertura_100mbps")), "poblacio": ent(p.get("poblacion_2023"))}
    return {"municipis": m, "font": info("perfil_municipal", "MITECO, Sistema d'Informació de Repte Demogràfic (dades del 2023)")}


def transit():
    m = {c: [] for c in MUNS}
    for p in props("trafico_estaciones"):
        if p.get("ccaa") != "Cataluña":
            continue
        c = codi(p.get("provincia"))     # la font hi desa el municipi
        if not c:
            continue
        m[c].append({"carretera": p.get("carretera"), "referencia": p.get("estacion"), "imd": ent(p.get("imd")),
                     "pesants": num(p.get("pesados_pct")), "any": ent(p.get("anio")), "tipus": p.get("tipo")})
    for c in m:
        m[c].sort(key=lambda x: -(x["imd"] or 0))
    return {"municipis": m, "font": info("trafico_estaciones", "Servei Català de Trànsit (aforaments, dades obertes de la Generalitat)",
                                         "La Generalitat publica en obert l'IMD per estació i només fins al 2022.")}


def vehicles():
    m = {}
    for p in props("dgt_municipal"):
        c = str(p.get("cod_ine") or "")
        if c in MUNS:
            m[c] = {k: p.get(k) for k in ("conductores", "conductores_1000_hab", "parque_total", "turismos", "motocicletas", "furgonetas",
                                           "camiones", "ciclomotores", "vehiculos_1000_hab", "turismos_1000_hab", "antiguedad_turismos",
                                           "antiguedad_parque", "pct_diesel", "pct_gasolina", "pct_electrificado", "pct_eco_cero", "anyo_parque")}
    return {"municipis": m, "font": info("dgt_municipal", "DGT, informació municipal")}


def contractes():
    m = {}
    for p in props("contratos_municipal"):
        c = str(p.get("cod_ine") or "")
        if c in MUNS:
            m[c] = {"contractes": ent(p.get("contratos")), "mesos": ent(p.get("contratos_meses")),
                    "per1000": num(p.get("contratos_1000_hab")), "any": ent(p.get("anyo_contratos"))}
    return {"municipis": m, "font": info("contratos_municipal", "SEPE, contractes registrats per municipi")}


def incendis():
    m = {c: [] for c in MUNS}
    for p in props("incendios_effis"):
        c = codi(p.get("municipio"))
        if c:
            m[c].append({"data": p.get("fecha"), "ha": num(p.get("hectareas")), "id": p.get("id")})
    for c in m:
        m[c].sort(key=lambda x: (x["data"] or "", x["ha"] or 0), reverse=True)
    return {"municipis": m, "font": info("incendios_effis", "Copernicus EMS, EFFIS (© Unió Europea)",
                                         "Perímetres cremats detectats pel satèl·lit MODIS (250 m), d'1 ha o més; cada perímetre s'assigna a un municipi.")}


BLOCS = {"nitrats": nitrats, "depuracio": depuracio, "inundacio": inundacio, "emissions": emissions, "cobertura": cobertura,
         "transit": transit, "vehicles": vehicles, "contractes": contractes, "incendis": incendis}


def main():
    anterior = {}
    if SORTIDA.exists():
        try:
            anterior = json.loads(SORTIDA.read_text(encoding="utf-8"))
        except Exception:
            anterior = {}
    sortida = {"generat": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "portal": "OpenInfraES (https://ntizar.github.io/OpenInfraES/)"}
    errors = []
    for clau, fn in BLOCS.items():
        try:
            sortida[clau] = fn()
            print(f"✅ {clau}")
        except Exception as e:
            errors.append(f"{clau}: {e}")
            print(f"⚠️ {clau}: {e}", file=sys.stderr)
            if clau in anterior:
                sortida[clau] = anterior[clau]
    if len(errors) == len(BLOCS):
        print("❌ No s'ha pogut baixar cap capa; no es toca el fitxer.", file=sys.stderr)
        sys.exit(1)
    SORTIDA.write_text(json.dumps(sortida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"✅ dades/openinfra.json ({SORTIDA.stat().st_size} bytes)" + (f" · {len(errors)} capes conservades" if errors else ""))


if __name__ == "__main__":
    main()
