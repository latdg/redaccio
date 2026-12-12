"""Guia de programació d'iptv-org per a la sala de control — La TdG · 05.12.2026

La programació de TDTChannels (tdt/epg.json) només cobreix les seves cadenes. Per a la resta (les del Món
d'iptv-org i les de TDTChannels que no en tenen), l'eina d'iptv-org (https://github.com/iptv-org/epg) baixa la
programació web per web en format XMLTV (guide.xml). Ho fa el workflow guia.yml un cop al dia:

  python tdt/guia.py prepara <carpeta de iptv-org/epg> <carpeta de treball>
      Tria les cadenes de tdt/tv.json i tdt/mon.json que no tenen programació de TDTChannels ni de Pluto TV o
      Plex (aquestes la llegeix la pàgina de i.mjh.nz), busca a sites/*/*.channels.xml quin web en dona la
      guia (només els que funcionen, 🟢 a SITES.md; primer en català, després en castellà i en anglès, i el
      web que en cobreix més) i en desa un fitxer <web>.channels.xml per web a la carpeta de treball.

  python tdt/guia.py recanvi <guia.xtra.xml> <carpeta de la branca «guia»>
      12.12.2026: només posa al dia la guia de recanvi (dobleM) als trossos que ja hi ha (workflow guia-doblem.yml).

  python tdt/guia.py desa <carpeta de treball> <carpeta de sortida>
      Llegeix els guide.xml que l'eina ha deixat a la carpeta de treball (<web>.guide.xml) i en desa la
      programació d'avui i demà a <sortida>/mon/NN.json (64 trossos, perquè la pàgina només baixi el del canal
      que s'obre) i un resum a <sortida>/index.json. El workflow ho puja a la branca «guia» del repositori
      (sense historial, per no fer créixer el repositori cada dia).

Cada emissió: [inici, final, títol, descripció, gènere], amb les hores en segons Unix (com a epg.json).
El tros d'un identificador d'iptv-org es calcula igual que a tdt/index.html (trosGuia).
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

CARPETA = Path(__file__).resolve().parent
TROSSOS = 64
# Webs que no cal fer servir: la programació de Pluto TV i Plex la pàgina la llegeix de i.mjh.nz.
WEBS_EXCLOSOS = {"pluto.tv", "plex.tv"}
ORDRE_LLENGUA = {"ca": 0, "es": 1, "en": 2}
# Màxim de cadenes per web (els webs amb milers de cadenes, com i.mjh.nz, van per tandes més petites).
MAX_PER_WEB = 400


def tros(k):
    h = 0
    for ch in k:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return "%02d" % (h % TROSSOS)


def base(xmltv_id):
    return (xmltv_id or "").split("@")[0].strip()


def llegeix(nom):
    try:
        return json.loads((CARPETA / nom).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def prepara(epg_dir, treball):
    epg_dir, treball = Path(epg_dir), Path(treball)
    treball.mkdir(parents=True, exist_ok=True)
    epg_tdt = llegeix("epg.json").get("tv") or {}
    # Identificadors d'iptv-org de les cadenes que no tenen programació d'una altra font.
    volguts = []
    for nom in ("tv.json", "mon.json"):
        for c in llegeix(nom).get("canals") or []:
            if c.get("e") and epg_tdt.get(c["e"]):
                continue
            ee = c.get("ee") or []
            if any("#" in k for k in ee):      # Pluto TV o Plex
                continue
            ids = [k for k in ee if "#" not in k and ":" not in k]
            if ids:
                volguts.append(ids)
    print(f"📋 cadenes sense programació amb identificador d'iptv-org: {len(volguts)}")

    estat = {}
    try:
        for l in (epg_dir / "SITES.md").read_text(encoding="utf-8").splitlines():
            m = re.search(r'<a href="sites/([^"]+)">.*?<td align="center">(.)', l)
            if m:
                estat[m.group(1)] = m.group(2)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ SITES.md: {e}")

    at = lambda t, k: (re.search(r'\b' + k + r'="([^"]*)"', t) or [None, None])[1]  # noqa: E731
    guies = {}   # id base → [(web, llengua, línia)]
    for f in sorted((epg_dir / "sites").glob("*/*.channels.xml")):
        try:
            text = f.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            continue
        for m in re.finditer(r"<channel\b[^>]*>.*?</channel>", text, re.S):
            tag = m.group(0)
            web, xid = at(tag, "site"), base(at(tag, "xmltv_id"))
            if not web or not xid or not at(tag, "site_id") or web in WEBS_EXCLOSOS:
                continue
            if estat and estat.get(web) != "🟢":
                continue
            guies.setdefault(xid, []).append((web, at(tag, "lang") or "", tag))

    cobertura = {}
    for ids in volguts:
        for web in {w for i in ids for w, _, _ in guies.get(i, [])}:
            cobertura[web] = cobertura.get(web, 0) + 1
    tria = {}    # web → [línies]
    sense = 0
    for ids in volguts:
        opcions = [(ORDRE_LLENGUA.get(ll, 3), -cobertura.get(w, 0), w, tag) for i in ids for w, ll, tag in guies.get(i, [])]
        if not opcions:
            sense += 1
            continue
        _, _, web, tag = min(opcions, key=lambda x: x[:3])
        if tag not in tria.setdefault(web, []):
            tria[web].append(tag)
    for f in treball.glob("*.channels.xml"):
        f.unlink()
    n = 0
    for web, tags in sorted(tria.items()):
        for i in range(0, len(tags), MAX_PER_WEB):
            part = tags[i:i + MAX_PER_WEB]
            nom = f"{web}.channels.xml" if len(tags) <= MAX_PER_WEB else f"{web}-{i // MAX_PER_WEB + 1}.channels.xml"
            (treball / nom).write_text('<?xml version="1.0" encoding="UTF-8"?>\n<channels>\n  ' + "\n  ".join(part) + "\n</channels>\n",
                                       encoding="utf-8")
        n += len(tags)
    print(f"🗂️ {n} cadenes amb guia en {len(tria)} webs; {sense} sense cap web que en doni")


def hora(t):
    try:
        return int(datetime.strptime(t.strip(), "%Y%m%d%H%M%S %z").timestamp())
    except Exception:  # noqa: BLE001
        try:
            return int(datetime.strptime(t.strip()[:14], "%Y%m%d%H%M%S").replace(tzinfo=ZoneInfo("UTC")).timestamp())
        except Exception:  # noqa: BLE001
            return 0


def llegeix_xtra(f, inici, final):
    """Programació d'avui i demà d'una guia XMLTV de recanvi; claus «<prefix del fitxer>:<id>»."""
    pre, canals = Path(f).name.split(".")[0] + ":", {}
    try:
        for _, el in ET.iterparse(f):
            if el.tag != "programme":
                if el.tag == "channel":
                    el.clear()
                continue
            ch = pre + (el.get("channel") or "").strip()
            hi, hf = hora(el.get("start") or ""), hora(el.get("stop") or "")
            t = (el.findtext("title") or "").strip()
            d = " ".join((el.findtext("desc") or "").split())
            g = (el.findtext("category") or "").strip()
            el.clear()
            if not hi or not t or hi >= final or (hf and hf <= inici):
                continue
            if len(d) > 2000:
                d = d[:1997].rsplit(" ", 1)[0] + "…"
            canals.setdefault(ch, {})[hi] = [hi, hf, t, d, g]
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ {Path(f).name}: {e}")
    return canals


def franja():
    ara = datetime.now(ZoneInfo("Europe/Madrid"))
    inici = int(ara.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    return ara, inici, inici + 2 * 86400 + 3600


def recanvi(fitxer, guia):
    """12.12.2026: posa al dia només la guia de recanvi (dobleM) a la branca «guia» ja baixada (<guia>/mon/NN.json),
    sense tornar a baixar la d'iptv-org. Treu les claus velles del mateix prefix i hi posa les noves."""
    guia = Path(guia)
    ara, inici, final = franja()
    nous = llegeix_xtra(fitxer, inici, final)
    if len(nous) < 50:
        print(f"❌ només {len(nous)} cadenes a {Path(fitxer).name}: no es toca res")
        return False
    pre = Path(fitxer).name.split(".")[0] + ":"
    trossos = {}
    for ch, ems in nous.items():
        trossos.setdefault(tros(ch), {})[ch] = [ems[k] for k in sorted(ems)]
    (guia / "mon").mkdir(parents=True, exist_ok=True)
    for i in range(TROSSOS):
        t = "%02d" % i
        f = guia / "mon" / f"{t}.json"
        d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"actualitzat": "", "canals": {}}
        cs = {k: v for k, v in (d.get("canals") or {}).items() if not k.startswith(pre)}
        cs.update(trossos.get(t, {}))
        if cs:
            f.write_text(json.dumps({"actualitzat": d.get("actualitzat") or ara.strftime("%d.%m.%Y %H.%M"), "canals": cs},
                                    ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"✅ {pre[:-1]}: {len(nous)} cadenes posades al dia a la guia")
    return True


def desa(treball, sortida):
    treball, sortida = Path(treball), Path(sortida)
    ara, inici, final = franja()

    canals = {}
    # 12.12.2026: guies de recanvi (<prefix>.xtra.xml, ara dobleM): les claus porten el prefix («dobleM:La 1 HD»).
    for f in sorted(treball.glob("*.xtra.xml")):
        canals.update(llegeix_xtra(f, inici, final))
    print(f"🗓️ guies de recanvi: {len(canals)} cadenes")
    for f in sorted(treball.glob("*.guide.xml")):
        try:
            for _, el in ET.iterparse(f):
                if el.tag == "channel":
                    el.clear()
                if el.tag != "programme":
                    continue
                ch, hi, hf = base(el.get("channel")), hora(el.get("start") or ""), hora(el.get("stop") or "")
                t = (el.findtext("title") or "").strip()
                d = " ".join((el.findtext("desc") or "").split())
                g = (el.findtext("category") or "").strip()
                el.clear()
                if not ch or not hi or not t or hi >= final or (hf and hf <= inici):
                    continue
                if len(d) > 2000:
                    d = d[:1997].rsplit(" ", 1)[0] + "…"
                canals.setdefault(ch, {})[hi] = [hi, hf, t, d, g]
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ {f.name}: {e}")
    if len(canals) < 50:
        print(f"❌ només {len(canals)} cadenes amb programació: no es desa res")
        return False
    trossos = {}
    for ch, ems in canals.items():
        trossos.setdefault(tros(ch), {})[ch] = [ems[k] for k in sorted(ems)]
    (sortida / "mon").mkdir(parents=True, exist_ok=True)
    for f in (sortida / "mon").glob("*.json"):
        f.unlink()
    act = ara.strftime("%d.%m.%Y %H.%M")
    for t, cs in trossos.items():
        (sortida / "mon" / f"{t}.json").write_text(json.dumps({"actualitzat": act, "canals": cs}, ensure_ascii=False, separators=(",", ":")),
                                                   encoding="utf-8")
    (sortida / "index.json").write_text(json.dumps({"actualitzat": act, "font": "iptv-org (https://github.com/iptv-org/epg)",
                                                    "canals": len(canals)}, ensure_ascii=False), encoding="utf-8")
    print(f"✅ guia d'iptv-org: {len(canals)} cadenes en {len(trossos)} trossos")
    return True


if __name__ == "__main__":
    if sys.argv[1:2] == ["prepara"] and len(sys.argv) == 4:
        prepara(sys.argv[2], sys.argv[3])
    elif sys.argv[1:2] == ["recanvi"] and len(sys.argv) == 4:
        sys.exit(0 if recanvi(sys.argv[2], sys.argv[3]) else 1)
    elif sys.argv[1:2] == ["desa"] and len(sys.argv) == 4:
        sys.exit(0 if desa(sys.argv[2], sys.argv[3]) else 1)
    else:
        print(__doc__)
        sys.exit(2)
