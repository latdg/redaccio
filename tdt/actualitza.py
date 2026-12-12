"""TDT i ràdio — La TdG · 05.11.2026

Baixa un cop al dia les llistes públiques de TDTChannels (tv.json i radio.json,
https://www.tdtchannels.com/listas/) i en desa una versió reduïda a tdt/ perquè la
pàgina tdt/index.html les llegeixi sense dependre de tdtchannels.com.

Si una baixada falla o arriba buida, no es toca el fitxer que ja hi ha.

14.11.2026: també la programació (EPG) de TDTChannels (epg/TV.json i epg/RADIO.json),
reduïda a les cadenes i emissores de les llistes i a la franja d'avui i demà, a tdt/epg.json.
«python tdt/actualitza.py epg» només baixa la programació (el workflow ho fa cada 6 hores).

22.11.2026: «Món». A la mateixa hora, la llista oberta d'iptv-org (https://github.com/iptv-org/iptv,
la que fa servir FreeTV) a tdt/mon.json: totes les cadenes del món amb senyal obert, sense les
d'adults, les tancades ni les de la llista de bloqueig, i sense les que ja hi ha a TDTChannels.
Les cadenes i emissores internacionals de TDTChannels es reclassifiquen per país (camp «cc») i les
de televisió hi sumen els senyals d'iptv-org que no tenien (marcats amb «fi»). Si iptv-org falla,
es manté el mon.json anterior i la classificació i els senyals de l'última llista bona.

22.11.2026: senyals caiguts. A la mateixa execució es prova cada senyal (.m3u8 i ràdio). D'iptv-org es
treuen els que no existeixen, no responen o no envien res; de TDTChannels, només els que segur que no
funcionen (404, servidor inexistent o que rebutja la connexió, pàgina en lloc de senyal), i les eventuals no es proven. Les cadenes de TDTChannels que es queden sense cap senyal
porten «mort»: 1 (la pàgina les amaga, però es poden veure a «Caigudes»); les d'iptv-org, no es desen.
Les respostes «prohibit» (401, 403, 451) no compten com a caigudes: la prova es fa des de GitHub, fora
d'Espanya, i moltes cadenes bloquegen per país. L'endemà es torna a provar tot.

05.12.2026: Pluto TV i Plex. Les cadenes de les dues plataformes gratuïtes amb anuncis (FAST) que s'emeten a
Espanya, de les llistes públiques de Matt Huisman (i.mjh.nz, les mateixes adreces jmp2.uk que fa servir
iptv-org), entren al Món amb «cc» ES i àmbit propi («ca»: «Pluto TV» o «Plex»). Les que ja hi són (per adreça
o pel nom d'una cadena espanyola) no es repeteixen: s'hi afegeixen com un senyal més, amb la font («fs»).
Cada canal porta a «ee» les claus de programació que no són de TDTChannels: l'identificador d'iptv-org
(la guia la baixa el workflow guia.yml) i, per a Pluto TV i Plex, «PlutoTV/<regió>#<id>» o «Plex/<regió>#<id>»
(la pàgina llegeix la programació directament dels fitxers XMLTV de i.mjh.nz).
"""
import gzip
import hashlib
import json
import re
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

FONTS = {
    "tv": "https://www.tdtchannels.com/lists/tv.json",
    "radio": "https://www.tdtchannels.com/lists/radio.json",
}
FONTS_EPG = {
    "tv": "https://www.tdtchannels.com/epg/TV.json",
    "radio": "https://www.tdtchannels.com/epg/RADIO.json",
}
# 14.11.2026: si la de TDTChannels falla, la mateixa programació publicada a OndaChannels (mateix projecte).
RECANVI_EPG = {"radio": "https://www.ondachannels.com/epg/RADIO.json"}
CARPETA = Path(__file__).resolve().parent
LOGOS = CARPETA / "logos"
TIPUS_IMATGE = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif", "image/svg+xml": "svg"}


def baixa_logo(url):
    """Copia el logotip a tdt/logos/ (un cop; si ja hi és, no es torna a baixar).
    Torna l'adreça relativa o None si no s'ha pogut."""
    h = hashlib.sha1(url.encode()).hexdigest()[:16]
    ja = list(LOGOS.glob(h + ".*"))
    if ja:
        return "logos/" + ja[0].name
    try:
        r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (LaTdG-redaccio)"})
        tipus = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if r.status_code != 200 or tipus not in TIPUS_IMATGE or not (200 < len(r.content) < 600_000):
            return None
        fitxer = LOGOS / f"{h}.{TIPUS_IMATGE[tipus]}"
        fitxer.write_bytes(r.content)
        return "logos/" + fitxer.name
    except Exception:  # noqa: BLE001
        return None


def logos_locals(totes):
    """Substitueix l'adreça de cada logotip per la còpia local quan s'ha pogut baixar."""
    LOGOS.mkdir(exist_ok=True)
    urls = sorted({c["l"] for canals in totes for c in canals if c.get("l", "").startswith("http")})
    with ThreadPoolExecutor(16) as ex:
        local = dict(zip(urls, ex.map(baixa_logo, urls)))
    for canals in totes:
        for c in canals:
            if local.get(c.get("l")):
                c["lo"] = c["l"]          # adreça original, per si cal
                c["l"] = local[c["l"]]
    print(f"🖼️ logotips: {sum(1 for v in local.values() if v)} de {len(urls)} copiats")


def redueix(dades):
    canals = []
    for pais in dades.get("countries", []):
        for ambit in pais.get("ambits", []):
            for c in ambit.get("channels", []):
                opcions = []
                for o in c.get("options") or []:
                    if not o.get("url"):
                        continue
                    op = {"f": o.get("format") or "", "u": o["url"]}
                    if o.get("geo2"):
                        op["g"] = o["geo2"]
                    if o.get("res"):
                        op["r"] = o["res"]
                    if o.get("lang"):
                        op["ll"] = o["lang"]
                    opcions.append(op)
                canal = {
                    "n": c.get("name") or "",
                    "a": ambit.get("name") or "",
                    "p": pais.get("name") or "",
                    "o": opcions,
                }
                for clau, camp in (("l", "logo"), ("w", "web"), ("e", "epg_id"), ("ref", "referer")):
                    if c.get(camp):
                        canal[clau] = c[camp]
                if c.get("extra_info"):
                    canal["x"] = c["extra_info"]
                canals.append(canal)
    return canals


# ---------- Món (iptv-org) · 22.11.2026 ----------
IPTV = "https://iptv-org.github.io/api/"
# Àmbits temàtics de TDTChannels → categories d'iptv-org.
CAT_AMBIT = {"Musicales": "music", "Religiosos": "religious", "Deportivos Int.": "sports"}
# Països tal com surten als noms de TDTChannels («La7 Italia», «Canal 7 Argentina»…).
PAISOS_NOM = {
    "andorra": "AD", "alemania": "DE", "argentina": "AR", "australia": "AU", "austria": "AT", "belgica": "BE",
    "bolivia": "BO", "brasil": "BR", "bulgaria": "BG", "canada": "CA", "chile": "CL", "china": "CN",
    "colombia": "CO", "corea del sur": "KR", "corea": "KR", "costa rica": "CR", "croacia": "HR", "cuba": "CU",
    "dinamarca": "DK", "ecuador": "EC", "egipto": "EG", "el salvador": "SV", "eslovaquia": "SK",
    "eslovenia": "SI", "estonia": "EE", "filipinas": "PH", "finlandia": "FI", "francia": "FR", "grecia": "GR",
    "guatemala": "GT", "honduras": "HN", "hungria": "HU", "india": "IN", "indonesia": "ID", "irlanda": "IE",
    "islandia": "IS", "israel": "IL", "italia": "IT", "japon": "JP", "letonia": "LV", "lituania": "LT",
    "luxemburgo": "LU", "malta": "MT", "marruecos": "MA", "mexico": "MX", "monaco": "MC", "nicaragua": "NI",
    "noruega": "NO", "paises bajos": "NL", "holanda": "NL", "panama": "PA", "paraguay": "PY", "peru": "PE",
    "polonia": "PL", "portugal": "PT", "puerto rico": "PR", "qatar": "QA", "reino unido": "GB", "uk": "GB",
    "republica checa": "CZ", "republica dominicana": "DO", "rumania": "RO", "rusia": "RU", "serbia": "RS",
    "suecia": "SE", "suiza": "CH", "turquia": "TR", "ucrania": "UA", "uruguay": "UY", "usa": "US",
    "eeuu": "US", "estados unidos": "US", "venezuela": "VE", "oman": "OM", "arabia saudi": "SA",
    "emiratos": "AE", "espana": "ES", "canarias": "ES", "catar": "QA", "pakistan": "PK", "iran": "IR",
    "singapur": "SG", "taiwan": "TW", "ghana": "GH", "chequia": "CZ", "bielorrusia": "BY", "montenegro": "ME",
    "albania": "AL", "trinidad y tobago": "TT", "gibraltar": "GI", "argelia": "DZ", "tunez": "TN", "nigeria": "NG", "sudafrica": "ZA", "kenia": "KE",
}
# 22.11.2026: comunitat autònoma de les cadenes espanyoles d'iptv-org (camp «subdivision», ISO 3166-2:ES,
# que pot ser la comunitat o la província), amb el mateix nom d'àmbit que fa servir TDTChannels.
COMUNITATS = {"AN": "Andalucía", "AR": "Aragón", "AS": "P. de Asturias", "IB": "Illes Balears", "CN": "Canarias",
              "CB": "Cantabria", "CL": "Castilla y León", "CM": "Castilla-La Mancha", "CT": "Cataluña", "CE": "Ceuta",
              "EX": "Extremadura", "GA": "Galicia", "RI": "La Rioja", "MD": "C. de Madrid", "ML": "Melilla",
              "MC": "R. de Murcia", "NC": "C. Foral de Navarra", "PV": "País Vasco", "VC": "C. Valenciana"}
PROVINCIES = {"AN": "AL CA CO GR H J MA SE", "AR": "HU TE Z", "AS": "O", "IB": "PM", "CN": "GC TF", "CB": "S",
              "CL": "AV BU LE P SA SG SO VA ZA", "CM": "AB CR CU GU TO", "CT": "B GI L T", "EX": "BA CC",
              "GA": "C LU OU PO", "RI": "LO", "MD": "M", "MC": "MU", "NC": "NA", "PV": "VI SS BI", "VC": "A CS V"}
PROVINCIA_COMUNITAT = {p: ca for ca, ps in PROVINCIES.items() for p in ps.split()}


