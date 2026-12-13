#!/usr/bin/env python3
"""
Builds every SVG used by the profile README into ./assets

  hero.svg            animated "whoami" terminal card
  stats.svg           live GitHub numbers (contributions, merged PRs, repos, languages)
  stack.svg           tech stack drawn as an `npm ls` dependency tree
  achievements.svg    `cat achievements.log`
  project-*.svg       one terminal-window card per project
  h-*.svg             animated "prompt" headers for each README section
  footer.svg          looping typing animation

Only the Python standard library is used. Network access is optional:
if GitHub can't be reached the stats card falls back to cached values.

Env vars:  GH_USERNAME (default Lishhhh07)   GH_TOKEN / GITHUB_TOKEN   OFFLINE=1
"""
from __future__ import annotations

import json
import os
import re
import sys
import textwrap
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape as esc

USER = os.environ.get("GH_USERNAME") or "Lishhhh07"
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
OFFLINE = os.environ.get("OFFLINE") == "1"
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

# ───────────────────────────── palette / fonts ─────────────────────────────
C = dict(
    bg="#060c17", bar="#0a1527", panel="#050a13", border="#15405c",
    cyan="#22d3ee", blue="#38bdf8", deep="#2563eb", indigo="#818cf8",
    teal="#2dd4bf", sky="#7dd3fc",
    text="#d7e3f0", white="#f1f8ff", mute="#6b829a", dim="#243a52",
    green="#34d399", amber="#fbbf24",
)
MONO = "'JetBrains Mono','Fira Code','SF Mono',Menlo,Consolas,'Courier New',monospace"
DISPLAY = "'Orbitron','Rajdhani','Segoe UI','Trebuchet MS',Verdana,sans-serif"

CSS = f"""
text{{font-family:{MONO}}}
.d{{font-family:{DISPLAY}}}
.a{{animation:show .4s ease-out both}}
.cur{{animation:blink 1.1s steps(1) infinite}}
.pulse{{animation:pulse 2s ease-in-out infinite}}
.grow{{animation:grow 1.1s cubic-bezier(.2,.7,.2,1) both}}
@keyframes show{{from{{opacity:0}}to{{opacity:1}}}}
@keyframes blink{{0%,49%{{opacity:1}}50%,100%{{opacity:0}}}}
@keyframes pulse{{0%,100%{{opacity:1}}50%{{opacity:.25}}}}
@keyframes grow{{from{{width:0}}}}
"""

DEFS = f"""
<filter id="neon" x="-30%" y="-40%" width="160%" height="180%">
  <feGaussianBlur in="SourceAlpha" stdDeviation="7" result="b"/>
  <feFlood flood-color="{C['cyan']}" flood-opacity=".7"/>
  <feComposite in2="b" operator="in" result="c"/>
  <feMerge><feMergeNode in="c"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter>
<filter id="glow" x="-30%" y="-40%" width="160%" height="180%">
  <feGaussianBlur in="SourceGraphic" stdDeviation="2.6" result="b"/>
  <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter>
<pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse">
  <rect width="4" height="1" fill="{C['cyan']}" opacity=".045"/>
</pattern>
<radialGradient id="rg" cx=".5" cy=".5" r=".5">
  <stop offset="0" stop-color="{C['cyan']}" stop-opacity=".20"/>
  <stop offset="1" stop-color="{C['cyan']}" stop-opacity="0"/>
</radialGradient>
<linearGradient id="line" x1="0" x2="1" y1="0" y2="0">
  <stop offset="0" stop-color="{C['cyan']}" stop-opacity=".9"/>
  <stop offset=".55" stop-color="{C['cyan']}" stop-opacity=".25"/>
  <stop offset="1" stop-color="{C['cyan']}" stop-opacity="0"/>
</linearGradient>
<linearGradient id="btn" x1="0" x2="1" y1="0" y2="0">
  <stop offset="0" stop-color="{C['deep']}"/>
  <stop offset="1" stop-color="{C['cyan']}"/>
</linearGradient>
<linearGradient id="barfill" x1="0" x2="1" y1="0" y2="0">
  <stop offset="0" stop-color="{C['deep']}"/>
  <stop offset="1" stop-color="{C['cyan']}"/>
</linearGradient>
"""


