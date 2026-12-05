"""Diagnosi de fonts (05.12.2026): mira com són els fitxers abans d'escriure'n el lector. No desa res."""
import io, zipfile, requests
import pandas as pd
CAP = {"User-Agent": "Mozilla/5.0 (LaTdG-redaccio; https://latdg.github.io/redaccio/)"}
BASE = "https://www.dgt.es/export/sites/web-DGT/.galleries/downloads/dgt-en-cifras/"
for u in [BASE + "24h/Diccionario_Tabla_Accidentes.xlsx",
          BASE + "publicaciones/Ficheros_microdatos_de_accidentalidad_con_victimas/TABLA_ACCIDENTES_24.XLSX"]:
    try:
        r = requests.get(u, headers=CAP, timeout=120); print("==", u, r.status_code, len(r.content))
        x = pd.read_excel(io.BytesIO(r.content), sheet_name=None)
        for nom, df in x.items():
            print("-- full", nom, df.shape); print(df.head(40).to_string()[:6000])
            for c in df.columns:
                if "MUN" in str(c).upper() or "PROV" in str(c).upper(): print("COL", c, df[c].astype(str).head(5).tolist())
            if "COD_MUNICIPIO" in df.columns or any("MUNICIPIO" in str(c).upper() for c in df.columns):
                col = [c for c in df.columns if "MUNICIPIO" in str(c).upper()][0]
                print("Girona mostra:", df[df[col].astype(str).str.startswith("17")].head(3).to_string()[:3000])
    except Exception as e:
        print("ERR", u, e)
for anys in ["23", "22", "21", "25"]:
    u = BASE + f"publicaciones/Ficheros_microdatos_de_accidentalidad_con_victimas/TABLA_ACCIDENTES_{anys}.XLSX"
    try: r = requests.head(u, headers=CAP, timeout=60, allow_redirects=True); print("HEAD", anys, r.status_code, r.headers.get("content-length"))
    except Exception as e: print("ERR head", anys, e)
for f in ["laminasPB-q100.zip", "laminasPB-q500.zip"]:
    u = "https://gis.miteco.gob.es/descargas/app/DescargaFichero?f=" + f
    try:
        r = requests.get(u, headers=CAP, timeout=600, stream=True); print("==", f, r.status_code, r.headers.get("content-type"), r.headers.get("content-length"))
        dades = r.content; print("bytes", len(dades))
        z = zipfile.ZipFile(io.BytesIO(dades)); print([ (i.filename, i.file_size) for i in z.infolist()][:30])
    except Exception as e:
        print("ERR", f, e)
