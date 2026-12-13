"""Generate GitHub profile cards (stats, top languages, activity graph) as SVGs.

Runs in GitHub Actions with the built-in GITHUB_TOKEN and writes the cards to
dist/, which the workflow publishes to the `output` branch next to the snake.
Only the standard library is used, so the job needs no installs.

Usage: python scripts/profile_cards.py <github-user> <out-dir>
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import urllib.request
from html import escape

# Tokyo Night palette, matching the streak card on the profile.
BG = "#1a1b27"
TITLE = "#70a5fd"
TEXT = "#38bdae"
MUTED = "#a9b1d6"
ICON = "#bf91f3"
GRID = "#2a2e45"

FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Sans-Serif"

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, ISSUE]) { totalCount }
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def graphql(token: str, variables: dict) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.load(resp)
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload["data"]["user"]


def fetch(login: str, token: str) -> dict:
    user, repos, cursor = None, [], None
    while True:
        page = graphql(token, {"login": login, "cursor": cursor})
        user = user or page
        repos += page["repositories"]["nodes"]
        info = page["repositories"]["pageInfo"]
        if not info["hasNextPage"]:
            break
        cursor = info["endCursor"]
    user["repo_nodes"] = repos
    return user


def summarise(user: dict) -> dict:
    cc = user["contributionsCollection"]
    langs: dict[str, list] = {}
    for repo in user["repo_nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            entry = langs.setdefault(name, [0, edge["node"]["color"] or "#858585"])
            entry[0] += edge["size"]
    days = [d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    return {
        "name": user.get("name") or "",
        "stars": sum(r["stargazerCount"] for r in user["repo_nodes"]),
        "repos": user["repositories"]["totalCount"],
        "followers": user["followers"]["totalCount"],
        "contributions": cc["contributionCalendar"]["totalContributions"],
        "commits": cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        "prs": cc["totalPullRequestContributions"],
        "issues": cc["totalIssueContributions"],
        "contributed_to": user["repositoriesContributedTo"]["totalCount"],
        "languages": sorted(langs.items(), key=lambda kv: kv[1][0], reverse=True),
        "days": days,
    }


def card(width: int, height: int, title: str, body: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">
<title>{escape(title)}</title>
<style>
  .title {{ font: 600 18px {FONT}; fill: {TITLE}; }}
  .label {{ font: 600 14px {FONT}; fill: {TEXT}; }}
  .value {{ font: 700 14px {FONT}; fill: {MUTED}; }}
  .small {{ font: 400 11px {FONT}; fill: {MUTED}; }}
  .fade {{ opacity: 0; animation: fade .6s ease-in-out forwards; }}
  @keyframes fade {{ to {{ opacity: 1; }} }}
</style>
<rect x="0.5" y="0.5" rx="6" width="{width - 1}" height="{height - 1}" fill="{BG}"/>
<text x="25" y="35" class="title">{escape(title)}</text>
{body}
</svg>
"""


ICONS = {
    # 16x16 Octicons paths
    "star": "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z",
    "commit": "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z",
    "pr": "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354Z",
    "issue": "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Z M8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z",
    "repo": "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8ZM5 12.25a.25.25 0 0 1 .25-.25h3.5a.25.25 0 0 1 .25.25v3.25a.25.25 0 0 1-.4.2l-1.45-1.087a.249.249 0 0 0-.3 0L5.4 15.7a.25.25 0 0 1-.4-.2Z",
    "graph": "M1.5 1.75V13.5h13.75a.75.75 0 0 1 0 1.5H.75a.75.75 0 0 1-.75-.75V1.75a.75.75 0 0 1 1.5 0Zm14.28 2.53-5.25 5.25a.75.75 0 0 1-1.06 0L7 7.06 4.28 9.78a.751.751 0 0 1-1.042-.018.751.751 0 0 1-.018-1.042l3.25-3.25a.75.75 0 0 1 1.06 0L10 7.94l4.72-4.72a.751.751 0 0 1 1.042.018.751.751 0 0 1 .018 1.042Z",
    "people": "M2 5.5a3.5 3.5 0 1 1 5.898 2.549 5.508 5.508 0 0 1 3.034 4.084.75.75 0 1 1-1.482.235 4 4 0 0 0-7.9 0 .75.75 0 0 1-1.482-.236A5.507 5.507 0 0 1 3.102 8.05 3.493 3.493 0 0 1 2 5.5ZM11 4a3.001 3.001 0 0 1 2.22 5.018 5.01 5.01 0 0 1 2.56 3.012.749.749 0 0 1-.885.954.752.752 0 0 1-.549-.514 3.507 3.507 0 0 0-2.522-2.372.75.75 0 0 1-.574-.73v-.352a.75.75 0 0 1 .416-.672A1.5 1.5 0 0 0 11 5.5.75.75 0 0 1 11 4Zm-5.5-.5a2 2 0 1 0-.001 3.999A2 2 0 0 0 5.5 3.5Z",
}


