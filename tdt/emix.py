"""EMix (llista de l'Emili) → tdt/emix.json · 06.12.2026

Llegeix la llista EMix.txt (JSON de grups amb «samples»: name, uri, kid, key…) i en desa a tdt/emix.json
només els senyals oberts que es poden fer servir a la sala de control:
  - dels grups de TDT, música, infantils, documentals, Rakuten, RunTime i Distrito TV, els senyals d'un
    servidor que ja surt a les llistes obertes de la sala (TDTChannels, iptv-org, Pluto TV, Plex, Samsung
    TV Plus) — així queden fora els reenviaments de plataformes de pagament;
  - el grup de càmeres en directe (webcams públiques), sencer.
Sempre fora: senyals amb claus DRM, adreces IP soles, adreces amb usuari i contrasenya, pel·lícules soltes
(Kaltura, archive.org, pixeldrain…) i tot el que no és m3u8 o YouTube. La resta de grups (Movistar, DAZN,
AceStream, cinema, sèries, adults…) no s'hi posen.

Ús: python tdt/emix.py <camí d'EMix.txt>
La llista no s'actualitza sola: quan l'Emili en passi una de nova, es torna a fer córrer aquest script.
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

CARPETA = Path(__file__).resolve().parent

# Paraules del nom del grup → tipus de grup.
GRUPS = [("camaras", "cam"), ("via", "tdt"), ("musica", "music"), ("infantiles", "kids"), ("documentales", "documentary"),
         ("rakuten", "rakuten"), ("tivify", "runtime"), ("distrito", "distrito")]
FORA_SERVIDORS = re.compile(r"(kaltura|archive\.org|pixeldrain|solanaflix|avatel|agiletv|milloh|tvcluboficial|samisat|lynxiptv)", re.I)


def tipus_grup(nom):
    # Els noms dels grups van amb lletres d'emoji (🇻🇮🇦) i de formes estranyes (ＤＯＣ…): es passen a lletres normals.
    nom = "".join(chr(ord(ch) - 0x1F1E6 + 97) if 0x1F1E6 <= ord(ch) <= 0x1F1FF else ch for ch in nom)
    nom = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", nom))
    t = re.sub(r"[^a-z ]", "", nom.encode("ascii", "ignore").decode().lower())
    t = " ".join(t.split())
    for paraula, tipus in GRUPS:
        if paraula in t.replace(" ", ""):
            return tipus
    return None


def format_senyal(u):
    if re.search(r"(youtube\.com|youtu\.be)/", u):
        return "youtube"
    if re.search(r"\.m3u8?(\?|$)", u.split("#")[0], re.I):
        return "m3u8"
    return None


def neteja_nom(n):
    """Treu els codis de la llista («🆃070 ⭐», «V10 ⭐»), els emojis i les opcions («(opc.1)»); torna (nom, nota)."""
    n = " ".join(str(n or "").replace("​", "").split())
    n = re.sub(r"^[^\w(¡¿]*(?:[A-Z]?\d{2,3}\s*)?⭐\s*", "", n)
    n = re.sub(r"^[^\w(¡¿]+", "", n)
    n = re.sub(r"[\U0001F000-\U0001FAFF☀-➿️]+", " ", n)
    notes = []
    for m in re.findall(r"\(([^)]*)\)", n):
        if not re.match(r"^\s*opc", m, re.I):
            notes.append(m.strip())
    n = re.sub(r"\([^)]*\)", " ", n)
    return " ".join(n.split()).strip(" -·"), ", ".join(x for x in notes if x)


def servidors_coneguts():
    hosts = set()
    for f in ("tv.json", "mon.json"):
        try:
            for c in json.loads((CARPETA / f).read_text(encoding="utf-8"))["canals"]:
                for o in c.get("o", []):
                    m = re.match(r"https?://([^/:?#]+)", o.get("u") or "")
                    if m:
                        hosts.add(m.group(1).lower())
        except Exception:  # noqa: BLE001
            pass
    return hosts


def main(cami):
    grups = json.loads(Path(cami).read_text(encoding="utf-8"))
    coneguts = servidors_coneguts()
    sortida, vistos, fora = [], set(), 0
    for g in grups:
        tipus = tipus_grup(g.get("name") or "")
        for s in g.get("samples") or []:
            u = str(s.get("uri") or "").strip()
            m = re.match(r"https?://([^/:?#@]+)(?::\d+)?/", u)
            if not tipus or not m or u in vistos:
                fora += 1
                continue
            host = m.group(1).lower()
            f = format_senyal(u)
            if (not f or s.get("key") or s.get("kid") or re.match(r"^\d+\.\d+\.\d+\.\d+$", host)
                    or re.match(r"https?://[^/]*@", u) or FORA_SERVIDORS.search(host)
                    or (tipus != "cam" and host not in coneguts)):
                fora += 1
                continue
            nom, nota = neteja_nom(s.get("name"))
            if not nom:
                fora += 1
                continue
            vistos.add(u)
            e = {"n": nom, "g": tipus, "f": f, "u": u}
            if nota:
                e["nt"] = nota
            sortida.append(e)
    (CARPETA / "emix.json").write_text(json.dumps({"font": "EMix (llista de l'Emili)", "senyals": sortida},
                                                  ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"✅ EMix: {len(sortida)} senyals oberts desats; {fora} fora")


if __name__ == "__main__":
    main(sys.argv[1])
