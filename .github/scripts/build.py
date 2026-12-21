#!/usr/bin/env python3
"""Builds the animated terminal SVGs for the profile README.

Run by .github/workflows/update.yml once a day. Standard library only.
Usage: python3 build.py OUTPUT_DIR
"""
import json
import os
import random
import sys
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape

USER = "aanshmishra"
ORGS = ["medtrackerapp"]
OUT = sys.argv[1] if len(sys.argv) > 1 else "dist"
IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime.now(IST)

W = 900
BG, PANEL, BAR = "#0d1117", "#0a0f0a", "#161b22"
GREEN, BRIGHT, DIM, MUTED = "#00ff41", "#b6ffc8", "#0f7a2e", "#5a7d62"
RED, AMBER, CYAN = "#ff3b5c", "#ffb000", "#00e5ff"
FONT = "Consolas, 'SF Mono', Menlo, 'DejaVu Sans Mono', 'Courier New', monospace"
FS, CW, LH = 14, 8.6, 21  # font size, assumed char width, line height

# ANSI Shadow "AANSH", drawn as shapes so it lines up in any font
BANNER = [
    " █████╗  █████╗ ███╗   ██╗███████╗██╗  ██╗",
    "██╔══██╗██╔══██╗████╗  ██║██╔════╝██║  ██║",
    "███████║███████║██╔██╗ ██║███████╗███████║",
    "██╔══██║██╔══██║██║╚██╗██║╚════██║██╔══██║",
    "██║  ██║██║  ██║██║ ╚████║███████║██║  ██║",
    "╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═══╝╚══════╝╚═╝  ╚═╝",
]

SKULL = [
    "       ______       ",
    "    .-'      '-.    ",
    "   /            \\   ",
    "  |   ,--.  ,--.  | ",
    "  |  ( () )( () ) | ",
    "  |   '--'  '--'  | ",
    "   \\     /\\     /  ",
    "    '.   ----   .'  ",
    "      |IIIIIIII|    ",
    "      '--------'    ",
    "                    ",
    "   [ root access ]  ",
]


# ---------------------------------------------------------------- data

