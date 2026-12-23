#!/usr/bin/env python3
"""Regenerate assets/hero-green-v5.svg for Muhammad Nabin's GitHub profile.

Fetches live GitHub stats (public repos, contributed-to, total stars,
total commits, followers) from the GitHub API and bakes them into the
banner. Run by .github/workflows/update-banner.yml on a daily schedule,
so the numbers on the profile stay current. If the API is unreachable,
falls back to the last known values below -- never invents numbers.

Avatar art: v5 (typing, eye blink, Doctor Doom AI chatbot waving hi,
drones; green/cyan/yellow theme). A GIF embedded in an SVG does not
animate when GitHub serves the SVG as an <img> (camo), so the avatar
frames are baked in as JPEGs stepped by SMIL opacity animation, which
does animate in SVG-as-image. The asset was renamed hero-green-v5.svg
because camo ignored the ?v=5 cache-bust query and kept serving the
old orange hero.svg.
"""
import base64
import json
import os
import urllib.request

USER = "muhammadnabin"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TILE = os.path.join(ROOT, "assets", "avatar.gif")
OUT = os.path.join(ROOT, "assets", "hero-green-v5.svg")
LEGACY = os.path.join(ROOT, "assets", "hero.svg")  # kept in sync

# Last verified values (GitHub API, 2026-12-23: contributed 10 = 9 own
# repos + BruceDevices/firmware, via unauthenticated public search).
FALLBACK = {"repos": 10, "contributed": 10, "stars": 2,
            "commits": 137, "followers": 4}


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


def existing_stats():
    """Stats baked into the current hero.svg ({} if unreadable).

    Cumulative counts (contributed, commits) must never go backwards:
    the Actions GITHUB_TOKEN is an installation token whose search
    scope only sees this repo, so a token-authenticated search once
    regenerated Contributed as 1, overwriting the correct 10.
    """
    import re
    cur = ""
    for path in (OUT, LEGACY):
        try:
            cur = open(path).read()
            break
        except Exception:
            continue
    if not cur:
        return {}
    found = {}
    for label, key in [("Repos:", "repos"), ("Contributed:", "contributed"),
                       ("Stars:", "stars"), ("Commits:", "commits"),
                       ("Followers:", "followers")]:
        # Value text follows the label, possibly after a dotted-leader
        # <line .../> element (leader rows) or directly (Contributed).
        m = re.search(re.escape(label)
                      + r"</text>(?:<line[^>]*/>)?<text[^>]*>([0-9,]+)",
                      cur)
        if m:
            found[key] = int(m.group(1).replace(",", ""))
    return found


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
    # Search API calls are deliberately UNAUTHENTICATED: public search
    # sees all public repos, while the Actions installation token's
    # search scope is limited to this repo (Contributed came back 1).
    try:  # total commits authored (search API, public scope)
        res = api(f"/search/commits?q=author:{USER}&per_page=1", "")
        stats["commits"] = res["total_count"]
    except Exception as e:
        print("commits fetch failed:", e)
    try:  # repositories contributed to (GraphQL)
        q = {"query": "query($l:String!){user(login:$l){"
                      "repositoriesContributedTo(first:1,"
                      "contributionTypes:[COMMIT,PULL_REQUEST,ISSUE,REPOSITORY])"
                      "{totalCount}}}", "variables": {"l": USER}}
        res = api("/graphql", token, graphql=q)
        if res.get("errors") or not res.get("data"):
            raise RuntimeError(f"GraphQL errors: {res.get('errors')}")
        stats["contributed"] = (res["data"]["user"]
                                ["repositoriesContributedTo"]["totalCount"])
    except Exception as e:
        # Actions' GITHUB_TOKEN is an installation token and cannot read
        # the GraphQL user field above, so fall back to REST search:
        # distinct public repos across authored commits + issues/PRs.
        print("contributed GraphQL failed, REST fallback:", e)
        try:
            repos_seen = set()
            for page in range(1, 11):
                res = api(f"/search/commits?q=author:{USER}"
                          f"&per_page=100&page={page}", "")
                repos_seen |= {i["repository"]["full_name"]
                               for i in res["items"]}
                if len(res["items"]) < 100:
                    break
            try:
                for page in range(1, 11):
                    res = api(f"/search/issues?q=author:{USER}"
                              f"&per_page=100&page={page}", "")
                    repos_seen |= {i["repository_url"].split("/repos/")[-1]
                                   for i in res["items"]}
                    if len(res["items"]) < 100:
                        break
            except Exception as e2:
                print("contributed issues search failed:", e2)
            if repos_seen:
                stats["contributed"] = len(repos_seen)
                print("contributed repos (REST):", sorted(repos_seen))
        except Exception as e:
            print("contributed fetch failed:", e)
    # Monotonic guard: cumulative counts never overwrite a higher
    # value already baked into hero.svg (rate limits / token scope
    # can only undercount, never legitimately shrink these).
    prev = existing_stats()
    for key in ("contributed", "commits"):
        old = prev.get(key)
        if isinstance(old, int) and (not isinstance(stats.get(key), int)
                                     or stats[key] < old):
            print(f"{key}: keeping existing {old} over fetched "
                  f"{stats.get(key)}")
            stats[key] = old
    print("stats:", stats)
    return stats


