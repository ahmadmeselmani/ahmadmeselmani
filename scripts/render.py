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
import hashlib
import html
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

USER = "ahmadmeselmani"
FEATURED = ["nestjs-starter-kit", "optimus", "footlocker-bot", "gamestop-monitor"]

ROOT = Path(__file__).resolve().parent.parent
CARDS, DATA, FONTS = ROOT / "cards", ROOT / "data", ROOT / "fonts"
STATIC = os.environ.get("STATIC") == "1"
OFFLINE = os.environ.get("OFFLINE") == "1"

# palette: the Meselmani Lens brand (midnight, lens gold, ivory)
BG, PANEL, LINE, DEEP = "#0e1a22", "#13232d", "#243843", "#0a141a"
INK, MUTED, DIM = "#f5f1e8", "#93a3ad", "#5e6a72"
GOLD = "#c9a45c"
HEAT = ["#172730", "#4b4433", "#7c6a42", "#a88a50", GOLD]
GLASSES = (ROOT / "scripts" / "glasses.path").read_text().strip()
LANG = {"TypeScript": "#3178c6", "Go": "#00add8", "JavaScript": "#f1e05a",
        "Lua": "#6a6ae0", "Shell": "#89e051", "HTML": "#e34c26", "Python": "#3572a5"}
EASE = "cubic-bezier(.2,.8,.2,1)"
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


# ---------------------------------------------------------------- data