# ───────────────────────────── svg helpers ─────────────────────────────
def T(x, y, s, fill=None, size=13, anchor="start", weight=None, cls="",
      delay=None, ls=None, filt=None, extra=""):
    """A <text> element. Fill/size are attributes (CSS would override them)."""
    a = f'x="{x}" y="{y}" font-size="{size}" fill="{fill or C["text"]}"'
    if anchor != "start":
        a += f' text-anchor="{anchor}"'
    if weight:
        a += f' font-weight="{weight}"'
    if ls:
        a += f' letter-spacing="{ls}"'
    if filt:
        a += f' filter="url(#{filt})"'
    classes = cls
    style = ""
    if delay is not None:
        classes = (classes + " a").strip()
        style = f' style="animation-delay:{delay:.2f}s"'
    if classes:
        a += f' class="{classes}"'
    return f"<text {a}{style} {extra}>{esc(s)}</text>"


def G(delay, inner):
    """Group that fades in after `delay` seconds."""
    return f'<g class="a" style="animation-delay:{delay:.2f}s">{inner}</g>'


def svg(w, h, inner, css_extra="", defs_extra=""):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" fill="none">\n<defs>{DEFS}{defs_extra}</defs>\n'
        f"<style>{CSS}{css_extra}</style>\n{inner}\n</svg>\n"
    )


def frame(w, h, title, content, badge=None, css_extra="", defs_extra=""):
    """Terminal window chrome: title bar, three dots, scanlines, border."""
    dots = "".join(
        f'<circle cx="{24 + i * 20}" cy="19" r="5.5" fill="{col}"/>'
        for i, col in enumerate((C["cyan"], C["blue"], C["dim"]))
    )
    bar_title = T(w / 2, 23, title, C["mute"], 12, "middle")
    badge_svg = ""
    if badge:
        bx = w - 24
        dot_x = bx - len(badge) * 7.5 - 10
        badge_svg = (
            f'<circle class="pulse" cx="{dot_x:.1f}" cy="19" r="3.5" fill="{C["cyan"]}"/>'
            + T(bx, 23, badge, C["cyan"], 10, "end", ls=1.5)
        )
    inner = f"""
<rect width="{w}" height="{h}" rx="14" fill="{C['bg']}"/>
<clipPath id="win"><rect width="{w}" height="{h}" rx="14"/></clipPath>
<g clip-path="url(#win)">
  <rect width="{w}" height="38" fill="{C['bar']}"/>
  <rect y="38" width="{w}" height="1" fill="{C['border']}"/>
  {dots}{bar_title}{badge_svg}
  {content}
  <rect width="{w}" height="{h}" fill="url(#scan)"/>
</g>
<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="14" stroke="{C['border']}"/>
"""
    return svg(w, h, inner, css_extra, defs_extra)


def chip(x, y, label, stroke, size=12, h=26, tcolor=None, delay=None, filled=False):
    w = len(label) * size * 0.6 + 22
    fill = "url(#btn)" if filled else stroke
    fop = "1" if filled else ".07"
    sop = "0" if filled else ".45"
    body = (
        f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" rx="{h / 2}" '
        f'fill="{fill}" fill-fill-opacity="{fop}" stroke="{stroke}" stroke-opacity="{sop}"/>'
    ).replace("fill-fill-opacity", "fill-opacity")
    body += T(x + 11, y + h / 2 + size * 0.35, label,
              tcolor or (C["white"] if filled else C["text"]), size)
    if delay is not None:
        body = G(delay, body)
    return body, w


def write(name, content):
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / name).write_text(content, encoding="utf-8")
    print(f"  wrote assets/{name}  ({len(content) / 1024:.1f} KB)")


