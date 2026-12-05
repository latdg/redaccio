"""Diagnosi de fonts (05.12.2026): WMS de zones inundables del MITECO. No desa res."""
import io, re, requests
from PIL import Image
CAP = {"User-Agent": "Mozilla/5.0 (LaTdG-redaccio; https://latdg.github.io/redaccio/)"}
for serv in ["agua/ZI_LaminasQ100", "agua/ZI_LaminasQ500", "Agua/ZI_LaminasQ100", "agua/ZI_LaminasQ10"]:
    u = f"https://wms.mapama.gob.es/sig/{serv}/wms.aspx"
    try:
        r = requests.get(u, params={"request": "GetCapabilities", "service": "WMS"}, headers=CAP, timeout=60)
        noms = re.findall(r"<Name>([^<]+)</Name>", r.text)
        print("CAPS", serv, r.status_code, noms[:12], "CRS25831" if "25831" in r.text else "sense 25831")
        if noms:
            capa = noms[-1]
            # La Bisbal d'Empordà, en UTM 31N (ETRS89): uns 4 km de costat
            bb = "500500,4642000,504500,4646500"
            g = requests.get(u, params={"service": "WMS", "version": "1.3.0", "request": "GetMap", "layers": capa, "styles": "", "crs": "EPSG:25831",
                                        "bbox": bb, "width": 400, "height": 450, "format": "image/png", "transparent": "true"}, headers=CAP, timeout=120)
            print("  GETMAP", capa, g.status_code, g.headers.get("content-type"), len(g.content))
            if g.headers.get("content-type", "").startswith("image"):
                im = Image.open(io.BytesIO(g.content)).convert("RGBA"); px = im.getdata()
                ple = sum(1 for p in px if p[3] > 0); print("  píxels pintats", ple, "de", len(px), "colors", im.getcolors(50)[:6] if im.getcolors(50) else "molts")
            else: print("  ", g.text[:300])
    except Exception as e: print("ERR", serv, e)