def api(path, query=None):
    url = "https://api.github.com" + path
    headers = {"Accept": "application/vnd.github+json", "User-Agent": USER}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if query is not None:
        url = "https://api.github.com/graphql"
        data = json.dumps({"query": query}).encode()
    try:
        req = urllib.request.Request(url, data=data, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except Exception as e:  # keep building with whatever we have
        print("warning:", path, e, file=sys.stderr)
        return None


def collect():
    if os.environ.get("SAMPLE_DATA"):
        return json.load(open(os.environ["SAMPLE_DATA"]))
    d = {}
    user = api(f"/users/{USER}") or {}
    created = user.get("created_at")
    if created:
        start = datetime.fromisoformat(created.replace("Z", "+00:00"))
        d["days"] = (NOW - start).days

    repos = api(f"/users/{USER}/repos?type=owner&sort=pushed&per_page=100") or []
    for org in ORGS:
        repos += api(f"/orgs/{org}/repos?type=public&sort=pushed&per_page=100") or []
    repos = [r for r in repos
             if not r.get("fork") and not r.get("private") and r["name"] != USER]
    repos.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)
    d["repos"] = len(repos)
    d["stars"] = sum(r.get("stargazers_count", 0) for r in repos)
    d["recent"] = [[r["full_name"], (r.get("pushed_at") or "")[:10]] for r in repos[:5]]

    langs = Counter()
    for r in repos[:30]:
        for name, size in (api(f"/repos/{r['full_name']}/languages") or {}).items():
            langs[name] += size
    if not langs:
        langs = Counter(r["language"] for r in repos if r.get("language"))
    total = sum(langs.values()) or 1
    d["langs"] = [[n, round(100 * v / total, 1)] for n, v in langs.most_common(5)]

    q = """{ user(login: "%s") { contributionsCollection { contributionCalendar {
            totalContributions weeks { contributionDays { date contributionCount } } } } } }""" % USER
    cal = api("graphql", q)
    try:
        c = cal["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        days = [x["contributionCount"] for w in c["weeks"] for x in w["contributionDays"]]
        d["contribs"] = c["totalContributions"]
        d["daily"] = days[-56:]
        streak = 0
        for i, n in enumerate(reversed(days)):
            if n:
                streak += 1
            elif i:  # today can still be empty without breaking the streak
                break
        d["streak"] = streak
    except Exception:
        pass
    return d


# ------------------------------------------------------------- helpers

def text(x, y, s, fill=GREEN, cls="", style="", weight=None, size=None):
    w = f' font-weight="{weight}"' if weight else ""
    fs = f' font-size="{size}"' if size else ""
    c = f' class="{cls}"' if cls else ""
    st = f' style="{style}"' if style else ""
    return (f'<text x="{x}" y="{y}" fill="{fill}"{w}{fs}{c}{st} '
            f'xml:space="preserve">{escape(s)}</text>')


def typed(x, y, s, delay, fill=GREEN, speed=0.045, bg=BG):
    """Text that types itself in, revealed by a cover that shrinks to the right."""
    n = max(len(s), 1)
    dur = n * speed
    width = n * CW + 12
    return (text(x, y, s, fill) +
            f'<rect x="{x - 1}" y="{y - FS}" width="{width:.0f}" height="{LH}" fill="{bg}" '
            f'class="cover" style="animation-duration:{dur:.2f}s;'
            f'animation-delay:{delay:.2f}s;animation-timing-function:steps({n})"/>'), delay + dur


def shown(inner, delay):
    # One animation that runs from load and flips at the end: Chrome skips
    # very short delayed animations inside <img>, so lines never appeared.
    return f'<g class="pop" style="animation-duration:{delay + 0.05:.2f}s">{inner}</g>'


def cursor(x, y, delay=0.0):
    return (f'<g class="pop" style="animation-duration:{delay + 0.05:.2f}s">'
            f'<rect x="{x}" y="{y - FS + 2}" width="{CW:.1f}" height="{FS + 2}" '
            f'fill="{GREEN}" class="blink"/></g>')


def window(h, title, body, extra_css=""):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}">
<style>
text {{ font-family: {FONT}; font-size: {FS}px; }}
.cover {{ transform-box: fill-box; transform-origin: 100% 50%;
  animation-name: wipe; animation-fill-mode: both; }}
@keyframes wipe {{ from {{ transform: scaleX(1); }} to {{ transform: scaleX(0); }} }}
.pop {{ animation-name: pop; animation-timing-function: linear; animation-fill-mode: both; }}
@keyframes pop {{ 0%, 99.5% {{ opacity: 0; }} 100% {{ opacity: 1; }} }}
.blink {{ animation: blink 1s steps(1) infinite; }}
@keyframes blink {{ 50% {{ opacity: 0; }} }}
.grow {{ transform-box: fill-box; transform-origin: 0 50%;
  animation: grow 1.2s cubic-bezier(.2,.8,.2,1) both; }}
.rise {{ transform-box: fill-box; transform-origin: 50% 100%;
  animation: rise .9s cubic-bezier(.2,.8,.2,1) both; }}
@keyframes grow {{ from {{ transform: scaleX(0); }} to {{ transform: scaleX(1); }} }}
@keyframes rise {{ from {{ transform: scaleY(0); }} to {{ transform: scaleY(1); }} }}
.scan {{ animation: scan 6s linear infinite; }}
@keyframes scan {{ from {{ transform: translateY(-60px); }} to {{ transform: translateY({h + 60}px); }} }}
{extra_css}
</style>
<defs>
  <pattern id="lines" width="4" height="3" patternUnits="userSpaceOnUse">
    <rect width="4" height="1" fill="#000" opacity=".35"/>
  </pattern>
  <linearGradient id="beam" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{GREEN}" stop-opacity="0"/>
    <stop offset=".5" stop-color="{GREEN}" stop-opacity=".07"/>
    <stop offset="1" stop-color="{GREEN}" stop-opacity="0"/>
  </linearGradient>
