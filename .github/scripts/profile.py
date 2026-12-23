"""Refresh the profile from public project data. Requires only Python 3.10+."""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
import json
from math import cos, sin, radians
import os
from pathlib import Path
import re
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

OWNER = "amalbijoy"
ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"
START = "<!-- top-projects:start -->"
END = "<!-- top-projects:end -->"
PROJECT_ICONS = {
    "OS": "🖥️", "TerminalX": "💻", "AI_Chatbot": "🤖", "Password-Cracker": "🔐",
    "Diabetes-Prediction-ML": "🩺", "Precedent": "📋", "bobship": "🚢", "Games": "🎮",
    "NeoEdit": "📝", "Student-Registration": "🎓",
    "DSA": "🧩", "AutoTap": "🖱️", "CalcPro": "🧮", "WebMiner": "🔎",
    "RecycleRadar": "♻️", "SmartPark": "🅿️", "Farm2Table": "🌾",
}


def pages(path, **params):
    """Read all pages. Errors abort the run before publishing partial data."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-cards"}
    if token := os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    page = 1
    while True:
        query = urlencode(dict(params, per_page=100, page=page))
        req = Request(f"https://api.github.com/{path}?{query}", headers=headers)
        with urlopen(req, timeout=30) as response:
            rows = json.load(response)
            if not isinstance(rows, list):
                raise ValueError("Expected a GitHub API list")
            yield from rows
            if 'rel="next"' not in response.headers.get("Link", ""):
                return
        page += 1


def weekly_totals(weeks, today):
    """Return the last 12 complete Monday–Sunday weeks, oldest first."""
    days = {}
    for week in weeks:
        for entry in week["contributionDays"]:
            day = date.fromisoformat(entry["date"])
            count = entry["contributionCount"]
            if day in days or not isinstance(count, int) or count < 0:
                raise ValueError(f"Invalid calendar entry for {day}")
            days[day] = count
    monday = today - timedelta(days=today.weekday())
    result = []
    for n in range(12, 0, -1):
        start = monday - timedelta(weeks=n)
        # A missing day is an incomplete response, never a zero contribution count.
        total = sum(days[start + timedelta(days=d)] for d in range(7))
        result.append((start, total))
    return result


def public_activity():
    """Count public PRs and issues, then deduplicate repositories across contribution types."""
    query = """
    query ProfileActivity($owner: String!, $prs: String!, $issues: String!) {
      pulls: search(type: ISSUE, query: $prs, first: 1) { issueCount }
      tickets: search(type: ISSUE, query: $issues, first: 1) { issueCount }
      user(login: $owner) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount } }
          }
          commits: commitContributionsByRepository(maxRepositories: 100) { repository { id isPrivate } }
          issues: issueContributionsByRepository(maxRepositories: 100) { repository { id isPrivate } }
          pulls: pullRequestContributionsByRepository(maxRepositories: 100) { repository { id isPrivate } }
          reviews: pullRequestReviewContributionsByRepository(maxRepositories: 100) { repository { id isPrivate } }
          created: repositoryContributions(first: 100) {
            nodes { repository { id isPrivate } }
            pageInfo { hasNextPage }
          }
        }
      }
    }
    """
    variables = {"owner": OWNER, "prs": f"author:{OWNER} is:pr is:public",
                 "issues": f"author:{OWNER} is:issue is:public"}
    data = json.dumps({"query": query, "variables": variables}).encode()
    request = Request("https://api.github.com/graphql", data=data, headers={
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        "Content-Type": "application/json", "User-Agent": "profile-cards",
    })
    with urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors"):
        raise ValueError("; ".join(e["message"] for e in result["errors"]))
    info = result["data"]
    year = info["user"]["contributionsCollection"]
    groups = [year[key] for key in ("commits", "issues", "pulls", "reviews")]
    if year["created"]["pageInfo"]["hasNextPage"] or any(len(g) >= 100 for g in groups):
        raise ValueError("Contribution data may be truncated. Check the repository limits.")
    groups.append(year["created"]["nodes"])
    ids = {entry["repository"]["id"] for group in groups for entry in group
           if entry and entry.get("repository") and not entry["repository"]["isPrivate"]}
    calendar = year["contributionCalendar"]
    trend = weekly_totals(calendar["weeks"], datetime.now(timezone.utc).date())
    return (info["pulls"]["issueCount"], info["tickets"]["issueCount"],
            calendar["totalContributions"], len(ids), trend)


def projects():
    for repo in pages(f"users/{OWNER}/repos", type="owner", sort="full_name"):
        name = repo["name"]
        if (repo["private"] or repo["visibility"] != "public" or name.lower() == OWNER
                or repo["owner"]["login"].lower() != OWNER):
            continue
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise ValueError("Unexpected repository name")
        # Newly pushed repositories can have a default branch before their size updates.
        project = f"repos/{OWNER}/{quote(name)}"
        if repo["size"] == 0 and not any(
            branch["name"] == repo["default_branch"] for branch in pages(f"{project}/branches")
        ):
            continue
        commits = pages(f"{project}/commits", author=OWNER)
        yield dict(name=name, fork=repo["fork"], language=repo["language"],
                   stars=repo["stargazers_count"], forks=repo["forks_count"],
                   commits=sum(1 for _ in commits))


BLUE, MINT, GOLD, LILAC = "#71bdff", "#5bdbb0", "#f8c564", "#c4a3ff"
FG, MUTED, LINE = "#edf3fa", "#a7b7cd", "#303b4b"
ICONS = {
    "activity": "M2 12h5l3-8 4 16 3-8h5",
    "code": "M7 6l-6 6 6 6m10-12 6 6-6 6M14 3l-4 18",
    "book": "M5 20V5a2 2 0 012-2h12v14H7a2 2 0 000 4h12v-4M9 7h6M9 11h4",
    "commit": "M1 12h6m10 0h6M7 12a5 5 0 1 0 10 0 5 5 0 1 0-10 0",
    "star": "M12 2l3.1 6.4 7.1 1-5.2 5 1.2 7-6.2-3.3-6.2 3.3 1.2-7-5.2-5 7.1-1z",
    "fork": ("M4 5a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M15 5a2.5 2.5 0 1 0 5 0 "
             "2.5 2.5 0 1 0-5 0M9.5 19a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0"
             "M6.5 7.5v2a2.5 2.5 0 002.5 2.5h6a2.5 2.5 0 002.5-2.5v-2M12 12v4.5"),
}


def icon(name, x, y, color, scale=1):
    return (f'<path d="{ICONS[name]}" transform="translate({x} {y}) scale({scale})" '
            f'fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" '
            'stroke-linejoin="round"/>')


def label(x, y, value, size=16, color=FG, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')


def svg(title, w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}">\n'
            f'<title>{escape(title)}</title>\n'
            '<g font-family="Segoe UI, Ubuntu, Arial, sans-serif">\n'
            + "\n".join(body) + "\n</g>\n</svg>\n")


def card(title, symbol, accent):
    return [
        f'<rect x=".5" y=".5" width="419" height="231" rx="15" fill="#101722" stroke="{LINE}"/>',
        icon(symbol, 22, 19, accent),
        label(57, 38, title, 20, FG, 650),
        f'<path d="M22 57h376" stroke="{LINE}"/>',
    ]


def statistics(total, commits, stars, forks):
    rows = [("book", BLUE, "Public projects", total), ("commit", MINT, "Authored commits", commits),
            ("star", GOLD, "Stars on original projects", stars), ("fork", LILAC, "Forks of original projects", forks)]
    body = card("GitHub statistics", "activity", MINT)
    for i, (symbol, color, caption, count) in enumerate(rows):
        y = 90 + 38 * i
        body += [icon(symbol, 24, y - 16, color, .82), label(56, y, caption),
                 label(395, y, f"{count:,}", 19, color, 700, "end")]
    return svg(", ".join(f"{name}: {n}" for _, _, name, n in rows), 420, 232, body)


def timeline(weeks):
    """Plot weekly GitHub contributions using a zero baseline and exact point labels."""
    first, last = weeks[0][0], weeks[-1][0] + timedelta(days=6)
    start = first.strftime("%d %b %Y" if first.year != last.year else "%d %b")
    span = f"{start} – {last:%d %b %Y}"
    total = sum(n for _, n in weeks)
    peak = max(1, max(n for _, n in weeks))
    points = [(54 + 68 * i, 332 - round(112 * n / peak)) for i, (_, n) in enumerate(weeks)]
    coords = " ".join(f"{x},{y}" for x, y in points)
    body = [
        '<defs><linearGradient id="trend" gradientUnits="userSpaceOnUse" x1="54" x2="802">'
        f'<stop stop-color="{BLUE}"/><stop offset=".5" stop-color="{MINT}"/>'
        f'<stop offset="1" stop-color="{LILAC}"/></linearGradient>'
        '<linearGradient id="wash" gradientUnits="userSpaceOnUse" x2="0" y1="220" y2="332">'
        f'<stop stop-color="{MINT}" stop-opacity=".23"/>'
        f'<stop offset="1" stop-color="{BLUE}" stop-opacity=".025"/></linearGradient></defs>',
        f'<rect x="4.5" y="132.5" width="847" height="244" rx="15" fill="#101722" stroke="{LINE}"/>',
        icon("activity", 26, 151, MINT),
        label(61, 170, "Weekly contributions", 20, FG, 650),
        label(830, 169, f"{total:,} total   ·   {span}", 16, MUTED, 500, "end"),
        f'<path d="M28 192H828M28 332H828" stroke="{LINE}"/>',
        f'<path d="M28 220H828M28 276H828" stroke="{LINE}" stroke-dasharray="3 6"/>',
        f'<polygon points="54,332 {coords} 802,332" fill="url(#wash)"/>',
        f'<polyline points="{coords}" fill="none" stroke="url(#trend)" stroke-width="3" '
        'stroke-linecap="round" stroke-linejoin="round"/>',
    ]
    for (day, count), (x, y) in zip(weeks, points):
        color = LILAC if x == points[-1][0] else MINT
        body += [
            f'<circle cx="{x}" cy="{y}" r="5" fill="{color}" stroke="#101722" stroke-width="2"/>',
            '<g stroke="#101722" stroke-width="4" paint-order="stroke" stroke-linejoin="round">'
            + label(x, y - 12, f"{count:,}", 16, FG, 650, "middle") + '</g>',
            label(x, 359, f"{day.day} {day:%b}", 14, MUTED, 400, "middle"),
        ]
    description = f"{span}. Weekly contributions by start date. " + ", ".join(
        f"{day:%d %b}: {n}" for day, n in weeks)
    return body, description


def activity(pulls, issues, contributions, repositories, weeks):
    """Pair the lifetime totals with the rolling year, keeping the periods visible."""
    body = []
    groups = [
        ("All time", "Pull requests", pulls, "Issues opened", issues, BLUE, LILAC),
        ("Past 12 months", "Contributions", contributions, "Repositories", repositories, MINT, GOLD),
    ]
    for i, (title, first, n, second, m, left, right) in enumerate(groups):
        x = 4 + i * 428
        body += [
            f'<rect x="{x+.5}" y=".5" width="419" height="117" rx="15" fill="#101722" stroke="{LINE}"/>',
            label(x + 210, 27, title, 16, FG, 600, "middle"),
            f'<path d="M{x+210} 42v58" stroke="{LINE}"/>',
            label(x + 105, 69, f"{n:,}", 27, left, 700, "middle"),
            label(x + 315, 69, f"{m:,}", 27, right, 700, "middle"),
            label(x + 105, 95, first, 16, MUTED, 400, "middle"),
            label(x + 315, 95, second, 16, MUTED, 400, "middle"),
        ]
    chart, description = timeline(weeks)
    return svg(f"All time: {pulls} public pull requests, {issues} public issues. "
               f"Past 12 months: {contributions} contributions, {repositories} public repositories. "
               + description, 856, 377, body + chart)


def languages(counts):
    ranked = sorted(counts.items(), key=lambda p: (-p[1], p[0]))
    if len(ranked) > 5:
        ranked = ranked[:4] + [("Other", sum(n for _, n in ranked[4:]))]
    total = sum(counts.values())
    colors = {"Python": BLUE, "HTML": "#ff946a", "Assembly": MINT, "Java": LILAC, "JavaScript": GOLD}
    fallback = [c for c in (BLUE, "#ff946a", MINT, LILAC, GOLD) if c not in
                [colors.get(name) for name, _ in ranked]]
    body = card("Most-used languages", "code", BLUE)
    if not total:
        body.append(label(210, 140, "No primary languages yet", 16, MUTED, 400, "middle"))
    angle = -90
    for i, (lang, n) in enumerate(ranked):
        color = colors.get(lang) or fallback.pop()
        span = 360 * n / total
        gap = min(1.4, span * .12)
        a, b = radians(angle + gap), radians(angle + span - gap)
        arc = (f'M{96+58*cos(a):.3f} {143+58*sin(a):.3f} A58 58 0 {int(b-a>radians(180))} 1 '
               f'{96+58*cos(b):.3f} {143+58*sin(b):.3f}')
        angle += span
        y = 149 + 30 * (i - (len(ranked) - 1) / 2)
        short = lang if len(lang) <= 15 else lang[:14] + "…"
        body += [f'<path d="{arc}" stroke="{color}" stroke-width="16" fill="none"/>',
                 f'<circle cx="197" cy="{y-6}" r="5" fill="{color}"/>',
                 label(212, y, short), label(394, y, n, 16, color, 700, "end")]
    if total:
        body += [label(96, 144, total, 29, FG, 700, "middle"),
                 label(96, 164, "projects", 13, MUTED, 400, "middle")]
    return svg("Primary languages by project. " + ", ".join(f"{k}: {v}" for k,v in ranked), 420, 232, body)


def trophies(commits, originals, stars, languages):
    """Display earned milestones, not an invented GitHub rank."""
    criteria = [(commits, [1, 10, 50, 100, 250, 500, 1000, 2500, 5000], "Commits", GOLD),
                (originals, [1, 5, 10, 20, 35, 50, 100], "Original projects", BLUE),
                (stars, [1, 5, 10, 25, 50, 100, 250, 500], "Stars earned", MINT),
                (languages, [1, 3, 5, 8, 10, 15, 20], "Languages", LILAC)]
    body, titles = [], []
    for i, (count, steps, caption, color) in enumerate(criteria):
        tier = max((v for v in steps if v <= count), default=0)
        cx = 107 + 214 * i
        amount = f"{tier:,}+" if tier else "—"
        titles.append(f"{caption}: {amount}")
        body += [
            f'<rect x="{cx-101}" y="1" width="202" height="130" rx="14" fill="#101722" stroke="{LINE}"/>',
            f'<g transform="translate({cx},36)" fill="{color}">',
            '<circle r="26" opacity=".09"/>',
            '<path d="M-12-14H12L10-3Q9 7 0 8Q-9 7-10-3Z"/>',
            f'<path d="M-11-10H-18Q-18 2-8 2M11-10H18Q18 2 8 2M0 7V14M-7 15H7" '
            f'fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>',
            '<path d="M0-10L1.8-6.2L6-5.5L3-2.6L3.7 1.6L0-.4L-3.7 1.6L-3-2.6L-6-5.5L-1.8-6.2Z" fill="#101722"/>',
            '<path d="M-36-8l1.4 3L-31-4l-3.6 1L-36 0l-1.4-3L-41-4l3.6-1Z'
            'M36 2l1.4 3L41 6l-3.6 1L36 10l-1.4-3L31 6l3.6-1Z"/></g>',
            label(cx, 88, amount, 25, color, 700, "middle"),
            label(cx, 113, caption, 16, FG, 500, "middle")]
    return svg("Project milestones. " + ", ".join(titles), 856, 132, body)


def ranking(repos):
    lines = ["| Repository | Primary language | Authored commits |", "| :-- | :-- | --: |"]
    top = sorted((r for r in repos if r["commits"]), key=lambda r: (-r["commits"], r["name"].lower()))
    for r in top[:5]:
        name = r["name"]
        url = f"https://github.com/{OWNER}/{name}"
        fork = " (fork)" if r["fork"] else ""
        history = f"{url}/commits?author={OWNER}"
        title = f'{PROJECT_ICONS.get(name, "📦")} [{name}]({url})'
        if name == "Password-Cracker":
            title += " (research only)"
        lines.append(f'| {title}{fork} | {r["language"] or "—"} | [{r["commits"]:,}]({history}) |')
    return "\n".join(lines)


def render(repos):
    if not repos or len({r["name"] for r in repos}) != len(repos):
        raise ValueError("Incomplete data or duplicate repositories")
    originals = [r for r in repos if not r["fork"]]
    langs = Counter(r["language"] for r in repos if r["language"])
    commits = sum(r["commits"] for r in repos)
    stars = sum(r["stars"] for r in originals)
    forks = sum(r["forks"] for r in originals)
    return {
        "statistics.svg": statistics(len(repos), commits, stars, forks),
        "languages.svg": languages(langs),
        "trophies.svg": trophies(commits, len(originals), stars, len(langs)),
    }


def write(repos, totals):
    readme = ROOT / "README.md"
    src = readme.read_text(encoding="utf-8")
    if src.count(START) != 1 or src.count(END) != 1 or src.index(END) < src.index(START):
        raise ValueError("Check top-projects markers in README.md")
    updated = src[:src.index(START)] + START + "\n\n" + ranking(repos) + "\n\n" + src[src.index(END):]
    cards = render(repos)
    cards["activity.svg"] = activity(*totals)
    ASSETS.mkdir(exist_ok=True)
    for file, payload in cards.items():
        (ASSETS / file).write_text(payload, encoding="utf-8")
    readme.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    write(list(projects()), public_activity())
