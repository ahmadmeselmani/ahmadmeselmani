#!/usr/bin/env python3
"""Render the profile README cards into cards/*.svg.

Standard library only. Reads live data from GitHub (public contribution
calendar + repo API), caches it in data/, then draws every card.

    python scripts/render.py            # fetch fresh data, then render
    OFFLINE=1 python scripts/render.py  # render from the cached data/
    STATIC=1 python scripts/render.py   # final frame, no animation (for screenshots)
"""
import base64
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

USER = "ahmadmeselmani"
FEATURED = ["nestjs-starter-kit", "optimus", "footlocker-bot", "gamestop-monitor"]
LOCAL_AI_REPO = "optimus"

ROOT = Path(__file__).resolve().parent.parent
CARDS, DATA, FONTS = ROOT / "cards", ROOT / "data", ROOT / "fonts"
STATIC = os.environ.get("STATIC") == "1"
OFFLINE = os.environ.get("OFFLINE") == "1"

# palette: workshop black, steel, safety orange
BG, PANEL, LINE = "#0d0e10", "#14161a", "#262a31"
INK, MUTED, DIM = "#ebe8e2", "#8d919a", "#565a63"
ORANGE, PAPER = "#ff5b1f", "#ebe8e2"
HEAT = ["#1a1d22", "#4d2513", "#8c3a17", "#cc4a1b", ORANGE]
LANG = {"TypeScript": "#3178c6", "Go": "#00add8", "JavaScript": "#f1e05a",
        "Lua": "#6a6ae0", "Shell": "#89e051", "HTML": "#e34c26", "Python": "#3572a5"}
EASE = "cubic-bezier(.2,.8,.2,1)"
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


# ---------------------------------------------------------------- data

def http(url, accept="application/vnd.github+json"):
    req = urllib.request.Request(url, headers={"User-Agent": "profile-cards", "Accept": accept})
    token = os.environ.get("GITHUB_TOKEN")
    if token and "api.github.com" in url:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def fetch_contributions():
    page = http(f"https://github.com/users/{USER}/contributions", accept="text/html")
    cells = {}
    for tag in re.findall(r"<td[^>]*ContributionCalendar-day[^>]*>", page):
        date = re.search(r'data-date="([\d-]+)"', tag)
        cid = re.search(r'id="([^"]+)"', tag)
        level = re.search(r'data-level="(\d)"', tag)
        if date and cid and level:
            cells[cid.group(1)] = {"date": date.group(1), "level": int(level.group(1)), "count": 0}
    for cid, text in re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]*)</tool-tip>', page):
        m = re.match(r"\s*([\d,]+) contribution", text)
        if cid in cells and m:
            cells[cid]["count"] = int(m.group(1).replace(",", ""))
    days = sorted(cells.values(), key=lambda d: d["date"])
    if len(days) < 300:
        raise RuntimeError(f"contribution calendar parse looks wrong ({len(days)} days)")
    return days


