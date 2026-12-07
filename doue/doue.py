# Diari Oficial de la Unió Europea (DOUE) per a La TdG redacció · 04.12.2026
# Busca els cinc municipis de referència (la Bisbal d'Empordà, Forallac, Corçà,
# Cruïlles, Monells i Sant Sadurní de l'Heura, Ullastret) a:
#   - les sèries L i C (dades obertes de l'Oficina de Publicacions: llista del dia per SPARQL
#     i text de cada acte, en castellà; des del 07.12.2026, perquè EUR-Lex no respon als programes);
#   - la sèrie S, de contractació pública (API de TED).
# Desa dades/doue.json. Cada acte de les sèries L i C es llegeix una sola vegada
# (doue/vistos.json).
import json, os, re, sys, time, datetime as dt
import requests

ARREL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SORTIDA = os.path.join(ARREL, "dades", "doue.json")
VISTOS = os.path.join(ARREL, "doue", "vistos.json")
H = {"User-Agent": "Mozilla/5.0 (compatible; LaTdG-redaccio/1.0; +https://latdg.github.io/redaccio/)",
     "Accept-Language": "es,ca;q=0.8,en;q=0.5"}
AVUI = dt.datetime.now(dt.timezone(dt.timedelta(hours=1))).date()
DIES_ENRERE = int(os.environ.get("DOUE_DIES", "4"))

# Municipis (codi INE) i com es poden escriure als textos.
MUNICIPIS = [
    ("17022", re.compile(r"Bisbal\s+(?:d['’]|de\s+l['’]|del\s+)(?:Empord[àa]|Ampurd[áa]n)", re.I)),
    ("17902", re.compile(r"\bForallac\b", re.I)),
    ("17057", re.compile(r"\bCor[çc][àa]\b", re.I)),
    ("17901", re.compile(r"\bCru[ïi]lles\b|\bMonells\b|Sant\s+Sadurn[íi]\s+de\s+l['’]Heura", re.I)),
    ("17205", re.compile(r"\bUllastret\b", re.I)),
]
# «Bisbal» sense «d'Empordà» (p. ex. «Ceràmica de la Bisbal»), si no és un altre Bisbal.
BISBAL_SOL = re.compile(r"\bBisbal\b(?!\s+(?:del\s+Pened[èé]s|de\s+Falset))", re.I)


def municipis_de(text):
    codis = [c for c, rx in MUNICIPIS if rx.search(text)]
    if "17022" not in codis and BISBAL_SOL.search(text):
        codis.insert(0, "17022")
    return codis


def context(text, codis):
    """Un tros del text al voltant de la primera menció, per saber de què va."""
    for c, rx in MUNICIPIS:
        if c in codis:
            m = rx.search(text) or (BISBAL_SOL.search(text) if c == "17022" else None)
            if m:
                a, b = max(0, m.start() - 220), min(len(text), m.end() + 220)
                return ("…" if a else "") + text[a:b].strip() + ("…" if b < len(text) else "")
    return ""


def llegeix_json(cami, defecte):
    try:
        with open(cami, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defecte


def net(html):
    t = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = (t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&#39;", "'")
          .replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">"))
    return re.sub(r"\s+", " ", t).strip()


SESSIO = requests.Session()
SESSIO.headers.update(H)
NO_HI_ES = "no hi és"


def get(url, intents=4):
    """Text de la pàgina; NO_HI_ES si no existeix (404); None si no ha respost.
    EUR-Lex respon 202 sense contingut quan se li demana massa de pressa: s'espera i es torna a provar."""
    for i in range(intents):
        try:
            r = SESSIO.get(url, timeout=60)
            if r.status_code == 200 and len(r.text) > 500:
                return r.text
            if r.status_code == 404:
                return NO_HI_ES
            print(f"  {r.status_code} ({len(r.text)} B) {url}")
        except Exception as e:
            print(f"  error {e} {url}")
        time.sleep(15 * (i + 1))
    return None


# ---------------------------------------------------------------------------
# Sèries L i C (07.12.2026: per les dades obertes de l'Oficina de Publicacions, Cellar)
# EUR-Lex respon buit (202) als programes; les dades obertes són fetes per consultar-les així:
#   - la llista d'actes de cada dia, pel punt SPARQL (data de publicació i col·lecció OJ-L / OJ-C);
#   - el text de cada acte, per publications.europa.eu/resource/oj/C_AAAANNNNN (en castellà).
# ---------------------------------------------------------------------------
SPARQL = "https://publications.europa.eu/webapi/rdf/sparql"
CONSULTA = """PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
SELECT DISTINCT ?work ?num ?coll ?titol WHERE {
  ?work cdm:official-journal-act_date_publication ?d ;
        cdm:official-journal-act_part_of_collection_document ?coll ;
        cdm:official-journal-act_number ?num .
  FILTER(str(?d) = "%s")
  OPTIONAL { ?work cdm:work_title ?titol . FILTER(lang(?titol) = "es") }
}"""


