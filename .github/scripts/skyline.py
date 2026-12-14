"""Render the last year of GitHub contributions as an isometric skyline SVG.

Writes dist/skyline.svg (light) and dist/skyline-dark.svg (dark).
Data comes from the GitHub GraphQL API (GITHUB_TOKEN), or from a
"YYYY-MM-DD count" file passed with --counts for local previews.
"""
import argparse, datetime as dt, json, os, urllib.request

QUERY = """query($login:String!){user(login:$login){contributionsCollection{
contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"""

THEMES = {
    "light": dict(text="#1f2328", muted="#59636e", empty=("#ebedf0", "#dfe3e8", "#d4d9df"),
                  ramp=[("#9be9a8", "#7fd18e", "#6bbd7a"), ("#40c463", "#32a852", "#2a9146"),
                        ("#30a14e", "#25843f", "#1f7035"), ("#216e39", "#19582d", "#144a26")]),
    "dark": dict(text="#e6edf3", muted="#8d96a0", empty=("#1c2128", "#161b22", "#12161c"),
                 ramp=[("#0e4429", "#0a3520", "#082b1a"), ("#006d32", "#005526", "#00461f"),
                       ("#26a641", "#1d8433", "#186d2a"), ("#39d353", "#2cae42", "#248f36")]),
}


def fetch(login):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    cal = json.load(urllib.request.urlopen(req))["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    return [[(d["date"], d["contributionCount"]) for d in w["contributionDays"]] for w in cal["weeks"]]


def from_counts(path):
    counts = {}
    for line in open(path):
        parts = line.split()
        if len(parts) == 2:
            counts[parts[1] if parts[0].isdigit() else parts[0]] = int(parts[0] if parts[0].isdigit() else parts[1])
    today = dt.date.today()
    start = today - dt.timedelta(days=364)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)  # back to Sunday
    weeks, day = [], start
    while day <= today:
        week = []
        for _ in range(7):
            if day <= today:
                week.append((day.isoformat(), counts.get(day.isoformat(), 0)))
            day += dt.timedelta(days=1)
        weeks.append(week)
    return weeks


def stats(weeks):
    days = [d for w in weeks for d in w]
    total = sum(c for _, c in days)
    best = max(days, key=lambda d: d[1])
    longest = run = 0
    for _, c in days:
        run = run + 1 if c else 0
        longest = max(longest, run)
    return total, best, longest


def render(weeks, theme):
    t = THEMES[theme]
    ux, uy, vx, vy = 11.0, 3.0, -6.0, 4.0   # week axis, day axis
    nonzero = sorted(c for w in weeks for _, c in w if c)
    top = nonzero[-1] if nonzero else 1
    ox, oy = 7 * -vx + 24, 56
    total, best, longest = stats(weeks)
    width = int(ox + len(weeks) * ux + 24)
    height = int(oy + len(weeks) * uy + 7 * vy + 16)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
           f'role="img" aria-label="{total} contributions in the last year, shown as a 3D skyline">',
           "<style>.c{animation:r .7s cubic-bezier(.2,.8,.2,1) both}"
           "@keyframes r{from{transform:translateY(14px);opacity:0}}"
           "@media (prefers-reduced-motion:reduce){.c{animation:none}}"
           f"text{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;fill:{t['muted']};font-size:11px}}"
           f".h{{fill:{t['text']};font-size:13px}}</style>"]
    cells = [(wi, di, c) for wi, w in enumerate(weeks) for di, (_, c) in enumerate(w)]
    cells.sort(key=lambda x: (x[0] * uy + x[1] * vy, x[0]))
    for wi, di, c in cells:
        px, py = ox + wi * ux + di * vx, oy + wi * uy + di * vy
        if c:
            lvl = min(3, int(4 * (c - 1) / max(top, 1)))
            h = 4 + 44 * (c / top) ** 0.6
            tf, ff, rf = t["ramp"][lvl]
        else:
            h, (tf, ff, rf) = 1.2, t["empty"]
        p = lambda x, y, z=0: f"{x:.1f},{y - z:.1f}"
        a, b, cc, d = (px, py), (px + ux, py + uy), (px + ux + vx, py + uy + vy), (px + vx, py + vy)
        delay = wi * 18 + di * 4
        out.append(f'<g class="c" style="animation-delay:{delay}ms">'
                   f'<polygon fill="{ff}" points="{p(*d, h)} {p(*cc, h)} {p(*cc)} {p(*d)}"/>'
                   f'<polygon fill="{rf}" points="{p(*b, h)} {p(*cc, h)} {p(*cc)} {p(*b)}"/>'
                   f'<polygon fill="{tf}" points="{p(*a, h)} {p(*b, h)} {p(*cc, h)} {p(*d, h)}"/></g>')
    bd = dt.date.fromisoformat(best[0]).strftime("%d %b")
    out.append(f'<text class="h" x="24" y="{height - 40}">{total} contributions in the last year</text>')
    out.append(f'<text x="24" y="{height - 22}">busiest day {bd} ({best[1]}) · longest streak {longest} day{"s" if longest != 1 else ""}</text>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", default=os.environ.get("GITHUB_REPOSITORY_OWNER", ""))
    ap.add_argument("--counts")
    ap.add_argument("--out", default="dist")
    args = ap.parse_args()
    weeks = from_counts(args.counts) if args.counts else fetch(args.login)
    os.makedirs(args.out, exist_ok=True)
    for name, theme in (("skyline.svg", "light"), ("skyline-dark.svg", "dark")):
        with open(os.path.join(args.out, name), "w") as f:
            f.write(render(weeks, theme))