def fmt(n):
    return f"{n:,}" if isinstance(n, int) else "—"


def avatar_frames():
    """SMIL-stepped avatar frame stack (animates in SVG-as-image).

    Locally, frames are extracted from assets/avatar.gif. In Actions
    that file is not in the repo, so the existing frame stack is
    reused verbatim from the current banner SVG.
    """
    import re
    if not os.path.exists(TILE):
        for path in (OUT, LEGACY):
            try:
                cur = open(path).read()
            except Exception:
                continue
            m = re.search(r'<g id="avatar-frames">.*?</g>', cur, re.S)
            if m:
                return m.group(0)
        raise RuntimeError("no avatar.gif and no frame stack to reuse")
    import io
    from PIL import Image
    im = Image.open(TILE)
    frames, durs = [], []
    for i in range(im.n_frames):
        im.seek(i)
        durs.append(im.info.get("duration", 100))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=82)
        frames.append(base64.b64encode(buf.getvalue()).decode())
    total = sum(durs)
    parts, t = [], 0
    for i, (b64, d) in enumerate(zip(frames, durs)):
        start, end = t / total, (t + d) / total
        t += d
        if i == 0:
            values, keys = "1;0", f"0;{end:.4f}"
        elif i == len(frames) - 1:
            values, keys = "0;1", f"0;{start:.4f}"
        else:
            values, keys = "0;1;0", f"0;{start:.4f};{end:.4f}"
        parts.append(
            f'<image x="42" y="165" width="360" height="480" '
            f'clip-path="url(#photo)" preserveAspectRatio="none" '
            f'opacity="{1 if i == 0 else 0}" '
            f'href="data:image/jpeg;base64,{b64}">'
            f'<animate attributeName="opacity" values="{values}" '
            f'keyTimes="{keys}" dur="{total / 1000:.2f}s" '
            f'calcMode="discrete" repeatCount="indefinite"/></image>')
    return '<g id="avatar-frames">' + "".join(parts) + "</g>"


