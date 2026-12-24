"""Construit le site : télécharge les fichiers épinglés, vérifie, zippe, écrit la page."""
import hashlib, html, io, json, pathlib, re, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageSequence

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/deed.fr"
MAX_BYTES = 900_000_000


def fetch(entry):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(entry["url"], timeout=180) as response:
                data = response.read()
            break
        except OSError as error:  # coupure réseau ou limite du serveur
            if getattr(error, "code", 429) not in (429, 500, 502, 503) or attempt == 4:
                raise
            time.sleep(15 * (attempt + 1))
    if len(data) != entry["bytes"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise SystemExit(f"Empreinte différente : {entry['url']}")
    return entry["name"], data


ACTIONS = (("repos", "Repos", "idle-"), ("marche", "Marche", "movement-"),
           ("attaque", "Attaque", "attack-"))
VIEWS = (("face", "Face", ("opponent", "-face")), ("dos", "Dos", ("player", "-dos")))


def pick(files, prefix, marks):
    """Fichier d'une action pour une vue."""
    for name, data in files:
        stem = name.rsplit(".", 1)[0]
        if stem.startswith(prefix) and any(mark in stem for mark in marks):
            return data
    return None


def still(files, marks):
    """Image fixe d'une vue (opponent-01, player-01…)."""
    for name, data in files:
        if name.startswith(tuple(mark for mark in marks if not mark.startswith("-"))):
            return data
    return None


def layout(files):
    """Range le contenu d'un zip : les archives « frames-x.zip » deviennent des dossiers x/."""
    for name, data in files:
        stem, _, ext = name.rpartition(".")
        if stem.startswith("frames-") and ext == "zip":
            folder = stem.removeprefix("frames-")
            with zipfile.ZipFile(io.BytesIO(data)) as inner:
                for item in inner.infolist():
                    if not item.is_dir():
                        yield f"{folder}/{pathlib.PurePosixPath(item.filename).name}", inner.read(item)
        elif stem.startswith(("idle-", "movement-face", "attack-face")) and ext == "gif":
            yield f"{stem.rsplit('-', 1)[1]}.gif", data
        else:
            yield name, data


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
    counter = json.loads((ROOT / "compteur.json").read_text(encoding="utf-8"))["code"].strip()
    if counter and not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", counter):
        raise SystemExit("compteur.json : « code » est le seul nom avant .goatcounter.com, en minuscules")
    (SITE / "zip").mkdir(parents=True, exist_ok=True)
    (SITE / "icones").mkdir(exist_ok=True)
    (SITE / "apercus").mkdir(exist_ok=True)
    waiting = set(json.loads((ROOT / "animations.json").read_text(encoding="utf-8"))["en_cours"])
    notice = (f"Créatures GenSrpG, licence CC BY 4.0 ({LICENSE_URL}).\n"
              f"Crédit à citer : {manifest['credit']}. Signalez vos modifications.\n")
    ready, later, people = [], [], []
    characters = [c for c in manifest.get("personnages", []) if c.get("publie", True)]
    for creature in characters + manifest["creatures"]:
        slug, name = creature["slug"], html.escape(creature["name"])
        with ThreadPoolExecutor(6) as pool:
            files = list(pool.map(fetch, creature["files"]))
        archive = SITE / "zip" / f"{slug}.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as z:
            z.writestr(f"{slug}/LICENCE.txt", notice)
            for filename, data in (layout(files) if creature in characters else files):
                z.writestr(f"{slug}/{filename}", data)
        badge = ""
        found = next((f for f in files if f[0].startswith("icon")), None)
        if found:
            icon_file = f"{slug}{pathlib.Path(found[0]).suffix}"
            (SITE / "icones" / icon_file).write_bytes(found[1])
            badge = f'<img src="icones/{icon_file}" alt="">'
        size = archive.stat().st_size / 1e6
        found_views = {}  # action -> {vue: données}
        for key, _, prefix in ACTIONS:
            found_views[key] = {view: data for view, _, marks in VIEWS
                                if (data := pick(files, prefix, marks))}
        fixed = {view: data for view, _, marks in VIEWS if (data := still(files, marks))}
        actions = [(key, label) for key, label, _ in ACTIONS if found_views[key]]
        shown = [(view, label) for view, label, _ in VIEWS
                 if view in fixed or any(view in found_views[k] for k, _ in actions)]

        def source(action, view):
            data = found_views.get(action, {}).get(view)
            name = f"{slug}-{view}-{action if data else 'fixe'}.webp"
            data = data or fixed.get(view)
            if not data:
                return None
            if not (SITE / "apercus" / name).exists():
                preview(data, SITE / "apercus" / name, creature in characters)
            return f"apercus/{name}"

        first = actions[0][0] if actions else "fixe"
        figures = []
        for view, label in shown:
            sources = {key: source(key, view) for key, _ in actions} or {"fixe": source("fixe", view)}
            data_attrs = "".join(f' data-{key}="{src}"' for key, src in sources.items() if src)
            start = sources.get(first) or next(src for src in sources.values() if src)
            caption = f"<figcaption>{label}</figcaption>" if len(shown) > 1 else ""
            figures.append(f'<figure><img class="apercu" src="{start}"{data_attrs} alt="{name}, {label.lower()}" '
                           f'width="256" height="256" loading="lazy">{caption}</figure>')
        buttons = "".join(
            f'<button type="button" data-action="{key}" aria-pressed="{str(key == first).lower()}">{label}</button>'
            for key, label in actions)
        complete = slug not in waiting and all(len(found_views[k]) == len(VIEWS) for k, _, _ in ACTIONS)
        (people if creature in characters else ready if complete else later).append(
            f'<li><div class="vues">{"".join(figures)}</div>'
            f'<h3>{badge}{name}</h3><div class="actions">{buttons}</div>'
            f'<a href="zip/{slug}.zip" download data-goatcounter-click="zip-{slug}">Télécharger ({size:.0f} Mo)</a></li>')
    button = (f'<section class="don"><p>{html.escape(don["texte"])}</p>'
              f'<a class="bouton" href="{html.escape(link)}" rel="noopener" data-goatcounter-click="don">{html.escape(don["bouton"])}</a></section>'
              if link else "")
    page = (ROOT / "scripts" / "page.html").read_text(encoding="utf-8")
    heading = "Créatures et personnages offerts" if people else f"{len(ready) + len(later)} créatures offertes"
    section = ('<h2>Personnages</h2>\n<ul>\n' + "\n".join(people) + '\n</ul>') if people else ""
    page = page.replace("{{TITRE}}", heading).replace("{{PERSONNAGES}}", section)
    page = page.replace("{{DON}}", button).replace("{{PRETES}}", "\n".join(ready)).replace("{{EN_COURS}}", "\n".join(later))
    page = page.replace("{{NOMBRE}}", str(len(ready) + len(later))).replace("{{LICENCE}}", LICENSE_URL)
    script = (f'<script data-goatcounter="https://{counter}.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>'
              if counter else "")
    page = page.replace("{{COMPTEUR}}", script)
    (SITE / "index.html").write_text(page, encoding="utf-8")
    total = sum(p.stat().st_size for p in SITE.rglob("*") if p.is_file())
    if total > MAX_BYTES:
        raise SystemExit(f"Site trop gros : {total} octets")
    print(f"{len(people)} personnages, {len(ready)} complètes, {len(later)} en cours, {total / 1e6:.0f} Mo")


if __name__ == "__main__":
    main()