def http(url, accept="application/vnd.github+json", want_headers=False):
    req = urllib.request.Request(url, headers={"User-Agent": "profile-cards", "Accept": accept})
    token = os.environ.get("GITHUB_TOKEN")
    if token and "api.github.com" in url:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode("utf-8")
        return (body, r.headers) if want_headers else body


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
    _, headers = http(f"https://api.github.com/users/{USER}/starred?per_page=1", want_headers=True)
    last = re.search(r'[?&]page=(\d+)>; rel="last"', headers.get("Link", ""))
    return {
        "starred": int(last.group(1)) if last else 0,
        "forked": len(repos) - len(own),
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
    faces = {"d": ("Montserrat", 800, "montserrat-800.woff2"),
             "s": ("Montserrat", 600, "montserrat-600.woff2"),
             "l": ("Montserrat", 300, "montserrat-300.woff2"),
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
.d{font-family:'Montserrat','Helvetica Neue',Arial,sans-serif;font-weight:800}
.s{font-family:'Montserrat','Helvetica Neue',Arial,sans-serif;font-weight:600}
.l{font-family:'Montserrat','Helvetica Neue',Arial,sans-serif;font-weight:300}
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
@keyframes spin{to{transform:rotate(360deg)}}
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

def lockup(x, y, color, scale=1.0):
    """Glasses mark + MESELMANI LENS wordmark."""
    gw = 58 * scale
    return (f'<svg x="{x}" y="{y}" width="{gw:.1f}" height="{gw * 487 / 1448:.1f}" viewBox="0 0 1448 487">'
            f'<path d="{GLASSES}" fill="{color}" fill-rule="evenodd"/></svg>'
            f'<text x="{x + gw + 11:.1f}" y="{y + 9 * scale:.1f}" class="d" font-size="{13 * scale:.1f}" '
            f'letter-spacing=".5" fill="{color}">MESELMANI</text>'
            f'<text x="{x + gw + 11:.1f}" y="{y + 21 * scale:.1f}" class="l" font-size="{8.5 * scale:.1f}" '
            f'letter-spacing="{2.6 * scale:.1f}" fill="{color}">LENS</text>')


def seal(cx, cy, r):
    """The Lens seal: gold rings, slogan turning slowly around the glasses."""
    s = r / 32
    return (f'<g transform="translate({cx - r} {cy - r}) scale({s:.4f})">'
            f'<circle cx="32" cy="32" r="32" fill="{DEEP}"/>'
            f'<circle cx="32" cy="32" r="29.5" fill="none" stroke="{GOLD}" stroke-width="1.1"/>'
            f'<circle cx="32" cy="32" r="21.5" fill="none" stroke="{GOLD}" stroke-width=".6"/>'
            f'<g class="fb" style="animation:spin 60s linear infinite">'
            f'<circle cx="32" cy="32" r="27" fill="none"/>'
            f'<text class="s" font-size="4.6" fill="{GOLD}"><textPath href="#ring" textLength="146" '
            f'lengthAdjust="spacing">MESELMANI · LENS · WATCH · THINK · EXECUTE ·</textPath></text></g>'
            f'<svg x="16" y="26.6" width="32" height="10.8" viewBox="0 0 1448 487">'
            f'<path d="{GLASSES}" fill="{INK}" fill-rule="evenodd"/></svg></g>')


def hero_parts(profile):
    """Hero artwork without its card frame, so banners can reuse it."""
    name = 'class="d" font-size="76" letter-spacing="1"'
    defs = (f'<clipPath id="nm"><text x="38" y="236" {name}>MESELMANI</text></clipPath>'
            '<path id="ring" d="M 8,32 A 24,24 0 1,1 56,32 A 24,24 0 1,1 8,32"/>'
            f'<radialGradient id="glow"><stop offset="0" stop-color="{GOLD}" stop-opacity=".16"/>'
            f'<stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></radialGradient>')
    b = f'<circle cx="728" cy="160" r="190" fill="url(#glow)" style="{anim("fade", 1.6, .4)}"/>'

    # top rail: company lockup + what he is
    b += f'<g style="{anim("fade", .7, .1)}">{lockup(40, 32, INK)}</g>'
    b += (f'<g style="{anim("fade", .6, .9)}">'
          f'<rect x="590" y="30" width="250" height="30" rx="15" fill="{PANEL}" stroke="{LINE}"/>'
          f'<circle cx="610" cy="45" r="4.5" fill="{GOLD}" class="fb" style="animation:ring 1.8s ease-out 1.4s infinite"/>'
          f'<circle cx="610" cy="45" r="4.5" fill="{GOLD}"/>'
          f'<text x="624" y="49" class="m b" font-size="10.5" fill="{INK}" letter-spacing="1.1">'
          f'FOUNDER · INVESTOR · BUILDER</text></g>')

    # name
    b += f'<text x="38" y="158" {name} fill="{INK}" style="{anim("rise", .8, .15)}">AHMAD</text>'
    b += (f'<g style="{anim("rise", .8, .3)}"><text x="38" y="236" {name} fill="{INK}">MESELMANI</text>'
          f'<g clip-path="url(#nm)"><g style="animation:sweep 5.5s ease-in-out 1.5s infinite both">'
          f'<rect x="-180" y="170" width="120" height="80" fill="{GOLD}" transform="skewX(-20)"/></g></g></g>')
    # spec plate: two titles, stack, base
    rows = [(40, "FOUNDER", "Meselmani Lens"), (192, "ROLE", "Software Engineer"),
            (366, "STACK", "TypeScript / Go / Linux"), (590, "BASE", profile["location"] or "Earth")]
    for i, (x, k, v) in enumerate(rows):
        b += (f'<g style="{anim("rise", .6, .55 + i * .09)}">'
              f'<text x="{x}" y="272" class="m" font-size="10.5" fill="{GOLD}" letter-spacing="1.6">{k}</text>'
              f'<text x="{x}" y="292" class="m" font-size="13" fill="{INK}">{esc(v)}</text></g>')

    # seal
    b += f'<g class="fb" style="{anim("pop", .9, .6)}">{seal(728, 160, 78)}</g>'

    # footer rule + slogan
    b += (f'<rect x="40" y="316" width="800" height="1.5" fill="{GOLD}" class="fb" '
          f'style="transform-origin:left;{anim("draw", .9, .7)}"/>')
    b += (f'<text x="40" y="343" class="s" font-size="13.5" fill="{INK}" style="{anim("fade", .8, 1.1)}">'
          f'Eyes watching. Brain thinking. <tspan fill="{GOLD}">Skills executing.</tspan></text>')
    return b, defs


HERO_LABEL = "Ahmad Meselmani, founder of Meselmani Lens. Eyes watching. Brain thinking. Skills executing."
HERO_FONTS = ("d", "s", "l", "mono", "monob")


def hero(profile):
    w, h = 880, 366
    body, defs = hero_parts(profile)
    return svg(w, h, HERO_LABEL, HERO_FONTS, frame(w, h, BG) + body, defs)


def banner(profile, w, h, scale, x, y):
    """Full-bleed social banner: the hero, kept clear of the avatar in the bottom-left corner."""
    body, defs = hero_parts(profile)
    gw = h * 1.9
    b = f'<rect width="{w}" height="{h}" fill="{BG}"/>'
    b += (f'<svg x="{-gw * .16:.0f}" y="{h * .12:.0f}" width="{gw:.0f}" height="{gw * 487 / 1448:.0f}" '
          f'viewBox="0 0 1448 487" opacity=".055"><path d="{GLASSES}" fill="{INK}" fill-rule="evenodd"/></svg>')
    b += f'<g transform="translate({x} {y}) scale({scale})">{body}</g>'
    return svg(w, h, HERO_LABEL, HERO_FONTS, b, defs)


ICONS = {
    "glasses": lambda c: (f'<svg x="308" y="33" width="60" height="20.2" viewBox="0 0 1448 487">'
                          f'<path d="{GLASSES}" fill="{c}" fill-rule="evenodd"/></svg>'),
    "brain": lambda c: (f'<g transform="translate(322 18) scale(2)" fill="none" stroke="{c}" stroke-width="1.6" '
                        'stroke-linecap="round" stroke-linejoin="round">'
                        '<path d="M9.5 4.5a2.5 2.5 0 0 0-2.5 2.3 2.8 2.8 0 0 0-2.2 4.4 2.8 2.8 0 0 0 1.4 4.6 2.6 2.6 0 0 0 4.3 2.3V6a1.5 1.5 0 0 0-1-1.5z"/>'
                        '<path d="M14.5 4.5a2.5 2.5 0 0 1 2.5 2.3 2.8 2.8 0 0 1 2.2 4.4 2.8 2.8 0 0 1-1.4 4.6 2.6 2.6 0 0 1-4.3 2.3V6a1.5 1.5 0 0 1 1-1.5z"/>'
                        '<path d="M7.5 10.5h2M14.5 13.5h2"/></g>'),
    "arrow": lambda c: (f'<path d="M340 60 L364 36 M346 36 H364 V54" fill="none" stroke="{c}" stroke-width="2.8" '
                        'stroke-linecap="round" stroke-linejoin="round"/>'),
}


def tile(idx, label, number, headline, caption, theme, icon, delay):
    w, h = 400, 300
    bg, fg, sub, num, edge = {
        "gold": (GOLD, DEEP, "#3d3115", DEEP, GOLD),
        "ivory": (INK, DEEP, "#4d5960", DEEP, INK),
        "dark": (PANEL, INK, MUTED, GOLD, LINE),
    }[theme]
    defs = f'<clipPath id="c"><rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="18"/></clipPath>'
    b = f'<g class="fb" style="{anim("swing", .95, delay, "cubic-bezier(.2,.9,.3,1)")}">'
    b += frame(w, h, bg, edge, 18)
    b += f'<g clip-path="url(#c)">'
    b += (f'<circle cx="340" cy="46" r="22" fill="none" stroke="{num}" stroke-width="2" class="fb" '
          f'style="opacity:0;animation:ring 1.4s ease-out {delay + .7:.2f}s 2"/>')
    b += (f'<g style="animation:sweep 6s ease-in-out {delay + 2.2:.2f}s infinite both">'
          f'<rect x="-220" y="-40" width="70" height="{h + 80}" fill="#ffffff" opacity=".14" transform="skewX(-20)"/></g>')
    b += '</g>'
    b += (f'<text x="32" y="52" class="m b" font-size="15" fill="{fg}" letter-spacing="2.5">'
          f'<tspan fill="{sub}">0{idx} /</tspan> {label}</text>')
    b += (f'<g class="fb" style="animation:nudge 2.4s ease-in-out {delay + 1.2:.2f}s infinite">'
          f'{ICONS[icon](fg)}</g>')
    b += count_up(number, 29, 178, f'class="d" font-size="98" letter-spacing="-2" fill="{num}"', delay + .35)
    b += f'<text x="32" y="228" class="d" font-size="23" fill="{fg}">{esc(headline)}</text>'
    b += f'<text x="32" y="258" class="m" font-size="14.5" fill="{sub}">{esc(caption)}</text>'
    b += '</g>'
    return svg(w, h, f"{label}: {headline} {number:,} {caption}", ("d", "mono", "monob"), b, defs)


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
        fill = GOLD if hot else ("#34505f" if c else LINE)
        d = .3 + i * .055
        b += (f'<rect x="{x:.1f}" y="{base - bh:.1f}" width="{bw}" height="{bh:.1f}" rx="3" fill="{fill}" '
              f'class="fbb" style="{anim("grow", .7, d)}"/>')
        b += (f'<text x="{x + bw / 2:.1f}" y="{base + 20}" class="m" font-size="10.5" text-anchor="middle" '
              f'fill="{INK if hot else DIM}" style="{anim("fade", .5, d)}">{MONTHS[int(ym[5:]) - 1]}</text>')
        if hot:
            b += (f'<text x="{x + bw / 2:.1f}" y="{base - bh - 9:.1f}" class="m b fb" font-size="13" '
                  f'text-anchor="middle" fill="{GOLD}" style="{anim("pop", .5, d + .7)}">{c:,}</text>')
    bd = dt.date.fromisoformat(st["busiest"]["date"])
    cells = [(st["total"], "CONTRIBUTIONS"), (st["active"], "ACTIVE DAYS"),
             (st["longest"], "DAY BEST STREAK"),
             (st["busiest"]["count"], f"BUSIEST / {MONTHS[bd.month - 1]} {bd.day:02d}")]
    b += f'<rect x="582" y="36" width="1" height="{h - 72}" fill="{LINE}"/>'
    for i, (n, lab) in enumerate(cells):
        x, y = 612 + (i % 2) * 136, 118 + (i // 2) * 104
        d = .6 + i * .12
        b += count_up(n, x, y, f'class="d" font-size="40" letter-spacing="-1" fill="{GOLD if i == 0 else INK}"', d)
        b += (f'<text x="{x}" y="{y + 22}" class="m" font-size="10" fill="{MUTED}" letter-spacing="1" '
              f'style="{anim("fade", .6, d)}">{lab}</text>')
    return svg(w, h, f"{st['total']:,} contributions in the last year across {st['active']} active days.",
               ("d", "mono", "monob"), b)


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
    b += (f'<rect x="28" y="31" width="10" height="10" rx="2" fill="{GOLD}"/>'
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
    b += (f'<path d="{star}" transform="translate({x + 6:.1f} 140)" fill="{GOLD}"/>'
          f'<text x="{x + 18:.1f}" y="144.5" class="m b" font-size="12" fill="{INK}">{repo["stars"]}</text>')
    x += 18 + len(str(repo["stars"])) * 7.2 + 22
    if repo["forks"]:
        b += (f'<text x="{x:.1f}" y="144.5" class="m" font-size="12" fill="{MUTED}">'
              f'{repo["forks"]} fork{"s" if repo["forks"] != 1 else ""}</text>')
    b += '</g>'
    return svg(w, h, f"{name}: {ascii_only(repo['description'])}", ("mono", "monob"), b)


def social(label, handle, glyph, delay):
    """Link pill for the footer row: gold ring, where it goes, and the handle."""
    w, h = 292, 92
    b = f'<g style="{anim("rise", .7, delay)}">' + frame(w, h, PANEL, LINE, 46)
    b += (f'<circle cx="46" cy="46" r="27" fill="{DEEP}" stroke="{GOLD}" stroke-width="1.6"/>'
          f'<circle cx="46" cy="46" r="27" fill="none" stroke="{GOLD}" stroke-width="1.5" class="fb" '
          f'style="opacity:0;animation:ring 2.6s ease-out {delay + 1:.2f}s infinite"/>')
    if glyph == "glasses":
        b += (f'<svg x="27" y="39.6" width="38" height="12.8" viewBox="0 0 1448 487">'
              f'<path d="{GLASSES}" fill="{INK}" fill-rule="evenodd"/></svg>')
    else:
        b += (f'<text x="46" y="{55.5 if len(glyph) == 1 else 54}" class="d" font-size="{26 if len(glyph) == 1 else 22}" text-anchor="middle" '
              f'fill="{INK}">{esc(glyph)}</text>')
    b += (f'<text x="90" y="40" class="m b" font-size="12.5" fill="{GOLD}" letter-spacing="2.2">{esc(label)}</text>'
          f'<text x="90" y="63" class="m" font-size="16.5" fill="{INK}">{esc(handle)}</text>')
    b += '</g>'
    return svg(w, h, f"{label}: {handle}", ("d", "mono", "monob"), b)


SOCIALS = [("link-x", "X", "@ahmadmeselmanii", "X"),
           ("link-linkedin", "LINKEDIN", "in/ahmadmeselmani", "in"),
           ("link-threads", "THREADS", "@ahmad.meselmanii", "@"),
           ("link-lens", "COMPANY", "Meselmani Lens", "glasses")]


# ---------------------------------------------------------------- main

def stamp_readme(out):
    """Version every card link by its layout, so GitHub's image cache never serves a stale design."""
    readme = ROOT / "README.md"
    text = readme.read_text()
    for name, content in out.items():
        shape = re.sub(r"<style>.*?</style>", "", content, flags=re.S)  # fonts aside
        shape = re.sub(r">[^<]*<", "><", shape)                         # numbers and words aside
        shape = re.sub(r"<(rect|circle)[^>]*/>", "", shape)             # data marks aside
        v = hashlib.sha1(shape.encode()).hexdigest()[:8]
        text = re.sub(rf'(\./cards/{re.escape(name)}\.svg)(\?v=\w+)?"', rf'\1?v={v}"', text)
    if text != readme.read_text():
        readme.write_text(text)


def main():
    days, profile = load_data()
    st = stats(days)
    CARDS.mkdir(exist_ok=True)
    out = {
        "hero": hero(profile),
        "watch": tile(1, "WATCH", profile["starred"], "Eyes watching.",
                      "repos starred. See the opportunity.", "gold", "glasses", .15),
        "think": tile(2, "THINK", profile["forked"], "Brain thinking.",
                      "codebases forked and studied.", "ivory", "brain", .3),
        "execute": tile(3, "EXECUTE", st["total"], "Skills executing.",
                        "contributions in the last year.", "dark", "arrow", .45),
        "activity": activity(st),
        "graph": graph(days, st),
    }
    for i, (file, label, handle, glyph) in enumerate(SOCIALS):
        out[file] = social(label, handle, glyph, .1 + i * .12)
    for i, name in enumerate(FEATURED):
        if name in profile["repos"]:
            out[f"repo-{name}"] = repo_card(name, profile["repos"][name], .1 + i * .12)
    if os.environ.get("BANNERS") == "1":  # social banners, rendered on demand (see README)
        (ROOT / "banners").mkdir(exist_ok=True)
        (ROOT / "banners" / "x-1500x500.svg").write_text(banner(profile, 1500, 500, 1.2, 400, 30))
        (ROOT / "banners" / "linkedin-1584x396.svg").write_text(banner(profile, 1584, 396, 1.0, 640, 15))
    for name, content in out.items():
        (CARDS / f"{name}.svg").write_text(content)
    if not STATIC:
        stamp_readme(out)
    print(f"rendered {len(out)} cards -> {CARDS}  (total={st['total']}, stars={profile['stars']})")


if __name__ == "__main__":
    main()
