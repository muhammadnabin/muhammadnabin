#!/usr/bin/env python3
"""Regenerate assets/hero.svg for Muhammad Nabin's GitHub profile.

Fetches live GitHub stats (public repos, contributed-to, total stars,
total commits, followers) from the GitHub API and bakes them into the
banner. Run by .github/workflows/update-banner.yml on a daily schedule,
so the numbers on the profile stay current. If the API is unreachable,
falls back to the last known values below -- never invents numbers.

Avatar art: assets/avatar-tile.jpg (his cartoon avatar hacking scene),
embedded as base64 so the SVG is self-contained.
"""
import base64
import json
import os
import urllib.request

USER = "muhammadnabin"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TILE = os.path.join(ROOT, "assets", "avatar-tile.jpg")
OUT = os.path.join(ROOT, "assets", "hero.svg")

# Last verified values (GitHub API via connector, 2026-12-23).
FALLBACK = {"repos": 10, "contributed": None, "stars": 2,
            "commits": None, "followers": 4}


def api(path, token, graphql=None):
    url = "https://api.github.com" + path
    data = json.dumps(graphql).encode() if graphql else None
    req = urllib.request.Request(url, data=data, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-banner-updater",
        **({"Authorization": f"Bearer {token}"} if token else {}),
    })
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def fetch_stats():
    stats = dict(FALLBACK)
    token = os.environ.get("GITHUB_TOKEN", "")
    try:
        user = api(f"/users/{USER}", token)
        stats["repos"] = user["public_repos"]
        stats["followers"] = user["followers"]
        repos = api(f"/users/{USER}/repos?per_page=100&type=owner", token)
        stats["stars"] = sum(r.get("stargazers_count", 0) for r in repos)
    except Exception as e:
        print("user/repos fetch failed:", e)
    try:  # total commits authored (search API)
        res = api(f"/search/commits?q=author:{USER}&per_page=1", token)
        stats["commits"] = res["total_count"]
    except Exception as e:
        print("commits fetch failed:", e)
    try:  # repositories contributed to (GraphQL)
        q = {"query": "query($l:String!){user(login:$l){"
                      "repositoriesContributedTo(first:1,"
                      "contributionTypes:[COMMIT,PULL_REQUEST,ISSUE,REPOSITORY])"
                      "{totalCount}}}", "variables": {"l": USER}}
        res = api("/graphql", token, graphql=q)
        stats["contributed"] = (res["data"]["user"]
                                ["repositoriesContributedTo"]["totalCount"])
    except Exception as e:
        print("contributed fetch failed:", e)
    print("stats:", stats)
    return stats


def fmt(n):
    return f"{n:,}" if isinstance(n, int) else "—"