# ───────────────────────────── hero ─────────────────────────────
def hero():
    W, H = 900, 430
    o = []
    o.append('<ellipse cx="240" cy="205" rx="310" ry="160" fill="url(#rg)"/>')
    o.append(
        f'<text x="44" y="84" font-size="14" fill="{C["white"]}">'
        f'<tspan fill="{C["cyan"]}">[ </tspan><tspan font-weight="700">lishika.dev</tspan>'
        f'<tspan fill="{C["cyan"]}"> ]</tspan></text>'
    )
    o.append(
        f'<text class="d" x="42" y="170" font-size="80" font-weight="800" fill="{C["white"]}" '
        f'filter="url(#neon)" textLength="392" lengthAdjust="spacingAndGlyphs">Lishika</text>'
    )
    o.append(
        f'<rect x="44" y="196" width="392" height="86" rx="12" fill="{C["cyan"]}" '
        f'fill-opacity=".05" stroke="{C["cyan"]}" stroke-opacity=".4"/>'
    )
    o.append(T(66, 231, "I build things that", C["cyan"], 21, cls="d", weight=700, filt="glow"))
    o.append(
        f'<text class="d" x="66" y="262" font-size="21" font-weight="700" fill="{C["cyan"]}" '
        f'filter="url(#glow)">somehow work.<tspan class="cur">_</tspan></text>'
    )
    o.append(T(44, 314, "full-stack  ·  open source  ·  pixel-obsessed", C["mute"], 13))
    x = 44
    for i, (label, filled) in enumerate((("> FULL_STACK", True), ("> OPEN_SOURCE", False), ("> SHIP_IT", False))):
        c, w = chip(x, 334, label, C["cyan"], 12, 32, delay=0.2 + i * 0.15, filled=filled)
        o.append(c)
        x += w + 12
    o.append(T(44, 404, "[ POWERED BY CURIOSITY x CAFFEINE ]", C["dim"], 11, ls=1.5))

    # right: log panel
    px, py, pw, ph = 470, 62, 408, 332
    o.append(
        f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="10" fill="{C["panel"]}" '
        f'stroke="{C["border"]}"/>'
    )
    o.append(
        f'<rect x="{px + pw - 6}" y="{py + 28}" width="3" height="{ph - 56}" rx="1.5" '
        f'fill="{C["cyan"]}" filter="url(#glow)"/>'
    )
    lx, y, step, t = px + 20, py + 34, 25, 0.4
    rows = [
        ("cmd", "whoami"),
        ("out", "lishika :: full-stack dev & OSS contributor"),
        ("gap",),
        ("cmd", "./status --verbose"),
        ("bar", "[BOOT]", "loading creativity", 100, C["blue"]),
        ("bar", "[SCAN]", "shipping side projects", 100, C["cyan"]),
        ("bar", "[SCAN]", "debugging my debugging", 63, C["cyan"]),
        ("log", "[INFO]", "GSSoC '26  top 300 / 43,585", C["green"]),
        ("log", "[INFO]", "20+ pull requests merged", C["green"]),
        ("log", "[WARN]", "sleep.exe not found", C["amber"]),
        ("gap",),
        ("prompt",),
    ]
    for r in rows:
        kind = r[0]
        if kind == "gap":
            y += step * 0.55
            continue
        if kind == "cmd":
            o.append(G(t, T(lx, y, "$", C["cyan"], 13, weight=700) + T(lx + 18, y, r[1], C["white"], 13)))
        elif kind == "out":
            o.append(G(t, T(lx + 18, y, r[1], C["text"], 13)))
        elif kind == "bar":
            _, tag, label, pct, col = r
            bx, bw = lx + 232, 84
            fill_w = bw * pct / 100
            o.append(G(t,
                T(lx, y, tag, col, 13, weight=700) + T(lx + 56, y, label, C["text"], 13)
                + f'<rect x="{bx}" y="{y - 9}" width="{bw}" height="9" rx="2" fill="{C["dim"]}"/>'
                + f'<rect class="grow" style="animation-delay:{t:.2f}s" x="{bx}" y="{y - 9}" '
                  f'width="{fill_w:.1f}" height="9" rx="2" fill="url(#barfill)"/>'
                + T(bx + bw + 10, y, f"{pct}%", C["mute"], 12)
            ))
        elif kind == "log":
            _, tag, msg, col = r
            o.append(G(t, T(lx, y, tag, col, 13, weight=700) + T(lx + 56, y, msg, C["text"], 13)))
        elif kind == "prompt":
            o.append(G(t, T(lx, y, ">", C["cyan"], 14, weight=700)
                       + f'<rect class="cur" x="{lx + 18}" y="{y - 11}" width="8" height="14" fill="{C["cyan"]}"/>'))
        y += step
        t += 0.32
    return frame(W, H, "lishika@dev — zsh — 100x30", "\n".join(o), badge="ONLINE")


