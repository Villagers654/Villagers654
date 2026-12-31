"""Regenerate profile cards using public data only."""
import json
import os
from datetime import datetime, timezone, timedelta
import re
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ASSETS = Path("assets")
OWNER = "Villagers654"
GH = "https://github.com/" + OWNER
API = "https://api.github.com"
MOD = "https://modtale.net/"


def fetch(url):
    if url.startswith(API + "/") and os.getenv("GH_TOKEN"):
        return subprocess.check_output(["gh", "api", url], text=True)
    return subprocess.check_output([
        "curl", "-fsSL", "--retry", "3", "--max-time", "45",
        "-A", "Villagers654-profile", url
    ]).decode()


def pages(path):
    page = 1
    while True:
        rows = json.loads(fetch(f"{API}/{path}?per_page=100&page={page}"))
        if not isinstance(rows, list):
            raise ValueError(path)
        yield from rows
        if len(rows) < 100:
            return
        page += 1


def downloads(name):
    # Include application packages and installers, excluding runtime components.
    total = 0
    for release in pages(f"repos/{OWNER}/{name}/releases"):
        if release["draft"]:
            continue
        for asset in release["assets"]:
            file = asset["name"].lower()
            if re.search("layoutlib|compat|dxvk|xrizer|revive", file):
                continue
            if file.endswith((".exe", ".zip", ".appimage", ".tar.gz", ".flatpak",
                              ".deb", ".rpm", ".apk", ".whl", "installer.sh")):
                total += asset["download_count"]
    if name in ("Venture", "RiftLift") and not total:
        raise ValueError(f"No packages for {name}")
    return total


def text(image, x, y, value, size, weight, color, width):
    draw = ImageDraw.Draw(image)
    while True:
        font = ImageFont.truetype(str(ASSETS / "Inter.ttf"), size*2)
        font.set_variation_by_axes([max(14, size), weight])
        if draw.textlength(value, font) <= width*2 or size <= 12:
            break
        size -= 1
    draw.text((x*2, y*2), value, font=font, anchor="ls", fill=color)


def modtale_metrics(stats):
    # Measure both lines so that changing digit counts preserve equal gaps.
    numbers = ImageFont.truetype(str(ASSETS / "Inter.ttf"), 50)
    numbers.set_variation_by_axes([25, 680])
    labels = ImageFont.truetype(str(ASSETS / "Inter.ttf"), 28)
    labels.set_variation_by_axes([14, 500])
    items = [(stats["totalDownloads"], "Downloads"), (stats["totalUsers"], "Creators"),
             (stats["totalProjects"], "Projects")]
    widths = [min(limit, max(numbers.getlength(f"{n:,}"), labels.getlength(title)) / 2)
              for (n, title), limit in zip(items, (112, 95, 84))]
    gap = (310 - sum(widths)) / 2
    x = 27
    for (n, title), width in zip(items, widths):
        yield round(2*x) / 2, width, n, title
        x += width + gap


def card(name, url, metrics, image=None):
    if image is None:
        image = Image.open(ASSETS / f"{name}.png").convert("RGBA")
    y = 45 if name == "GitHub" else 132
    details = []
    for x, width, value, label in metrics:
        if type(value) is not int or (value < 0 and name != "GitHub"):
            raise ValueError(label)
        text(image, x, y, f"{value:,}", 25, 680, "#ffffff", width)
        text(image, x, y+21, label, 14, 500, "#b7c8df", width)
        details.append(f"{value:,} {label.lower()}")
    path = Path("cards") / f"{name}.png"
    image.save(path)
    titles = {
        "Venture": "Venture — The Meta Quest Emulator",
        "RiftLift": "RiftLift — Rift games on Windows & Linux",
        "Modtale": "Modtale — The Hytale Community Repository",
    }
    if name == "Fate":
        return f'<img src="{path}" width="100%" alt="Fate — Discord bot with moderation, leveling, games, utilities, giveaways and community tools — {details[0]}, {details[1]}">'
    alt = titles.get(name, name) + " — " + ", ".join(details)
    print(alt)
    return f'<a href="{url}"><img src="{path}" width="100%" alt="{alt}"></a>'


def star_history(total):
    # The initial series uses public star timestamps. Store end-of-day totals
    # thereafter so the workflow never needs access to individual stargazers.
    today = datetime.now(timezone.utc).date()
    path = Path("stars.json")
    history = json.loads(path.read_text())
    history[today.isoformat()] = total
    series = []
    for offset in reversed(range(31)):
        day = (today - timedelta(days=offset)).isoformat()
        series.append(history[max(k for k in history if k <= day)])
    values = [right - left for left, right in zip(series, series[1:])]
    path.write_text(json.dumps(dict(sorted(history.items())[-62:]), indent=2) + "\n")
    im = Image.open(ASSETS / "GitHub.png").convert("RGBA")
    draw = ImageDraw.Draw(im)
    draw.line((368,52,368,140), fill="#303944",width=2)
    peak = max(1, max(values)) - min(0, min(values))
    base = 149 + round(107*min(0,min(values))/peak)
    for i, value in enumerate(values):
        x = 806 + 25*i
        h = max(4, round(107*abs(value)/peak))
        y = base if value < 0 else base-h
        draw.rounded_rectangle((x,y,x+16,y+h), 2,
                               fill="#e38a88" if value < 0 else "#77baff" if value else "#354359")
    return im, sum(values)


def main():
    repos = {r["name"]: r for r in pages(f"users/{OWNER}/repos") if not r["private"]}
    stars = sum(r["stargazers_count"] for r in repos.values() if not r["fork"])
    graph, recent = star_history(stars)
    home = fetch(MOD)
    payload = re.split(r"window\.INITIAL_DATA\s*=\s*", home, maxsplit=1)[1]
    stats = json.JSONDecoder().raw_decode(payload)[0]["stats"]
    if not all(stats[k] > 0 for k in ("totalProjects", "totalUsers", "totalDownloads")):
        raise ValueError("Missing Modtale statistics")
    packages = {n: downloads(n) for n in ("Venture", "RiftLift")}
    Path("cards").mkdir(exist_ok=True)
    cards = [card("GitHub", GH + "?tab=repositories", [
        (68, 108, stars, "Total stars"),
        (219, 167, recent, "Net stars · 30 days")], graph)]
    for name, total in packages.items():
        url = "https://venture-emu.org/" if name == "Venture" else GH + "/" + name
        cards.append(card(name, url, [
            (27, 139, total, "Downloads"),
            (174, 140, repos[name]["stargazers_count"], "Stars")]))
    cards.append(card("Modtale", MOD, modtale_metrics(stats)))
    # Owner-supplied totals until Fate publishes a stats feed.
    cards.append(card("Fate", None, [
        (27, 134, 14580, "Servers"),
        (174, 161, 1788945, "Users")]))
    Path("README.md").write_text("<br>\n".join(cards) + "\n")


if __name__ == "__main__":
    main()
