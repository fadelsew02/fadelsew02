#!/usr/bin/env python3
"""Génère assets/stats.svg : une carte d'activité GitHub 100 % auto-hébergée.

Aucune dépendance externe (stdlib uniquement). Les données viennent de l'API
GitHub, avec le GITHUB_TOKEN fourni par GitHub Actions.

Usage :
    GITHUB_TOKEN=... python scripts/generate_stats.py <login> [sortie.svg]
    python scripts/generate_stats.py --mock data.json [sortie.svg]   # test local
"""
import json
import os
import sys
import urllib.request
from collections import Counter
from html import escape

API = "https://api.github.com"

# Couleurs des langages (extrait de GitHub Linguist) ; gris par défaut.
LANG_COLORS = {
    "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "Python": "#3572A5",
    "PHP": "#4F5D95", "Java": "#b07219", "Ruby": "#701516", "C++": "#f34b7d",
    "C": "#7d7d7d", "HTML": "#e34c26", "CSS": "#8b5cf6", "Vue": "#41b883",
    "Shell": "#89e051", "Jupyter Notebook": "#DA5B0B", "Pug": "#a86454",
    "Blade": "#f7523f",
}


def _request(url, token, data=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-stats"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def fetch(login, token):
    user = _request(f"{API}/users/{login}", token)

    repos, page = [], 1
    while True:
        chunk = _request(f"{API}/users/{login}/repos?per_page=100&type=owner&page={page}", token)
        repos += chunk
        if len(chunk) < 100:
            break
        page += 1

    # Le GITHUB_TOKEN d'Actions ne voit que l'activité publique : le total serait
    # très inférieur à celui du profil. On ne l'affiche qu'avec un jeton perso
    # (secret STATS_TOKEN, portée read:user) qui voit aussi les contributions privées.
    contributions = None
    token = os.environ.get("STATS_TOKEN")
    if token:
        query = """query($login:String!){user(login:$login){
          contributionsCollection{contributionCalendar{totalContributions}}}}"""
        res = _request(f"{API}/graphql", token, {"query": query, "variables": {"login": login}})
        contributions = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]

    own = [r for r in repos if not r["fork"]]
    return {
        "login": login,
        "repos": user["public_repos"],
        "followers": user["followers"],
        "stars": sum(r["stargazers_count"] for r in own),
        "contributions": contributions,
        "languages": dict(Counter(r["language"] for r in own if r["language"])),
    }


def render(d):
    langs = sorted(d["languages"].items(), key=lambda kv: -kv[1])
    total = sum(n for _, n in langs) or 1
    top = langs[:6]
    shown = sum(n for _, n in top)
    if total - shown > 0:
        top.append(("Autres", total - shown))

    stats = [
        ("Contributions · 12 mois", d["contributions"], "#22d3ee"),
        ("Dépôts publics", d["repos"], "#818cf8"),
        ("Langages pratiqués", len(d["languages"]), "#34d399"),
        ("Étoiles reçues", d["stars"], "#fbbf24"),
        ("Abonnés", d["followers"], "#f472b6"),
    ]
    # on masque ce qui est vide : mieux vaut 4 chiffres flatteurs que 6 dont des zéros
    stats = [s for s in stats if s[1]][:4]

    W, H = 840, 230
    out = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Statistiques GitHub de {escape(d['login'])}">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#07111f"/><stop offset="1" stop-color="#0b2a38"/>
    </linearGradient>
    <clipPath id="bar"><rect x="440" y="62" width="360" height="12" rx="6"/></clipPath>
  </defs>
  <rect width="{W}" height="{H}" rx="18" fill="url(#bg)"/>
  <rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="17.5" fill="none" stroke="#22d3ee" stroke-opacity="0.25"/>
  <g font-family="'Segoe UI','Helvetica Neue',Arial,sans-serif">
  <text x="36" y="44" font-size="17" font-weight="700" fill="#e6fbff">Activité GitHub</text>
  <text x="440" y="44" font-size="17" font-weight="700" fill="#e6fbff">Langages principaux</text>
  <text x="800" y="44" font-size="11" text-anchor="end" fill="#7aa3b0">par nombre de dépôts</text>''']

    # colonne gauche : chiffres clés (grille 2×2)
    for i, (label, value, color) in enumerate(stats):
        x = 36 + (i % 2) * 190
        y = 98 + (i // 2) * 62
        out.append(
            f'  <text x="{x}" y="{y}" font-size="34" font-weight="800" fill="{color}">{value:,}'.replace(",", " ")
            + f'<animate attributeName="opacity" from="0" to="1" dur="0.8s" begin="{i*0.15:.2f}s" fill="freeze"/></text>'
        )
        out.append(f'  <text x="{x}" y="{y+20}" font-size="12" fill="#9bc4d0">{escape(label)}</text>')

    # colonne droite : barre empilée + légende
    x = 440.0
    out.append('  <g clip-path="url(#bar)">')
    out.append('  <rect x="440" y="62" width="360" height="12" fill="#12303d"/>')
    for name, n in top:
        w = 360 * n / total
        color = LANG_COLORS.get(name, "#64748b") if name != "Autres" else "#475569"
        out.append(
            f'  <rect x="{x:.1f}" y="62" width="{w:.1f}" height="12" fill="{color}">'
            f'<animate attributeName="width" from="0" to="{w:.1f}" dur="1s" fill="freeze"/></rect>'
        )
        x += w
    out.append("  </g>")

    for i, (name, n) in enumerate(top):
        col, row = i % 2, i // 2
        lx = 440 + col * 190
        ly = 104 + row * 28
        color = LANG_COLORS.get(name, "#64748b") if name != "Autres" else "#475569"
        pct = 100 * n / total
        out.append(f'  <circle cx="{lx+5}" cy="{ly-4}" r="5" fill="{color}"/>')
        out.append(f'  <text x="{lx+18}" y="{ly}" font-size="13" fill="#d5eef4">{escape(name)}'
                   f'<tspan fill="#7aa3b0" dx="6">{pct:.0f} %</tspan></text>')

    out.append("  </g>\n</svg>\n")
    return "\n".join(out)


def main(argv):
    if len(argv) >= 3 and argv[1] == "--mock":
        data = json.load(open(argv[2]))
        dest = argv[3] if len(argv) > 3 else "assets/stats.svg"
    else:
        if len(argv) < 2:
            sys.exit(__doc__)
        data = fetch(argv[1], os.environ.get("GITHUB_TOKEN"))
        dest = argv[2] if len(argv) > 2 else "assets/stats.svg"
    svg = render(data)
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    with open(dest, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"{dest} écrit ({data['repos']} dépôts, {len(data['languages'])} langages)")


if __name__ == "__main__":
    main(sys.argv)