# 05.12.2026: comunitat pel nom de la cadena o de la ciutat (quan iptv-org no dona la zona).
LLOCS_COMUNITAT = {
    "Cataluña": "catalunya, cataluna, barcelona, bcn, girona, lleida, tarragona, reus, mataro, sabadell, terrassa, badalona, "
                "cardedeu, tvreus, vic, manresa, igualada, olot, figueres, emporda, maresme, penedes, osona, garrotxa, tortosa, "
                "granollers, vilanova, sitges, hospitalet, cornella, sant cugat, vilafranca, berga, solsona, balaguer, tremp, "
                "puigcerda, banyoles, palafrugell, blanes, televisio de catalunya, tv3",
    "C. Valenciana": "comunitat valenciana, valencia, valenciana, alacant, alicante, castello, castellon, elx, elche, alcoi, "
                     "alcoy, gandia, benidorm, xativa, ontinyent, torrevieja, orihuela, vila real, villarreal, sagunt, sagunto, "
                     "la vall, apunt, a punt",
    "Andalucía": "andalucia, malaga, marbella, mijas, manilva, sevilla, granada, cordoba, almeria, cadiz, jerez, huelva, jaen, "
                 "estepona, fuengirola, algeciras, motril, ronda, torremolinos, benalmadena, antequera, linares, ubeda, guadix",
    "C. de Madrid": "comunidad de madrid, madrid, alcala de henares, getafe, mostoles, fuenlabrada, leganes, alcorcon",
    "Galicia": "galicia, galega, galego, coruna, vigo, santiago de compostela, ourense, lugo, pontevedra, ferrol",
    "País Vasco": "pais vasco, euskadi, bilbao, donostia, gipuzkoa, bizkaia, araba, vitoria, gasteiz, hamaika, eitb",
    "Canarias": "canarias, canaria, tenerife, lanzarote, fuerteventura, las palmas, la palma, gomera, el hierro",
    "Illes Balears": "illes balears, mallorca, menorca, eivissa, ibiza, formentera, balears, baleares",
    "Aragón": "aragon, zaragoza, huesca, teruel",
    "P. de Asturias": "asturias, oviedo, gijon, aviles",
    "Cantabria": "cantabria, santander, torrelavega",
    "Castilla y León": "castilla y leon, valladolid, leon, aranda, burgos, salamanca, segovia, soria, avila, zamora, palencia, ponferrada",
    "Castilla-La Mancha": "castilla la mancha, toledo, albacete, ciudad real, cuenca, talavera, puertollano",
    "Extremadura": "extremadura, badajoz, caceres, merida, plasencia",
    "R. de Murcia": "region de murcia, murcia, cartagena, lorca",
    "C. Foral de Navarra": "navarra, nafarroa, pamplona, iruna",
    "La Rioja": "la rioja, rioja, logrono",
    "Ceuta": "ceuta", "Melilla": "melilla",
}
# Els llocs de més d'una paraula, primer («la palma» abans que «palma», «castilla la mancha» abans que «mancha»).
LLOCS_ORDENATS = sorted(((l.strip(), ca) for ca, ll in LLOCS_COMUNITAT.items() for l in ll.split(",") if l.strip()),
                        key=lambda x: -len(x[0]))
# Noms que tenen un lloc però no són de la comunitat (equips, cadenes estatals).
NO_LLOC = re.compile(r"\b(real madrid|atletico de madrid|rayo vallecano|tve|rne|antena 3|clan|congreso|senado)\b")
# Cadenes espanyoles sense comunitat → àmbit estatal de TDTChannels segons la categoria d'iptv-org.
CAT_AMBIT_ES = {"news": "Informativos", "legislative": "Informativos", "business": "Informativos",
                "sports": "Deportivos", "kids": "Infantiles", "animation": "Infantiles",
                # 05.12.2026: perquè no en quedi cap a «Altres cadenes espanyoles»
                "movies": "Cine y series", "series": "Cine y series", "classic": "Cine y series", "comedy": "Cine y series",
                "religious": "Religiosos", "music": "Musicales",
                "documentary": "Cultura y documentales", "culture": "Cultura y documentales", "education": "Cultura y documentales",
                "science": "Cultura y documentales", "travel": "Cultura y documentales", "outdoor": "Cultura y documentales",
                "lifestyle": "Cultura y documentales", "cooking": "Cultura y documentales", "auto": "Cultura y documentales"}
ESTATALS_ES = re.compile(r"\b(tve|rne|clan|antena 3|la 1|la 2|telecinco|cuatro|lasexta|24h)\b")


def comunitat_del_nom(*textos):
    t = " ".join(normalitza(x) for x in textos if x)
    if not t or NO_LLOC.search(t):
        return None
    for lloc, ca in LLOCS_ORDENATS:
        if re.search(rf"\b{lloc}\b", t):
            return ca
    return None


def ambit_es(nom, cat):
    """Àmbit estatal (de TDTChannels) d'una cadena espanyola que no és de cap comunitat."""
    if ESTATALS_ES.search(normalitza(nom)):
        return "Generalistas"
    return CAT_AMBIT_ES.get(cat) or "Temáticos"


def comunitat(subdivisio):
    codi = str(subdivisio or "").upper().removeprefix("ES-")
    return COMUNITATS.get(codi) or COMUNITATS.get(PROVINCIA_COMUNITAT.get(codi, ""))


# Dominis de país que no indiquen el país (es fan servir per a qualsevol cosa).
TLD_GENERICS = {"tv", "fm", "me", "io", "ai", "co", "ws", "cc", "to", "ly", "am", "gg", "la", "eu", "int"}


