# Butlletins i taulers nous per a La TdG redacció · 04.12.2026
#
#   python butlletins/butlletins.py <font>
#
# Fonts (cada una desa dades/<font>.json):
#   teu        Tauler Edictal Únic (suplement de notificacions del BOE)
#   placsp     Plataforma de Contractació del Sector Públic (contractes de l'Estat)
#   senat      Senat (iniciatives, preguntes i interpel·lacions)
#   bocg       BOCG, secció Congrés dels Diputats, sèrie D (control: preguntes, proposicions no de llei…)
#   bocg-senat BOCG, secció Senat (XML de senado.es; al runner de casa)
#   dscd       Diari de Sessions del Congrés dels Diputats (Ple i Diputació Permanent, i Comissions)
#   premsa-diputacio  Notícies de la Diputació de Girona (ddgi.cat, sense RSS: es llegeix la llista)
#   premsa-parlament  Notícies del Parlament de Catalunya (parlament.cat, sense RSS: es llegeix la llista)
#   diputacio  Tauler d'anuncis de la Diputació de Girona (e-Tauler)
#   etauler    Tauler d'anuncis de la Generalitat de Catalunya (e-Tauler)
#
# Només hi entra el que esmenta els cinc municipis de referència (la Bisbal d'Empordà,
# Forallac, Corçà, Cruïlles, Monells i Sant Sadurní de l'Heura, Ullastret), el Consell
# Comarcal del Baix Empordà o el Consorci de les Gavarres. Cada element porta:
#   id, data (aaaa-mm-dd), titol, ens (qui el publica), tipusEns (ajuntament, ccbe,
#   gavarres, diputacio, generalitat, altres), municipis (codis INE), url, tipus, ref, trobat.
# El panell en fa una fitxa per administració (vegeu index.html, BUTLLETINS).
import hashlib
import html as htmlmod
import json, os, re, sys, time, datetime as dt
import xml.etree.ElementTree as ET
import requests

ARREL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = {"User-Agent": "Mozilla/5.0 (compatible; LaTdG-redaccio/1.0; +https://latdg.github.io/redaccio/)",
     "Accept-Language": "ca,es;q=0.8,en;q=0.5"}
ARA = dt.datetime.now(dt.timezone(dt.timedelta(hours=1)))
AVUI = ARA.date()
DIES = int(os.environ.get("BUTLLETINS_DIES", "4"))      # dies enrere que es revisen
CONSERVA = 120                                          # dies que es guarden els elements
LIMIT_TEMPS = time.time() + (23 if "placsp" in sys.argv else 21) * 60   # temps màxim de cada font


def temps_esgotat(avisos, font):
    if time.time() > LIMIT_TEMPS:
        avisos.append(f"{font}: s'ha aturat per temps; la resta, a la propera revisió.")
        return True
    return False

MUNICIPIS = [
    ("17022", re.compile(r"Bisbal\s+(?:d['’´]\s*|de\s+l['’´]\s*|del\s+)(?:Empord[àaá]|Ampurd[áa]n)", re.I)),
    ("17902", re.compile(r"\bForallac\b", re.I)),
    ("17057", re.compile(r"\bCor[çc][àaá]\b", re.I)),
    ("17901", re.compile(r"\bCru[ïi]lles\b|\bMonells\b|Sant\s+Sadurn[íi]\s+de\s+l['’]\s*Heura", re.I)),
    ("17205", re.compile(r"\bUllastret\b", re.I)),
]
# Noms escrits a l'inrevés als índexs oficials («BISBAL D'EMPORDÀ, LA»).
BISBAL_INVERS = re.compile(r"Bisbal\s+d['’´]\s*Empord[àaá]\s*,\s*la\b", re.I)
RX_CCBE = re.compile(r"Consell\s+Comarcal\s+(?:del\s+)?Baix\s+Empord[àa]|Consejo\s+Comarcal\s+del\s+Baix\s+Empord", re.I)
RX_GAVARRES = re.compile(r"Consorci\s+(?:de\s+)?les\s+Gavarres", re.I)
RX_AJUNT = re.compile(r"\b(?:ajuntament|ayuntamiento|ajunt\.)\b", re.I)
RX_DIPUTACIO = re.compile(r"Diputaci[óo]n?\s+(?:de\s+)?Girona|Diputación\s+Provincial\s+de\s+Gerona", re.I)
RX_GENERALITAT = re.compile(r"Generalitat\s+de\s+Catalunya|^Departament\s+d|Departament\s+(?:de|d['’])\s*\w", re.I)


def resum_hash(t):
    return hashlib.sha1(str(t).encode("utf-8")).hexdigest()[:12]


def municipis_de(text):
    return [c for c, rx in MUNICIPIS if rx.search(text or "")]


def tipus_ens(ens, codis):
    """A quina fitxa va: l'ajuntament (si el que publica és un dels nostres ajuntaments),
    el Consell Comarcal, el Consorci de les Gavarres, la Diputació, la Generalitat o «altres»
    (llavors va a la fitxa del municipi que s'hi esmenta)."""
    e = ens or ""
    if RX_CCBE.search(e):
        return "ccbe"
    if RX_GAVARRES.search(e):
        return "gavarres"
    if RX_AJUNT.search(e) and municipis_de(e):
        return "ajuntament"
    if RX_DIPUTACIO.search(e):
        return "diputacio"
    if RX_GENERALITAT.search(e):
        return "generalitat"
    return "altres"