</defs>
<rect x=".5" y=".5" width="{W - 1}" height="{h - 1}" rx="10" fill="{BG}" stroke="#1f6f35"/>
<path d="M10.5 .5h{W - 21}a10 10 0 0 1 10 10v22h-{W - 1}v-22a10 10 0 0 1 10-10z" fill="{BAR}"/>
<circle cx="22" cy="17" r="6" fill="#ff5f56"/><circle cx="42" cy="17" r="6" fill="#ffbd2e"/>
<circle cx="62" cy="17" r="6" fill="#27c93f"/>
{text(W / 2, 22, title, MUTED, style="text-anchor:middle", size=12)}
{body}
<rect x="1" y="33" width="{W - 2}" height="{h - 34}" fill="url(#lines)" pointer-events="none"/>
<rect class="scan" x="1" y="0" width="{W - 2}" height="60" fill="url(#beam)"/>
</svg>'''


def ok_line(x, y, msg, delay):
    return shown(text(x, y, "[") + text(x + CW, y, "  OK  ", BRIGHT, weight="bold") +
                 text(x + 7 * CW, y, "] " + msg), delay)


# --------------------------------------------------------------- header

def header():
    h = 250
    rnd = random.Random(7)
    glyphs = "0123456789ABCDEF<>/{}[]$#*+=:;"
    cols = []
    for cx in range(6, W, 15):
        n = rnd.randint(9, 20)
        dur = rnd.uniform(3.5, 8.5)
        spans = []
        for i in range(n):
            last = i == n - 1
            op = 1 if last else round(0.15 + 0.7 * i / n, 2)
            fill = "#d7ffe0" if last else GREEN
            spans.append(f'<tspan x="{cx}" dy="15" fill="{fill}" fill-opacity="{op}">'
                         f'{escape(rnd.choice(glyphs))}</tspan>')
        cols.append(f'<text class="rain" font-size="13" y="{-15 * n}" style="animation-duration:'
                    f'{dur:.2f}s;animation-delay:-{rnd.uniform(0, dur):.2f}s">{"".join(spans)}</text>')

    cell_w, cell_h = 12, 14
    bw = len(BANNER[0]) * cell_w
    bx, by = (W - bw) / 2, 52

    def banner(fill, shadow):
        out = []
        for r, row in enumerate(BANNER):
            for c, ch in enumerate(row):
                x, y = bx + c * cell_w, by + r * cell_h
                if ch == "█":
                    out.append(f'<rect x="{x}" y="{y}" width="{cell_w + .4}" height="{cell_h + .4}"/>')
                elif ch != " ":
                    mx, my = x + cell_w / 2, y + cell_h / 2
                    seg = {"═": f"M{x} {my}H{x + cell_w}", "║": f"M{mx} {y}V{y + cell_h}",
                           "╗": f"M{x} {my}H{mx}V{y + cell_h}", "╔": f"M{x + cell_w} {my}H{mx}V{y + cell_h}",
                           "╝": f"M{x} {my}H{mx}V{y}", "╚": f"M{x + cell_w} {my}H{mx}V{y}"}[ch]
                    out.append(f'<path d="{seg}" fill="none" stroke="{shadow}" stroke-width="2.5"/>')
        return f'<g fill="{fill}">{"".join(out)}</g>'

    tag = "> student // builder // breaking things to learn"
    tx = (W - len(tag) * CW) / 2
    sub, end = typed(tx, 182, tag, 1.2, GREEN, 0.04, bg="#050805")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}">
<style>
text {{ font-family: {FONT}; font-size: {FS}px; }}
.rain {{ animation-name: fall; animation-timing-function: linear; animation-iteration-count: infinite; }}
@keyframes fall {{ from {{ transform: translateY(0); }} to {{ transform: translateY({h + 330}px); }} }}
.g1 {{ animation: g1 3.2s steps(1) infinite; }} .g2 {{ animation: g2 3.2s steps(1) infinite; }}
@keyframes g1 {{ 0%,88%,100% {{ transform: translate(0,0); opacity:0; }} 90% {{ transform: translate(-6px,2px); opacity:.8; }}
  93% {{ transform: translate(4px,-1px); opacity:.8; }} 96% {{ transform: translate(-2px,0); opacity:.8; }} }}
@keyframes g2 {{ 0%,88%,100% {{ transform: translate(0,0); opacity:0; }} 90% {{ transform: translate(6px,-2px); opacity:.8; }}
  93% {{ transform: translate(-4px,1px); opacity:.8; }} 96% {{ transform: translate(2px,0); opacity:.8; }} }}
.main {{ animation: jit 3.2s steps(1) infinite; }}
@keyframes jit {{ 0%,88%,100% {{ transform: translate(0,0); }} 91% {{ transform: translate(3px,0); }} 94% {{ transform: translate(-2px,0); }} }}
.cover {{ transform-box: fill-box; transform-origin: 100% 50%; animation-name: wipe; animation-fill-mode: both; }}
@keyframes wipe {{ from {{ transform: scaleX(1); }} to {{ transform: scaleX(0); }} }}
.pop {{ animation-name: pop; animation-timing-function: linear; animation-fill-mode: both; }}
@keyframes pop {{ 0%, 99.5% {{ opacity: 0; }} 100% {{ opacity: 1; }} }}
.blink {{ animation: blink 1s steps(1) infinite; }}
@keyframes blink {{ 50% {{ opacity: 0; }} }}
.scan {{ animation: scan 5s linear infinite; }}
@keyframes scan {{ from {{ transform: translateY(-60px); }} to {{ transform: translateY({h + 60}px); }} }}
</style>
<defs>
  <pattern id="lines" width="4" height="3" patternUnits="userSpaceOnUse"><rect width="4" height="1" fill="#000" opacity=".4"/></pattern>
  <linearGradient id="beam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{GREEN}" stop-opacity="0"/>
    <stop offset=".5" stop-color="{GREEN}" stop-opacity=".08"/><stop offset="1" stop-color="{GREEN}" stop-opacity="0"/></linearGradient>
  <clipPath id="frame"><rect width="{W}" height="{h}" rx="10"/></clipPath>
</defs>
<g clip-path="url(#frame)">
<rect width="{W}" height="{h}" fill="#000"/>
<g opacity=".55">{"".join(cols)}</g>
<rect x="{bx - 34}" y="30" width="{bw + 68}" height="180" rx="6" fill="#050805" fill-opacity=".93" stroke="{DIM}"/>
<g class="g1">{banner(RED, RED)}</g><g class="g2">{banner(CYAN, CYAN)}</g>
<g class="main">{banner(GREEN, DIM)}</g>
{sub}{cursor(tx + len(tag) * CW + 4, 182, end)}
{text(20, 236, "root@mainframe", MUTED, size=12)}
<g class="blink">{text(W - 20, 236, "● SECURE CONNECTION", RED, style="text-anchor:end", size=12)}</g>
<rect width="{W}" height="{h}" fill="url(#lines)"/>
<rect class="scan" width="{W}" height="60" fill="url(#beam)"/>
</g>
<rect x=".5" y=".5" width="{W - 1}" height="{h - 1}" rx="10" fill="none" stroke="#1f6f35"/>
</svg>'''