def fetch_profile():
    user = json.loads(http(f"https://api.github.com/users/{USER}"))
    repos, page = [], 1
    while True:
        batch = json.loads(http(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner&page={page}"))
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    own = [r for r in repos if not r["fork"]]
    return {
        "hireable": bool(user.get("hireable")),
        "location": user.get("location") or "",
        "stars": sum(r["stargazers_count"] for r in own),
        "repos": {r["name"]: {"description": r["description"] or "", "language": r["language"] or "",
                              "stars": r["stargazers_count"], "forks": r["forks_count"]} for r in own},
    }


def load_data():
    DATA.mkdir(exist_ok=True)
    out = {}
    for name, fetch in (("contributions", fetch_contributions), ("profile", fetch_profile)):
        path = DATA / f"{name}.json"
        if not OFFLINE:
            try:
                path.write_text(json.dumps(fetch(), indent=1) + "\n")
            except Exception as e:  # keep yesterday's data rather than break the page
                print(f"warning: could not refresh {name}: {e}", file=sys.stderr)
        out[name] = json.loads(path.read_text())
    return out["contributions"], out["profile"]


def stats(days):
    total = sum(d["count"] for d in days)
    active = sum(1 for d in days if d["count"])
    longest = run = 0
    for d in days:
        run = run + 1 if d["count"] else 0
        longest = max(longest, run)
    busiest = max(days, key=lambda d: d["count"])
    months = {}
    for d in days:
        months[d["date"][:7]] = months.get(d["date"][:7], 0) + d["count"]
    months = sorted(months.items())[-12:]
    return {"total": total, "active": active, "longest": longest, "busiest": busiest, "months": months}


# ---------------------------------------------------------------- svg helpers

def esc(s):
    return html.escape(str(s), quote=True)


def ascii_only(s):
    s = re.sub(r"\s+", " ", s.encode("ascii", "ignore").decode()).strip()
    return re.sub(r" ([.,!?])", r"\1", s)


def font_css(*names):
    faces = {"display": ("Big Shoulders Display", 800, "big-shoulders-display-800.woff2"),
             "mono": ("JetBrains Mono", 400, "jetbrains-mono-400.woff2"),
             "monob": ("JetBrains Mono", 700, "jetbrains-mono-700.woff2")}
    css = ""
    for n in names:
        fam, weight, file = faces[n]
        b64 = base64.b64encode((FONTS / file).read_bytes()).decode()
        css += (f"@font-face{{font-family:'{fam}';font-weight:{weight};"
                f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
    return css


BASE_CSS = """
.d{font-family:'Big Shoulders Display',Impact,'Arial Narrow',sans-serif;font-weight:800}
.m{font-family:'JetBrains Mono',ui-monospace,SFMono-Regular,Menlo,monospace}
.b{font-weight:700}
.fb{transform-box:fill-box;transform-origin:center}
.fbb{transform-box:fill-box;transform-origin:bottom}
@keyframes rise{from{opacity:0;transform:translateY(26px)}}
@keyframes fade{from{opacity:0}}
@keyframes grow{from{transform:scaleY(0)}}
@keyframes draw{from{transform:scaleX(0)}}
@keyframes pop{0%{opacity:0;transform:scale(.2)}70%{opacity:1;transform:scale(1.25)}100%{transform:none}}
@keyframes swing{0%{opacity:0;transform:translateY(70px) rotate(5deg)}65%{opacity:1;transform:translateY(-7px) rotate(-.8deg)}100%{transform:none}}
@keyframes ring{0%{transform:scale(1);opacity:.75}100%{transform:scale(3.4);opacity:0}}
@keyframes nudge{0%,100%{transform:none}50%{transform:translate(5px,-5px)}}
@keyframes sweep{0%{transform:none}32%,100%{transform:translateX(1240px)}}
@keyframes show{from{opacity:1}to{opacity:1}}
@keyframes hide{from{opacity:0}to{opacity:0}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
"""


def svg(w, h, label, fonts, body, defs=""):
    css = font_css(*fonts) + BASE_CSS + ("*{animation:none!important}" if STATIC else "")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'role="img" aria-label="{esc(label)}"><title>{esc(label)}</title>'
            f"<style>{css}</style><defs>{defs}</defs>{body}</svg>\n")


def anim(name, dur, delay=0.0, ease=EASE, extra="both"):
    return f"animation:{name} {dur}s {ease} {delay:.3f}s {extra}"


def count_up(final, x, y, attrs, delay, suffix="", frames=18, step=0.045):
    """Number that counts up from zero: one text element per frame, toggled by CSS."""
    fmt = lambda v: f"{v:,}{suffix}"
    out = ""
    for i in range(frames):
        v = round(final * (1 - (1 - i / frames) ** 3))
        out += (f'<text x="{x}" y="{y}" {attrs} style="opacity:0;'
                f'animation:show {step}s steps(1) {delay + i * step:.3f}s">{fmt(v)}</text>')
    out += (f'<text x="{x}" y="{y}" {attrs} '
            f'style="animation:hide {delay + frames * step:.3f}s steps(1)">{fmt(final)}</text>')
    return out


def wrap(text, width, max_lines):
    lines, cur = [], ""
    for word in text.split():
        if len(cur) + len(word) + (1 if cur else 0) <= width:
            cur = f"{cur} {word}".strip()
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][: width - 3].rstrip(" ,.") + "..."
    return lines


def frame(w, h, fill=PANEL, stroke=LINE, r=14):
    return f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="{r}" fill="{fill}" stroke="{stroke}"/>'


# ---------------------------------------------------------------- cards

def hero(profile):
    w, h = 880, 340
    defs = ('<clipPath id="nm"><text x="40" y="268" class="d" font-size="108" '
            'letter-spacing="1">MESELMANI</text></clipPath>'
            f'<pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">'
            f'<path d="M40 0H0V40" fill="none" stroke="{LINE}" stroke-width="1" opacity=".45"/></pattern>'
            f'<linearGradient id="gf" x1="0" x2="1"><stop offset="0" stop-color="{BG}" stop-opacity="0"/>'
            f'<stop offset=".55" stop-color="{BG}" stop-opacity="0"/><stop offset="1" stop-color="{BG}"/></linearGradient>')
    b = frame(w, h, BG)
    b += f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="13" fill="url(#grid)" style="{anim("fade", 1.2)}"/>'
    b += f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="13" fill="url(#gf)" transform="rotate(180 {w / 2} {h / 2})"/>'

    # top rail
    b += (f'<g style="{anim("fade", .6, .1)}"><text x="40" y="50" class="m" font-size="12.5" fill="{MUTED}" '
          f'letter-spacing="1.5">~/{USER}</text></g>')
    if profile["hireable"]:
        b += (f'<g style="{anim("fade", .6, .9)}">'
              f'<rect x="646" y="30" width="194" height="30" rx="15" fill="{PANEL}" stroke="{LINE}"/>'
              f'<circle cx="666" cy="45" r="4.5" fill="{ORANGE}" class="fb" style="animation:ring 1.8s ease-out 1.4s infinite"/>'
              f'<circle cx="666" cy="45" r="4.5" fill="{ORANGE}"/>'
              f'<text x="680" y="49.5" class="m b" font-size="11.5" fill="{INK}" letter-spacing="1.2">AVAILABLE FOR HIRE</text></g>')

    # name
    b += (f'<text x="40" y="170" class="d" font-size="108" letter-spacing="1" fill="{INK}" '
          f'style="{anim("rise", .8, .15)}">AHMAD</text>')
    b += (f'<g style="{anim("rise", .8, .3)}"><text x="40" y="268" class="d" font-size="108" letter-spacing="1" '
          f'fill="{INK}">MESELMANI</text><g clip-path="url(#nm)">'
          f'<g style="animation:sweep 5.5s ease-in-out 1.5s infinite both">'
          f'<rect x="-180" y="170" width="130" height="110" fill="{ORANGE}" transform="skewX(-20)"/></g></g></g>')

    # spec plate
    rows = [("ROLE", "Software Engineer"), ("STACK", "TypeScript / Go / Linux"),
            ("FOCUS", "Local AI agents"), ("BASE", profile["location"] or "Earth")]
    for i, (k, v) in enumerate(rows):
        y = 112 + i * 34
        b += (f'<g style="{anim("rise", .6, .55 + i * .09)}">'
              f'<text x="596" y="{y}" class="m" font-size="11" fill="{DIM}" letter-spacing="1.5">{k}</text>'
              f'<text x="656" y="{y}" class="m" font-size="13" fill="{INK}">{esc(v)}</text>'
              f'<rect x="596" y="{y + 11}" width="244" height="1" fill="{LINE}"/></g>')

    # footer rule + tagline
    b += (f'<rect x="40" y="290" width="800" height="2" fill="{ORANGE}" class="fb" '
          f'style="transform-origin:left;{anim("draw", .9, .7)}"/>')
    b += (f'<text x="40" y="316" class="m" font-size="12.5" fill="{MUTED}" style="{anim("fade", .8, 1.1)}">'
          f'Building systems, driving business, and getting my hands dirty.</text>')
    return svg(w, h, "Ahmad Meselmani. Software engineer: TypeScript, Go, Linux, local AI agents.",
               ("display", "mono", "monob"), b, defs)


def tile(idx, label, number, suffix, lines, theme, delay):
    w, h = 400, 300
    bg, fg, sub, num, edge = {
        "orange": (ORANGE, "#160a04", "#4a1c08", "#160a04", ORANGE),
        "paper": (PAPER, "#15171b", "#5d6068", "#15171b", PAPER),
        "dark": (PANEL, INK, MUTED, ORANGE, LINE),
    }[theme]
    defs = f'<clipPath id="c"><rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="18"/></clipPath>'
    b = f'<g class="fb" style="{anim("swing", .95, delay, "cubic-bezier(.2,.9,.3,1)")}">'
    b += frame(w, h, bg, edge, 18)
    b += f'<g clip-path="url(#c)">'
    b += (f'<circle cx="352" cy="48" r="20" fill="none" stroke="{num}" stroke-width="2" class="fb" '
          f'style="opacity:0;animation:ring 1.4s ease-out {delay + .7:.2f}s 2"/>')
    b += (f'<g style="animation:sweep 6s ease-in-out {delay + 2.2:.2f}s infinite both">'
          f'<rect x="-220" y="-40" width="70" height="{h + 80}" fill="#ffffff" opacity=".13" transform="skewX(-20)"/></g>')
    b += '</g>'
    b += (f'<text x="32" y="54" class="m b" font-size="15" fill="{fg}" letter-spacing="2.5">'
          f'<tspan fill="{sub}">0{idx} /</tspan> {label}</text>')
    b += (f'<g class="fb" style="animation:nudge 2.4s ease-in-out {delay + 1.2:.2f}s infinite">'
          f'<path d="M343 57 L361 39 M347 39 H361 V53" fill="none" stroke="{fg}" stroke-width="2.6" '
          f'stroke-linecap="round" stroke-linejoin="round"/></g>')
    b += count_up(number, 30, 196, f'class="d" font-size="136" fill="{num}"', delay + .35, suffix)
    for i, line in enumerate(lines):
        b += (f'<text x="32" y="{236 + i * 24}" class="m" font-size="16" '
              f'fill="{fg if i == 0 else sub}">{esc(line)}</text>')
    b += '</g>'
    return svg(w, h, f"{label}: {number:,}{suffix} {' '.join(lines)}", ("display", "mono", "monob"), b, defs)


def activity(st):
    w, h = 880, 290
    b = frame(w, h)
    b += (f'<text x="36" y="48" class="m b" font-size="12" fill="{MUTED}" letter-spacing="2" '
          f'style="{anim("fade", .6, .1)}">ACTIVITY <tspan fill="{DIM}">/ LAST 12 MONTHS</tspan></text>')
    months = st["months"]
    peak = max(c for _, c in months) or 1
    best = max(range(len(months)), key=lambda i: months[i][1])
    x0, base, maxh, slot, bw = 36, 228, 132, 43.5, 28
    b += f'<rect x="{x0}" y="{base}" width="{slot * len(months) - (slot - bw):.0f}" height="1" fill="{LINE}"/>'
    for i, (ym, c) in enumerate(months):
        x = x0 + i * slot
        bh = max(3, maxh * c / peak) if c else 3
        hot = i == best and c > 0
        fill = ORANGE if hot else ("#3a3e47" if c else LINE)
        d = .3 + i * .055
        b += (f'<rect x="{x:.1f}" y="{base - bh:.1f}" width="{bw}" height="{bh:.1f}" rx="3" fill="{fill}" '
              f'class="fbb" style="{anim("grow", .7, d)}"/>')
        b += (f'<text x="{x + bw / 2:.1f}" y="{base + 20}" class="m" font-size="10.5" text-anchor="middle" '
              f'fill="{INK if hot else DIM}" style="{anim("fade", .5, d)}">{MONTHS[int(ym[5:]) - 1]}</text>')
        if hot:
            b += (f'<text x="{x + bw / 2:.1f}" y="{base - bh - 9:.1f}" class="m b fb" font-size="13" '
                  f'text-anchor="middle" fill="{ORANGE}" style="{anim("pop", .5, d + .7)}">{c:,}</text>')
    bd = dt.date.fromisoformat(st["busiest"]["date"])
    cells = [(st["total"], "CONTRIBUTIONS"), (st["active"], "ACTIVE DAYS"),
             (st["longest"], "DAY BEST STREAK"),
             (st["busiest"]["count"], f"BUSIEST / {MONTHS[bd.month - 1]} {bd.day:02d}")]
    b += f'<rect x="582" y="36" width="1" height="{h - 72}" fill="{LINE}"/>'
    for i, (n, lab) in enumerate(cells):
        x, y = 612 + (i % 2) * 136, 118 + (i // 2) * 104
        d = .6 + i * .12
        b += count_up(n, x, y, f'class="d" font-size="56" fill="{ORANGE if i == 0 else INK}"', d)
        b += (f'<text x="{x}" y="{y + 22}" class="m" font-size="10" fill="{MUTED}" letter-spacing="1" '
              f'style="{anim("fade", .6, d)}">{lab}</text>')
    return svg(w, h, f"{st['total']:,} contributions in the last year across {st['active']} active days.",
               ("display", "mono", "monob"), b)


def graph(days, st):
    w, h = 880, 184
    b = frame(w, h)
    b += (f'<text x="44" y="42" class="m b" font-size="12" fill="{MUTED}" letter-spacing="2" '
          f'style="{anim("fade", .6, .1)}">CONTRIBUTION GRAPH</text>')
    lx = 836 - 5 * 15
    b += f'<g style="{anim("fade", .6, .3)}"><text x="{lx - 10}" y="42" class="m" font-size="10.5" fill="{DIM}" text-anchor="end">LESS</text>'
    for i, c in enumerate(HEAT):
        b += f'<rect x="{lx + i * 15}" y="32" width="12" height="12" rx="2.5" fill="{c}"/>'
    b += '</g>'
    first = dt.date.fromisoformat(days[0]["date"])
    start = first - dt.timedelta(days=(first.weekday() + 1) % 7)  # back to Sunday
    cols = ((dt.date.fromisoformat(days[-1]["date"]) - start).days // 7) + 1
    x0 = (w - (cols * 15 - 3)) / 2
    for d in days:
        date = dt.date.fromisoformat(d["date"])
        col, row = (date - start).days // 7, (date.weekday() + 1) % 7
        x, y = x0 + col * 15, 60 + row * 15
        if d["level"]:
            b += (f'<rect x="{x:.1f}" y="{y}" width="12" height="12" rx="2.5" fill="{HEAT[d["level"]]}" '
                  f'class="fb" style="{anim("pop", .45, .35 + col * .022 + row * .012)}"/>')
        else:
            b += f'<rect x="{x:.1f}" y="{y}" width="12" height="12" rx="2.5" fill="{HEAT[0]}"/>'
    return svg(w, h, f"Contribution graph: {st['total']:,} contributions in the last year.", ("monob", "mono"), b)


def repo_card(name, repo, delay):
    w, h = 432, 168
    b = f'<g style="{anim("rise", .7, delay)}">' + frame(w, h)
    b += (f'<rect x="28" y="31" width="10" height="10" rx="2" fill="{ORANGE}"/>'
          f'<text x="48" y="42" class="m b" font-size="17" fill="{INK}">{esc(name)}</text>')
    b += (f'<path d="M392 40 L404 28 M395 28 H404 V37" fill="none" stroke="{DIM}" stroke-width="2" '
          f'stroke-linecap="round" stroke-linejoin="round"/>')
    for i, line in enumerate(wrap(ascii_only(repo["description"]) or "No description yet.", 50, 3)):
        b += f'<text x="28" y="{72 + i * 19}" class="m" font-size="12.5" fill="{MUTED}">{esc(line)}</text>'
    x = 28
    if repo["language"]:
        b += (f'<circle cx="{x + 5}" cy="140" r="5" fill="{LANG.get(repo["language"], MUTED)}"/>'
              f'<text x="{x + 17}" y="144.5" class="m" font-size="12" fill="{INK}">{esc(repo["language"])}</text>')
        x += 17 + len(repo["language"]) * 7.2 + 22
    star = "M0-6.5 1.9-2 6.6-1.7 3-.9 4.1 5.6 0 3.1-4.1 5.6-3-.9-6.6-1.7-1.9-2Z"
    b += (f'<path d="{star}" transform="translate({x + 6:.1f} 140)" fill="{ORANGE}"/>'
          f'<text x="{x + 18:.1f}" y="144.5" class="m b" font-size="12" fill="{INK}">{repo["stars"]}</text>')
    x += 18 + len(str(repo["stars"])) * 7.2 + 22
    if repo["forks"]:
        b += (f'<text x="{x:.1f}" y="144.5" class="m" font-size="12" fill="{MUTED}">'
              f'{repo["forks"]} fork{"s" if repo["forks"] != 1 else ""}</text>')
    b += '</g>'
    return svg(w, h, f"{name}: {ascii_only(repo['description'])}", ("mono", "monob"), b)


# ---------------------------------------------------------------- main

def main():
    days, profile = load_data()
    st = stats(days)
    CARDS.mkdir(exist_ok=True)
    top = profile["repos"].get("nestjs-starter-kit", {"stars": 0})
    out = {
        "hero": hero(profile),
        "build": tile(1, "BUILD", profile["stars"], "", ["stars earned in the open",
                      f"{top['stars']} on nestjs-starter-kit"], "orange", .15),
        "agents": tile(2, "AGENTS", 100, "%", ["local. no cloud calls",
                       f"{LOCAL_AI_REPO}, a TUI for Ollama"], "paper", .3),
        "systems": tile(3, "SYSTEMS", st["total"], "", ["contributions this year",
                        "TypeScript, Go, Linux"], "dark", .45),
        "activity": activity(st),
        "graph": graph(days, st),
    }
    for i, name in enumerate(FEATURED):
        if name in profile["repos"]:
            out[f"repo-{name}"] = repo_card(name, profile["repos"][name], .1 + i * .12)
    for name, content in out.items():
        (CARDS / f"{name}.svg").write_text(content)
    print(f"rendered {len(out)} cards -> {CARDS}  (total={st['total']}, stars={profile['stars']})")


if __name__ == "__main__":
    main()