def net(t):
    t = re.sub(r"<(script|style)\b.*?</\1>", " ", t or "", flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", htmlmod.unescape(t)).strip()


DIAGNOSI = {}
SESSIO = requests.Session()
SESSIO.headers.update(H)


def get(url, intents=3, **kw):
    """La resposta (requests.Response) si és 200; None si no."""
    for i in range(intents):
        try:
            r = SESSIO.get(url, timeout=90, **kw)
            if r.status_code == 200:
                return r
            print(f"  HTTP {r.status_code} ({len(r.content)} B) {url}")
            if r.status_code in (400, 401, 403, 404, 410):
                return None
        except Exception as e:
            print(f"  error {type(e).__name__}: {e} · {url}")
        time.sleep(10 * (i + 1))
    return None


def element(font, ident, data, titol, ens, codis, url, tipus="", ref="", ambit=""):
    return {"id": f"{font}:{ident}", "data": data, "titol": titol.strip(), "ens": (ens or "").strip(),
            "tipusEns": tipus_ens(ens, codis), "municipis": codis, "url": url,
            "tipus": tipus, "ref": ref, **({"ambit": ambit} if ambit else {})}


def es_nostre(text):
    """Codis dels municipis i si hi surten el Consell Comarcal o el Consorci de les Gavarres."""
    t = text or ""
    codis = municipis_de(t)
    if "17022" not in codis and BISBAL_INVERS.search(t):
        codis.insert(0, "17022")
    return codis, bool(RX_CCBE.search(t) or RX_GAVARRES.search(t))


def data_iso(t):
    """«03/12/2026», «2026-12-03…», «Wed, 03 Dec 2026 …» → 2026-12-03."""
    t = str(t or "").strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return m.group(0)
    m = re.search(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", t)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    try:
        from email.utils import parsedate_to_datetime
        return parsedate_to_datetime(t).astimezone(dt.timezone(dt.timedelta(hours=1))).date().isoformat()
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# TEU: suplement de notificacions del BOE (identificadors BOE-N-…)
# ---------------------------------------------------------------------------
def teu(avisos):
    trobats, revisats, dies_ok = [], 0, 0
    for d in range(DIES, -1, -1):
        dia = AVUI - dt.timedelta(days=d)
        if dia.weekday() == 6:      # el BOE no surt els diumenges
            continue
        if temps_esgotat(avisos, "TEU"):
            break
        r = get(f"https://www.boe.es/datosabiertos/api/boe/sumario/{dia:%Y%m%d}", headers={"Accept": "application/json"})
        anuncis = []
        if r is not None:
            try:
                arrel = r.json()
            except Exception:
                arrel = None

            def recorre(node, avant):
                if isinstance(node, dict):
                    ident = str(node.get("identificador") or "")
                    if ident.startswith("BOE-N-") and node.get("titulo"):
                        anuncis.append((ident, node["titulo"], avant,
                                        (node.get("url_html") or "") if isinstance(node.get("url_html"), str) else ""))
                        return
                    nom = node.get("nombre")
                    nous = avant + [nom] if isinstance(nom, str) and nom.strip() else avant
                    for v in node.values():
                        recorre(v, nous)
                elif isinstance(node, list):
                    for v in node:
                        recorre(v, avant)
            if arrel is not None:
                recorre(arrel, [])
                if not anuncis and not DIAGNOSI.get("teu-api"):
                    DIAGNOSI["teu-api"] = True
                    noms = []

                    def noms_seccio(n, prof=0):
                        if isinstance(n, dict):
                            if isinstance(n.get("nombre"), str):
                                noms.append(("  " * min(prof, 8)) + n["nombre"] + (f" [{n.get('codigo')}]" if n.get("codigo") else ""))
                            for k, v in n.items():
                                if k != "item":
                                    noms_seccio(v, prof + 1)
                        elif isinstance(n, list):
                            for v in n:
                                noms_seccio(v, prof)
                    noms_seccio(arrel)
                    print("  DIAGNOSI API: seccions i departaments (primers 40):")
                    for n in noms[:40]:
                        print("    " + n)
        if not anuncis:
            # Si l'API no porta el suplement, l'índex del dia en HTML.
            for adreca in (f"https://www.boe.es/boe_n/dias/{dia:%Y/%m/%d}/index.php?l=N",):
                r2 = get(adreca, intents=1)
                if r2 is None:
                    continue
                anuncis = teu_html(r2.text)
                if not anuncis and not DIAGNOSI.get("teu"):
                    DIAGNOSI["teu"] = True
                    hrefs = re.findall(r'href="([^"]+)"', r2.text)
                    print(f"  DIAGNOSI {adreca}: {len(r2.text)} B, {len(hrefs)} enllaços. Mostra:")
                    for h in hrefs[60:110]:
                        print("    " + h)
                    t = net(r2.text)
                    i = t.find("ADMINISTRACI")
                    print("    TEXT: " + t[max(0, i - 200):i + 2500])
                if anuncis:
                    break
        if r is None and not anuncis:
            if dia != AVUI:      # el d'avui potser encara no ha sortit
                avisos.append(f"El BOE no ha respost ({dia:%d.%m.%Y}).")
            continue
        dies_ok += 1
        revisats += len(anuncis)
        if anuncis and not DIAGNOSI.get("teu-mostra"):
            DIAGNOSI["teu-mostra"] = True
            print("  MOSTRA del TEU:")
            for a in anuncis[:4] + anuncis[len(anuncis) // 2:len(anuncis) // 2 + 3]:
                print(f"    {a[0]} | {' › '.join(a[2])} | {a[1][:120]}")
            from collections import Counter
            print("  ENS MÉS FREQÜENTS: " + "; ".join(f"{k} ({v})" for k, v in Counter(a[2][-1] if a[2] else "?" for a in anuncis).most_common(25)))
            locals_ = sorted({a[2][-1] for a in anuncis if a[2] and re.search(r"girona|gerona|empord|catalu", " ".join(a[2]), re.I)})
            print("  ENS DE GIRONA/CATALUNYA: " + "; ".join(locals_[:60]))
        for ident, titol, avant, url in anuncis:
            ens = avant[-1] if avant else ""
            ambit = " › ".join(avant)
            codis, organisme = es_nostre(ambit + " " + titol)
            if not codis and not organisme:
                continue
            # A l'índex del BOE, «BISBAL D'EMPORDÀ, LA» sota «Administración Local» és l'Ajuntament.
            mun_ens = municipis_de(ens) or (["17022"] if BISBAL_INVERS.search(ens) else [])
            if re.search(r"local", ambit, re.I) and mun_ens and not RX_CCBE.search(ens) \
                    and not RX_GAVARRES.search(ens) and not RX_AJUNT.search(ens):
                ens = "Ajuntament de " + nom_mun(mun_ens[0])
            ens = majuscules_a_frase(re.sub(r"^(?:GIRONA|BARCELONA|TARRAGONA|LLEIDA)\s+", "", ens.strip(" .")))
            print(f"  TROBAT {ident}: {codis} · {ens} — {titol[:90]}")
            trobats.append(element("teu", ident, dia.isoformat(), titol, ens, codis,
                                   url or f"https://www.boe.es/diario_boe/txt.php?id={ident}",
                                   tipus="Notificació", ref=ident, ambit=ambit))
    print(f"TEU: {dies_ok} dies, {revisats} anuncis revisats, {len(trobats)} dels nostres")
    if dies_ok and not revisats:
        avisos.append("El BOE ha respost, però no s'hi ha trobat cap anunci del TEU (cal revisar el format).")
    return trobats


RX_ENS_TEU = re.compile(r"((?:AYUNTAMIENTO|AJUNTAMENT|CONSELL COMARCAL|CONSEJO COMARCAL|CONSORCI|CONSORCIO|DIPUTACI[ÓO]N?|"
                        r"MANCOMUNITAT|ORGANISMO AUT[ÓO]NOMO|XALOC)\b[^.]{0,120})", re.I)
RX_INICI_ANUNCI = re.compile(r"\b(Anuncio|Edicto|Notificaci[óo]n|Resoluci[óo]n|Acuerdo|Anunci|Edicte)\b")


def teu_html(text):
    """Índex de notificacions del dia (index.php?l=N), llegit com a text: cada anunci acaba amb
    «PDF (BOE-N-…)»; el que hi ha abans del text de l'anunci és qui el publica (es manté per als
    anuncis següents del mateix ens)."""
    enllacos = {}
    for h in re.findall(r'href="([^"]*BOE-N-\d{4}-\d+[^"]*)"', text):
        m = re.search(r"BOE-N-\d{4}-\d+", h)
        h = htmlmod.unescape(h)
        enllacos.setdefault(m.group(0), h if h.startswith("http") else "https://www.boe.es/" + re.sub(r"^(\.\./|/)+", "", h))
    t = net(text)
    inici = t.find("Notificaciones ESTADO")
    t = t[inici + len("Notificaciones "):] if inici >= 0 else t
    trossos = re.split(r"PDF \((BOE-N-\d{4}-\d+)[^)]*\)", t)
    anuncis, context = [], ""
    for k in range(1, len(trossos), 2):
        ident = trossos[k]
        seg = re.sub(r"\bsubir\b", " ", trossos[k - 1]).strip()
        m = RX_INICI_ANUNCI.search(seg)
        prefix, cos = (seg[:m.start()], seg[m.start():]) if m else ("", seg)
        if prefix.strip():
            context = prefix.strip()
        ens_m = RX_ENS_TEU.findall(context)
        ens = ens_m[-1].strip(" -.") if ens_m else context[-120:]
        anuncis.append((ident, cos.strip() or ident, [context, ens] if ens != context else [context],
                        enllacos.get(ident, f"https://www.boe.es/diario_boe/txt.php?id={ident}")))
    return anuncis


PETITES = {"de", "del", "la", "les", "el", "els", "i", "y", "d", "l", "en", "a", "per", "las", "los"}


def majuscules_a_frase(t):
    """«AJUNTAMENT DE LA BISBAL D'EMPORDÀ» → «Ajuntament de la Bisbal d'Empordà»."""
    if not t or t != t.upper():
        return t
    paraules = re.split(r"(\s+|['’])", t.lower())
    sortida = []
    for i, w in enumerate(paraules):
        sortida.append(w if (w in PETITES and i > 0) or not w.strip() or w in "'’" else w[:1].upper() + w[1:])
    return "".join(sortida)


NOMS = {"17022": "la Bisbal d'Empordà", "17902": "Forallac", "17057": "Corçà",
        "17901": "Cruïlles, Monells i Sant Sadurní de l'Heura", "17205": "Ullastret"}


def nom_mun(codi):
    return NOMS.get(codi, "")


# ---------------------------------------------------------------------------
# PLACSP: contractes del sector públic estatal (sindicació ATOM 643)
# ---------------------------------------------------------------------------
PLACSP = "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom"
# 07.12.2026: la Plataforma té dues adreces i, quan una es queda encallada (des del 30.11.2026 no
# s'actualitzava), l'altra pot estar al dia: es mira la capçalera de totes dues i es fa servir la més nova.
PLACSP_ADRECES = [PLACSP, "https://contrataciondelestado.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom"]


def placsp_mes_nova():
    millor, data_millor = PLACSP, ""
    for u in PLACSP_ADRECES:
        r = get(u, intents=2)
        if r is None:
            print(f"  {u}: no ha respost")
            continue
        m = re.search(rb"<updated>([^<]+)</updated>", r.content[:5000])
        d = m.group(1).decode() if m else ""
        print(f"  {u}: capçalera {d}")
        if d > data_millor:
            millor, data_millor = u, d
    return millor
A = "{http://www.w3.org/2005/Atom}"


def local(tag):
    return tag.rsplit("}", 1)[-1]


ESTAT_PLACSP = os.path.join(ARREL, "butlletins", "placsp-estat.json")


def placsp(avisos):
    # El fil de la Plataforma és un fitxer de capçalera amb els darrers canvis i, enllaçats amb
    # «next», fitxers arxivats (que ja no canvien). Cada revisió llegeix la capçalera i els arxivats
    # nous, fins a trobar-ne un que ja havia llegit (estat: butlletins/placsp-estat.json).
    # La primera vegada, com a molt 8 fitxers.
    try:
        with open(ESTAT_PLACSP, encoding="utf-8") as f:
            estat = json.load(f)
    except Exception:
        estat = {}
    llegits = estat.get("llegits", [])
    pendent = estat.get("pendent")        # on es va aturar l'anterior, si no va acabar
    primera = not llegits
    nous_llegits, complet = [], False
    cap = placsp_mes_nova()
    url, pagines, entrades, trobats, vistos = cap, 0, 0, [], set()
    while url and pagines < 60:
        if url != cap and url in llegits:
            if pendent and pendent not in llegits and pendent not in nous_llegits:
                url, pendent = pendent, None      # el que va quedar per llegir la vegada anterior
                continue
            complet = True
            break
        if primera and pagines >= 8:
            complet = True
            break
        if temps_esgotat(avisos, "Contractació de l'Estat"):
            break
        r = get(url)
        if r is None:
            avisos.append(f"La Plataforma de Contractació no ha respost (fitxer {pagines + 1}).")
            break
        pagines += 1
        try:
            arrel = ET.fromstring(r.content)
        except ET.ParseError as e:
            avisos.append(f"Resposta il·legible de la Plataforma de Contractació ({e}).")
            break
        if pagines == 1:
            capcalera = arrel.findtext(A + "updated") or ""
            print(f"  Capçalera: actualitzada {capcalera}, {len(arrel.findall(A + 'entry'))} entrades")
            # La Plataforma publica cada dia els canvis del dia anterior; si fa més de dos dies que no
            # s'actualitza, és una incidència seva (n'hi ha hagut d'altres, p. ex. al setembre del 2026).
            dc = data_iso(capcalera)
            if dc and dc < (AVUI - dt.timedelta(days=2)).isoformat():
                avisos.append(f"La Plataforma de Contractació no actualitza les dades obertes des del {dc[8:10]}.{dc[5:7]}.{dc[:4]}.")
        for e in arrel.findall(A + "entry"):
            entrades += 1
            actualitzat = (e.findtext(A + "updated") or "")[:10]
            ident = (e.findtext(A + "id") or "").strip()
            titol = net(e.findtext(A + "title") or "")
            ciutats, ens, estat, tipus, imp = [], "", "", "", ""
            for n in e.iter():
                t = local(n.tag)
                if t == "CityName" and n.text:
                    ciutats.append(n.text.strip())
                elif t == "Name" and not ens and n.text:
                    ens = n.text.strip()
                elif t == "ContractFolderStatusCode" and n.text:
                    estat = n.text.strip()
                elif t == "TotalAmount" and n.text and not imp:
                    imp = n.text.strip()
            codis, organisme = es_nostre(" ".join(ciutats) + " " + titol + " " + ens)
            if not codis and not organisme:
                continue
            clau = ident.rsplit("/", 1)[-1] or ident
            if clau in vistos:
                continue
            vistos.add(clau)
            enllac = ""
            for l in e.findall(A + "link"):
                enllac = l.get("href") or enllac
            print(f"  TROBAT {clau}: {codis} · {ens} — {titol[:90]}")
            el = element("placsp", clau, actualitzat, titol, ens, codis, enllac,
                         tipus="Contracte" + (f" ({ESTATS.get(estat, estat)})" if estat else ""),
                         ref=(f"{float(imp):,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".") if re.match(r"^[\d.]+$", imp) else ""))
            # Per a la contractació de La TdG dades (amb la de la Generalitat).
            el["fase"] = ESTATS.get(estat, estat).capitalize() if estat else ""
            el["import"] = float(imp) if re.match(r"^[\d.]+$", imp) else None
            trobats.append(el)
        seguent = None
        for l in arrel.findall(A + "link"):
            if l.get("rel") == "next":
                seguent = l.get("href")
        if url != cap:
            nous_llegits.append(url)
        url = seguent
        time.sleep(1)
    if not url:
        complet = True
    with open(ESTAT_PLACSP, "w", encoding="utf-8") as f:
        json.dump({"llegits": (nous_llegits + llegits)[:300], "pendent": None if complet else url}, f, indent=0)
    if not complet and not primera:
        avisos.append("Contractació de l'Estat: no s'ha pogut llegir tot el que s'ha publicat des de la revisió anterior; continua a la propera.")
    print(f"PLACSP: {pagines} fitxers, {entrades} entrades, {len(trobats)} dels nostres")
    if pagines and not entrades:
        avisos.append("La Plataforma de Contractació ha respost sense cap entrada (cal revisar el format).")
    return trobats


def utc_iso(t):
    """«2026-12-04T11:02:03.123+01:00» → «2026-12-04T10:02:03» (UTC)."""
    t = (t or "").strip()
    if not t:
        return ""
    try:
        d = dt.datetime.fromisoformat(t.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    except Exception:
        return ""


ESTATS = {"PRE": "anunci previ", "PUB": "en termini", "EV": "en avaluació", "ADJ": "adjudicat",
          "RES": "resolt", "ANUL": "anul·lat"}


# ---------------------------------------------------------------------------
# Senat: dades obertes (XML de la legislatura)
# ---------------------------------------------------------------------------
TIPUS_SENAT = {9: "Iniciativa", 12: "Pregunta", 13: "Pregunta", 14: "Pregunta", 15: "Interpel·lació", 16: "Moció"}


def senat(avisos):
    trobats, total, respostes = [], 0, 0
    for legis in (16, 15):
        for tf, nom in TIPUS_SENAT.items():
            if temps_esgotat(avisos, "Senat"):
                break
            print(f"  Senat: baixant tipoFich={tf} legis={legis}…")
            r = get(f"https://www.senado.es/web/ficopendataservlet?tipoFich={tf}&legis={legis}", intents=2)
            if r is None or len(r.content) < 200:
                continue
            try:
                arrel = ET.fromstring(r.content)
            except ET.ParseError:
                print(f"  Senat tipoFich={tf} legis={legis}: no és XML")
                continue
            respostes += 1
            registres = list(arrel)
            if len(registres) == 1 and len(list(registres[0])) > 1:
                registres = list(registres[0])
            total += len(registres)
            print(f"  Senat tipoFich={tf} legis={legis}: {len(registres)} registres, etiquetes {sorted({local(c.tag) for c in (registres[0] if registres else [])})[:14]}")
            for reg in registres:
                camps = {}
                for n in reg.iter():
                    if n.text and n.text.strip():
                        camps.setdefault(local(n.tag).lower(), n.text.strip())
                text = " ".join(camps.values())
                codis, organisme = es_nostre(text)
                if not codis and not organisme:
                    continue
                titol = next((v for k, v in camps.items() if "titulo" in k or "objeto" in k or "texto" in k), "") or text[:300]
                data = data_iso(next((v for k, v in camps.items() if "fecha" in k), ""))
                exp = next((v for k, v in camps.items() if "expediente" in k or k in ("numex", "numexp")), "")
                url = next((v for k, v in camps.items() if k.startswith("url") or v.startswith("http")), "")
                if not url:
                    url = "https://www.senado.es/web/actividadparlamentaria/iniciativas/index.html"
                autor = next((v for k, v in camps.items() if "autor" in k), "")
                clau = f"{legis}-{exp or resum_hash(titol)}"
                if any(t["id"] == "senat:" + clau for t in trobats):
                    continue
                print(f"  TROBAT {clau}: {codis} — {titol[:90]}")
                trobats.append(element("senat", clau, data, titol, autor or "Senat", codis, url,
                                       tipus=nom, ref=f"Exp. {exp}" if exp else ""))
    print(f"Senat: {respostes} fitxers, {total} registres, {len(trobats)} dels nostres")
    if not respostes:
        avisos.append("El Senat no ha respost.")
    return trobats


# ---------------------------------------------------------------------------
# e-Tauler (AOC): Diputació de Girona i Generalitat de Catalunya
# ---------------------------------------------------------------------------
def etauler_rss(font, ens_id, ens_nom, avisos, max_pagines=40):
    limit = (AVUI - dt.timedelta(days=max(DIES, 7))).isoformat()
    trobats, total, vistos = [], 0, set()
    for pagina in range(1, max_pagines + 1):
        if temps_esgotat(avisos, ens_nom):
            break
        r = get(f"https://tauler.seu-e.cat/api/rss?ens={ens_id}&locale=ca&page={pagina}")
        if r is None:
            if pagina == 1:
                avisos.append(f"El tauler de {ens_nom} no ha respost.")
            break
        try:
            arrel = ET.fromstring(r.content)
        except ET.ParseError:
            avisos.append(f"Resposta il·legible del tauler de {ens_nom}.")
            break
        items = arrel.findall(".//item")
        if not items:
            break
        mes_antiga = "9999"
        for it in items:
            total += 1
            titol = net(it.findtext("title") or "")
            enllac = (it.findtext("link") or "").strip().split("#")[0]
            desc = net(it.findtext("description") or "")
            data = data_iso(it.findtext("pubDate") or "")
            mes_antiga = min(mes_antiga, data or "9999")
            if not enllac or enllac in vistos:
                continue
            vistos.add(enllac)
            codis, organisme = es_nostre(titol + " " + desc)
            if not codis and not organisme:
                continue
            # Alguns anuncis només porten el número d'expedient com a títol: llavors, la descripció.
            if desc and (len(titol) < 25 or re.fullmatch(r"[\d/ .\-]+", titol)):
                titol = (titol + " · " if titol else "") + (desc if len(desc) < 300 else desc[:297] + "…")
            ident = re.sub(r"\W+", "", enllac.rsplit("/", 1)[-1].rsplit("=", 1)[-1])[-40:] or resum_hash(enllac)
            print(f"  TROBAT {ident}: {codis} — {titol[:90]}")
            el = element(font, ident, data, titol, ens_nom, codis, enllac, tipus="Anunci")
            trobats.append(el)
        if mes_antiga < limit:
            break
        time.sleep(1)
    print(f"{ens_nom}: {total} anuncis revisats, {len(trobats)} dels nostres")
    return trobats


def diputacio(avisos):
    return etauler_rss("diputacio", "8001760009", "Diputació de Girona", avisos)


def etauler(avisos):
    return etauler_rss("etauler", "1", "Generalitat de Catalunya", avisos, max_pagines=60)


# ---------------------------------------------------------------------------
# Congrés dels Diputats: BOCG (secció Congrés, sèrie D) i Diari de Sessions (06.12.2026)
# Els PDF tenen adreces fixes i numerades (public_oficiales/L15/CONG/BOCG/D/BOCG-15-D-518.PDF,
# …/DS/PL/DSCD-15-PL-157.PDF). Es guarda el darrer número revisat de cada sèrie («estat») i a
# cada passada es baixen els números nous; la primera vegada, els darrers PRIMERS_NUMS.
# El Congrés no deixa entrar els servidors de GitHub: corre al runner de casa.
# ---------------------------------------------------------------------------
ESTAT = {}
PRIMERS_NUMS = 12
LEGISLATURES_CORTS = (16, 15)
URL_CORTS = "https://www.congreso.es/public_oficiales"
MESOS_ES = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                        "septiembre", "octubre", "noviembre", "diciembre"], 1)}


class Resposta:
    def __init__(self, status, content):
        self.status_code, self.content = status, content


def baixa_corts(url, rang=False):
    """El Congrés rebutja Python (requests) i accepta Node: per a congreso.es es baixa amb Node
    (butlletins/baixa.mjs); per a la resta, amb requests. Torna una Resposta (o None)."""
    if "congreso.es" in url:
        import subprocess, tempfile
        with tempfile.NamedTemporaryFile(delete=False) as t:
            cami = t.name
        try:
            p = subprocess.run(["node", os.path.join(ARREL, "butlletins", "baixa.mjs"), url, cami] + (["rang"] if rang else []),
                               capture_output=True, text=True, timeout=150)
            status = int((p.stdout or "0").strip() or 0)
            with open(cami, "rb") as f:
                return Resposta(status, f.read())
        except Exception as e:
            print(f"  error {type(e).__name__} · {url}")
            return None
        finally:
            try:
                os.unlink(cami)
            except OSError:
                pass
    try:
        r = SESSIO.get(url, timeout=90, headers={"Range": "bytes=0-1023"} if rang else {})
        return Resposta(r.status_code, r.content)
    except Exception as e:
        print(f"  error {type(e).__name__} · {url}")
        return None


def es_document(contingut):
    c = (contingut or b"").lstrip()
    return c.startswith(b"%PDF") or c.startswith(b"<?xml")


def existeix_pdf(url):
    for i in range(2):
        r = baixa_corts(url, rang=True)
        if r is not None:
            ok = r.status_code in (200, 206) and es_document(r.content)
            if ok or r.status_code in (403, 404, 410):
                if r.status_code == 403:
                    print(f"  403 · {url}")
                return ok
        time.sleep(5)
    return False


def darrer_numero(url_de):
    """El darrer número publicat d'una sèrie (cerca per salts i després binària)."""
    if not existeix_pdf(url_de(1)):
        return 0
    baix, alt = 1, 2
    while existeix_pdf(url_de(alt)):
        baix, alt = alt, alt * 2
        if alt > 5000:
            return baix
    while alt - baix > 1:
        mig = (baix + alt) // 2
        if existeix_pdf(url_de(mig)):
            baix = mig
        else:
            alt = mig
    return baix


def text_pdf(contingut):
    from pypdf import PdfReader
    import io
    lector = PdfReader(io.BytesIO(contingut))
    return "\n".join((p.extract_text() or "") for p in lector.pages)


def data_corts(text):
    # 07.12.2026: la data del número és a la capçalera («Núm. 617 20 de octubre de 2026»); si no hi és,
    # la més recent de les primeres pàgines que no passi d'avui (el text en cita d'altres d'anys enrere).
    rx = r"(\d{1,2})\s+de\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\s+de\s+(\d{4})"
    m = re.search(r"N[úu]m\.\s*\d+\D{0,40}?" + rx, text[:3000], re.I)
    if m:
        return f"{m.group(3)}-{MESOS_ES[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    dates = [f"{y}-{MESOS_ES[mes.lower()]:02d}-{int(d):02d}" for d, mes, y in re.findall(rx, text[:8000], re.I)]
    dates = [d for d in dates if d <= AVUI.isoformat()]
    if dates:
        return max(dates)
    m = re.search(r"(\d{1,2})\s+de\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\s+de\s+(\d{4})", text[:6000], re.I)
    return f"{m.group(3)}-{MESOS_ES[m.group(2).lower()]:02d}-{int(m.group(1)):02d}" if m else ""


def fragments_nostres(text):
    """Per a cada esment dels nostres municipis (o del Consell Comarcal / Gavarres), un tros de
    text al voltant i els codis dels municipis que hi surten."""
    net_text = re.sub(r"[ \t]+", " ", re.sub(r"-\n(?=[a-zà-ú])", "", text))
    trossos, vistos = [], set()
    rxs = [rx for _, rx in MUNICIPIS] + [BISBAL_INVERS, RX_CCBE, RX_GAVARRES]
    for rx in rxs:
        for m in rx.finditer(net_text):
            ini = max(0, m.start() - 260)
            fi = min(len(net_text), m.end() + 260)
            # Un esment per paràgraf: es busca on comença i acaba el paràgraf.
            p0 = net_text.rfind("\n\n", 0, m.start())
            ini = max(ini, p0 + 2 if p0 >= 0 else 0)
            clau = ini // 400
            if clau in vistos:
                continue
            vistos.add(clau)
            tros = re.sub(r"\s+", " ", net_text[ini:fi]).strip()
            codis, org = es_nostre(tros)
            if codis or org:
                trossos.append((tros, codis))
    return trossos


def serie_corts(font, legis, serie, url_de, nom_doc, tipus, avisos):
    clau = f"{legis}-{serie}"
    darrer = ESTAT.get(clau)
    if darrer is None:
        ultim = darrer_numero(url_de)
        print(f"  {nom_doc} L{legis}: darrer número publicat {ultim}")
        if not ultim:
            return []
        darrer = max(0, ultim - PRIMERS_NUMS)
    trobats, falten, n = [], 0, darrer
    while falten < 3:
        if temps_esgotat(avisos, nom_doc):
            break
        n += 1
        url = url_de(n)
        r = baixa_corts(url)
        if r is None or r.status_code != 200 or not es_document(r.content):
            falten += 1
            continue
        falten = 0
        darrer = n
        try:
            if r.content.lstrip().startswith(b"<?xml"):      # el Senat dona el BOCG també en XML
                text = re.sub(r"\s+", " ", htmlmod.unescape(re.sub(rb"<[^>]+>", b" ", r.content).decode("utf-8", "replace")))
            else:
                text = text_pdf(r.content)
        except Exception as e:
            avisos.append(f"{nom_doc} núm. {n}: no s'ha pogut llegir ({type(e).__name__}).")
            continue
        url = url.replace("/xml/", "/pdf/").replace(".XML", ".PDF")   # a la fitxa, l'enllaç al PDF
        data = data_corts(text)
        trossos = fragments_nostres(text)
        print(f"  {nom_doc} L{legis} núm. {n} ({data}): {len(trossos)} esments")
        for i, (tros, codis) in enumerate(trossos):
            trobats.append(element(font, f"{legis}-{serie}-{n}-{i}", data, tros[:520], "", codis, url,
                                   tipus=tipus, ref=f"{nom_doc} núm. {n}"))
    ESTAT[clau] = darrer
    return trobats


def corts_legislatures(font, series, avisos, qui="El Congrés"):
    trobats, respostes = [], 0
    for legis in LEGISLATURES_CORTS:
        for serie, url_de, nom_doc, tipus in series(legis):
            abans = ESTAT.get(f"{legis}-{serie}")
            trobats += serie_corts(font, legis, serie, url_de, nom_doc, tipus, avisos)
            if ESTAT.get(f"{legis}-{serie}") or abans:
                respostes += 1
    if not respostes:
        avisos.append(f"{qui} no ha respost o encara no hi ha publicacions.")
    return trobats


def bocg(avisos):
    return corts_legislatures("bocg", lambda L: [
        ("D", lambda n, L=L: f"{URL_CORTS}/L{L}/CONG/BOCG/D/BOCG-{L}-D-{n}.PDF",
         "BOCG Congrés, sèrie D", "BOCG · Congrés dels Diputats (sèrie D)")], avisos)


def dscd(avisos):
    return corts_legislatures("dscd", lambda L: [
        ("PL", lambda n, L=L: f"{URL_CORTS}/L{L}/CONG/DS/PL/DSCD-{L}-PL-{n}.PDF",
         "Diari de Sessions, Ple", "Diari de Sessions · Ple i Diputació Permanent"),
        ("CO", lambda n, L=L: f"{URL_CORTS}/L{L}/CONG/DS/CO/DSCD-{L}-CO-{n}.PDF",
         "Diari de Sessions, Comissions", "Diari de Sessions · Comissions")], avisos)


# ---------------------------------------------------------------------------
# Premsa de la Diputació de Girona i del Parlament de Catalunya (06.12.2026)
# No tenen RSS: es llegeix la pàgina de notícies, s'obre cada notícia nova (les ja vistes es
# guarden a l'«estat») i només es desa si esmenta els nostres municipis, el Consell Comarcal
# o el Consorci de les Gavarres.
# ---------------------------------------------------------------------------
MESOS_CA = {m: i for i, m in enumerate(["gener", "febrer", "març", "abril", "maig", "juny", "juliol", "agost",
                                        "setembre", "octubre", "novembre", "desembre"], 1)}


def data_text(t):
    t = t or ""
    m = re.search(r"\b(\d{1,2})\s+(?:de\s+|d['’])(gener|febrer|març|abril|maig|juny|juliol|agost|setembre|octubre|novembre|desembre)\s+(?:de\s+)?(\d{4})", t, re.I)
    if m:
        return f"{m.group(3)}-{MESOS_CA[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    m = re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](20\d{2})\b", t)
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else ""


def cos_noticia(html):
    """El cos de la notícia, sense menús ni peu (per no trobar-hi esments que no són de la notícia)."""
    h = re.sub(r"<(script|style|nav|footer|header|aside|form)\b.*?</\1>", " ", html or "", flags=re.S | re.I)
    for etiqueta in ("article", "main"):
        m = re.search(rf"<{etiqueta}\b.*?</{etiqueta}>", h, re.S | re.I)
        if m:
            return m.group(0)
    return h


def premsa_llista(font, ens, url_llista, rx_enllac, base, avisos):
    r = get(url_llista)
    if r is None:
        avisos.append(f"La pàgina de notícies de {ens} no ha respost.")
        return []
    enllacos, vistos_ara = [], set()
    for m in rx_enllac.finditer(r.text):
        ident, url = m.group("id"), htmlmod.unescape(m.group("url"))
        if ident in vistos_ara:
            continue
        vistos_ara.add(ident)
        enllacos.append((ident, url if url.startswith("http") else base + url))
    print(f"  {ens}: {len(enllacos)} notícies a la llista")
    if not enllacos:
        avisos.append(f"No s'ha trobat cap notícia a la pàgina de {ens} (potser ha canviat).")
        return []
    vistos = ESTAT.get("vistos") or []
    trobats = []
    for ident, url in enllacos:
        if ident in vistos or temps_esgotat(avisos, ens):
            continue
        p = get(url, intents=2)
        if p is None:
            continue
        vistos.append(ident)
        cos = cos_noticia(p.text)
        tm = re.search(r"<h1\b[^>]*>(.*?)</h1>", cos, re.S | re.I) or re.search(r"<title>(.*?)</title>", p.text, re.S | re.I)
        titol = net(tm.group(1)) if tm else ""
        text = net(cos)
        codis, org = es_nostre(titol + " " + text)
        if not codis and not org:
            continue
        print(f"  TROBAT {ident}: {codis} — {titol[:90]}")
        trobats.append(element(font, ident, data_text(text[:1500]), titol or text[:200], ens, codis, url,
                               tipus="Notícia"))
    ESTAT["vistos"] = vistos[-500:]
    return trobats


def premsa_diputacio(avisos):
    return premsa_llista("premsa-diputacio", "Diputació de Girona", "https://www.ddgi.cat/web/noticies",
                         re.compile(r'href="(?P<url>(?:https?://www\.ddgi\.cat)?/web/noticia/(?P<id>\d+)/[^"#?]*)"', re.I),
                         "https://www.ddgi.cat", avisos)


def premsa_parlament(avisos):
    return premsa_llista("premsa-parlament", "Parlament de Catalunya",
                         "https://www.parlament.cat/web/actualitat/noticies/index.html",
                         re.compile(r'href="(?P<url>[^"]*noticies/index\.html\?p_format=D&(?:amp;)?p_id=(?P<id>\d+)[^"]*)"', re.I),
                         "https://www.parlament.cat", avisos)


def bocg_senat(avisos):
    # 07.12.2026: BOCG, secció Senat. Números seguits (BOCG_T_15_474…), en XML a senado.es.
    # El Senat no deixa entrar els servidors de GitHub: corre al runner de casa.
    return corts_legislatures("bocg-senat", lambda L: [
        ("T", lambda n, L=L: f"https://www.senado.es/legis{L}/publicaciones/xml/senado/bocg/BOCG_T_{L}_{n}.XML",
         "BOCG Senat", "BOCG · Senat")], avisos, qui="El Senat")


FONTS = {"bocg-senat": bocg_senat, "premsa-diputacio": premsa_diputacio, "premsa-parlament": premsa_parlament, "bocg": bocg, "dscd": dscd, "teu": teu, "placsp": placsp, "senat": senat, "diputacio": diputacio, "etauler": etauler}


def main():
    font = sys.argv[1] if len(sys.argv) > 1 else ""
    if font not in FONTS:
        sys.exit("Font desconeguda. Fonts: " + ", ".join(FONTS))
    cami = os.path.join(ARREL, "dades", f"{font}.json")
    try:
        with open(cami, encoding="utf-8") as f:
            abans = json.load(f)
    except Exception:
        abans = {}
    ESTAT.update(abans.get("estat") or {})
    avisos = []
    nous = FONTS[font](avisos)
    vells = {x["id"]: x for x in abans.get("items", [])}
    avui = AVUI.isoformat()
    for x in nous:
        x["trobat"] = vells.get(x["id"], {}).get("trobat") or avui
        vells[x["id"]] = x
    tall = (AVUI - dt.timedelta(days=CONSERVA)).isoformat()
    items = sorted((x for x in vells.values() if (x.get("data") or x["trobat"]) >= tall),
                   key=lambda x: (x.get("data") or "", x["id"]), reverse=True)
    sortida = {"generat": ARA.strftime("%d.%m.%Y %H.%M"), "items": items, "avisos": avisos}
    if ESTAT:
        sortida["estat"] = ESTAT
    os.makedirs(os.path.dirname(cami), exist_ok=True)   # al runner de casa, la carpeta pot no existir
    with open(cami, "w", encoding="utf-8") as f:
        json.dump(sortida, f, ensure_ascii=False, indent=1)
    print(f"Desat {cami}: {len(items)} elements ({len(nous)} trobats ara). Avisos: {avisos or 'cap'}")


if __name__ == "__main__":
    main()