# ───────────────────────────── section headers ─────────────────────────────
def section_header(cmd, path="~"):
    W, H = 900, 46
    prompt = "lishika@dev"
    total = len(prompt) + 1 + len(path) + 2 + len(cmd) + 1
    est = total * 9.1
    final_w = est * 1.3 + 20
    css = (
        f"@keyframes type{{from{{width:0}}to{{width:{final_w:.0f}px}}}}"
        f".tp{{animation:type {max(0.8, len(cmd) * 0.07):.2f}s steps({len(cmd) + 8}) .25s both}}"
    )
    text = (
        f'<text x="6" y="29" font-size="15" fill="{C["white"]}">'
        f'<tspan fill="{C["cyan"]}" font-weight="700">{prompt}</tspan>'
        f'<tspan fill="{C["mute"]}">:</tspan><tspan fill="{C["blue"]}">{esc(path)}</tspan>'
        f'<tspan fill="{C["white"]}">$ </tspan><tspan>{esc(cmd)}</tspan>'
        f'<tspan class="cur" fill="{C["cyan"]}">_</tspan></text>'
    )
    inner = (
        f'<clipPath id="tc"><rect class="tp" x="0" y="0" height="{H}" width="{final_w:.0f}"/></clipPath>'
        f'<g clip-path="url(#tc)">{text}</g>'
        f'<rect x="6" y="40" width="888" height="1.5" fill="url(#line)"/>'
    )
    return svg(W, H, inner, css)


# ───────────────────────────── live stats ─────────────────────────────
FALLBACK = dict(contributions=227, merged=20, prs=None, repos=None, followers=None,
                langs=[])


def http(url, headers=None, data=None, timeout=20):
    req = urllib.request.Request(url, headers=headers or {}, data=data)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        print(f"    ! {url.split('?')[0]} -> {e}", file=sys.stderr)
        return None


