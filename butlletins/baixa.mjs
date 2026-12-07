// Baixa una adreça amb el fetch de Node (07.12.2026). El Congrés (Akamai) rebutja les peticions de
// Python (requests) fins i tot des de casa, però accepta les de Node, com les del cercador d'iniciatives.
// Ús: node baixa.mjs <url> <fitxer de sortida> [rang]   → escriu l'estat HTTP a la sortida estàndard.
import { writeFileSync } from "node:fs";
const [url, sortida, rang] = process.argv.slice(2);
const capcaleres = {
  "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36",
  "Accept": "application/pdf,text/html;q=0.9,*/*;q=0.8",
  "Accept-Language": "es-ES,es;q=0.9,ca;q=0.8",
};
if (rang) capcaleres["Range"] = "bytes=0-1023";
try {
  const r = await fetch(url, { headers: capcaleres, redirect: "follow", signal: AbortSignal.timeout(90000) });
  const cos = Buffer.from(await r.arrayBuffer());
  writeFileSync(sortida, cos);
  process.stdout.write(String(r.status));
} catch (e) {
  process.stdout.write("0");
}
