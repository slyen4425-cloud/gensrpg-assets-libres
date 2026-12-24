"""Construit le site : télécharge les fichiers épinglés, vérifie, zippe, écrit la page."""
import hashlib, html, io, json, pathlib, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageSequence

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


ACTIONS = (("repos", "Repos", "idle-opponent-"), ("marche", "Marche", "movement-"),
           ("attaque", "Attaque", "attack-"))


def pick(files, prefix):
    """Fichier d'une action, vue de face."""
    for name, data in files:
        stem = name.rsplit(".", 1)[0]
        if stem.startswith(prefix) and ("opponent" in stem or "-face" in stem):
            return data
    return None


def preview(data, target, crop=False):
    """Petit WebP animé, depuis un GIF/WebP animé ou une bande de cases carrées."""
    image = Image.open(io.BytesIO(data))
    if getattr(image, "is_animated", False):
        frames, durations = [], []
        for frame in ImageSequence.Iterator(image):
            frames.append(frame.convert("RGBA"))
            durations.append(frame.info.get("duration") or 100)
    else:
        side = image.height
        sheet = image.convert("RGBA")
        frames = [sheet.crop((x, 0, x + side, side)) for x in range(0, sheet.width - side + 1, side)]
        durations = [100] * len(frames)
    if crop:
        boxes = [b for b in (f.getchannel("A").getbbox() for f in frames) if b]
        box = (min(b[0] for b in boxes), min(b[1] for b in boxes),
               max(b[2] for b in boxes), max(b[3] for b in boxes))
        frames = [f.crop(box) for f in frames]
    for frame in frames:
        frame.thumbnail((256, 256))
    frames[0].save(target, "WEBP", save_all=True, append_images=frames[1:],
                   duration=durations, loop=0, quality=80, method=4)


def main():
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    don = json.loads((ROOT / "don.json").read_text(encoding="utf-8"))
    link = don["lien"].strip()
    if link and not link.startswith("https://"):
        raise SystemExit("don.json : « lien » doit commencer par https://")
    (SITE / "zip").mkdir(parents=True, exist_ok=True)
    (SITE / "icones").mkdir(exist_ok=True)
    (SITE / "apercus").mkdir(exist_ok=True)
    waiting = set(json.loads((ROOT / "animations.json").read_text(encoding="utf-8"))["en_cours"])
    notice = (f"Créatures GenSrpG, licence CC BY 4.0 ({LICENSE_URL}).\n"
              f"Crédit à citer : {manifest['credit']}. Signalez vos modifications.\n")
    ready, later, people = [], [], []
    characters = manifest.get("personnages", [])
    for creature in characters + manifest["creatures"]:
        slug, name = creature["slug"], html.escape(creature["name"])
        with ThreadPoolExecutor(6) as pool:
            files = list(pool.map(fetch, creature["files"]))
        archive = SITE / "zip" / f"{slug}.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as z:
            z.writestr(f"{slug}/LICENCE.txt", notice)
            for filename, data in files:
                z.writestr(f"{slug}/{filename}", data)
        badge = ""
        found = next((f for f in files if f[0].startswith("icon")), None)
        if found:
            icon_file = f"{slug}{pathlib.Path(found[0]).suffix}"
            (SITE / "icones" / icon_file).write_bytes(found[1])
            badge = f'<img src="icones/{icon_file}" alt="">'
        size = archive.stat().st_size / 1e6
        previews = {}
        for key, label, prefix in ACTIONS:
            data = pick(files, prefix)
            if data:
                preview(data, SITE / "apercus" / f"{slug}-{key}.webp", creature in characters)
                previews[key] = label
        if not previews:
            still = next(data for n, data in files if n.startswith("opponent"))
            image = Image.open(io.BytesIO(still)).convert("RGBA")
            image.thumbnail((256, 256))
            image.save(SITE / "apercus" / f"{slug}-fixe.webp", "WEBP", quality=85)
        first = next(iter(previews), "fixe")
        buttons = "".join(
            f'<button type="button" data-src="apercus/{slug}-{key}.webp" aria-pressed="{str(key == first).lower()}">{label}</button>'
            for key, label in previews.items())
        complete = len(previews) == len(ACTIONS) and slug not in waiting
        (people if creature in characters else ready if complete else later).append(
            f'<li><img class="apercu" src="apercus/{slug}-{first}.webp" alt="{name}" width="256" height="256" loading="lazy">'
            f'<h3>{badge}{name}</h3><div class="actions">{buttons}</div>'
            f'<a href="zip/{slug}.zip" download>Télécharger ({size:.0f} Mo)</a></li>')
    button = (f'<section class="don"><p>{html.escape(don["texte"])}</p>'
              f'<a class="bouton" href="{html.escape(link)}" rel="noopener">{html.escape(don["bouton"])}</a></section>'
              if link else "")
    page = (ROOT / "scripts" / "page.html").read_text(encoding="utf-8")
    page = page.replace("{{DON}}", button).replace("{{PERSOS}}", "\n".join(people)).replace("{{NB_PERSOS}}", str(len(people))).replace("{{PRETES}}", "\n".join(ready)).replace("{{EN_COURS}}", "\n".join(later))
    page = page.replace("{{NOMBRE}}", str(len(ready) + len(later))).replace("{{LICENCE}}", LICENSE_URL)
    (SITE / "index.html").write_text(page, encoding="utf-8")
    total = sum(p.stat().st_size for p in SITE.rglob("*") if p.is_file())
    if total > MAX_BYTES:
        raise SystemExit(f"Site trop gros : {total} octets")
    print(f"{len(people)} personnages, {len(ready)} complètes, {len(later)} en cours, {total / 1e6:.0f} Mo")


if __name__ == "__main__":
    main()