def actes_del_dia(dia):
    """{ident: títol} dels actes de les sèries L i C publicats aquell dia; None si no ha respost."""
    for i in range(3):
        try:
            r = SESSIO.post(SPARQL, data={"query": CONSULTA % dia.isoformat(), "format": "application/sparql-results+json"},
                            headers={"Accept": "application/sparql-results+json"}, timeout=120)
            if r.status_code == 200:
                actes = {}
                for b in r.json().get("results", {}).get("bindings", []):
                    coll = b.get("coll", {}).get("value", "")
                    serie = "L" if coll.endswith("OJ-L") else "C" if coll.endswith("OJ-C") else ""
                    try:
                        num = int(float(b.get("num", {}).get("value", "")))
                    except ValueError:
                        continue
                    if not serie:
                        continue
                    ident = f"{serie}_{dia.year}{num:05d}"
                    titol = (b.get("titol") or {}).get("value", "")
                    if ident not in actes or len(titol) > len(actes[ident]):
                        actes[ident] = titol
                return actes
            print(f"  SPARQL {r.status_code} ({len(r.text)} B): {r.text[:200]}")
        except Exception as e:
            print(f"  SPARQL error {e}")
        time.sleep(20 * (i + 1))
    return None


def text_acte(ident):
    """Text de l'acte (castellà; si no n'hi ha, anglès). NO_HI_ES si no existeix; None si no ha respost."""
    for llengua in ("spa", "eng"):
        for i in range(2):
            try:
                r = SESSIO.get(f"http://publications.europa.eu/resource/oj/{ident}", timeout=90, allow_redirects=True,
                               headers={"Accept": "application/xhtml+xml, text/html;q=0.9, application/pdf;q=0.5",
                                        "Accept-Language": llengua})
                if r.status_code == 300:
                    # Diversos fitxers: el primer en (x)html.
                    enllacos = re.findall(r'href="([^"]+)"', r.text)
                    tria = [u for u in enllacos if re.search(r"x?html", u, re.I)] or enllacos
                    if tria:
                        r = SESSIO.get(tria[0], timeout=90)
                if r.status_code in (404, 406):
                    break                     # aquesta llengua no hi és: la següent
                if r.status_code == 200 and r.content:
                    tipus = r.headers.get("Content-Type", "")
                    if "pdf" in tipus or r.content[:5] == b"%PDF-":
                        try:
                            from pypdf import PdfReader
                            import io
                            return " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(r.content)).pages)
                        except Exception as e:
                            print(f"  PDF il·legible {ident}: {e}")
                            return ""
                    return net(r.text)
                print(f"  {r.status_code} ({len(r.content)} B) {ident} {llengua}")
            except Exception as e:
                print(f"  error {e} {ident}")
            time.sleep(10)
    return NO_HI_ES


def ref_oj(ident):
    s, n = ident.split("_")          # C_202606413 → C/2026/6413
    return f"{s}/{n[:4]}/{int(n[4:])}"


def serie_lc(vistos, trobats, avisos):
    revisats = 0
    for d in range(DIES_ENRERE, -1, -1):
        dia = AVUI - dt.timedelta(days=d)
        if dia.weekday() >= 5:
            continue
        actes = actes_del_dia(dia)
        if actes is None:
            avisos.append(f"Les dades obertes del DOUE no han respost (sèries L i C, {dia:%d.%m.%Y}).")
            continue
        print(f"  {dia:%d.%m.%Y}: {len(actes)} actes de les sèries L i C")
        for ident, titol in sorted(actes.items()):
            if ident in vistos:
                continue
            txt = text_acte(ident)
            if txt is None:
                continue               # es tornarà a provar la propera vegada
            vistos[ident] = dia.isoformat()
            revisats += 1
            text = "" if txt == NO_HI_ES else txt
            if not titol:                 # el títol, del començament del text (després de la data)
                m = re.search(r"\b\d{1,2}\.\d{1,2}\.\d{4}\s+(.{10,220}?)(?:\.\s|$)", text[:1500])
                titol = m.group(1).strip() if m else ""
            codis = municipis_de(titol + " " + text)
            if codis:
                print(f"  TROBAT {ident}: {codis} — {titol[:90]}")
                trobats.append({
                    "id": ident, "serie": ident[0], "ref": ref_oj(ident),
                    "data": dia.isoformat(), "titol": titol or ref_oj(ident),
                    "municipis": codis, "context": context(text, codis),
                    "url": f"https://eur-lex.europa.eu/legal-content/ES/TXT/?uri=OJ:{ident}",
                })
            time.sleep(1)
    print(f"Sèries L i C: {revisats} actes nous revisats")


