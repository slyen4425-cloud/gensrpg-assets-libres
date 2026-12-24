"""Construit le site : télécharge les fichiers épinglés, vérifie, zippe, écrit la page."""
import hashlib, html, json, pathlib, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/deed.fr"
MAX_BYTES = 900_000_000


def fetch(entry):
    with urllib.request.urlopen(entry["url"], timeout=180) as response:
        data = response.read()
    if len(data) != entry["bytes"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise SystemExit(f"Empreinte différente : {entry['url']}")
    return entry["name"], data


def main():
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    don = json.loads((ROOT / "don.json").read_text(encoding="utf-8"))
    link = don["lien"].strip()
    if link and not link.startswith("https://"):
        raise SystemExit("don.json : « lien » doit commencer par https://")
    (SITE / "zip").mkdir(parents=True, exist_ok=True)
    (SITE / "icones").mkdir(exist_ok=True)
    notice = (f"Créatures GenSrpG, licence CC BY 4.0 ({LICENSE_URL}).\n"
              f"Crédit à citer : {manifest['credit']}. Signalez vos modifications.\n")
    cards = []
    for creature in manifest["creatures"]:
        slug, name = creature["slug"], html.escape(creature["name"])
        with ThreadPoolExecutor(6) as pool:
            files = list(pool.map(fetch, creature["files"]))
        archive = SITE / "zip" / f"{slug}.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as z:
            z.writestr(f"{slug}/LICENCE.txt", notice)
            for filename, data in files:
                z.writestr(f"{slug}/{filename}", data)
        icon_name, icon = next(f for f in files if f[0].startswith("icon"))
        icon_file = f"{slug}{pathlib.Path(icon_name).suffix}"
        (SITE / "icones" / icon_file).write_bytes(icon)
        size = archive.stat().st_size / 1e6
        cards.append(f'<li><img src="icones/{icon_file}" alt="" loading="lazy"><h2>{name}</h2>'
                     f'<a href="zip/{slug}.zip" download>Télécharger ({size:.0f} Mo)</a></li>')
    button = (f'<section class="don"><p>{html.escape(don["texte"])}</p>'
              f'<a class="bouton" href="{html.escape(link)}" rel="noopener">{html.escape(don["bouton"])}</a></section>'
              if link else "")
    page = (ROOT / "scripts" / "page.html").read_text(encoding="utf-8")
    page = page.replace("{{DON}}", button).replace("{{CARTES}}", "\n".join(cards))
    page = page.replace("{{NOMBRE}}", str(len(cards))).replace("{{LICENCE}}", LICENSE_URL)
    (SITE / "index.html").write_text(page, encoding="utf-8")
    total = sum(p.stat().st_size for p in SITE.rglob("*") if p.is_file())
    if total > MAX_BYTES:
        raise SystemExit(f"Site trop gros : {total} octets")
    print(f"{len(cards)} créatures, {total / 1e6:.0f} Mo")


if __name__ == "__main__":
    main()
