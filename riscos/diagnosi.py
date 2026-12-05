"""Diagnosi de fonts (05.12.2026): mira com són els fitxers abans d'escriure'n el lector. No desa res."""
import json, requests
CAP = {"User-Agent": "Mozilla/5.0 (LaTdG-redaccio; https://latdg.github.io/redaccio/)"}
B = "https://www.dgt.es/export/sites/web-DGT/.galleries/downloads/dgt-en-cifras/"
for a in ["19", "20", "21", "22", "23", "24", "25"]:
    for cam in ["24h/", "publicaciones/Ficheros_microdatos_de_accidentalidad_con_victimas/"]:
        for ext in ["XLSX", "xlsx"]:
            u = f"{B}{cam}TABLA_ACCIDENTES_{a}.{ext}"
            try:
                r = requests.head(u, headers=CAP, timeout=60, allow_redirects=True)
                if r.status_code == 200: print("DGT OK", a, u, r.headers.get("content-length"))
            except Exception as e: print("ERR", u, e)
API = "https://wmts.mapama.gob.es/sig-api/ogc/features/v1"
try:
    r = requests.get(API + "/collections?f=json", headers=CAP, timeout=120); print("API", r.status_code, r.headers.get("content-type"))
    cols = r.json().get("collections", [])
    print("total col·leccions", len(cols))
    for c in cols:
        t = (c.get("id", "") + " " + c.get("title", "")).lower()
        if "lamina" in t or "inund" in t or "zi_" in t or "zim" in t: print("COL", c.get("id"), "|", c.get("title"))
except Exception as e: print("ERR API", e)
BBOX = "2.95,41.90,3.16,42.06"
for col in ["ZI_LaminasQ100", "ZI_LaminasQ500", "ZIM_LaminasQ100", "ZIM_LaminasQ500", "zi_laminasq100", "ZI_LaminasQ10"]:
    try:
        r = requests.get(f"{API}/collections/{col}/items?f=json&bbox={BBOX}&limit=50", headers=CAP, timeout=120)
        print("ITEMS", col, r.status_code, r.text[:300].replace("\n", " "))
        if r.ok:
            d = r.json(); fs = d.get("features", []); print("  nombre", len(fs), "matched", d.get("numberMatched"), "props", fs[0]["properties"] if fs else None, "tipus", fs[0]["geometry"]["type"] if fs else None)
    except Exception as e: print("ERR", col, e)