# ---------------------------------------------------------------------------
# Sèrie S (TED): contractació pública
# ---------------------------------------------------------------------------
TED = "https://api.ted.europa.eu/v3/notices/search"
ALTRES_BISBALS = re.compile(r"Pened[èé]s|Vendrell|Falset|Priorat|Tarragon", re.I)
TERMES_TED = ["Bisbal", "Forallac", "Corçà", "Cruïlles", "Monells", "Ullastret"]
CAMPS = ["publication-number", "publication-date", "notice-title", "buyer-name", "buyer-city", "place-of-performance-city-lot"]


def tria_idioma(v):
    if isinstance(v, dict):
        for k in ("spa", "cat", "eng"):
            if v.get(k):
                return tria_idioma(v[k])
        return tria_idioma(next(iter(v.values()), ""))
    if isinstance(v, list):
        return "; ".join(dict.fromkeys(tria_idioma(x) for x in v if x))
    return str(v or "")


def cerca_ted(terme):
    desde = (AVUI - dt.timedelta(days=400)).strftime("%Y%m%d")
    for camps in (CAMPS, ["publication-number", "publication-date", "notice-title", "buyer-name"]):
        cos = {"query": f'FT="{terme}" AND publication-date>={desde} SORT BY publication-number DESC',
               "fields": camps, "limit": 50, "page": 1, "scope": "ALL", "paginationMode": "PAGE_NUMBER"}
        try:
            r = requests.post(TED, json=cos, headers={"Accept": "application/json"}, timeout=60)
            if r.status_code == 200:
                return r.json().get("notices", [])
            print(f"  TED {terme}: {r.status_code} {r.text[:300]}")
        except Exception as e:
            print(f"  TED {terme}: error {e}")
    return None


def serie_s(trobats, avisos):
    vist = set()
    for terme in TERMES_TED:
        avisos_ted = cerca_ted(terme)
        if avisos_ted is None:
            avisos.append(f"TED no ha respost (cerca «{terme}»).")
            continue
        for n in avisos_ted:
            pn = str(n.get("publication-number") or "")
            if not pn or pn in vist:
                continue
            titol = tria_idioma(n.get("notice-title"))
            qui = tria_idioma(n.get("buyer-name"))
            llocs = " ".join(tria_idioma(n.get(k)) for k in ("buyer-city", "place-of-performance-city-lot"))
            tot = " ".join([titol, qui, llocs])
            # Fora els anuncis de la Bisbal del Penedès i de la Bisbal de Falset (i el seu entorn).
            if terme == "Bisbal" and ALTRES_BISBALS.search(tot) and not re.search(r"Empord|Ampurd", tot, re.I):
                continue
            codis = municipis_de(tot)
            if not codis:
                # La paraula surt en algun lloc de l'anunci, però no al títol ni al comprador:
                # s'assigna pel terme buscat (si no és un altre Bisbal).
                if re.search(r"Pened[èé]s|Falset", tot, re.I):
                    continue
                codis = municipis_de(terme if terme != "Bisbal" else "Bisbal")
            vist.add(pn)
            data = str(n.get("publication-date") or "")[:10]
            trobats.append({
                "id": "S_" + pn, "serie": "S", "ref": "S " + pn, "data": data,
                "titol": titol or ("Anunci " + pn), "comprador": qui, "municipis": codis,
                "url": f"https://ted.europa.eu/es/notice/-/detail/{pn}",
            })
    print(f"Sèrie S: {len(vist)} anuncis")


def main():
    vistos = llegeix_json(VISTOS, {})
    abans = llegeix_json(SORTIDA, {})
    anteriors = {x["id"]: x for x in abans.get("items", [])}
    trobats, avisos = [], []

    serie_lc(vistos, trobats, avisos)
    serie_s(trobats, avisos)

    avui = AVUI.isoformat()
    for t in trobats:
        t["trobat"] = anteriors.get(t["id"], {}).get("trobat", avui)
        anteriors[t["id"]] = t
    items = sorted(anteriors.values(), key=lambda x: (x.get("data", ""), x["id"]), reverse=True)

    # Els actes revisats, només els darrers 60 dies (perquè el fitxer no creixi).
    limit = (AVUI - dt.timedelta(days=60)).isoformat()
    vistos = {k: v for k, v in vistos.items() if v >= limit}

    ara = dt.datetime.now(dt.timezone(dt.timedelta(hours=1)))
    sortida = {"generat": ara.strftime("%d.%m.%Y %H.%M"), "items": items, "avisos": avisos}
    os.makedirs(os.path.dirname(SORTIDA), exist_ok=True)
    with open(SORTIDA, "w", encoding="utf-8") as f:
        json.dump(sortida, f, ensure_ascii=False, indent=1)
    with open(VISTOS, "w", encoding="utf-8") as f:
        json.dump(vistos, f, ensure_ascii=False)
    print(f"{len(items)} elements desats; avisos: {avisos or 'cap'}")


if __name__ == "__main__":
    sys.exit(main())