def build(stats):
    if os.path.exists(TILE):
        with open(TILE, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
    else:  # self-contained: reuse avatar embedded in current hero.svg
        import re
        cur = open(OUT).read()
        b64 = re.search(r"data:image/jpeg;base64,([A-Za-z0-9+/=]+)", cur).group(1)

    W, H = 1000, 745
    ORANGE = "#f45c1c"
    WHITE, GRAY, DIM = "#f0f6fc", "#9fb0c1", "#6e7b8a"
    X, XR = 436, 958          # right column left / right edges
    CW = 9.02                 # monospace char width at 15px

    # --- rich background grid: minor dots, major lines, glowing nodes ---
    minor = "".join(
        f'<circle cx="{x}" cy="{y}" r="1" fill="{ORANGE}" opacity="0.10"/>'
        for x in range(22, W, 22) for y in range(22, H, 22))
    major = "".join(
        f'<line x1="{x}" y1="0" x2="{x}" y2="{H}" stroke="{ORANGE}" stroke-opacity="0.10"/>'
        for x in range(0, W + 1, 88)) + "".join(
        f'<line x1="0" y1="{y}" x2="{W}" y2="{y}" stroke="{ORANGE}" stroke-opacity="0.10"/>'
        for y in range(0, H + 1, 88))
    nodes = ""
    for i, x in enumerate(range(0, W + 1, 88)):
        for j, y in enumerate(range(0, H + 1, 88)):
            bright = (i * 7 + j * 13) % 5 == 0
            r, op = (2.6, 0.85) if bright else (1.7, 0.45)
            nodes += (f'<circle cx="{x}" cy="{y}" r="{r + 3.4}" fill="{ORANGE}" opacity="0.10"/>'
                      f'<circle cx="{x}" cy="{y}" r="{r}" fill="{ORANGE}" opacity="{op}"/>')

    def bracket(x, y, dx, dy):
        return (f'<path d="M {x + dx * 30} {y} L {x} {y} L {x} {y + dy * 30}" '
                f'fill="none" stroke="{ORANGE}" stroke-width="2.5"/>')
    corners = (bracket(16, 16, 1, 1) + bracket(W - 16, 16, -1, 1)
               + bracket(16, H - 16, 1, -1) + bracket(W - 16, H - 16, -1, -1))

    def text(x, y, s, fill=WHITE, size=15, anchor="start", extra=""):
        return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" '
                f'text-anchor="{anchor}" {extra}>{s}</text>')

    def leader(y, label, value, x=X, xr=XR, value_fill=WHITE):
        """Orange label, dotted leader, right-aligned value (screenshot style)."""
        x1 = x + (len(label) + 1.6) * CW
        x2 = xr - len(value) * CW - 12
        dots = (f'<line x1="{x1:.0f}" y1="{y - 4}" x2="{x2:.0f}" y2="{y - 4}" '
                f'stroke="{DIM}" stroke-width="2.2" stroke-dasharray="0.1 7.5" '
                f'stroke-linecap="round"/>') if x2 > x1 else ""
        return (text(x, y, label, ORANGE) + dots
                + text(xr, y, value, value_fill, anchor="end"))

    def section(y, name):
        x1 = X + (len(name) + 4) * CW
        return (text(X, y, f"- {name}", ORANGE)
                + f'<line x1="{x1:.0f}" y1="{y - 4}" x2="{XR}" y2="{y - 4}" '
                  f'stroke="{DIM}" stroke-width="1.4" stroke-dasharray="7 5"/>')

    body = []
    y = 52
    body.append(text(X, y, "$ whoami", ORANGE)
                + text(X + 9 * CW, y, "-> Muhammad Nabin", WHITE)
                + f'<line x1="{X + 26 * CW:.0f}" y1="{y - 4}" x2="{XR}" y2="{y - 4}" '
                  f'stroke="{DIM}" stroke-width="1.4" stroke-dasharray="7 5"/>')
    for line in ['"Don\'t just use technology. Understand it.',
                 'Build it. Improve it. Create something',
                 'that didn\'t exist before."']:
        y += 27
        body.append(text(X, y, line, GRAY))
    y += 38
    body.append(text(X, y, "[!] Heads up!", ORANGE)
                + text(X + 13.5 * CW, y, "These are personal projects.", WHITE))
    for line, fill in [
            ("One person behind it all, not a company.", WHITE),
            ("Something broken? Fork it. Fix it. Fly it.", WHITE),
            ("Here to learn? Build it, break it, ask me.", WHITE),
            ("Otherwise, enjoy the flight.", ORANGE)]:
        y += 27
        body.append(text(X, y, line, fill))
    y += 40
    for label, value in [
            ("Builds:", "Mortal DIV, TV-B-Gone, EchoBox, AI Journey"),
            ("Radios:", "Wi-Fi, BLE, Sub-GHz, LoRa"),
            ("Tools:", "ESP32, Arduino IDE, PlatformIO, VSCode"),
            ("Languages:", "C++, C, Python, TypeScript")]:
        body.append(leader(y, label, value))
        y += 29
    y += 12
    body.append(section(y, "Contact"))
    y += 31
    for label, value in [
            ("Email:", "muhammadnabin.dev@gmail.com"),
            ("Web:", "not available yet"),
            ("YouTube:", "@TheTechMortal"),
            ("Instagram:", "@naabin.__"),
            ("Facebook:", "@muhammadnabinn")]:
        body.append(leader(y, label, value))
        y += 29
    y += 12
    body.append(section(y, "GitHub Stats"))
    y += 31
    mid = 725
    body.append(leader(y, "Repos:", fmt(stats["repos"]), xr=515)
                + text(527, y, "{Contributed:", ORANGE)
                + text(527 + 14 * CW, y, fmt(stats["contributed"]) + "}", WHITE)
                + leader(y, "Stars:", fmt(stats["stars"]), x=mid))
    y += 29
    body.append(leader(y, "Commits:", fmt(stats["commits"]), xr=705)
                + leader(y, "Followers:", fmt(stats["followers"]), x=mid))

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Muhammad Nabin — The Tech Mortal. Robotics, Aviation and Embedded Systems Researcher, Dhaka, Bangladesh">
<title>Muhammad Nabin — The Tech Mortal</title>
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#0d1117"/><stop offset="0.5" stop-color="#090d13"/><stop offset="1" stop-color="#12100e"/>
  </linearGradient>
  <radialGradient id="glowL" cx="0.2" cy="0.52" r="0.42">
    <stop offset="0" stop-color="{ORANGE}" stop-opacity="0.30"/><stop offset="0.6" stop-color="{ORANGE}" stop-opacity="0.10"/><stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="glowR" cx="0.88" cy="0.08" r="0.45">
    <stop offset="0" stop-color="{ORANGE}" stop-opacity="0.16"/><stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="vig" cx="0.5" cy="0.5" r="0.75">
    <stop offset="0.62" stop-color="#000000" stop-opacity="0"/><stop offset="1" stop-color="#000000" stop-opacity="0.45"/>
  </radialGradient>
  <pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse">
    <rect width="4" height="1.4" fill="#000000" opacity="0.17"/>
  </pattern>
  <linearGradient id="scanbar" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{ORANGE}" stop-opacity="0"/>
    <stop offset="0.5" stop-color="{ORANGE}" stop-opacity="0.14"/>
    <stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/>
  </linearGradient>
  <clipPath id="panel"><rect width="{W}" height="{H}" rx="16"/></clipPath>
  <clipPath id="photo"><rect x="42" y="152" width="360" height="440" rx="18"/></clipPath>