def normalitza(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", t).strip()


def clau_nom(t):
    """Nom per comparar cadenes: sense accents, signes, «HD», «TV» ni el país al final."""
    t = normalitza(t)
    for pais in sorted(PAISOS_NOM, key=len, reverse=True):
        t = re.sub(rf"\b{pais}$", "", t).strip()
    t = re.sub(r"\b(hd|fhd|uhd|4k|sd|tv|channel|canal)\b", " ", t)
    return re.sub(r"\s+", "", t)


# 05.12.2026: internacionals de TDTChannels que són d'un país però no ho diuen ni el nom ni el web.
# Les que són de debò internacionals (Euronews, CNN Internacional, ONU, FIBA, Eurovisió…) queden sense país.
PAIS_CADENA = {"bloomberg europe": "GB", "ntn24 america": "CO", "tastemade": "US", "fashion tv": "FR",
               "miami tv": "US", "classic mr bean": "GB", "akc tv": "US", "earth tv": "DE", "servustv": "AT",
               "ufc": "US", "x games": "US", "pro padel league": "US", "tomorrowland": "BE", "chillhop": "NL",
               "lofi hip hop": "FR", "v2beat": "IT",
               # ràdio
               "cbn": "US", "radio exterior": "ES"}


def pais_del_nom(nom):
    n = normalitza(nom)
    for cad in sorted(PAIS_CADENA, key=len, reverse=True):
        if re.search(rf"\b{cad}\b", n):
            return PAIS_CADENA[cad]
    for pais in sorted(PAISOS_NOM, key=len, reverse=True):
        if re.search(rf"\b{pais}\b", n):
            return PAISOS_NOM[pais]
    return None


def pais_del_web(web):
    m = re.match(r"https?://([^/:?#]+)", str(web or ""))
    if not m:
        return None
    tld = m.group(1).lower().rsplit(".", 1)[-1]
    if len(tld) != 2 or tld in TLD_GENERICS:
        return None
    return "GB" if tld == "uk" else tld.upper()


def format_senyal(u):
    if re.search(r"(youtube\.com|youtu\.be)/", u):
        return "youtube"
    if re.search(r"\.m3u8?(\?|$)", u.split("#")[0], re.I):
        return "m3u8"
    return None


def baixa_iptv():
    """Torna {fitxer: dades} de l'API d'iptv-org, o None si falla alguna de les imprescindibles."""
    dades = {}
    for nom in ("channels", "streams", "logos", "blocklist", "feeds"):
        try:
            r = requests.get(IPTV + nom + ".json", timeout=180, headers={"User-Agent": "LaTdG-redaccio/1.0"})
            r.raise_for_status()
            d = r.json()
            if not isinstance(d, list):
                raise ValueError("no és una llista")
            dades[nom] = d
        except Exception as e:  # noqa: BLE001
            print(f"❌ iptv-org {nom}: {e}")
            if nom in ("channels", "streams"):
                return None
            dades[nom] = []
    if len(dades["channels"]) < 1000 or len(dades["streams"]) < 1000:
        print("❌ iptv-org: llista massa curta")
        return None
    return dades


def mon(ara, llistes):
    """Reclassifica les internacionals de TDTChannels i desa tdt/mon.json (llistes: {"tv": [...], "radio": [...]})."""
    # Classificació i senyals de l'última llista bona, per si avui iptv-org falla.
    vell = {}
    for nom in llistes:
        try:
            for c in json.loads((CARPETA / f"{nom}.json").read_text(encoding="utf-8"))["canals"]:
                if c.get("p") in ("International", "Spain"):
                    vell[(nom, c["n"])] = c
        except Exception:  # noqa: BLE001
            pass

    dades = baixa_iptv()
    canals_iptv, per_nom, senyals = {}, {}, {}
    if dades:
        bloquejats = {b.get("channel") for b in dades["blocklist"] if isinstance(b, dict)}
        for c in dades["channels"]:
            if not isinstance(c, dict) or not c.get("id") or not c.get("name"):
                continue
            if c.get("is_nsfw") or c.get("closed") or c.get("replaced_by") or c["id"] in bloquejats:
                continue
            canals_iptv[c["id"]] = c
        for s in dades["streams"]:
            if not isinstance(s, dict) or s.get("channel") not in canals_iptv or not s.get("url"):
                continue
            f = format_senyal(s["url"])
            if not f:
                continue
            ll = senyals.setdefault(s["channel"], [])
            if any(o["u"] == s["url"] for o in ll):
                continue
            op = {"f": f, "u": s["url"], "fi": 1}
            if s.get("quality"):
                op["r"] = s["quality"]
            if s.get("label"):
                op["ll"] = s["label"]
            if s.get("referrer"):
                op["rf"] = s["referrer"]
            ll.append(op)
        for cid in senyals:
            c = canals_iptv[cid]
            for n in [c["name"], *(c.get("alt_names") or [])]:
                k = clau_nom(n)
                if k:
                    per_nom.setdefault(k, []).append(cid)

    def troba(nom, cc):
        cands = per_nom.get(clau_nom(nom)) or []
        if cc:
            cands = [x for x in cands if (canals_iptv[x].get("country") or "").upper().replace("UK", "GB") == cc] or (cands if len(cands) == 1 else [])
        return cands[0] if len(cands) == 1 or (cands and cc) else None

    usats = set()
    # Les de TDTChannels que ja són a Espanya no es repeteixen al Món.
    # 05.12.2026: però els seus senyals d'iptv-org s'afegeixen a la cadena de TDTChannels (marcats «fi»),
    # perquè des de dins del canal es pugui triar una altra font si la de TDTChannels no es veu.
    afegits_es = 0
    for c in llistes.get("tv", []):
        if c.get("p") != "Spain":
            continue
        if dades:
            for cid in per_nom.get(clau_nom(c["n"])) or []:
                if (canals_iptv[cid].get("country") or "").upper() == "ES":
                    usats.add(cid)
                    afegeix_ee(c, cid)
                    ja = {o["u"] for o in c["o"]}
                    nous = [dict(o) for o in senyals.get(cid, []) if o["u"] not in ja]
                    c["o"] += nous
                    afegits_es += len(nous)
        elif ("tv", c["n"]) in vell:
            # iptv-org ha fallat avui: es mantenen els senyals seus de l'última llista bona.
            ja = {o["u"] for o in c["o"]}
            c["o"] += [o for o in vell[("tv", c["n"])].get("o", []) if o.get("fi") and o["u"] not in ja]
            for k in vell[("tv", c["n"])].get("ee") or []:
                afegeix_ee(c, k)
    print(f"🇪🇸 senyals d'iptv-org afegits a cadenes espanyoles de TDTChannels: {afegits_es}")
    reclassificades = 0
    for nom, canals in llistes.items():
        for c in canals:
            if c.get("p") != "International":
                continue
            cc = pais_del_nom(c["n"]) or pais_del_web(c.get("w"))
            cat = CAT_AMBIT.get(c.get("a"))
            cid = troba(c["n"], cc) if nom == "tv" and dades else None
            if cid:
                usats.add(cid)
                afegeix_ee(c, cid)
                ic = canals_iptv[cid]
                cc = cc or ((ic.get("country") or "").upper().replace("UK", "GB") or None)
                cat = cat or ((ic.get("categories") or [None])[0])
                ja = {o["u"] for o in c["o"]}
                c["o"] += [o for o in senyals.get(cid, []) if o["u"] not in ja]
            elif not dades and (nom, c["n"]) in vell:
                v = vell[(nom, c["n"])]
                ja = {o["u"] for o in c["o"]}
                c["o"] += [o for o in v.get("o", []) if o.get("fi") and o["u"] not in ja]
                for k in v.get("ee") or []:
                    afegeix_ee(c, k)
                cc = cc or v.get("cc")
                cat = cat or v.get("k")
            if cc == "ES" and nom == "radio":
                # 05.12.2026: Radio Exterior (RNE) és espanyola: va amb les estatals d'Espanya
                c["p"], c["a"] = "Spain", "Populares"
                c.pop("cc", None)
                reclassificades += 1
            elif cc:
                c["cc"] = cc
                reclassificades += 1
            if cat:
                c["k"] = cat
    print(f"🌍 internacionals de TDTChannels amb país: {reclassificades}")
    if not dades:
        return False

    logos = {}
    for l in dades["logos"]:
        if isinstance(l, dict) and l.get("channel") and str(l.get("url", "")).startswith("http"):
            # el logotip general de la cadena (sense «feed») té preferència
            if l["channel"] not in logos or (not l.get("feed") and logos[l["channel"]][0]):
                logos[l["channel"]] = (bool(l.get("feed")), l["url"])
    # Comunitat de les cadenes espanyoles segons la zona d'emissió dels seus senyals («s/ES-CT», «s/ES-B»…).
    comunitat_feed = {}
    for f in dades.get("feeds", []):
        if not isinstance(f, dict) or not f.get("channel"):
            continue
        for zona in f.get("broadcast_area") or []:
            if isinstance(zona, str) and zona.upper().startswith("S/ES-") and comunitat(zona[2:]):
                if f.get("is_main") or f["channel"] not in comunitat_feed:
                    comunitat_feed[f["channel"]] = comunitat(zona[2:])
                break
    sortida = []
    for cid, ops in senyals.items():
        if cid in usats or not ops:
            continue
        ic = canals_iptv[cid]
        canal = {"n": ic["name"], "a": "", "p": "Món", "cc": (ic.get("country") or "").upper().replace("UK", "GB"), "o": [], "ee": [cid]}
        for o in ops:
            o = dict(o)
            rf = o.pop("rf", None)
            if rf and not canal.get("ref"):
                canal["ref"] = rf
            canal["o"].append(o)
        cats = [k for k in (ic.get("categories") or []) if isinstance(k, str)]
        if canal["cc"] == "ES":
            # 05.12.2026: si iptv-org no dona la comunitat, pel nom de la cadena o de la ciutat; si no és de
            # cap comunitat, l'àmbit estatal segons la categoria (Informativos, Deportivos, Infantiles…).
            # el nom (ciutat o comarca) mana sobre la zona d'iptv-org, que de vegades s'equivoca (Television Aranda)
            ca = (comunitat_del_nom(ic["name"], ic.get("city")) or comunitat(ic.get("subdivision")) or comunitat_feed.get(cid)
                  or ambit_es(ic["name"], cats[0] if cats else None))
            if ca:
                canal["ca"] = ca
        if cats:
            canal["k"] = cats[0]
        if cid in logos:
            canal["l"] = logos[cid][1]
        webs = ic.get("website")
        web = webs[0] if isinstance(webs, list) and webs else webs if isinstance(webs, str) else None
        if web:
            canal["w"] = web
        sortida.append(canal)
    try:
        prova_senyals(sortida, "iptv-org")
        sortida = [c for c in sortida if c.get("o")]
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ prova de senyals d'iptv-org: {e}")
    if len(sortida) < 500:
        print(f"❌ Món: només {len(sortida)} cadenes; es manté l'anterior")
        return False
    try:
        sortida[:] = fusiona_espanyoles(llistes, sortida)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ fusió de les cadenes espanyoles: {e}")
    try:
        sortida[:] = fusiona_paisos(llistes, sortida)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ fusió de les cadenes repetides dels països: {e}")
    try:
        fast(llistes, sortida)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ Pluto TV i Plex: {e}")
    try:
        emix(llistes, sortida)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ EMix: {e}")
    try:
        propies(llistes, sortida)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ Llistes pròpies: {e}")
    sortida.sort(key=lambda c: normalitza(c["n"]))
    (CARPETA / "mon.json").write_text(json.dumps({
        "actualitzat": ara.strftime("%d.%m.%Y %H.%M"),
        "font": "iptv-org (https://github.com/iptv-org/iptv)",
        "canals": sortida,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"✅ Món: {len(sortida)} cadenes")
    return True


# ---------- Cadenes espanyoles repetides amb un altre nom · 05.12.2026 ----------
# Moltes cadenes d'iptv-org ja són a TDTChannels amb el nom escrit diferent («Lleida Televisio» i «Lleida TV»,
# «24 Horas Catalunya» i «24h Catalunya», «Urola Telebista» i «Urola TB»). Es comparen sense les paraules de
# «televisió» i sense el que va entre parèntesis; si coincideixen (o un nom comença amb l'altre, dins la
# mateixa comunitat, o el que sobra és el nom de la comunitat), el senyal d'iptv-org passa a la cadena de
# TDTChannels com una font més i la d'iptv-org desapareix de la llista.
PARAULES_TELE = {"tv", "television", "televisio", "televisao", "telebista", "tb", "rtv", "rtvc", "radio", "canal",
                 "la", "el", "de", "del", "hd", "fhd", "sd", "tele", "teve"}
NO_FUSIONAR = {"internacional", "international", "america", "europa", "english"}
COMUNITATS_TDT = set(COMUNITATS.values())
NOMS_COMUNITAT = {"Cataluña": "Catalunya", "C. Valenciana": "Valenciana", "País Vasco": "Euskadi", "Illes Balears": "Balears",
                  "P. de Asturias": "Asturias", "R. de Murcia": "Murcia", "C. de Madrid": "Madrid", "C. Foral de Navarra": "Navarra"}


def clau_es(n):
    t = normalitza(re.sub(r"\(.*?\)", " ", n or ""))
    t = re.sub(r"\b24 horas\b", "24h", t)
    t = re.sub(r"\bplus\b", "mas", t)
    return "".join(w for w in re.findall(r"[a-z0-9]+", t) if w not in PARAULES_TELE)


# 05.12.2026: la mateixa versió d'una cadena es diu diferent a cada llista segons l'idioma del nom
# («Euronews Español» a Plex, «Euronews Spanish» a iptv-org; «Deutsch» i «German»): l'idioma es compara pel codi.
LLENGUES_NOM = {"es": "espanol spanish castellano espana spain", "de": "deutsch german aleman alemania",
                "fr": "francais french frances", "it": "italiano italian", "pt": "portugues portuguese",
                "en": "english ingles", "ru": "russian ruso russkiy", "ar": "arabic arabe", "el": "greek griego",
                "hu": "hungarian hungaro", "tr": "turkish turco", "pl": "polish polaco"}
PARAULA_LLENGUA = {w: k for k, ws in LLENGUES_NOM.items() for w in ws.split()}


def clau_llengua(n):
    t = " ".join(PARAULA_LLENGUA.get(w, w) for w in normalitza(n).split())
    return clau_nom(t)


def sense_castella(n):
    """El nom sense la paraula que diu que és la versió en castellà («Euronews Español» → «Euronews»)."""
    t = " ".join(w for w in normalitza(n).split() if PARAULA_LLENGUA.get(w) != "es")
    return t if t != normalitza(n) else ""


def fusiona_espanyoles(llistes, sortida):
    tdt = [c for c in llistes.get("tv", []) if c.get("p") == "Spain"]
    per_clau = {}
    for c in tdt:
        if clau_es(c["n"]):
            per_clau.setdefault(clau_es(c["n"]), []).append(c)
    per_url = {o["u"]: c for c in tdt for o in c.get("o", []) if o.get("u")}
    queden, fusionades = [], 0
    for c in sortida:
        k = clau_es(c["n"])
        if c.get("cc") != "ES" and c.get("ca") not in FONTS_FAST:
            # una versió en castellà («Euronews Spanish») d'una cadena que ja és a TDTChannels: hi va com a font
            sc = sense_castella(c["n"])
            d = (per_clau.get(clau_es(sc)) or [None])[0] if sc and len(per_clau.get(clau_es(sc)) or []) == 1 else None
            if d is None:
                queden.append(c)
                continue
            ja = {o["u"] for o in d["o"]}
            d["o"] += [dict(o, fi=1) for o in c["o"] if o["u"] not in ja]
            for kk in c.get("ee") or []:
                afegeix_ee(d, kk)
            fusionades += 1
            continue
        if c.get("ca") in FONTS_FAST:
            queden.append(c)
            continue
        ca = c.get("ca")
        com = ca in COMUNITATS_TDT
        # el mateix senyal ja és a una cadena de TDTChannels: és la mateixa cadena
        cands = list({id(per_url[o["u"]]): per_url[o["u"]] for o in c["o"] if o.get("u") in per_url}.values())
        if len(cands) > 1 and c["o"] and all(o.get("u") in per_url for o in c["o"]):
            fusionades += 1      # tots els seus senyals ja són a cadenes de TDTChannels (p. ex. «7TV», un per província)
            continue
        if not cands and len(k) >= 3:
            cands = per_clau.get(k) or []
        if not cands and k:
            parcials = []
            for k2, cs in per_clau.items():
                curt, llarg = sorted((k, k2), key=len)
                if not llarg.startswith(curt) or not curt:
                    continue
                sobra = llarg[len(curt):]
                if sobra.isdigit() or sobra in NO_FUSIONAR:
                    continue
                for d in cs:
                    if com and d.get("a") == ca:
                        bo = sobra == clau_es(ca) or sobra == clau_es(NOMS_COMUNITAT.get(ca, ""))
                        if bo or len(curt) >= 3:     # «7TV» només amb «7TV Andalucía», no amb «7TV Almería»
                            parcials.append((bo, d))
                    elif not com and len(curt) >= 4:
                        parcials.append((False, d))
            exactes = [d for bo, d in parcials if bo]
            cands = exactes if len(exactes) == 1 else [d for _, d in parcials] if len(parcials) == 1 else []
        if len(cands) != 1:
            queden.append(c)
            continue
        d = cands[0]
        ja = {o["u"] for o in d["o"]}
        d["o"] += [dict(o, fi=1) for o in c["o"] if o["u"] not in ja]
        for kk in c.get("ee") or []:
            afegeix_ee(d, kk)
        for camp in ("l", "w"):
            if c.get(camp) and not d.get(camp):
                d[camp] = c[camp]
        fusionades += 1
    print(f"🇪🇸 {fusionades} cadenes d'iptv-org fusionades amb la de TDTChannels que té un altre nom")
    return queden



def clau_pais(n):
    """Més estricta que clau_es: «ATV+» no és «ATV», ni «Omroep Brabant Radio» és «Omroep Brabant»."""
    t = normalitza(re.sub(r"\(.*?\)", " ", n or ""))
    clau = "".join(w for w in re.findall(r"[a-z0-9]+", t) if w not in {"tv", "television", "hd", "fhd", "sd", "uhd", "4k"})
    return clau + "".join(x for x in "+!" if x in (n or ""))


def fusiona_paisos(llistes, sortida):
    """05.12.2026: dins de cada país (França, Portugal, Andorra i la resta), una sola cadena per nom: les que
    es diuen igual (sense «TV», «HD»…) s'ajunten en una, amb tots els senyals com a fonts. Mana la de
    TDTChannels (internacionals) si n'hi ha."""
    primeres, queden, fusionades = {}, [], 0
    for c in llistes.get("tv", []):
        if c.get("p") == "International" and c.get("cc") and len(clau_pais(c["n"])) >= 3:
            primeres.setdefault((c["cc"], clau_pais(c["n"])), c)
    for c in sortida:
        k = (c.get("cc"), clau_pais(c["n"]))
        if not c.get("cc") or c.get("cc") == "ES" or len(k[1]) < 3:
            queden.append(c)
            continue
        d = primeres.get(k)
        if d is None:
            primeres[k] = c
            queden.append(c)
            continue
        ja = {o["u"] for o in d["o"]}
        d["o"] += [dict(o, fi=1) for o in c["o"] if o["u"] not in ja]
        for kk in c.get("ee") or []:
            afegeix_ee(d, kk)
        for camp in ("l", "w", "k"):
            if c.get(camp) and not d.get(camp):
                d[camp] = c[camp]
        fusionades += 1
    print(f"🌍 {fusionades} cadenes repetides dins del mateix país, ajuntades en una")
    return queden


# ---------- Pluto TV i Plex · 05.12.2026 ----------
MJH = ("https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/", "https://i.mjh.nz/")
# servei a l'adreça jmp2.uk → (carpeta de i.mjh.nz, nom de la font)
# 05.12.2026: també Samsung TV Plus (prova). Els seus identificadors són en majúscules i l'adreça no porta «.m3u8»
# (és la que dona i.mjh.nz: «stvp-<id>»); els canals amb DRM («license_url») no s'hi posen.
SERVEIS_FAST = {"plu": ("PlutoTV", "Pluto TV"), "plex": ("Plex", "Plex"), "stvp": ("SamsungTVPlus", "Samsung TV Plus")}
FONTS_FAST = {v[1] for v in SERVEIS_FAST.values()}
RE_FAST = re.compile(r"^https?://jmp2\.uk/(?:(plu|plex)-([0-9a-f]+(?:-[0-9a-f]+)?)\.m3u8|(stvp)-([A-Za-z0-9]+)(?:\.m3u8)?$)", re.I)


def fast_id(m):
    """(servei, identificador) d'una adreça jmp2.uk; l'identificador de Samsung TV Plus manté les majúscules."""
    if m.group(3):
        return "stvp", m.group(4)
    return m.group(1).lower(), m.group(2).lower()


def url_fast(serv, cid):
    return f"https://jmp2.uk/stvp-{cid}" if serv == "stvp" else f"https://jmp2.uk/{serv}-{cid}.m3u8"


# Grups de Samsung TV Plus (en castellà) → categories de la sala.
GRUPS_SAMSUNG = {"cine": "movies", "entretenimiento": "entertainment", "musica ambiente": "music", "ninos": "kids",
                 "documentales": "documentary", "deporte": "sports", "noticias": "news", "serie": "series",
                 "crimen": "series", "comedia": "comedy", "viajes y cocina": "cooking", "telenovela": "series"}
# Grups de Pluto TV (en castellà) → categories de la sala.
GRUPS_PLUTO = {"infantil": "kids", "anime": "animation", "cine": "movies", "series": "series", "policiacas": "series",
               "crimen y misterio": "series", "comedia": "comedy", "entretenimiento": "entertainment", "reality": "entertainment",
               "mtv en pluto tv": "entertainment", "podcasts": "entertainment", "cultura": "culture", "deportes": "sports",
               "musica": "music", "noticias": "news"}
# Plex no dona categoria: es dedueix del nom (si no, queda «Sense categoria» i es pot classificar a mà).
NOMS_PLEX = [(r"\b(noticias|news|cnn|bloomberg|euronews|headlines)\b", "news"),
             (r"\b(fifa|nfl|ufc|mma|tennis|sport|sports|deporte|deportes|futbol|football|kickboxing|racer|racing|surf|fuel|glory|poker|24 7|wrestling)\b", "sports"),
             (r"\b(kids|infantil|masha|pitufo|toon|baby|junior|cartoon)\b", "kids"),
             (r"\b(cine|movie|movies|film|films|western|hollywood|runtime|moviesphere)\b", "movies"),
             (r"\b(series|novela|novelas|drama|pasion|thriller|crimen|crimenes|forense|forenses)\b", "series"),
             (r"\b(music|musica)\b", "music"),
             (r"\b(historia|documental|documentales|nature|naturaleza|earth|planet)\b", "documentary"),
             (r"\b(cocina|food|chef|kitchen)\b", "cooking")]


def afegeix_ee(c, k):
    """Afegeix una clau de programació que no és de TDTChannels (iptv-org, Pluto TV o Plex) al canal."""
    ll = c.setdefault("ee", [])
    if k not in ll:
        ll.append(k)


def baixa_mjh(cami):
    """Torna el JSON (comprimit amb gzip) de i.mjh.nz, o None."""
    for base in MJH:
        try:
            r = requests.get(base + cami, timeout=120, headers={"User-Agent": "LaTdG-redaccio/1.0"})
            r.raise_for_status()
            try:
                cos = gzip.decompress(r.content)
            except OSError:
                cos = r.content
            d = json.loads(cos)
            if isinstance(d, dict):
                return d
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ {base}{cami}: {e}")
    return None


def categoria_fast(serv, ch):
    if serv == "stvp":
        return GRUPS_SAMSUNG.get(" ".join(normalitza(ch.get("group")).split()))
    if serv == "plu":
        return GRUPS_PLUTO.get(normalitza(ch.get("group")))
    n = normalitza(ch.get("name"))
    for patro, k in NOMS_PLEX:
        if re.search(patro, n):
            return k
    return None


def fast(llistes, sortida):
    """Pluto TV i Plex: marca la font dels senyals que ja hi són, els hi afegeix la clau de programació,
    i suma les cadenes d'Espanya que falten (al Món, «cc» ES, àmbit «Pluto TV» o «Plex»), fusionant-les
    amb les cadenes espanyoles del mateix nom."""
    regions, info = {k: {} for k in SERVEIS_FAST}, {k: {} for k in SERVEIS_FAST}
    for serv in ("plu", "stvp"):
        dades = baixa_mjh(f"{SERVEIS_FAST[serv][0]}/.channels.json.gz")
        for reg, rd in ((dades or {}).get("regions") or {}).items():
            for cid, ch in ((rd or {}).get("channels") or {}).items():
                if serv == "stvp" and ch.get("license_url"):
                    continue          # amb DRM: el navegador no el pot reproduir
                regions[serv].setdefault(cid, []).append(reg)
                if reg == "es" or cid not in info[serv]:
                    info[serv][cid] = ch
    plex = baixa_mjh("Plex/.channels.json.gz")
    for cid, ch in ((plex or {}).get("channels") or {}).items():
        regions["plex"][cid] = [r for r in (ch.get("regions") or []) if isinstance(r, str)]
        info["plex"][cid] = ch
    if not any(regions.values()):
        print("❌ Pluto TV, Plex i Samsung TV Plus: no s'han pogut llegir les llistes")
        return
    print("📺 canals d'Espanya: " + ", ".join(f"{SERVEIS_FAST[k][1]} {sum('es' in r for r in v.values())}" for k, v in regions.items()))
    # Prova d'una adreça de Samsung TV Plus (només per veure al registre si jmp2.uk hi respon)
    mostra = next((cid for cid, r in regions["stvp"].items() if "es" in r), None)
    if mostra:
        try:
            r = requests.get(url_fast("stvp", mostra), timeout=20, allow_redirects=False, headers={"User-Agent": UA_NAVEGADOR})
            print(f"🔎 Samsung TV Plus {mostra}: {r.status_code} → {str(r.headers.get('Location') or r.text[:120])[:160]}")
        except Exception as e:  # noqa: BLE001
            print(f"🔎 Samsung TV Plus {mostra}: {e}")

    def clau(serv, cid, cc):
        regs = regions[serv].get(cid) or []
        if not regs:
            return None
        pref = (cc or "").lower()
        reg = pref if pref in regs else "es" if "es" in regs else "us" if "us" in regs else regs[0]
        return f"{SERVEIS_FAST[serv][0]}/{reg}#{cid}"

    totes = list(llistes.get("tv", [])) + sortida
    vistos, marcats = set(), 0
    for c in totes:
        for o in c.get("o", []):
            m = RE_FAST.match(o.get("u") or "")
            if not m:
                continue
            serv, cid = fast_id(m)
            vistos.add((serv, cid))
            o["fs"] = SERVEIS_FAST[serv][1]
            k = clau(serv, cid, c.get("cc") or ("ES" if c.get("p") == "Spain" else None))
            if k:
                afegeix_ee(c, k)
                marcats += 1
    # Cadenes del Món que només són senyals de Pluto TV o Plex d'Espanya (iptv-org en posa algunes en un altre
    # país): passen a Espanya, a l'àmbit de la plataforma.
    a_espanya = 0
    for c in sortida:
        ms = [RE_FAST.match(o.get("u") or "") for o in c.get("o", [])]
        if c.get("cc") == "ES" or not ms or not all(ms):
            continue
        if all("es" in (regions[fast_id(m)[0]].get(fast_id(m)[1]) or []) for m in ms):
            c["cc"], c["ca"] = "ES", SERVEIS_FAST[fast_id(ms[0])[0]][1]
            c["ee"] = [k.replace(k.split("#")[0], k.split("#")[0].split("/")[0] + "/es") if "#" in k else k for k in c.get("ee") or []]
            a_espanya += 1
    # Cadenes espanyoles (i internacionals sense país) per nom, per fusionar-hi les de Pluto TV i Plex que es diuen igual.
    per_nom = {}
    for c in totes:
        # també les internacionals sense país (FIFA+, Red Bull TV…): són la mateixa cadena arreu
        if (c.get("p") == "Spain" or c.get("cc") in ("ES", "", None, "INT")) and clau_nom(c["n"]):
            per_nom.setdefault(clau_nom(c["n"]), []).append(c)
    per_mon = {}
    for c in sortida:
        if c.get("cc") not in ("ES", "", None, "INT") and clau_llengua(c["n"]):
            per_mon.setdefault(clau_llengua(c["n"]), []).append(c)
    nous = fusionats = 0
    for serv in SERVEIS_FAST:
        carpeta, font = SERVEIS_FAST[serv]
        for cid in sorted(regions[serv]):
            if "es" not in regions[serv][cid] or (serv, cid) in vistos:
                continue
            ch = info[serv].get(cid) or {}
            nom = " ".join(str(ch.get("name") or "").split())
            if not nom:
                continue
            vistos.add((serv, cid))
            op = {"f": "m3u8", "u": url_fast(serv, cid), "fi": 1, "fs": font}
            k = f"{carpeta}/es#{cid}"
            # 05.12.2026: una sola cadena per a cada canal, amb totes les fonts (TDTChannels, iptv-org, Pluto TV,
            # Plex) per triar des de dins. Primer, la cadena espanyola (o sense país) del mateix nom; si no n'hi
            # ha, l'única cadena del món que es diu igual.
            cands = per_nom.get(clau_nom(nom)) or []
            if not cands and sense_castella(nom):
                cands = per_nom.get(clau_nom(sense_castella(nom))) or []
            if not cands and len(per_mon.get(clau_llengua(nom)) or []) == 1:
                cands = per_mon[clau_llengua(nom)]
            if len(cands) == 1:
                c = cands[0]
                if all(o["u"] != op["u"] for o in c["o"]):
                    c["o"].append(op)
                afegeix_ee(c, k)
                fusionats += 1
                continue
            c = {"n": nom, "a": "", "p": "Món", "cc": "ES", "ca": font, "o": [op], "ee": [k]}
            cat = categoria_fast(serv, ch)
            if cat:
                c["k"] = cat
            if ch.get("logo"):
                c["l"] = ch["logo"]
            c["w"] = (f"https://pluto.tv/es/live-tv/{cid}" if serv == "plu" else "https://watch.plex.tv/es/live-tv" if serv == "plex"
                      else "https://www.samsung.com/es/tvs/smart-tv/samsung-tv-plus/")
            sortida.append(c)
            if clau_nom(nom):
                per_nom.setdefault(clau_nom(nom), []).append(c)
            nous += 1
    print(f"📺 Pluto TV, Plex i Samsung TV Plus: {nous} cadenes noves, {fusionats} fusionades amb una cadena del mateix nom, {marcats} senyals que ja hi eren, {a_espanya} passades a Espanya")


# ---------- EMix (llista de l'Emili) · 06.12.2026 ----------
# tdt/emix.json el fa tdt/emix.py a partir de la llista EMix.txt, només amb els senyals oberts. Cada senyal va
# a la cadena del mateix nom (com una font més, «EMix»); si no n'hi ha cap, és una cadena nova d'Espanya, a la
# seva comunitat si el nom la diu. Les càmeres en directe tenen àmbit propi («Càmeres»).
# Noms de l'EMix que a les llistes es diuen d'una altra manera.
ALIES_EMIX = {"super 3": "SX3", "sport 3": "Esport3", "la 1 cataluna": "La 1 Catalunya", "la 2 cat": "La 2Cat"}
COMUNITAT_EMIX = {"8 tv": "Cataluña", "canal sur cine andaluz": "Andalucía"}
PAIS_EMIX = {"servus tv": "AT"}
CATEGORIA_EMIX = {"music": "music", "kids": "kids", "documentary": "documentary", "runtime": "movies", "cam": "webcam"}


def emix(llistes, sortida, prova=True):
    try:
        senyals = json.loads((CARPETA / "emix.json").read_text(encoding="utf-8"))["senyals"]
    except Exception:  # noqa: BLE001
        return
    totes = list(llistes.get("tv", [])) + sortida
    urls = {o.get("u") for c in totes for o in c.get("o", [])}
    per_nom = {}
    for c in totes:
        if (c.get("p") == "Spain" or c.get("cc") in ("ES", "", None, "INT")) and clau_nom(c["n"]):
            per_nom.setdefault(clau_nom(c["n"]), []).append(c)
    nous, afegits = {}, []


    exactes = {}
    for c in totes:
        if c.get("p") == "Spain" or c.get("cc") in ("ES", "", None, "INT"):
            exactes.setdefault(normalitza(c["n"]).replace(" ", ""), []).append(c)

    def tria(cands):
        """Una sola cadena; si n'hi ha més d'una, la de TDTChannels (si només n'hi ha una)."""
        if len(cands) > 1:
            cands = [c for c in cands if c.get("p") == "Spain"]
        return cands[0] if len(cands) == 1 else None

    def troba(nom):
        """La cadena del mateix nom; si no n'hi ha, prova traient paraules del final («La 1 HD 2H CAT» → «La 1»)."""
        nom = ALIES_EMIX.get(normalitza(nom), nom)
        c = tria(exactes.get(normalitza(nom).replace(" ", "")) or [])
        if c:
            return c, ""
        paraules = nom.split()
        for i in range(len(paraules), 0, -1):
            k = clau_nom(" ".join(paraules[:i]))
            if len(k) < 2:
                break
            cands = per_nom.get(k) or []
            if cands:
                c = tria(cands)
                return (c, " ".join(paraules[i:])) if c else (None, "")
        return None, ""

    for e in senyals:
        if e["u"] in urls:
            continue
        urls.add(e["u"])
        op = {"f": e["f"], "u": e["u"], "fi": 1, "fs": "EMix"}
        c, resta = (None, "") if e["g"] == "cam" else troba(e["n"])
        nota = ", ".join(x for x in (resta, e.get("nt")) if x)
        if nota:
            op["ll"] = nota
        if c is None:
            clau = (e["g"] == "cam", clau_nom(e["n"]) or e["n"])
            c = nous.get(clau)
            if c is None:
                if e["g"] == "cam":
                    c = {"n": e["n"], "a": "", "p": "Món", "cc": "ES", "ca": "Càmeres", "o": []}
                elif e["g"] == "tdt":
                    # la comunitat del nom (les basques, per «telebista», «kanala», «ETB»)
                    nn = normalitza(e["n"])
                    ca = (COMUNITAT_EMIX.get(nn) or comunitat_del_nom(e["n"])
                          or ("País Vasco" if re.search(r"\b(telebista|kanala|etb|gitb)\b", nn) else ""))
                    c = {"n": e["n"], "a": "", "p": "Món", "cc": "ES", "ca": ca, "o": []}
                    if PAIS_EMIX.get(nn):
                        c["cc"] = PAIS_EMIX[nn]
                        del c["ca"]
                else:
                    # les cadenes de plataformes (Rakuten, Stingray, FIFA+…) són internacionals
                    c = {"n": e["n"], "a": "", "p": "Món", "cc": "", "o": []}
                if CATEGORIA_EMIX.get(e["g"]):
                    c["k"] = CATEGORIA_EMIX[e["g"]]
                nous[clau] = c
        c["o"].append(op)
        afegits.append((c, op))
    morts = set()
    if prova and afegits:
        with ThreadPoolExecutor(64) as ex:
            res = list(ex.map(lambda co: senyal_viu(co[1]), afegits))
        morts = {id(op) for (c, op), r in zip(afegits, res) if r == "mort"}
        for c, op in afegits:
            c["o"] = [o for o in c["o"] if id(o) not in morts]
    nous_vius = [c for c in nous.values() if c["o"]]
    sortida.extend(nous_vius)
    print(f"📺 EMix: {len(afegits) - len(morts)} senyals afegits ({len(morts)} caiguts fora); "
          f"{len(nous_vius)} cadenes noves, de les quals {sum(c.get('ca') == 'Càmeres' for c in nous_vius)} càmeres")


# ---------- Llistes pròpies · 06.12.2026 ----------
# Les llistes que s'afegeixen des de la sala («📋 Llistes») es desen a tdt/correccions.json («llistes»: adreça → nom).
# Cada dia es tornen a baixar i se'n classifiquen els senyals oberts com els de l'EMix: cada senyal va a la cadena
# del mateix nom com una font més (amb el nom de la llista); si no n'hi ha cap, és una cadena nova, al seu país
# (tvg-country o el nom del grup), a la seva comunitat si el nom la diu, o a «Altres cadenes espanyoles».
# Fora: senyals amb DRM, adreces IP soles, adreces amb usuari i contrasenya, el que no és m3u8 o YouTube i els grups
# de plataformes de pagament.
# 12.12.2026: també les de pagament llatinoamericanes (ESPN, DSports, Win Sports…) i «adultos».
PAGAMENT_GRUP = re.compile(r"\b(dazn|movistar|m\+|m plus|laliga|la liga tv|champions|bein|sky|canal\+|eleven|f1 tv|"
                           r"acestream|ace stream|ppv|premium|vod|adult|adultos|xxx|hbo|netflix|disney|prime video|"
                           r"espn|dsports|directv|win sports|fox sports|tnt sports|star\+)\b")
# 12.12.2026: emissores de ràdio que arriben dins de llistes de televisió (van a la llista de ràdio).
RADIO_NOM = re.compile(r"^(radio|radios|emisora|emisoras)\b(?!.*\btv$)|\b(radios?|emisoras?|fm|am)$")
RADIO_GRUP = re.compile(r"\b(radio|radios|emisoras?)\b")
CATEGORIA_GRUP = [(r"notic|news|informa", "news"), (r"deport|sport|esport", "sports"), (r"music|musica", "music"),
                  (r"infantil|kids|nens|ninos|dibuix|anim", "kids"), (r"document", "documentary"),
                  (r"cine|movie|pelicul|film", "movies"), (r"serie", "series"), (r"relig", "religious"),
                  (r"cocina|cuina|cook", "cooking"), (r"camar|webcam|cam\b", "webcam")]


def llegeix_llista_propia(text):
    """Torna [{n, u, l, g, cc, drm}] d'una llista M3U o JSON."""
    res = []
    t = text.lstrip("\ufeff").strip()
    if t[:1] in "[{":
        try:
            d = json.loads(t)
        except Exception:  # noqa: BLE001
            d = None
        if d is not None:
            def camp(o, ks):
                for k in ks:
                    v = o.get(k)
                    if isinstance(v, str) and v.strip():
                        return v.strip()
                return ""

            def recorre(n, grup, prof):
                if prof > 7 or not n:
                    return
                if isinstance(n, list):
                    for x in n:
                        recorre(x, grup, prof + 1)
                    return
                if not isinstance(n, dict):
                    return
                if isinstance(n.get("o"), list) and n.get("n"):
                    for o in n["o"]:
                        if isinstance(o, dict) and o.get("u"):
                            res.append({"n": n["n"], "u": o["u"], "l": n.get("l") or "", "g": grup, "cc": n.get("cc") or "", "drm": False})
                    return
                u = camp(n, ["uri", "url", "u", "link", "stream", "src", "link_m3u8"])
                if re.match(r"^https?://", u, re.I):
                    drm = any(n.get(k) for k in ("key", "kid", "keys", "drm", "drm_scheme", "drm_license_uri", "license"))
                    res.append({"n": camp(n, ["name", "n", "title", "nom"]) or u, "u": u, "l": camp(n, ["logo", "l", "icon", "image", "tvg-logo", "link_logo"]),
                                "g": camp(n, ["group", "group-title", "category"]) or grup, "cc": camp(n, ["country", "tvg-country", "cc"]), "drm": drm})
                    return
                g = camp(n, ["name", "n", "title", "nom"]) or grup
                for v in n.values():
                    if isinstance(v, (dict, list)):
                        recorre(v, g, prof + 1)

            recorre(d, "", 0)
            return res
    # 12.12.2026: README en Markdown amb taules «| Cadena | … | [m3u8](adreça) - [web](…) |» sota títols «## / ###».
    if "#EXTINF" not in t.upper() and re.search(r"^\|.*\]\(https?://", t, re.M):
        grup = ""
        for l in t.splitlines():
            m = re.match(r"^#{2,4}\s+(.+)", l.strip())
            if m:
                grup = m.group(1).strip()
                continue
            if not l.strip().startswith("|"):
                continue
            cel = [x.strip() for x in l.strip().strip("|").split("|")]
            if len(cel) < 2 or re.fullmatch(r"[-: ]*", cel[0] or "-"):
                continue
            for txt, u in re.findall(r"\[([^\]]*)\]\((https?://[^)\s]+)\)", " ".join(cel[1:])):
                if re.search(r"m3u8|youtube|directo|stream|audio|mp3|aac", txt, re.I) and not re.fullmatch(r"\s*web\s*", txt, re.I):
                    res.append({"n": cel[0], "u": u, "l": "", "g": grup, "cc": "", "drm": False})
        return res
    inf, drm = None, False
    for brut in t.splitlines():
        l = brut.strip()
        if not l:
            continue
        if l.upper().startswith("#EXTINF"):
            m = re.search(r',(?=[^"]*$)', l)
            cap, nom = (l[:m.start()], l[m.end():].strip()) if m else (l, "")
            at = {k.lower(): v for k, v in re.findall(r'([\w-]+)="([^"]*)"', cap)}
            inf = {"n": nom or at.get("tvg-name", ""), "l": at.get("tvg-logo", ""), "g": at.get("group-title", ""),
                   "cc": at.get("tvg-country", ""), "drm": False, "id": at.get("tvg-id", "")}
            continue
        if re.match(r"#KODIPROP:inputstream\.adaptive\.license", l, re.I):
            drm = True   # pot anar abans o després de #EXTINF: val per a l'adreça que ve
            continue
        if l.upper().startswith("#EXTGRP:"):
            if inf and not inf["g"]:
                inf["g"] = l[8:].strip()
            continue
        if l.startswith("#"):
            continue
        if re.match(r"^https?://", l, re.I):
            e = dict(inf or {"n": "", "l": "", "g": "", "cc": "", "drm": False})
            e["u"] = l.split("|")[0]
            e["n"] = e["n"] or l
            e["drm"] = e.get("drm") or drm
            res.append(e)
        inf, drm = None, False
    return res


def grup_net(g):
    """Noms de grup amb lletres d'emoji (🇩🇦🇿🇳) o d'amplada completa (ＤＯＣ) → lletres normals."""
    g = "".join(chr(ord(ch) - 0x1F1E6 + 97) if 0x1F1E6 <= ord(ch) <= 0x1F1FF else ch for ch in str(g or ""))
    return " ".join(normalitza(unicodedata.normalize("NFKC", g)).split())


def propies(llistes, sortida, prova=True):
    try:
        cor = json.loads((CARPETA / "correccions.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return
    fonts = cor.get("llistes") or {}
    if not fonts:
        return
    totes = list(llistes.get("tv", [])) + sortida
    urls = {o.get("u") for c in totes for o in c.get("o", [])}
    exactes = {}
    for c in totes:
        k = clau_nom(c["n"])
        if k:
            exactes.setdefault(k, []).append(c)

    def troba(nom, cc):
        cands = exactes.get(clau_nom(nom)) or []
        if cc:
            cands = [c for c in cands if (c.get("cc") or ("ES" if c.get("p") == "Spain" else "")) == cc] or cands
        if len(cands) > 1:
            cands = [c for c in cands if c.get("p") == "Spain"] or cands[:1]
        return cands[0] if cands else None

    # 12.12.2026: ràdio (emissores que vénen dins les llistes), a la llista de ràdio com a Radio Browser
    radio = llistes.get("radio")
    if radio is not None:
        urls |= {o.get("u") for c in radio for o in c.get("o", [])}
    radio_nom = {}
    for c in radio or []:
        cc = "ES" if c.get("p") == "Spain" else (c.get("cc") or "")
        if clau_nom(c["n"]):
            radio_nom.setdefault((cc, clau_nom(c["n"])), []).append(c)

    def troba_es(nom):
        """Segona oportunitat per a les espanyoles: el nom sense parèntesis ni paraules de tele («La 1 de TVE (Nacional)»)."""
        k = clau_es(re.sub(r"\bde (r?tve)\b", " ", nom, flags=re.I))
        if len(k) < 2:
            return None
        cands = [c for c in totes if (c.get("p") == "Spain" or c.get("cc") == "ES") and clau_es(c["n"]) == k]
        return cands[0] if len(cands) == 1 else None

    for url, nom_llista in fonts.items():
        nom_llista = str(nom_llista or "Llista")[:40]
        try:
            r = requests.get(url, timeout=60, headers={"User-Agent": UA_NAVEGADOR})
            r.raise_for_status()
            entrades = llegeix_llista_propia(r.text)
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ llista «{nom_llista}»: {e}")
            continue
        nous, afegits, fora, nous_radio = {}, [], 0, []

        def pais_entrada(e):
            cc = str(e.get("cc") or "").upper()[:2]
            if re.fullmatch(r"[A-Z]{2}", cc):
                return cc
            b = re.match(r"\s*([\U0001F1E6-\U0001F1FF])([\U0001F1E6-\U0001F1FF])", str(e.get("g") or ""))
            if b:
                return "".join(chr(ord(x) - 0x1F1E6 + 65) for x in b.groups())
            g = grup_net(e.get("g"))
            return next((v for k, v in PAISOS_NOM.items() if re.search(rf"\b{k}\b", g)), "")

        # 12.12.2026: si la llista diu el país dels canals (grups per països), els que no en diuen cap van a
        # «Internacional» (sense país), tret que el nom digui una comunitat; si no en diu mai cap, és una llista d'Espanya.
        amb_pais = any(pais_entrada(e) for e in entrades[:5000])
        for e in entrades[:5000]:
            u = str(e.get("u") or "").strip()
            m = re.match(r"https?://([^/:?#@]+)(?::\d+)?/", u)
            g = grup_net(e.get("g"))
            brut = " ".join(str(e.get("n") or "").split())
            # «[Opc.2]», «[Geo-Blocked]»… fora del nom; el que va entre parèntesis serveix per a la comunitat
            entre = " ".join(re.findall(r"\(([^)]*)\)", brut))
            net = re.sub(r"\s*\[[^\]]*\]\s*", " ", brut)
            net = " ".join(re.sub(r"\s*\([^)]*\)\s*", " ", net).split()) or net.strip() or brut
            es_radio = bool(RADIO_GRUP.search(g) or RADIO_NOM.search(normalitza(net))
                            or re.search(r"\.(mp3|aac|pls)(\?|$)|/(stream|listen|;)$|icecast|shoutcast|zeno\.fm", u.split("#")[0], re.I))
            f = "youtube" if re.search(r"(youtube\.com|youtu\.be)/", u) else "m3u8" if m and not re.search(
                r"\.(mp4|mkv|avi|mpd|mp3|aac|ts|pls)(\?|$)", u.split("#")[0], re.I) else None
            if es_radio and m and f != "youtube":
                f = ("mp3" if re.search(r"\.mp3(\?|$)", u, re.I) else "aac" if re.search(r"\.aac(\?|$)", u, re.I)
                     else "m3u8" if re.search(r"\.m3u8?(\?|$)", u, re.I) else "stream")
            if (not m or not f or e.get("drm") or u in urls or re.match(r"^\d+\.\d+\.\d+\.\d+$", m.group(1))
                    or re.match(r"https?://[^/]*@", u) or PAGAMENT_GRUP.search(g) or PAGAMENT_GRUP.search(normalitza(e.get("n")))):
                fora += 1
                continue
            urls.add(u)
            nom = net[:120]
            cc = pais_entrada(e) or pais_del_nom(nom) or ""
            cc = "GB" if cc == "UK" else cc
            if not cc and (not amb_pais or comunitat_del_nom(entre, nom)):
                cc = "ES"
            op = {"f": f, "u": u, "fi": 1, "fs": nom_llista}
            if es_radio:
                if radio is None or f == "youtube":
                    fora += 1
                    continue
                ccr = cc
                ca = comunitat_del_nom(entre, nom, g) if ccr == "ES" else None
                cands = radio_nom.get((ccr, clau_nom(nom))) or []
                if len(cands) > 1 and ca:
                    cands = [x for x in cands if x.get("a") == ca] or cands
                c = cands[0] if cands else None
                if c is None:
                    if ccr == "ES":
                        c = {"n": nom, "a": ca or "Altres emissores", "p": "Spain", "o": []}
                    else:
                        c = {"n": nom, "a": "Internacional", "p": "International", "o": []}
                        if ccr:
                            c["cc"] = ccr
                    if e.get("l") and str(e["l"]).startswith("https://"):
                        c["l"] = e["l"]
                    radio_nom.setdefault((ccr, clau_nom(nom)), []).append(c)
                    nous_radio.append(c)
                c["o"].append(op)
                afegits.append((c, op))
                continue
            c = troba(nom, cc) or (troba_es(nom) if cc == "ES" else None)
            if c is None:
                clau = clau_nom(nom) or nom
                c = nous.get(clau)
                if c is None:
                    k = next((k for pat, k in CATEGORIA_GRUP if re.search(pat, g)), None)
                    if cc == "ES":
                        # 12.12.2026: la comunitat també pel que diu entre parèntesis («Canal Málaga (Málaga)») i, si no
                        # és de cap comunitat, l'àmbit estatal per temes (com les d'iptv-org), no «Altres cadenes espanyoles»
                        ca = comunitat_del_nom(entre, nom, g) or ambit_es(nom, k if k != "webcam" else None) or ""
                        c = {"n": nom, "a": "", "p": "Món", "cc": "ES", "ca": ca, "o": []}
                    else:
                        c = {"n": nom, "a": "", "p": "Món", "cc": cc, "o": []}
                    if k == "webcam":
                        c["ca"] = "Càmeres"
                    if k:
                        c["k"] = k
                    if e.get("l") and re.match(r"^https?://", e["l"]):
                        c["l"] = e["l"]
                    nous[clau] = c
            # 12.12.2026: identificador d'iptv-org («La.1.es», «X.fr@SD») → programació de la guia d'iptv-org
            xid = str(e.get("id") or "").split("@")[0].strip()
            if re.fullmatch(r"[\w.+-]+\.[a-z]{2}", xid):
                afegeix_ee(c, xid)
            c["o"].append(op)
            afegits.append((c, op))
        morts = set()
        if prova and afegits:
            with ThreadPoolExecutor(64) as ex:
                res = list(ex.map(lambda co: senyal_viu(co[1]), afegits))
            morts = {id(op) for (c, op), rr in zip(afegits, res) if rr == "mort"}
            for c, op in afegits:
                c["o"] = [o for o in c["o"] if id(o) not in morts]
        nous_vius = [c for c in nous.values() if c["o"]]
        sortida.extend(nous_vius)
        for c in nous_vius:
            exactes.setdefault(clau_nom(c["n"]), []).append(c)
            totes.append(c)
        radio_vives = [c for c in nous_radio if c["o"]]
        if radio is not None:
            radio.extend(radio_vives)
            for c in nous_radio:
                if not c["o"]:
                    for k, v in radio_nom.items():
                        if c in v:
                            v.remove(c)
        print(f"📺 Llista «{nom_llista}»: {len(afegits) - len(morts)} senyals afegits ({len(morts)} caiguts, {fora} fora); "
              f"{len(nous_vius)} cadenes noves, {len(radio_vives)} emissores de ràdio noves")


# ---------- Radio Browser (radio-browser.info) · 06.12.2026 ----------
# Base de dades oberta d'emissores. Només les que funcionen, d'Espanya, Andorra, Portugal, França i Itàlia
# (les de fora, al seu país, com les internacionals de TDTChannels). Les d'Espanya («lastcheckok»): cada una va a l'emissora
# del mateix nom de TDTChannels com una font més («Radio Browser») o és una emissora nova, a la seva comunitat
# (per la comunitat o la província que diu Radio Browser, o pel nom); les que no en diuen cap, a «Altres emissores».
SERVIDORS_RB = ["de1.api.radio-browser.info", "fi1.api.radio-browser.info", "at1.api.radio-browser.info",
                "de2.api.radio-browser.info", "nl1.api.radio-browser.info"]
ESTATS_RB = {"andalusia": "Andalucía", "andalucia": "Andalucía", "aragon": "Aragón", "asturias": "P. de Asturias",
             "principality of asturias": "P. de Asturias", "balearic islands": "Illes Balears", "illes balears": "Illes Balears",
             "islas baleares": "Illes Balears", "baleares": "Illes Balears", "canary islands": "Canarias", "islas canarias": "Canarias",
             "canarias": "Canarias", "cantabria": "Cantabria", "castile and leon": "Castilla y León", "castilla y leon": "Castilla y León",
             "castilla leon": "Castilla y León", "castile la mancha": "Castilla-La Mancha", "castilla la mancha": "Castilla-La Mancha",
             "catalonia": "Cataluña", "cataluna": "Cataluña", "catalunya": "Cataluña", "valencian community": "C. Valenciana",
             "comunidad valenciana": "C. Valenciana", "comunitat valenciana": "C. Valenciana", "valencia": "C. Valenciana",
             "extremadura": "Extremadura", "galicia": "Galicia", "la rioja": "La Rioja", "rioja": "La Rioja",
             "community of madrid": "C. de Madrid", "comunidad de madrid": "C. de Madrid", "madrid": "C. de Madrid",
             "region of murcia": "R. de Murcia", "murcia": "R. de Murcia", "navarre": "C. Foral de Navarra", "navarra": "C. Foral de Navarra",
             "basque country": "País Vasco", "pais vasco": "País Vasco", "euskadi": "País Vasco", "ceuta": "Ceuta", "melilla": "Melilla"}


def format_rb(e):
    if e.get("hls") in (1, "1", True):
        return "m3u8"
    codec = str(e.get("codec") or "").upper()
    return "mp3" if codec == "MP3" else "aac" if codec.startswith("AAC") else "stream"


PAISOS_RB = ["ES", "AD", "PT", "FR", "IT"]   # 06.12.2026: Espanya i, a part, Andorra, Portugal, França i Itàlia


def baixa_rb(cc):
    for srv in SERVIDORS_RB:
        try:
            r = requests.get(f"https://{srv}/json/stations/search", timeout=90,
                             params={"countrycode": cc, "hidebroken": "true", "limit": 100000},
                             headers={"User-Agent": "LaTdG-redaccio/1.0"})
            r.raise_for_status()
            dades = r.json()
            if isinstance(dades, list) and dades:
                return dades
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ Radio Browser {cc} ({srv}): {e}")
    return None


def radio_browser(llistes):
    radio = llistes.get("radio")
    if not radio:
        return
    urls = {o.get("u") for c in radio for o in c.get("o", [])}
    # emissores que ja hi són, per país («ES» les de TDTChannels d'Espanya)
    exactes, per_nom = {}, {}
    for c in radio:
        cc = "ES" if c.get("p") == "Spain" else (c.get("cc") or "")
        exactes.setdefault((cc, normalitza(c["n"]).replace(" ", "")), []).append(c)
        if clau_nom(c["n"]):
            per_nom.setdefault((cc, clau_nom(c["n"])), []).append(c)

    def comunitat(e):
        estat = " ".join(normalitza(e.get("state")).replace("-", " ").split())
        return ESTATS_RB.get(estat) or comunitat_del_nom(e.get("state")) or comunitat_del_nom(e.get("name"))

    def tria(cands, ca):
        if len(cands) > 1 and ca:
            cands = [c for c in cands if c.get("a") == ca] or cands
        return cands[0] if len(cands) == 1 else None

    resum = []
    for pais in PAISOS_RB:
        dades = baixa_rb(pais)
        if not dades:
            print(f"❌ Radio Browser {pais}: no s'ha pogut llegir la llista")
            continue
        nous, fusionats = {}, 0
        for e in dades:
            u = str(e.get("url_resolved") or e.get("url") or "").strip()
            nom = " ".join(str(e.get("name") or "").split()).strip(" -·")
            if str(e.get("lastcheckok")) != "1" or not u.startswith("http") or u in urls or not nom:
                continue
            urls.add(u)
            ca = comunitat(e) if pais == "ES" else None
            op = {"f": format_rb(e), "u": u, "fs": "Radio Browser"}
            c = (tria(exactes.get((pais, normalitza(nom).replace(" ", ""))) or [], ca)
                 or tria(per_nom.get((pais, clau_nom(nom))) or [], ca))
            if c:
                c["o"].append(op)
                fusionats += 1
                continue
            clau = (clau_nom(nom) or normalitza(nom), ca)
            c = nous.get(clau)
            if c is None:
                if pais == "ES":
                    amb = ca or ("Musicales" if re.search(r"\b(music|musica|pop|rock|dance|jazz|classical|clasica|flamenco|hits|80s|90s)\b",
                                                            normalitza(e.get("tags"))) else "Altres emissores")
                    c = {"n": nom, "a": amb, "p": "Spain", "o": []}
                else:
                    c = {"n": nom, "a": "Internacional", "p": "International", "cc": pais, "o": []}
                fav = str(e.get("favicon") or "")
                if fav.startswith("https://"):
                    c["l"] = fav
                if str(e.get("homepage") or "").startswith("http"):
                    c["w"] = e["homepage"]
                nous[clau] = c
            c["o"].append(op)
        radio.extend(nous.values())
        extra = f", {sum(1 for c in nous.values() if c['a'] == 'Altres emissores')} sense comunitat" if pais == "ES" else ""
        resum.append(f"{pais} {len(dades)} ({fusionats} senyals a emissores que ja hi eren, {len(nous)} noves{extra})")
    print("📻 Radio Browser: " + "; ".join(resum))


# ---------- Senyals caiguts · 22.11.2026 ----------
UA_NAVEGADOR = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
FORMATS_PROVA = {"m3u8", "mp3", "aac", "stream"}


def pistes_del_senyal(op, text):
    """Marca al senyal «au» (els idiomes, si porta més d'un àudio) i «st» (si porta subtítols)."""
    audios, subs = [], False
    for l in text.splitlines():
        if not l.startswith("#EXT-X-MEDIA:"):
            continue
        tipus = (re.search(r"TYPE=([A-Z-]+)", l) or [None, ""])[1]
        if tipus == "AUDIO":
            nom = (re.search(r'LANGUAGE="([^"]+)"', l) or re.search(r'NAME="([^"]+)"', l) or [None, ""])[1]
            if nom and nom not in audios:
                audios.append(nom)
        elif tipus in ("SUBTITLES", "CLOSED-CAPTIONS"):
            subs = True
    op.pop("au", None)
    op.pop("st", None)
    if len(audios) > 1:
        op["au"] = audios
    if subs:
        op["st"] = 1


def senyal_viu(op, ref=None):
    """Torna "viu", "mort" (segur: no existeix, rebutja la connexió o no és vídeo/so) o "dubte"
    (no respon a temps o talla la connexió: pot ser un bloqueig per país)."""
    cap = {"User-Agent": UA_NAVEGADOR}
    if ref:
        cap["Referer"] = ref
    for intent in (1, 2):
        try:
            with requests.get(op["u"], timeout=(8, 12), stream=True, headers=cap, allow_redirects=True) as r:
                if r.status_code in (401, 403, 451):
                    return "viu"          # bloqueig per país o per origen: des d'aquí no es pot saber
                if r.status_code in (404, 410):
                    return "mort"
                if r.status_code >= 400:
                    return "dubte"
                tros = b""
                for bloc in r.iter_content(4096):
                    tros += bloc
                    if len(tros) >= 512:
                        break
                if op["f"] == "m3u8":
                    if b"#EXT" in tros[:1024]:
                        # 05.12.2026: àudio dual i subtítols declarats a la llista principal del senyal
                        try:
                            for bloc in r.iter_content(8192):
                                tros += bloc
                                if len(tros) >= 65536:
                                    break
                            pistes_del_senyal(op, tros.decode("utf-8", "replace"))
                        except Exception:  # noqa: BLE001
                            pass
                        return "viu"
                    return "mort" if b"<html" in tros[:1024].lower() or b"<!doctype" in tros[:1024].lower() else "dubte"
                return "viu" if tros else "dubte"
        except requests.exceptions.ConnectionError as e:
            t = str(e)
            if any(x in t for x in ("NameResolutionError", "Name or service not known", "Failed to resolve", "Connection refused")):
                return "mort"
            if intent == 2:
                return "dubte"
        except requests.exceptions.Timeout:
            if intent == 2:
                return "dubte"
        except Exception:  # noqa: BLE001
            return "dubte"
    return "dubte"


def prova_senyals(canals, etiqueta, nomes_segurs=False):
    """Treu de cada canal els senyals caiguts. Amb nomes_segurs, només els que segur que no funcionen."""
    feines = [(c, o) for c in canals for o in c.get("o", []) if o.get("f") in FORMATS_PROVA and o.get("u") and not o.get("fs")]
    with ThreadPoolExecutor(96) as ex:
        resultats = list(ex.map(lambda co: senyal_viu(co[1], co[0].get("ref") or co[1].get("rf")), feines))
    caigut = {"mort"} if nomes_segurs else {"mort", "dubte"}
    morts = {id(o) for (c, o), res in zip(feines, resultats) if res in caigut}
    dubtes = sum(1 for r in resultats if r == "dubte")
    sense = 0
    for c in canals:
        if not c.get("o"):
            continue
        c["o"] = [o for o in c["o"] if id(o) not in morts]
        if not c["o"]:
            sense += 1
    print(f"📡 {etiqueta}: {len(morts)} senyals caiguts de {len(feines)} ({dubtes} sense resposta clara); {sense} canals sense cap senyal viu")
    return sense


def marca_morts(canals):
    """Prova els senyals de les llistes de TDTChannels i marca «mort» les que es queden sense cap.
    Només compten les caigudes segures (des de fora d'Espanya, moltes tallen la connexió per bloqueig),
    i les eventuals («EVT»), que només emeten de tant en tant, no es proven."""
    candidats = [c for c in canals if "EVT" not in (c.get("x") or [])]
    abans = {id(c): bool(c.get("o")) for c in candidats}
    prova_senyals(candidats, "TDTChannels", nomes_segurs=True)
    for c in candidats:
        if abans[id(c)] and not c.get("o"):
            c["mort"] = 1


def programacio(ara):
    """Desa tdt/epg.json: {tv: {epg_id: [[inici, final, títol, descripció, gènere], …]}, radio: {…}}.
    Hores en segons Unix; només des de les 00.00 d'avui fins al final de demà."""
    inici = int(ara.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    final = inici + 2 * 86400 + 3600
    sortida = {"actualitzat": ara.strftime("%d.%m.%Y %H.%M"), "font": "TDTChannels (https://www.tdtchannels.com)"}
    bons = 0
    for nom, url in FONTS_EPG.items():
        try:
            ids = {c["e"] for c in json.loads((CARPETA / f"{nom}.json").read_text(encoding="utf-8"))["canals"] if c.get("e")}
        except Exception:  # noqa: BLE001
            ids = None
        try:
            try:
                r = requests.get(url, timeout=120, headers={"User-Agent": "LaTdG-redaccio/1.0"})
                r.raise_for_status()
                llista = r.json()
                if not isinstance(llista, list) or len(llista) < 5:
                    raise ValueError("buida")
            except Exception as e:  # noqa: BLE001
                if nom not in RECANVI_EPG:
                    raise
                print(f"⚠️ programació {nom} de TDTChannels: {e}; provo OndaChannels")
                r = requests.get(RECANVI_EPG[nom], timeout=120, headers={"User-Agent": "LaTdG-redaccio/1.0"})
                r.raise_for_status()
                llista = r.json()
            canals = {}
            for c in llista:
                if not c.get("name") or (ids is not None and c["name"] not in ids):
                    continue
                emissions = []
                for e in sorted(c.get("events") or [], key=lambda e: e.get("hi") or 0):
                    hi, hf = int(e.get("hi") or 0), int(e.get("hf") or 0)
                    if not hi or not e.get("t") or hi >= final or (hf and hf <= inici):
                        continue
                    d = " ".join(str(e.get("d") or "").split())
                    if len(d) > 2000:   # 14.11.2026: la descripció sencera (abans es tallava a 280)
                        d = d[:1997].rsplit(" ", 1)[0] + "…"
                    emissions.append([hi, hf, str(e["t"]).strip(), d, e.get("g") or ""])
                if emissions:
                    canals[c["name"]] = emissions
            if len(canals) < 5:
                raise ValueError(f"només {len(canals)} canals amb programació")
        except Exception as e:  # noqa: BLE001
            print(f"❌ programació {nom}: {e}")
            continue
        sortida[nom] = canals
        bons += 1
        print(f"✅ programació {nom}: {len(canals)} canals")
    if not bons:
        return False
    fitxer = CARPETA / "epg.json"
    if bons < len(FONTS_EPG) and fitxer.exists():
        # Si una de les dues ha fallat, es manté la que ja hi havia.
        try:
            vell = json.loads(fitxer.read_text(encoding="utf-8"))
            for nom in FONTS_EPG:
                if nom not in sortida and nom in vell:
                    sortida[nom] = vell[nom]
        except Exception:  # noqa: BLE001
            pass
    fitxer.write_text(json.dumps(sortida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return True


# ---------- Números de canal · 05.12.2026 ----------
# Cada cadena (tele i ràdio) té un número fix, com en una tele, que es desa a tdt/numeros.json i no canvia
# quan la llista s'actualitza: les cadenes noves agafen el primer número lliure del seu bloc, i la que canvia
# d'àmbit (també si es reclassifica a mà) en pren un del bloc nou.
# Tele (blocs de 100): 1-99 estatals principals (Generalistes, Informatius, Infantils, Esports, en l'ordre de
# TDTChannels), 100-199 Catalunya (TV3 = 100), 200-1999 la resta de comunitats (Andalusia 200, Aragó 300…),
# 2000-2999 la resta d'estatals, 3000-3999 Pluto TV, 4000-4999 Plex, 5000-5999 Samsung TV Plus (05.12.2026), 6000-6999 càmeres en directe
# (EMix, 06.12.2026), 10000-29999 la resta de països.
# Ràdio: igual però amb blocs de 200 (la resta d'estatals, 4000-4999). Si el bloc d'un àmbit d'Espanya s'omple,
# el número va al de la resta d'estatals; si també és ple, a partir del 30000.
ESTATALS_PRINCIPALS = ["Generalistas", "Populares", "Informativos", "Infantiles", "Deportivos", "Deportivas"]
# Comunitats per ordre alfabètic del nom en català (com al desplegable de la sala).
ORDRE_COMUNITATS = ["Andalucía", "Aragón", "P. de Asturias", "Illes Balears", "Canarias", "Cantabria", "Castilla y León",
                    "Castilla-La Mancha", "Ceuta", "Extremadura", "Galicia", "La Rioja", "C. de Madrid", "Melilla",
                    "R. de Murcia", "C. Foral de Navarra", "País Vasco", "C. Valenciana"]


def clau_numero(c):
    return f'{c.get("p")}|{c.get("cc") or ""}|{c["n"]}'


def ambit_numero(c, correccions):
    a = (correccions.get(f'{c.get("p")}|{c["n"]}') or {}).get("ambit")
    if a:
        return a
    if c.get("p") == "Spain":
        return c.get("a") or ""
    return c.get("ca") or "cc:" + (c.get("cc") or "")


def bloc_numero(amb, mida):
    """(primer, darrer, ordre dins el bloc) del bloc d'un àmbit."""
    if amb in ESTATALS_PRINCIPALS:
        return 1, mida - 1, ESTATALS_PRINCIPALS.index(amb)
    if amb == "Cataluña":
        return mida, 2 * mida - 1, 0
    if amb in ORDRE_COMUNITATS:
        i = ORDRE_COMUNITATS.index(amb)
        return (2 + i) * mida, (3 + i) * mida - 1, 0
    if amb == "Pluto TV":
        return 3000, 3999, 0
    if amb == "Plex":
        return 4000, 4999, 0
    if amb == "Samsung TV Plus":
        return 5000, 5999, 0
    if amb == "Càmeres":
        return 6000, 6999, 0
    if amb.startswith("cc:") and amb != "cc:ES":
        return 10000, 29999, amb
    return 2000, 2999, amb


def numera(llistes, mon_canals):
    """Posa el número fix («nu») a totes les cadenes de la tele (TDTChannels i món) i de la ràdio."""
    fitxer = CARPETA / "numeros.json"
    try:
        desats = json.loads(fitxer.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        desats = {}
    try:
        correccions = json.loads((CARPETA / "correccions.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        correccions = {}
    for tipus, canals, mida in (("tv", llistes.get("tv", []) + mon_canals, 100), ("radio", llistes.get("radio", []), 200)):
        if not canals:
            continue
        nums = desats.setdefault(tipus, {})
        usats = set(nums.values())
        corr = correccions.get(tipus) or {}
        pendents = []
        resta = (2000, 2999) if tipus == "tv" else (4000, 4999)
        canviats = 0
        for i, c in enumerate(canals):
            k = clau_numero(c)
            primer, darrer, ordre = bloc_numero(ambit_numero(c, corr), mida)
            # La ràdio no té Pluto TV ni Plex; el bloc de la resta d'estatals de la ràdio és el 4000-4999.
            if tipus == "radio" and primer == 2000:
                primer, darrer = resta
            if k in nums:
                n = nums[k]
                # El número es manté mentre sigui del bloc del seu àmbit (o del de desbordament); si la cadena
                # ha canviat d'àmbit (a mà o perquè s'ha corregit la classificació), en pren un del bloc nou.
                if primer <= n <= darrer or n >= 30000 or (primer < 2000 and resta[0] <= n <= resta[1]):
                    c["nu"] = n
                    continue
                usats.discard(n)
                del nums[k]
                canviats += 1
            pendents.append(((primer, str(ordre), i), primer, darrer, c, k))
        pendents.sort(key=lambda x: x[0])
        nous = 0
        for _, primer, darrer, c, k in pendents:
            n = primer
            while n in usats and n <= darrer:
                n += 1
            if n > darrer and primer < 2000:
                # bloc ple: primer, el de la resta d'estatals (tele 2000-2999, ràdio 4000-4999)
                n, darrer = (2000, 2999) if tipus == "tv" else (4000, 4999)
                while n in usats and n <= darrer:
                    n += 1
            if n > darrer:
                n = max([30000] + [u + 1 for u in usats if u >= 30000])
            usats.add(n)
            nums[k] = c["nu"] = n
            nous += 1
        print(f"🔢 {tipus}: {nous} números nous, {canviats} per canvi d'àmbit ({len(nums)} en total)")
    fitxer.write_text(json.dumps(desats, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")


def fusiona_mateixa_web(llistes):
    """05.12.2026: una internacional de TDTChannels amb la mateixa pàgina de directe que una cadena espanyola és la
    mateixa cadena (TV3 CAT és TV3; Euronews Internacional és Euronews): els seus senyals hi passen com a fonts,
    amb el nom de la versió («TDTChannels · TV3 CAT»), i ella desapareix de la llista."""
    tv = llistes.get("tv") or []
    per_web = {}
    for c in tv:
        if c.get("p") == "Spain" and c.get("w"):
            per_web.setdefault(c["w"].rstrip("/"), []).append(c)
    queden, n = [], 0
    for c in tv:
        cs = per_web.get((c.get("w") or "").rstrip("/")) if c.get("p") != "Spain" else None
        if not cs or len(cs) != 1 or not c.get("o"):
            queden.append(c)
            continue
        d = cs[0]
        ja = {o["u"] for o in d["o"]}
        d["o"] += [dict(o, fi=1, fs=o.get("fs") or f"TDTChannels · {c['n']}") for o in c["o"] if o["u"] not in ja]
        n += 1
    llistes["tv"] = queden
    print(f"🔗 {n} internacionals de TDTChannels que són la mateixa cadena que una d'espanyola, ajuntades")


# ---------- Guia de dobleM · 12.12.2026 ----------
# Font de programació de recanvi per a les cadenes espanyoles (https://github.com/davidmuma/EPG_dobleM): cada cadena
# d'Espanya porta a «ee» la clau «dobleM:<id>» de la seva guia (pel nom). La programació la baixa guia.yml amb la
# d'iptv-org i la pàgina la fa servir quan TDTChannels no en dona.
DOBLEM_GUIA = "https://raw.githubusercontent.com/davidmuma/EPG_dobleM/master/guiatv.xml.gz"


def guia_doblem(tv, mon_canals):
    r = requests.get(DOBLEM_GUIA, timeout=120, headers={"User-Agent": "LaTdG-redaccio/1.0"})
    r.raise_for_status()
    text = gzip.decompress(r.content).decode("utf-8", "replace")
    noms = {}
    for m in re.finditer(r'<channel id="([^"]+)"[^>]*>(.*?)</channel>', text, re.S):
        cid = m.group(1).replace("&amp;", "&")
        for dn in re.findall(r"<display-name[^>]*>([^<]+)</display-name>", m.group(2)) + [cid]:
            k = clau_es(dn.replace("&amp;", "&"))
            if len(k) >= 2:
                noms.setdefault(k, set()).add(cid)
    if len(noms) < 100:
        raise ValueError(f"només {len(noms)} noms")
    n = 0
    for c in list(tv) + list(mon_canals):
        if not (c.get("p") == "Spain" or c.get("cc") == "ES"):
            continue
        c["ee"] = [k for k in c.get("ee") or [] if not k.startswith("dobleM:")] or None
        if c["ee"] is None:
            del c["ee"]
        k = clau_es(c["n"])
        ids = noms.get(k) or set()
        if len(ids) > 1:     # «La 1»: l'identificador que es diu igual (si n'hi ha més d'un, el primer)
            ids = set(sorted(i for i in ids if clau_es(i) == k)[:1])
        if len(ids) == 1:
            afegeix_ee(c, "dobleM:" + next(iter(ids)))
            n += 1
    print(f"🗓️ dobleM: {n} cadenes espanyoles amb guia de recanvi")


def main():
    ara = datetime.now(ZoneInfo("Europe/Madrid"))
    if sys.argv[1:] == ["epg"]:
        sys.exit(0 if programacio(ara) else 1)
    errors = 0
    llistes = {}
    for nom, url in FONTS.items():
        try:
            r = requests.get(url, timeout=60, headers={"User-Agent": "LaTdG-redaccio/1.0"})
            r.raise_for_status()
            canals = redueix(r.json())
            if len(canals) < 20:
                raise ValueError(f"només {len(canals)} canals")
        except Exception as e:  # noqa: BLE001
            print(f"❌ {nom}: {e}")
            errors += 1
            continue
        llistes[nom] = canals
    if llistes:
        try:
            fusiona_mateixa_web(llistes)
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ fusió per web: {e}")
        try:
            mon(ara, llistes)
        except Exception as e:  # noqa: BLE001
            print(f"❌ Món: {e}")
        try:
            # Els senyals de TDTChannels es proven un cop afegits els d'iptv-org (internacionals).
            # Els canals sense cap senyal ja d'entrada («Només a la seva web») no es toquen.
            marca_morts([c for canals in llistes.values() for c in canals])
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ prova de senyals de TDTChannels: {e}")
        logos_locals(llistes.values())
        try:
            # després dels logotips: els de Radio Browser no es copien (en serien milers), es fan servir des d'allà
            radio_browser(llistes)
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ Radio Browser: {e}")
        # 05.12.2026: número fix de cada cadena (també les del món, que són a mon.json).
        try:
            fm = CARPETA / "mon.json"
            dm = json.loads(fm.read_text(encoding="utf-8")) if fm.exists() else None
            try:
                guia_doblem(llistes.get("tv") or [], (dm or {}).get("canals") or [])
            except Exception as e:  # noqa: BLE001
                print(f"⚠️ guia de dobleM: {e}")
            numera(llistes, (dm or {}).get("canals") or [])
            if dm:
                fm.write_text(json.dumps(dm, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ números de canal: {e}")
    for nom, canals in llistes.items():
        sortida = {
            "actualitzat": ara.strftime("%d.%m.%Y %H.%M"),
            "font": "TDTChannels (https://www.tdtchannels.com)",
            "canals": canals,
        }
        (CARPETA / f"{nom}.json").write_text(
            json.dumps(sortida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
        print(f"✅ {nom}: {len(canals)} canals")
    programacio(ara)
    sys.exit(1 if errors == len(FONTS) else 0)


if __name__ == "__main__":
    main()