# ----------------------------------------------------------------- boot

def boot(d):
    x, y = 22, 62
    parts = []
    t = 0.4

    def prompt(user, host, cmd):
        nonlocal t, y
        p = f"{user}@{host}:~$ "
        parts.append(shown(text(x, y, p, CYAN if user == "guest" else GREEN, weight="bold"), t))
        line, t = typed(x + len(p) * CW, y, cmd, t + 0.3, BRIGHT)
        parts.append(line)
        y += LH

    prompt("guest", "github", "ssh aansh@mainframe")
    t += 0.3
    parts.append(shown(text(x, y, "Connecting to mainframe ...", MUTED), t)); y += LH; t += 0.5
    parts.append(ok_line(x, y, "Handshake complete", t)); y += LH; t += 0.35
    msg = "Decrypting profile "
    parts.append(ok_line(x, y, msg, t))
    bar_x = x + (9 + len(msg)) * CW
    parts.append(shown(f'<rect x="{bar_x}" y="{y - 11}" width="200" height="12" fill="none" stroke="{DIM}"/>'
                       f'<rect class="grow" x="{bar_x + 2}" y="{y - 9}" width="196" height="8" fill="{GREEN}" '
                       f'style="animation-delay:{t:.2f}s;animation-duration:1.1s"/>', t))
    parts.append(shown(text(bar_x + 210, y, "100%", BRIGHT), t + 1.1))
    y += LH; t += 1.3
    parts.append(ok_line(x, y, "Access granted. Welcome back.", t)); y += LH; t += 0.3
    stamp = NOW.strftime("%a %b %d %H:%M IST %Y")
    parts.append(shown(text(x, y, f"Last login: {stamp} from 127.0.0.1", MUTED), t)); y += LH * 1.6; t += 0.5

    prompt("aansh", "mainframe", "neofetch")
    t += 0.3
    top = y
    for i, row in enumerate(SKULL):
        fill = RED if "root" in row else GREEN
        parts.append(shown(text(x + 6, top + i * LH, row, fill), t + i * 0.06))

    def fmt(v, suffix=""):
        return f"{v}{suffix}" if v not in (None, "") else "--"

    langs = ", ".join(n for n, _ in d.get("langs", [])[:3]) or "--"
    info = [
        ("aansh@mainframe", None),
        ("-" * 15, None),
        ("OS", "StudentOS x86_64 (always learning)"),
        ("Host", f"github.com/{USER}"),
        ("Uptime", fmt(d.get("days"), " days on GitHub")),
        ("Shell", "curiosity 5.2"),
        ("Repos", f"{fmt(d.get('repos'))} public  *  {fmt(d.get('stars'))} stars"),
        ("Langs", langs),
        ("Commits", fmt(d.get("contribs"), " contributions this year")),
        ("Streak", fmt(d.get("streak"), " days")),
    ]
    ix = x + 24 * CW
    for i, (k, v) in enumerate(info):
        yy = top + i * LH
        if v is None:
            row = text(ix, yy, k, BRIGHT if i == 0 else DIM, weight="bold" if i == 0 else None)
        else:
            row = text(ix, yy, k, GREEN, weight="bold") + text(ix + 9 * CW, yy, v, "#c9d1d9")
        parts.append(shown(row, t + 0.15 + i * 0.09))
    yy = top + len(info) * LH - 6
    palette = [BG, RED, GREEN, AMBER, "#3d7dff", "#c678dd", CYAN, "#e6edf3"]
    blocks = "".join(f'<rect x="{ix + i * 26}" y="{yy}" width="26" height="14" fill="{c}"/>'
                     for i, c in enumerate(palette))
    parts.append(shown(blocks, t + 0.15 + len(info) * 0.09))
    t += 0.3 + len(info) * 0.09
    y = top + max(len(SKULL), len(info) + 1) * LH + 8

    p = "aansh@mainframe:~$ "
    parts.append(shown(text(x, y, p, GREEN, weight="bold"), t))
    parts.append(cursor(x + len(p) * CW + 2, y, t))
    h = int(y + 26)
    return window(h, "aansh@mainframe: ~ (ssh)", "\n".join(parts))