def api(path):
    h = {"Accept": "application/vnd.github+json", "User-Agent": "readme-asset-builder"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    body = http("https://api.github.com" + path, h)
    return json.loads(body) if body else None


def contributions_last_year():
    if TOKEN:  # GraphQL: exact + includes private counts the token can see
        q = ("query($l:String!){user(login:$l){contributionsCollection"
             "{contributionCalendar{totalContributions}}}}")
        body = http(
            "https://api.github.com/graphql",
            {"Authorization": f"Bearer {TOKEN}", "User-Agent": "readme-asset-builder",
             "Content-Type": "application/json"},
            json.dumps({"query": q, "variables": {"l": USER}}).encode(),
        )
        try:
            return json.loads(body)["data"]["user"]["contributionsCollection"][
                "contributionCalendar"]["totalContributions"]
        except Exception:  # noqa: BLE001
            pass
    html = http(f"https://github.com/users/{USER}/contributions", {"User-Agent": "Mozilla/5.0"})
    if html:
        m = re.search(r"([\d,]+)\s+contributions?\s+in\s+the\s+last\s+year", html)
        if m:
            return int(m.group(1).replace(",", ""))
    return None


def fetch_stats():
    s = dict(FALLBACK, live=False)
    if OFFLINE:
        return s
    print("  fetching GitHub data ...")
    user = api(f"/users/{USER}")
    if user and "public_repos" in user:
        s.update(repos=user["public_repos"], followers=user["followers"], live=True)
    repos = api(f"/users/{USER}/repos?per_page=100&type=owner")
    if isinstance(repos, list):
        own = [r for r in repos if not r["fork"] and r.get("language")]
        pool = own or [r for r in repos if r.get("language")]
        if pool:
            cnt = Counter(r["language"] for r in pool)
            tot = sum(cnt.values())
            s["langs"] = [(k, round(v * 100 / tot)) for k, v in cnt.most_common(5)]
    prs = api(f"/search/issues?q=author:{USER}+type:pr&per_page=1")
    if prs and "total_count" in prs:
        s["prs"] = prs["total_count"]
    merged = api(f"/search/issues?q=author:{USER}+type:pr+is:merged&per_page=1")
    if merged and "total_count" in merged:
        s["merged"] = merged["total_count"]
    c = contributions_last_year()
    if c is not None:
        s["contributions"] = c
        s["live"] = True
    return s


def num(v):
    return "—" if v is None else f"{v:,}"


def stats(s):
    W, H = 900, 336
    o = []
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    o.append(G(0.1, T(30, 70, "$", C["cyan"], 13, weight=700)
                    + T(48, 70, f"gh stats --live --user {USER}", C["white"], 13)))
    tiles = [
        ("CONTRIBUTIONS", num(s["contributions"]), "last 12 months"),
        ("PRS MERGED", num(s["merged"]),
         f"of {num(s['prs'])} opened" if s["prs"] is not None else "pull requests"),
        ("REPOSITORIES", num(s["repos"]), "public on GitHub"),
        ("FOLLOWERS", num(s["followers"]), "humans (and maybe bots)"),
    ]
    for i, (label, value, sub) in enumerate(tiles):
        x = 30 + (i % 2) * 236
        y = 92 + (i // 2) * 106
        o.append(G(0.3 + i * 0.12,
            f'<rect x="{x}" y="{y}" width="220" height="92" rx="10" fill="{C["cyan"]}" '
            f'fill-opacity=".05" stroke="{C["border"]}"/>'
            + T(x + 16, y + 24, label, C["mute"], 11, ls=1.6)
            + T(x + 16, y + 62, value, C["white"], 36, cls="d", weight=800, filt="neon")
            + T(x + 16, y + 82, sub, C["mute"], 11)
        ))
    # languages
    lx = 520
    o.append(G(0.4, T(lx, 106, "TOP LANGUAGES", C["mute"], 11, ls=1.6)
                    + T(lx + 350, 106, "by repo", C["dim"], 11, "end")))
    if not s["langs"]:
        o.append(G(0.5, T(lx, 140, "waiting for first live sync...", C["mute"], 12)
                        + T(lx, 162, "(runs automatically via GitHub Actions)", C["dim"], 11)))
    for i, (name, pct) in enumerate((s["langs"] or [])[:5]):
        y = 134 + i * 34
        tw = 170
        o.append(G(0.5 + i * 0.12,
            T(lx, y, name, C["text"], 13)
            + f'<rect x="{lx + 118}" y="{y - 10}" width="{tw}" height="10" rx="3" fill="{C["dim"]}"/>'
            + f'<rect class="grow" x="{lx + 118}" y="{y - 10}" width="{max(3, tw * pct / 100):.1f}" '
              f'height="10" rx="3" fill="url(#barfill)"/>'
            + T(lx + 350, y, f"{pct}%", C["cyan"], 12, "end")
        ))
    state = "live" if s["live"] else "cached"
    o.append(f'<circle class="pulse" cx="34" cy="{H - 24}" r="3.5" fill="{C["cyan"] if s["live"] else C["amber"]}"/>')
    o.append(T(46, H - 20, f"{state} · synced {now}", C["mute"], 11))
    o.append(T(W - 30, H - 20, "source: GitHub API", C["dim"], 11, "end"))
    return frame(W, H, "lishika@dev — git log --stat", "\n".join(o), badge="LIVE" if s["live"] else "CACHED")


# ───────────────────────────── tech stack ─────────────────────────────
STACK = [
    ("languages", ["TypeScript", "JavaScript", "Python", "Java", "C", "C++", "MATLAB"]),
    ("frontend", ["React", "Next.js", "Tailwind CSS", "Bootstrap", "HTML5"]),
    ("backend", ["Node.js", "Express", "FastAPI"]),
    ("databases", ["PostgreSQL", "MySQL", "MongoDB", "Redis", "Firebase"]),
    ("tooling", ["Git", "VS Code", "Turborepo", "OpenEnv", "Google Cloud", "npm", "Figma", "Canva", "Notion"]),
]
STACK_COLORS = [C["cyan"], C["blue"], C["indigo"], C["teal"], C["sky"]]


def stack():
    W = 900
    o = [G(0.1, T(30, 70, "$", C["cyan"], 13, weight=700) + T(48, 70, "npm ls --depth=0", C["white"], 13)),
         G(0.2, T(30, 94, "lishika-dev@1.0.0", C["blue"], 13) + T(166, 94, "/home/lishika", C["mute"], 13))]
    top = 128
    y = top
    t = 0.3
    mids = []
    last_mid = top
    for gi, (group, items) in enumerate(STACK):
        col = STACK_COLORS[gi % len(STACK_COLORS)]
        x0, max_x = 232, W - 34
        x, row = x0, 0
        chips = []
        for it in items:
            w = len(it) * 7.9 + 26
            if x + w > max_x:
                x, row = x0, row + 1
            chips.append((it, x, row, w))
            x += w + 10
        rows = row + 1
        first_mid = y + 14
        mids.append(first_mid)
        o.append(G(t, f'<line x1="52" y1="{first_mid}" x2="74" y2="{first_mid}" stroke="{C["border"]}" stroke-width="1.5"/>'
                      + T(84, first_mid + 4, group, col, 14, weight=700)))
        for it, cx, r, w in chips:
            cy = y + r * 38
            o.append(G(t, f'<rect x="{cx:.1f}" y="{cy}" width="{w:.1f}" height="28" rx="14" fill="{col}" '
                          f'fill-opacity=".07" stroke="{col}" stroke-opacity=".45"/>'
                          f'<circle cx="{cx + 13:.1f}" cy="{cy + 14}" r="3" fill="{col}"/>'
                          + T(cx + 23, cy + 18.5, it, C["text"], 13)))
            t += 0.03
        last_mid = first_mid
        y += rows * 38 + 14
    o.insert(0, f'<line x1="52" y1="{top - 6}" x2="52" y2="{last_mid}" stroke="{C["border"]}" stroke-width="1.5"/>')
    H = y + 16
    return frame(W, H, "lishika@dev — npm ls", "\n".join(o), badge="INSTALLED")


# ───────────────────────────── achievements ─────────────────────────────
ACHIEVEMENTS = [
    dict(tag="OPEN SOURCE", title="GirlScript Summer of Code '26",
         sub="Contributor  ·  ranked Top 300 of 43,585", stat="TOP 0.7%", cap="of all contributors",
         bar=99.3),
    dict(tag="MERGED", title="20+ Pull Requests Merged",
         sub="across open-source repositories", stat="20+", cap="PRs shipped", bar=None),
    dict(tag="HACKATHON", title="Meta PyTorch OpenEnv Scalar",
         sub="Finalist  ·  ~2,000 selected from 70,000+ registrations", stat="TOP ~2.9%",
         cap="of all registrations", bar=97.1),
]


def achievements():
    W = 900
    o = [G(0.1, T(30, 70, "$", C["cyan"], 13, weight=700) + T(48, 70, "cat achievements.log", C["white"], 13))]
    y = 92
    for i, a in enumerate(ACHIEVEMENTS):
        t = 0.3 + i * 0.25
        row = (
            f'<rect x="30" y="{y}" width="840" height="82" rx="10" fill="{C["cyan"]}" fill-opacity=".04" '
            f'stroke="{C["border"]}"/>'
            f'<rect x="30" y="{y + 14}" width="3" height="54" rx="1.5" fill="{C["cyan"]}" filter="url(#glow)"/>'
            + T(54, y + 25, f"[ {a['tag']} ]", C["cyan"], 11, ls=1.6)
            + T(54, y + 50, a["title"], C["white"], 19, cls="d", weight=700)
            + T(54, y + 69, a["sub"], C["mute"], 12.5)
            + T(846, y + 42, a["stat"], C["cyan"], 26, "end", cls="d", weight=800, filt="neon")
            + T(846, y + 60, a["cap"], C["mute"], 11, "end")
        )
        if a["bar"]:
            row += (f'<rect x="646" y="{y + 67}" width="200" height="5" rx="2.5" fill="{C["dim"]}"/>'
                    f'<rect class="grow" x="646" y="{y + 67}" width="{200 * a["bar"] / 100:.1f}" '
                    f'height="5" rx="2.5" fill="url(#barfill)"/>')
        o.append(G(t, row))
        y += 94
    H = y + 14
    return frame(W, H, "lishika@dev — cat achievements.log", "\n".join(o), badge="UNLOCKED")


# ───────────────────────────── projects ─────────────────────────────
GH = f"https://github.com/{USER}"
PROJECTS = [
    dict(slug="secsphere", name="SecSphere", badge="FEATURED",
         desc="AI-powered security for code, cloud and access. Detects vulnerabilities, "
              "misconfigurations and IAM risks in seconds, then generates the fixes.",
         tags=["AI", "AWS", "Security"], foot="> find vulnerabilities before attackers do.", link=None),
    dict(slug="vaultpay", name="Vaultpay", badge="PUBLIC",
         desc="Paytm-style payments platform in a Turborepo monorepo. Hold a wallet, send money "
              "to friends, pay merchants by QR or link, with merchant KYC onboarding.",
         tags=["TypeScript", "Turborepo", "Payments"], link=f"{GH}/Vaultpay"),
    dict(slug="estate-vault", name="Estate-Vault", badge="PUBLIC",
         desc="GriefSync pulls assets out of insurance and bank PDFs, flags nominee vs heir "
              "conflicts under Indian succession law, drafts a will and runs lifeline check-ins.",
         tags=["TypeScript", "Legal-tech", "PDF parsing"], link=f"{GH}/Estate-Vault"),
    dict(slug="tetris-hf", name="Tetris-hf", badge="PUBLIC",
         desc="Teaching language models to plan ahead by playing Tetris. A turn-based environment "
              "on the OpenEnv framework where an LLM agent learns long-horizon planning.",
         tags=["OpenEnv", "RL", "LLM"], link=f"{GH}/Tetris-hf"),
    dict(slug="transactionlab", name="TransactionLab", badge="PUBLIC",
         desc="Web-based DBMS transaction simulator. A framework-independent TypeScript engine "
              "modelling strict two-phase locking, four isolation levels and deadlock detection.",
         tags=["TypeScript", "DBMS", "2PL"], link=f"{GH}/Transactionlabfinal"),
    dict(slug="receiptvault", name="ReceiptVault", badge="FORK",
         desc="Forked from printf-sourav/ReceiptVaultFinal.",
         tags=["TypeScript", "Fork"], link=f"{GH}/ReceiptVault"),
]


def project_card(p):
    W, H = 440, 244
    o = []
    featured = p["badge"] == "FEATURED"
    o.append(G(0.15, T(24, 84, p["name"], C["cyan"], 25, cls="d", weight=800, filt="neon" if featured else "glow")))
    lines = textwrap.wrap(p["desc"], 50)[:4]
    if len(textwrap.wrap(p["desc"], 50)) > 4:
        lines[-1] = lines[-1].rstrip(".,; ") + " …"
    for i, ln in enumerate(lines):
        o.append(G(0.3 + i * 0.1, T(24, 114 + i * 19, ln, C["text"], 13)))
    x = 24
    for i, tag in enumerate(p["tags"]):
        c, w = chip(x, 192, f"#{tag}", C["cyan"] if i == 0 else C["blue"], 11, 24, delay=0.6 + i * 0.1)
        o.append(c)
        x += w + 8
    foot = p.get("foot") or p["link"].replace("https://", "")
    o.append(T(24, 232, ("→ " if p.get("link") else "") + foot, C["mute"], 11))
    badge_col = C["cyan"]
    return frame(W, H, f"~/projects/{p['slug']}", "\n".join(o), badge=p["badge"])


# ───────────────────────────── footer ─────────────────────────────
def footer():
    phrases = ["turning ideas into projects.", "projects into production.",
               "debugging my own debugging.", "it works on my machine."]
    n, slot, dur = len(phrases), 100 / len(phrases), 4.6 * len(phrases)
    W, H = 760, 64
    css, body = "", []
    for i, ph in enumerate(phrases):
        p0 = i * slot
        p1, p2, p3 = p0 + slot * .38, p0 + slot * .88, p0 + slot * .98
        wmax = (len(ph) + 2) * 10.4
        op = ([(0, 0), (p0, 0), (p0 + 0.01, 1)] if p0 > 0 else [(0, 1)]) + [(p2, 1), (p3, 0), (100, 0)]
        wd = ([(0, 0), (p0, 0)] if p0 > 0 else [(0, 0)]) + [(p1, wmax), (100, wmax)]
        fmt = lambda stops, prop, unit="": "".join(f"{a:.2f}%{{{prop}:{b}{unit}}}" for a, b in stops)  # noqa: E731
        css += (f"@keyframes op{i}{{{fmt(op, 'opacity')}}}@keyframes wd{i}{{{fmt(wd, 'width', 'px')}}}"
                f".o{i}{{animation:op{i} {dur}s linear infinite}}"
                f".w{i}{{animation:wd{i} {dur}s steps({len(ph) + 2},end) infinite}}")
        body.append(
            f'<clipPath id="cp{i}"><rect class="w{i}" x="62" y="0" height="{H}" width="{wmax:.0f}"/></clipPath>'
            f'<g class="o{i}" clip-path="url(#cp{i})">{T(62, 39, ph, C["white"], 17)}</g>'
        )
    inner = (
        f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="12" fill="{C["bg"]}" stroke="{C["border"]}"/>'
        f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="12" fill="url(#scan)"/>'
        + T(34, 39, "$", C["cyan"], 17, weight=700) + "".join(body)
        + T(W - 28, 39, "[ lishika.dev ]", C["dim"], 12, "end")
    )
    return svg(W, H, inner, css)


# ───────────────────────────── main ─────────────────────────────
def main():
    print(f"Building assets for {USER} → {ASSETS}")
    write("hero.svg", hero())
    for name, cmd in (("galaga", "./galaga --play"), ("stats", "git log --stat"),
                      ("stack", "npm ls --depth=0"), ("projects", "ls -la ./projects/"),
                      ("achievements", "cat achievements.log"), ("contact", "./contact --now")):
        write(f"h-{name}.svg", section_header(cmd))
    write("stats.svg", stats(fetch_stats()))
    write("stack.svg", stack())
    write("achievements.svg", achievements())
    for p in PROJECTS:
        write(f"project-{p['slug']}.svg", project_card(p))
    write("footer.svg", footer())
    print("Done.")


if __name__ == "__main__":
    main()
