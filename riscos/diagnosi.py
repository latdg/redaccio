"""Diagnosi de fonts (05.12.2026): tessel·les vectorials de zones inundables del MITECO. No desa res."""
import math, requests, mapbox_vector_tile
CAP = {"User-Agent": "Mozilla/5.0 (LaTdG-redaccio; https://latdg.github.io/redaccio/)"}
def tile(lon, lat, z):
    n = 2 ** z; x = int((lon + 180) / 360 * n); r = math.radians(lat)
    y = int((1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n); return x, y
for capa in ["ZI_LaminasQ100", "ZI_LaminasQ500", "ZI_LaminasQ10", "ZI_LaminasQ50", "ZIM_LaminasQ100", "ZIM_LaminasQ500", "ZI_ARPSI", "ZI_LaminasDPH"]:
    for z in (12, 14):
        x, y = tile(3.04, 41.96, z)
        u = f"https://wmts.mapama.gob.es/sig/tiles/{capa}/{z}/{x}/{y}"
        try:
            r = requests.get(u, headers=CAP, timeout=60)
            info = ""
            if r.ok and r.content:
                try:
                    d = mapbox_vector_tile.decode(r.content)
                    info = "; ".join(f"{k}: {len(v['features'])} elements, props {v['features'][0]['properties'] if v['features'] else None}" for k, v in d.items())
                except Exception as e: info = f"no decodifica: {e}"
            print("TILE", capa, z, r.status_code, r.headers.get("content-type"), len(r.content), info[:400])
        except Exception as e: print("ERR", capa, e)
r = requests.get("https://wmts.mapama.gob.es/sig-api/ogc/features/v1/collections?f=json", headers=CAP, timeout=60)
print("COL·LECCIONS:", [c.get("id") for c in r.json().get("collections", [])])