# ----------------------------------------------------------------- live

def ago(date):
    try:
        days = (NOW.date() - datetime.fromisoformat(date).date()).days
    except ValueError:
        return "--"
    return "today" if days <= 0 else "1d ago" if days == 1 else f"{days}d ago"


def panel(x, y, w, h, title):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{PANEL}" stroke="{DIM}"/>'
            f'<rect x="{x + 12}" y="{y - 9}" width="{(len(title) + 2) * CW:.0f}" height="18" fill="{BG}"/>'
            + text(x + 12 + CW, y + 5, title, BRIGHT, weight="bold"))


def live(d):
    parts = []
    stamp = NOW.strftime("%d %b %Y %H:%M IST")
    head, t = typed(22, 62, "aansh@mainframe:~$ ./monitor --daily", 0.3, GREEN)
    parts.append(head)
    parts.append(f'<g class="blink"><circle cx="{W - 120}" cy="57" r="5" fill="{RED}"/></g>'
                 + text(W - 108, 62, "LIVE", RED, weight="bold"))
    parts.append(shown(text(22, 84, f"last sync: {stamp}  |  refreshes every 24h", MUTED), t))
    t += 0.2

    py = 112
    lw, rw = 410, W - 22 - 22 - 410 - 16
    ph = 168
    parts.append(shown(panel(22, py, lw, ph, "languages"), t))
    parts.append(shown(panel(22 + lw + 16, py, rw, ph, "recent activity"), t))
    langs = d.get("langs") or []
    for i, (name, pct) in enumerate(langs):
        yy = py + 34 + i * 26
        delay = t + 0.2 + i * 0.15
        width = max(2, 190 * pct / 100)
        parts.append(shown(text(38, yy, name[:12], "#c9d1d9"), delay))
        parts.append(shown(f'<rect x="{38 + 13 * CW}" y="{yy - 11}" width="190" height="12" fill="#0f2416"/>', delay))
        parts.append(f'<rect class="grow" x="{38 + 13 * CW}" y="{yy - 11}" width="{width:.1f}" height="12" '
                     f'fill="{GREEN}" style="animation-delay:{delay:.2f}s"/>')
        parts.append(shown(text(38 + 13 * CW + 200, yy, f"{pct:>5.1f}%", BRIGHT), delay + 0.8))
    if not langs:
        parts.append(shown(text(38, py + 34, "no data yet", MUTED), t))

    rx = 22 + lw + 16 + 16
    recent = d.get("recent") or []
    for i, (name, date) in enumerate(recent):
        yy = py + 34 + i * 26
        label = name if len(name) <= 36 else name[:33] + "..."
        line, _ = typed(rx, yy, f"> {label}", t + 0.4 + i * 0.35, "#c9d1d9", 0.025, bg=PANEL)
        parts.append(shown(line, t))
        parts.append(shown(text(22 + lw + 16 + rw - 14, yy, ago(date), MUTED, style="text-anchor:end"),
                           t + 0.4 + i * 0.35))
    if not recent:
        parts.append(shown(text(rx, py + 34, "no data yet", MUTED), t))

    y = py + ph + 26
    daily = d.get("daily") or []
    if daily:
        gh = 86
        parts.append(shown(panel(22, y, W - 44, gh + 30, "contributions // last 8 weeks"), t + 0.6))
        peak = max(daily) or 1
        bw = (W - 44 - 32) / len(daily)
        for i, n in enumerate(daily):
            bh = 3 if n == 0 else 6 + (gh - 12) * n / peak
            fill = "#14361f" if n == 0 else GREEN if n >= peak * 0.6 else "#1fae4b"
            parts.append(f'<rect class="rise" x="{38 + i * bw:.1f}" y="{y + 18 + gh - bh:.1f}" '
                         f'width="{bw - 3:.1f}" height="{bh:.1f}" fill="{fill}" '
                         f'style="animation-delay:{t + 0.8 + i * 0.02:.2f}s"/>')
        y += gh + 30 + 18
    h = int(y + 10)
    return window(h, "monitor (updated daily)", "\n".join(parts))


def main():
    os.makedirs(OUT, exist_ok=True)
    d = collect()
    for name, svg in [("header.svg", header()), ("boot.svg", boot(d)), ("live.svg", live(d))]:
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write(svg)
        print("wrote", name)


if __name__ == "__main__":
    main()