def build(stats):
    frames = avatar_frames()

    W, H = 1000, 810
    GREEN, CYAN, YELLOW = "#00e676", "#22d3ee", "#ffd60a"
    ORANGE = GREEN  # primary theme colour (was orange)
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
            nc = CYAN if bright else GREEN
            nodes += (f'<circle cx="{x}" cy="{y}" r="{r + 3.4}" fill="{nc}" opacity="0.10"/>'
                      f'<circle cx="{x}" cy="{y}" r="{r}" fill="{nc}" opacity="{op}"/>')

    def bracket(x, y, dx, dy):
        return (f'<path d="M {x + dx * 30} {y} L {x} {y} L {x} {y + dy * 30}" '
                f'fill="none" stroke="{ORANGE}" stroke-width="2.5"/>')
    corners = (bracket(16, 16, 1, 1) + bracket(W - 16, 16, -1, 1)
               + bracket(16, H - 16, 1, -1) + bracket(W - 16, H - 16, -1, -1))

    def text(x, y, s, fill=WHITE, size=15, anchor="start", extra=""):
        return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" '
                f'text-anchor="{anchor}" {extra}>{s}</text>')

    def leader(y, label, value, x=X, xr=XR, value_fill=WHITE):
        """Green label, dotted leader, right-aligned value (screenshot style)."""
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
    name = "-> Muhammad Nabin"
    steps = ";".join(f"{i * CW:.1f}" for i in range(len(name) + 1))
    cursor_x = ";".join(f"{X + 9 * CW + i * CW:.1f}"
                         for i in range(len(name) + 1))
    typing = (
        f'<clipPath id="typeclip"><rect x="{X + 9 * CW:.0f}" y="{y - 16}" '
        f'height="22" width="0"><animate attributeName="width" '
        f'values="{steps}" dur="2.4s" begin="0.4s" calcMode="discrete" '
        f'fill="freeze"/></rect></clipPath>'
        f'<g clip-path="url(#typeclip)">'
        + text(X + 9 * CW, y, name, WHITE) + "</g>"
        f'<rect x="{X + 9 * CW:.0f}" y="{y - 13}" width="8" height="16" '
        f'fill="{YELLOW}"><animate attributeName="x" values="{cursor_x}" '
        f'dur="2.4s" begin="0.4s" calcMode="discrete" fill="freeze"/>'
        f'<animate attributeName="opacity" values="1;1;0;0" '
        f'keyTimes="0;0.5;0.51;1" dur="1s" begin="2.8s" '
        f'repeatCount="indefinite"/></rect>')
    body.append(text(X, y, "$ whoami", ORANGE)
                + typing
                + f'<line x1="{X + 26 * CW:.0f}" y1="{y - 4}" x2="{XR}" y2="{y - 4}" '
                  f'stroke="{DIM}" stroke-width="1.4" stroke-dasharray="7 5"/>')
    for line in ['"Don\'t just use technology. Understand it.',
                 'Build it. Improve it. Create something',
                 'that didn\'t exist before."']:
        y += 29
        body.append(text(X, y, line, GRAY))
    y += 42
    body.append(text(X, y, "[!] Heads up!", YELLOW)
                + text(X + 13.5 * CW, y, "These are personal projects.", WHITE))
    for line, fill in [
            ("One person behind it all, not a company.", WHITE),
            ("Something broken? Fork it. Fix it. Fly it.", WHITE),
            ("Here to learn? Build it, break it, ask me.", WHITE),
            ("Otherwise, enjoy the flight.", YELLOW)]:
        y += 29
        body.append(text(X, y, line, fill))
    y += 44
    for label, value in [
            ("Builds:", "Mortal DIV, TV-B-Gone, EchoBox, AI Journey"),
            ("Radios:", "Wi-Fi, BLE, Sub-GHz, LoRa"),
            ("Tools:", "ESP32, Arduino IDE, PlatformIO, VSCode"),
            ("Languages:", "C++, C, Python, TypeScript")]:
        body.append(leader(y, label, value))
        y += 31
    y += 14
    body.append(section(y, "Contact"))
    y += 33
    for label, value in [
            ("Email:", "muhammadnabin.dev@gmail.com"),
            ("Web:", "not available yet"),
            ("YouTube:", "@TheTechMortal"),
            ("Instagram:", "@naabin.__"),
            ("Facebook:", "@muhammadnabinn")]:
        body.append(leader(y, label, value))
        y += 31
    y += 14
    body.append(section(y, "GitHub Stats"))
    y += 33
    mid = 725
    contrib = stats["contributed"]
    body.append(leader(y, "Repos:", fmt(stats["repos"]), xr=515)
                + text(527, y, "{Contributed:" if isinstance(contrib, int)
                       else "Contributed:", ORANGE)
                + text(527 + 14 * CW, y,
                       fmt(contrib) + ("}" if isinstance(contrib, int) else ""),
                       WHITE)
                + leader(y, "Stars:", fmt(stats["stars"]), x=mid))
    y += 31
    body.append(leader(y, "Commits:", fmt(stats["commits"]), xr=705)
                + leader(y, "Followers:", fmt(stats["followers"]), x=mid))

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Muhammad Nabin — The Tech Mortal. Robotics, Aviation and Embedded Systems Researcher, Dhaka, Bangladesh">
<title>Muhammad Nabin — The Tech Mortal</title>
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#0a140e"/><stop offset="0.5" stop-color="#07100c"/><stop offset="1" stop-color="#0b1210"/>
  </linearGradient>
  <radialGradient id="glowL" cx="0.2" cy="0.52" r="0.42">
    <stop offset="0" stop-color="{ORANGE}" stop-opacity="0.30"/><stop offset="0.6" stop-color="{ORANGE}" stop-opacity="0.10"/><stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="glowR" cx="0.88" cy="0.08" r="0.45">
    <stop offset="0" stop-color="{CYAN}" stop-opacity="0.16"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="vig" cx="0.5" cy="0.5" r="0.75">
    <stop offset="0.62" stop-color="#000000" stop-opacity="0"/><stop offset="1" stop-color="#000000" stop-opacity="0.45"/>
  </radialGradient>
  <pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse">
    <rect width="4" height="1.4" fill="#000000" opacity="0.17"/>
  </pattern>
  <linearGradient id="scanbar" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{CYAN}" stop-opacity="0"/>
    <stop offset="0.5" stop-color="{CYAN}" stop-opacity="0.14"/>
    <stop offset="1" stop-color="{CYAN}" stop-opacity="0"/>
  </linearGradient>
  <clipPath id="panel"><rect width="{W}" height="{H}" rx="16"/></clipPath>
  <clipPath id="photo"><rect x="42" y="165" width="360" height="480" rx="18"/></clipPath>
</defs>
<g clip-path="url(#panel)">
  <rect width="{W}" height="{H}" fill="url(#bg)"/>
  {major}
  {minor}
  {nodes}
  <rect width="{W}" height="{H}" fill="url(#glowL)"/>
  <rect width="{W}" height="{H}" fill="url(#glowR)"/>
  <rect x="34" y="157" width="376" height="496" rx="22" fill="{ORANGE}" opacity="0.14"/>
  {frames}
  <rect x="42" y="165" width="360" height="480" rx="18" fill="none" stroke="{ORANGE}" stroke-opacity="0.65" stroke-width="1.6"/>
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
    for path in (OUT, LEGACY):
        with open(path, "w") as f:
            f.write(svg)
    print("hero-green-v5.svg bytes", len(svg), "height", H, "last text y", y)




if __name__ == "__main__":
    build(fetch_stats())