</defs>
<g clip-path="url(#panel)">
  <rect width="{W}" height="{H}" fill="url(#bg)"/>
  {major}
  {minor}
  {nodes}
  <rect width="{W}" height="{H}" fill="url(#glowL)"/>
  <rect width="{W}" height="{H}" fill="url(#glowR)"/>
  <rect x="34" y="144" width="376" height="456" rx="22" fill="{ORANGE}" opacity="0.14"/>
  <image x="42" y="152" width="360" height="440" clip-path="url(#photo)" preserveAspectRatio="xMidYMid slice" href="data:image/jpeg;base64,{b64}"/>
  <rect x="42" y="152" width="360" height="440" rx="18" fill="none" stroke="{ORANGE}" stroke-opacity="0.65" stroke-width="1.6"/>
  <rect width="{W}" height="{H}" fill="url(#vig)"/>
  <rect width="{W}" height="{H}" fill="url(#scan)"/>
  <rect x="0" y="-100" width="{W}" height="100" fill="url(#scanbar)">
    <animate attributeName="y" from="-100" to="{H}" dur="7s" repeatCount="indefinite"/>
  </rect>
</g>
<rect x="0.75" y="0.75" width="{W - 1.5}" height="{H - 1.5}" rx="16" fill="none" stroke="{ORANGE}" stroke-opacity="0.35" stroke-width="1.5"/>
{corners}
<g font-family="ui-monospace, 'Cascadia Code', Consolas, 'DejaVu Sans Mono', monospace">
{chr(10).join(body)}
</g>
</svg>'''
    with open(OUT, "w") as f:
        f.write(svg)
    print("hero.svg bytes", len(svg), "height", H, "last text y", y)



# --- dot-matrix LED header (5x7 letterforms, actual SVG dots) ---
FONT = {
 "A": [".###.","#...#","#...#","#####","#...#","#...#","#...#"],
 "B": ["####.","#...#","#...#","####.","#...#","#...#","####."],
 "C": [".####","#....","#....","#....","#....","#....",".####"],
 "D": ["####.","#...#","#...#","#...#","#...#","#...#","####."],
 "E": ["#####","#....","#....","####.","#....","#....","#####"],
 "G": [".####","#....","#....","#.###","#...#","#...#",".###."],
 "H": ["#...#","#...#","#...#","#####","#...#","#...#","#...#"],
 "I": ["#####","..#..","..#..","..#..","..#..","..#..","#####"],
 "K": ["#...#","#..#.","#.#..","##...","#.#..","#..#.","#...#"],
 "L": ["#....","#....","#....","#....","#....","#....","#####"],
 "M": ["#...#","##.##","#.#.#","#.#.#","#...#","#...#","#...#"],
 "N": ["#...#","##..#","##..#","#.#.#","#..##","#..##","#...#"],
 "O": [".###.","#...#","#...#","#...#","#...#","#...#",".###."],
 "P": ["####.","#...#","#...#","####.","#....","#....","#...."],
 "R": ["####.","#...#","#...#","####.","#.#..","#..#.","#...#"],
 "S": [".####","#....","#....",".###.","....#","....#","####."],
 "T": ["#####","..#..","..#..","..#..","..#..","..#..","..#.."],
 "U": ["#...#","#...#","#...#","#...#","#...#","#...#",".###."],
 "V": ["#...#","#...#","#...#","#...#","#...#",".#.#.","..#.."],
 "W": ["#...#","#...#","#...#","#.#.#","#.#.#","##.##","#...#"],
 "Y": ["#...#","#...#",".#.#.","..#..","..#..","..#..","..#.."],
 " ": ["....."]*7, "·": [".....",".....",".....","..#..",".....",".....","....."],
}

def dot_text(text, cx, y, pitch, color_fn, dot):
    units = len(text) * 6 - 1
    x0 = cx - units * pitch / 2
    out = []
    for ci, ch in enumerate(text):
        glyph = FONT.get(ch, FONT[" "])
        for r, row in enumerate(glyph):
            for c, px in enumerate(row):
                if px == "#":
                    x = x0 + (ci * 6 + c) * pitch
                    yy = y + r * pitch
                    out.append(dot(x, yy, color_fn(ci)))
    return "".join(out)

def build_header():
    W, H, ORANGE = 1000, 300, "#f45c1c"
    minor = "".join(
        f'<circle cx="{x}" cy="{y}" r="1" fill="{ORANGE}" opacity="0.10"/>'
        for x in range(22, W, 22) for y in range(22, H, 22))
    major = "".join(
        f'<line x1="{x}" y1="0" x2="{x}" y2="{H}" stroke="{ORANGE}" stroke-opacity="0.08"/>'
        for x in range(0, W + 1, 88)) + "".join(
        f'<line x1="0" y1="{y}" x2="{W}" y2="{y}" stroke="{ORANGE}" stroke-opacity="0.08"/>'
        for y in range(0, H + 1, 88))
    nodes = "".join(
        f'<circle cx="{x}" cy="{y}" r="4.6" fill="{ORANGE}" opacity="0.10"/>'
        f'<circle cx="{x}" cy="{y}" r="1.7" fill="{ORANGE}" opacity="0.45"/>'
        for x in range(0, W + 1, 88) for y in range(0, H + 1, 88))
    name = dot_text("MUHAMMAD NABIN", W/2, 62, 10.5,
                    lambda i: ORANGE if i < 8 else "#f5f7fa",
                    lambda x, y, col: f'<rect x="{x-3.4:.1f}" y="{y-3.4:.1f}" width="6.8" height="6.8" rx="1.4" fill="{col}"/>')
    subs = ""
    for i, line in enumerate(["ROBOTICS · AVIATION · EMBEDDED SYSTEMS",
                              "DRONES · IOT · OPEN HARDWARE"]):
        subs += dot_text(line, W/2, 178 + i * 42, 4.3,
                         lambda i: "#c8d2dc",
                         lambda x, y, col: f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.35" fill="{col}" opacity="0.85"/>')
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="MUHAMMAD NABIN — Robotics, Aviation, Embedded Systems">
<title>Muhammad Nabin</title>
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#0d1117"/><stop offset="0.5" stop-color="#090d13"/><stop offset="1" stop-color="#12100e"/>
  </linearGradient>
  <radialGradient id="glow" cx="0.5" cy="0.42" r="0.55">
    <stop offset="0" stop-color="{ORANGE}" stop-opacity="0.20"/><stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/>
  </radialGradient>
  <pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse">
    <rect width="4" height="1.4" fill="#000000" opacity="0.17"/>
  </pattern>
  <filter id="blur" x="-20%" y="-20%" width="140%" height="140%">
    <feGaussianBlur stdDeviation="6"/>
  </filter>
  <clipPath id="panel"><rect width="{W}" height="{H}" rx="16"/></clipPath>
</defs>
<g clip-path="url(#panel)">
  <rect width="{W}" height="{H}" fill="url(#bg)"/>
  {major}{minor}{nodes}
  <rect width="{W}" height="{H}" fill="url(#glow)"/>
  <g filter="url(#blur)" opacity="0.75">{name}</g>
  {name}
  {subs}
  <rect width="{W}" height="{H}" fill="url(#scan)"/>
</g>
<rect x="0.75" y="0.75" width="{W-1.5}" height="{H-1.5}" rx="16" fill="none" stroke="{ORANGE}" stroke-opacity="0.35" stroke-width="1.5"/>
</svg>'''
    out = os.path.join(ROOT, "assets", "header.svg")
    with open(out, "w") as f:
        f.write(svg)
    print("header.svg bytes", len(svg))


if __name__ == "__main__":
    build_header()
    build(fetch_stats())