def fmt(n: int) -> str:
    return f"{n / 1000:.1f}k" if n >= 10000 else f"{n:,}"


def stats_card(s: dict) -> str:
    year = dt.date.today().year
    rows = [
        ("graph", "Contributions (last year)", s["contributions"]),
        ("commit", "Commits (last year)", s["commits"]),
        ("pr", "Pull requests", s["prs"]),
        ("issue", "Issues", s["issues"]),
        ("repo", "Public repositories", s["repos"]),
        ("star", "Stars earned", s["stars"]),
        ("people", "Contributed to", s["contributed_to"]),
    ]
    body = []
    for i, (icon, label, value) in enumerate(rows):
        y = 62 + i * 25
        body.append(
            f'<g class="fade" style="animation-delay:{150 + i * 120}ms" transform="translate(25,{y})">'
            f'<path transform="translate(0,-12)" fill="{ICON}" d="{ICONS[icon]}"/>'
            f'<text x="26" y="0" class="label">{label}:</text>'
            f'<text x="245" y="0" class="value">{fmt(value)}</text></g>'
        )
    first = (s["name"] or "My").split()[0].title()
    return card(400, 245, f"{first}'s GitHub Stats", "\n".join(body))


def langs_card(s: dict, top: int = 8) -> str:
    langs = s["languages"][:top]
    total = sum(size for _, (size, _) in langs) or 1
    width, bar_w = 400, 350
    x, segs = 25, []
    for name, (size, color) in langs:
        w = bar_w * size / total
        segs.append(f'<rect x="{x:.2f}" y="50" width="{w:.2f}" height="8" fill="{color}"/>')
        x += w
    rows = []
    for i, (name, (size, color)) in enumerate(langs):
        col, row = i % 2, i // 2
        rows.append(
            f'<g class="fade" style="animation-delay:{150 + i * 100}ms" transform="translate({25 + col * 180},{84 + row * 24})">'
            f'<circle cx="5" cy="-4" r="5" fill="{color}"/>'
            f'<text x="16" y="0" class="small" style="font-size:12px">{escape(name)} {100 * size / total:.1f}%</text></g>'
        )
    height = 84 + ((len(langs) + 1) // 2) * 24
    body = (
        '<clipPath id="bar"><rect x="25" y="50" width="350" height="8" rx="4"/></clipPath>'
        f'<g clip-path="url(#bar)">{"".join(segs)}</g>' + "".join(rows)
    )
    return card(width, height, "Most Used Languages", body)


def activity_card(s: dict, n_days: int = 31) -> str:
    days = s["days"][-n_days:]
    counts = [d["contributionCount"] for d in days]
    width, height = 1000, 300
    left, right, top, bottom = 60, 30, 60, 250
    peak = max(max(counts), 1)
    step = (width - left - right) / max(len(counts) - 1, 1)
    pts = [(left + i * step, bottom - (c / peak) * (bottom - top)) for i, c in enumerate(counts)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"{left},{bottom} {line} {pts[-1][0]:.1f},{bottom}"
    grid, labels = [], []
    for k in range(5):
        y = bottom - k * (bottom - top) / 4
        grid.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" stroke="{GRID}"/>')
        labels.append(f'<text x="{left - 10}" y="{y + 4:.1f}" class="small" text-anchor="end">{round(peak * k / 4)}</text>')
    for i, d in enumerate(days):
        if i % 5 == 0 or i == len(days) - 1:
            day = dt.date.fromisoformat(d["date"])
            labels.append(
                f'<text x="{pts[i][0]:.1f}" y="{bottom + 22}" class="small" text-anchor="middle">{day.strftime("%b %d")}</text>'
            )
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{ICON}"/>' for x, y in pts)
    body = (
        '<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{TITLE}" stop-opacity=".45"/><stop offset="1" stop-color="{TITLE}" stop-opacity="0"/>'
        "</linearGradient></defs>"
        + "".join(grid)
        + f'<polygon points="{area}" fill="url(#g)"/>'
        + f'<polyline points="{line}" fill="none" stroke="{TITLE}" stroke-width="2.5" stroke-linejoin="round"/>'
        + dots
        + "".join(labels)
        + f'<text x="{width - right}" y="35" class="small" text-anchor="end">{sum(counts)} contributions in the last {len(days)} days</text>'
    )
    return card(width, height, "Contribution Activity", body)


def main() -> None:
    login, out = sys.argv[1], sys.argv[2]
    token = os.environ["GITHUB_TOKEN"]
    s = summarise(fetch(login, token))
    os.makedirs(out, exist_ok=True)
    for name, svg in (
        ("stats.svg", stats_card(s)),
        ("top-langs.svg", langs_card(s)),
        ("activity.svg", activity_card(s)),
    ):
        with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
            fh.write(svg)
    print(json.dumps({k: v for k, v in s.items() if k not in ("days", "languages")}))
    print("top languages:", [name for name, _ in s["languages"][:8]])


if __name__ == "__main__":
    main()
