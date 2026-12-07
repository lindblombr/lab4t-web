#!/usr/bin/env python3
"""
Generate the central index.html for the lab4t-web site.

Layout: fixed navigation sidebar (nested menu) + main column.

Sidebar structure is declared in the manifest under `site.nav`:
  - title / children: [{title, href, note?}]  -> a collapsible group
  - note: "..." renders a "soon" chip on the child link
If `nav` is absent, a default is derived: Projects (filled from the synced
source list), Analysis (coming soon), Blog (coming soon), Games (coming soon).

Manifest `about` block (all optional):

    site:
      title: "lab4t.xyz"
      subtitle: "..."
      about:
        intro: "One or two sentences under the title."
        sections:
          - title: "What this lab is"
            body: "Paragraph text."
        hardware: "One-line infrastructure summary."

Each source lands in an index section by its manifest `section` field:
"projects" (default) renders under "Things I've built"; "analysis" renders
under its own Analysis section, which is omitted when no source uses it.

site.json shape (all fields optional):
    {
      "title": "Macaddy",
      "description": "Mac-native reverse proxy manager.",
      "href": "macaddy/",          # defaults to <name>/
      "icon": "macaddy/icon.png"   # optional, relative to site root
    }
"""

import argparse
import html
import json
import os
import sys

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<meta name="description" content="{meta_desc}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<style>
  /* ============================================================
     lab4t.xyz — central index
     Sidebar navigation (nested menu) + main column. Shares the
     design language of the project pages (Space Grotesk +
     JetBrains Mono, deep-navy ground, warm accent).
     ============================================================ */
  :root{{
    --bg-0:#0B1220;
    --bg-1:#101B30;
    --bg-2:#152441;
    --ink:#E9EFF5;
    --ink-dim:#A7B6C6;
    --ink-faint:#6E8093;
    --accent:#E8B04B;          /* warm lab-amber */
    --accent-hi:#F5C86E;
    --teal:#4FB8AE;
    --line:rgba(232,176,75,.16);
    --line-soft:rgba(167,182,198,.12);
    --card:rgba(21,36,65,.66);
    --radius:16px;
    --sidebar-w:264px;
    --font-display:"Space Grotesk",system-ui,-apple-system,sans-serif;
    --font-body:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
    --font-mono:"JetBrains Mono",ui-monospace,SFMono-Regular,Menlo,monospace;
  }}
  *{{margin:0;padding:0;box-sizing:border-box}}
  html{{scroll-behavior:smooth}}
  body{{font-family:var(--font-body);background:var(--bg-0);color:var(--ink);line-height:1.6;-webkit-font-smoothing:antialiased}}
  ::selection{{background:var(--accent);color:#141005}}
  a{{color:inherit;text-decoration:none}}

  /* ---------- sidebar ---------- */
  .sidebar{{
    position:fixed;top:0;left:0;bottom:0;width:var(--sidebar-w);z-index:60;
    background:rgba(13,21,38,.92);backdrop-filter:blur(14px);
    border-right:1px solid var(--line-soft);
    display:flex;flex-direction:column;overflow-y:auto;
  }}
  .sb-brand{{display:flex;align-items:center;gap:10px;padding:20px 22px 16px;border-bottom:1px solid var(--line-soft)}}
  .sb-brand .mark{{width:30px;height:30px;border-radius:8px;background:linear-gradient(135deg,var(--accent),var(--teal));flex:0 0 auto}}
  .sb-brand .name{{font-family:var(--font-display);font-weight:700;font-size:1.05rem;letter-spacing:.01em}}
  .sb-brand .tag{{font-family:var(--font-mono);font-size:.64rem;color:var(--ink-faint);letter-spacing:.12em;text-transform:uppercase}}
  .sb-nav{{padding:14px 12px;flex:1}}
  .sb-item{{display:block;margin-bottom:2px}}
  .sb-top{{
    display:flex;align-items:center;gap:10px;width:100%;text-align:left;
    font-family:var(--font-display);font-weight:600;font-size:.95rem;color:var(--ink);
    background:none;border:0;border-radius:10px;padding:10px 12px;cursor:pointer;
    transition:background .15s,color .15s;
  }}
  .sb-top:hover{{background:rgba(232,176,75,.08);color:var(--accent-hi)}}
  .sb-top .caret{{margin-left:auto;font-size:.7rem;color:var(--ink-faint);transition:transform .2s}}
  .sb-item.open .sb-top .caret{{transform:rotate(90deg)}}
  .sb-item.open > .sb-top{{color:var(--accent-hi)}}
  .sb-children{{
    list-style:none;margin:2px 0 8px;padding-left:14px;
    border-left:1px solid var(--line-soft);margin-left:20px;
    display:none;
  }}
  .sb-item.open .sb-children{{display:block}}
  .sb-children a{{
    display:block;font-size:.88rem;color:var(--ink-dim);padding:7px 12px;border-radius:8px;
    transition:color .15s,background .15s;
  }}
  .sb-children a:hover{{color:var(--accent-hi);background:rgba(232,176,75,.07)}}
  .sb-children a.soon{{color:var(--ink-faint);cursor:default;font-style:italic}}
  .sb-children a.soon:hover{{color:var(--ink-faint);background:none}}
  .chip{{
    font-family:var(--font-mono);font-size:.6rem;letter-spacing:.1em;text-transform:uppercase;
    color:var(--teal);border:1px solid rgba(79,184,174,.35);border-radius:999px;padding:2px 8px;
    margin-left:8px;vertical-align:1px;
  }}
  .sb-foot{{padding:16px 22px;border-top:1px solid var(--line-soft);font-family:var(--font-mono);font-size:.68rem;color:var(--ink-faint)}}
  .sb-foot a{{color:var(--ink-dim)}} .sb-foot a:hover{{color:var(--accent)}}

  /* hamburger (mobile) */
  .menu-btn{{
    display:none;position:fixed;top:14px;left:14px;z-index:70;
    width:42px;height:42px;border-radius:10px;border:1px solid var(--line-soft);
    background:rgba(13,21,38,.92);color:var(--ink);font-size:1.15rem;cursor:pointer;
    align-items:center;justify-content:center;
  }}
  .scrim{{display:none;position:fixed;inset:0;background:rgba(4,8,16,.6);z-index:55}}

  /* ---------- main ---------- */
  .main{{margin-left:var(--sidebar-w);min-height:100vh}}
  .wrap{{max-width:920px;margin:0 auto;padding:0 32px}}

  .hero{{position:relative;background:radial-gradient(1000px 460px at 82% -12%,rgba(79,184,174,.14),transparent 60%),radial-gradient(820px 420px at 4% 6%,rgba(232,176,75,.10),transparent 55%),linear-gradient(180deg,var(--bg-1) 0%,var(--bg-0) 82%);border-bottom:1px solid var(--line-soft);overflow:hidden}}
  .hero::after{{content:"";position:absolute;left:0;right:0;bottom:0;height:3px;background:repeating-linear-gradient(90deg,var(--accent) 0 30px,transparent 30px 62px);opacity:.28}}
  .hero-inner{{padding:84px 0 72px}}
  .eyebrow{{display:inline-flex;align-items:center;gap:8px;font-family:var(--font-mono);font-size:.76rem;letter-spacing:.15em;text-transform:uppercase;color:var(--accent);border:1px solid var(--line);border-radius:999px;padding:6px 14px;margin-bottom:22px}}
  .eyebrow .dot{{width:7px;height:7px;border-radius:50%;background:var(--teal);box-shadow:0 0 10px var(--teal)}}
  h1{{font-family:var(--font-display);font-weight:700;font-size:clamp(2.2rem,4.4vw,3.2rem);line-height:1.1;letter-spacing:-.015em;text-wrap:balance;margin-bottom:14px}}
  .sub{{font-size:1.1rem;color:var(--ink-dim);max-width:40rem}}
  .intro{{margin-top:18px;font-size:1.02rem;color:var(--ink-dim);max-width:44rem}}

  section{{padding:64px 0}}
  .kicker{{font-family:var(--font-mono);font-size:.76rem;letter-spacing:.16em;text-transform:uppercase;color:var(--teal);margin-bottom:12px}}
  h2{{font-family:var(--font-display);font-weight:700;font-size:clamp(1.5rem,2.8vw,2rem);line-height:1.15;letter-spacing:-.01em;margin-bottom:26px}}

  .about-grid{{display:grid;grid-template-columns:repeat(2,1fr);gap:18px}}
  .about-card{{background:var(--card);border:1px solid var(--line-soft);border-radius:var(--radius);padding:24px}}
  .about-card h3{{font-family:var(--font-display);font-size:1.04rem;font-weight:600;margin-bottom:8px;color:var(--accent-hi)}}
  .about-card p{{color:var(--ink-dim);font-size:.94rem}}

  .hw{{margin-top:22px;background:var(--card);border:1px solid var(--line-soft);border-left:3px solid var(--teal);border-radius:12px;padding:16px 20px;font-family:var(--font-mono);font-size:.84rem;color:var(--ink-dim)}}
  .hw strong{{color:var(--teal);font-weight:600}}

  .grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(15rem,1fr));gap:16px}}
  a.card{{display:block;padding:1.2rem 1.25rem;background:var(--card);border:1px solid var(--line-soft);border-radius:var(--radius);transition:border-color .15s,transform .15s}}
  a.card:hover{{border-color:var(--accent);transform:translateY(-2px)}}
  .card h3{{font-family:var(--font-display);font-size:1.08rem;font-weight:600;margin:0 0 .4rem}}
  .card p{{font-size:.9rem;color:var(--ink-dim);margin:0}}

  footer{{border-top:1px solid var(--line-soft);padding:36px 0;color:var(--ink-faint);font-size:.85rem}}
  .foot{{display:flex;gap:16px;flex-wrap:wrap;align-items:center}}
  .foot .sp{{margin-left:auto;font-family:var(--font-mono);font-size:.76rem}}

  @media (max-width:900px){{
    .sidebar{{transform:translateX(-100%);transition:transform .2s}}
    body.nav-open .sidebar{{transform:translateX(0)}}
    body.nav-open .scrim{{display:block}}
    .menu-btn{{display:flex}}
    .main{{margin-left:0}}
    .wrap{{padding:0 20px}}
    .hero-inner{{padding:88px 0 56px}}
    .about-grid{{grid-template-columns:1fr}}
  }}
</style>
</head>
<body>

<button class="menu-btn" id="menuBtn" aria-label="Toggle navigation">☰</button>
<div class="scrim" id="scrim"></div>

<aside class="sidebar" id="sidebar">
  <div class="sb-brand">
    <div class="mark"></div>
    <div>
      <div class="name">{title}</div>
      <div class="tag">home lab</div>
    </div>
  </div>
  <nav class="sb-nav">
{nav_html}
  </nav>
  <div class="sb-foot">fronted by <a href="macaddy/">Macaddy</a><br>generated from sources.yaml</div>
</aside>

<div class="main">

<div class="hero">
  <div class="wrap">
    <div class="hero-inner">
      <span class="eyebrow"><span class="dot"></span> home lab · open weight models · built in the open</span>
      <h1>{title}</h1>
      <p class="sub">{subtitle}</p>
      {intro_html}
    </div>
  </div>
</div>

{about_html}

<section id="projects">
  <div class="wrap">
    <div class="kicker">Projects</div>
    <h2>Things I've built</h2>
    <div class="grid">
{cards}
    </div>
  </div>
</section>
{analysis_html}
<footer>
  <div class="wrap foot">
    <span>{title} — a home lab, fronted by Macaddy.</span>
    <span class="sp">Generated by lab4t-web from sources.yaml — edit the manifest, not this file.</span>
  </div>
</footer>

</div>

<script>
  // Nested sidebar: toggle groups; open the one matching the hash target.
  (function(){{
    var items = document.querySelectorAll('.sb-item');
    items.forEach(function(it){{
      var top = it.querySelector('.sb-top');
      if(top) top.addEventListener('click', function(){{ it.classList.toggle('open'); }});
    }});
    function openForHash(){{
      var h = location.hash.replace('#','');
      if(!h) return;
      items.forEach(function(it){{
        it.querySelectorAll('.sb-children a').forEach(function(a){{
          if(a.getAttribute('href') === '#' + h) it.classList.add('open');
        }});
      }});
    }}
    openForHash();
    window.addEventListener('hashchange', openForHash);
    var btn = document.getElementById('menuBtn'), scrim = document.getElementById('scrim');
    function closeNav(){{ document.body.classList.remove('nav-open'); }}
    btn.addEventListener('click', function(){{ document.body.classList.toggle('nav-open'); }});
    scrim.addEventListener('click', closeNav);
    document.querySelectorAll('.sidebar a').forEach(function(a){{
      a.addEventListener('click', closeNav);
    }});
  }})();
</script>

</body>
</html>
"""

CARD = """      <a class="card" href="{href}">
        <h3>{name}</h3>
        <p>{desc}</p>
      </a>"""

ABOUT_CARD = """    <div class="about-card">
      <h3>{title}</h3>
      <p>{body}</p>
    </div>"""

NAV_GROUP = """    <div class="sb-item">
      <button class="sb-top" type="button">{label}<span class="caret">▶</span></button>
      <ul class="sb-children">
{children}
      </ul>
    </div>"""

NAV_LINK = """        <li><a href="{href}">{label}</a></li>"""

NAV_SOON = """        <li><a class="soon" href="{href}" aria-disabled="true">{label}<span class="chip">soon</span></a></li>"""


def default_nav(entries):
    """Fallback nav when the manifest declares none."""
    projects = [{"title": (e.get("meta") or {}).get("title") or e["name"],
                 "href": (e.get("meta") or {}).get("href") or e["url"]}
                for e in entries]
    return [
        {"title": "Projects", "children": projects},
        {"title": "Analysis", "children": [{"title": "Model analysis", "href": "#analysis", "note": "coming soon"}]},
        {"title": "Blog", "children": [{"title": "First posts", "href": "#blog", "note": "coming soon"}]},
        {"title": "Games", "children": [{"title": "Gameslop", "href": "#games", "note": "coming soon"}]},
    ]


def build_nav(site: dict, entries) -> str:
    nav = site.get("nav") or default_nav(entries)
    out = []
    for item in nav:
        label = html.escape(item.get("title", ""))
        children = item.get("children") or []
        kids = []
        for c in children:
            clabel = html.escape(c.get("title", ""))
            chref = c.get("href") or "#"
            if c.get("note"):
                kids.append(NAV_SOON.format(href=chref, label=clabel))
            else:
                kids.append(NAV_LINK.format(href=chref, label=clabel))
        if not kids:
            continue
        out.append(NAV_GROUP.format(label=label, children="\n".join(kids)))
    return "\n".join(out)


def build_about(site: dict) -> str:
    about = site.get("about") or {}
    parts = []

    sections = about.get("sections") or []
    if sections:
        cards = "\n".join(
            ABOUT_CARD.format(title=html.escape(s.get("title", "")),
                              body=html.escape(s.get("body", "")))
            for s in sections)
        parts.append(f"""
<section id="about">
  <div class="wrap">
    <div class="kicker">About the lab</div>
    <h2>What this place is</h2>
    <div class="about-grid">
{cards}
    </div>""")
        hw = about.get("hardware")
        if hw:
            parts.append(f"""    <div class="hw"><strong>infrastructure</strong> &nbsp;{html.escape(hw)}</div>""")
        parts.append("  </div>\n</section>")

    return "\n".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--staging", required=True, help="site staging dir (build/site)")
    ap.add_argument("--manifest", required=True, help="JSON manifest")
    ap.add_argument("--entries", required=True, help="JSON entries list")
    args = ap.parse_args()

    manifest = json.loads(args.manifest)
    entries = json.loads(args.entries)
    site = manifest.get("site") or {}
    title = site.get("title") or "lab4t.xyz"
    subtitle = site.get("subtitle") or "Projects, tools, and experiments."
    intro = (site.get("about") or {}).get("intro")
    intro_html = (f'<p class="intro">{html.escape(intro)}</p>' if intro else "")

    cards, analysis_cards = [], []
    for e in entries:
        section = e.get("section")
        if section == "pages":
            # Nav-only pages (e.g. process/governance): synced and linked from
            # the sidebar nav, but not rendered as index cards.
            continue
        meta = e.get("meta") or {}
        name = meta.get("title") or e["name"]
        desc = meta.get("description") or "No description — add site.json to the source."
        href = meta.get("href") or e["url"]
        card = CARD.format(href=html.escape(href), name=html.escape(name),
                           desc=html.escape(desc))
        (analysis_cards if section == "analysis" else cards).append(card)

    analysis_html = ""
    if analysis_cards:
        analysis_html = f"""
<section id="analysis">
  <div class="wrap">
    <div class="kicker">Analysis</div>
    <h2>What the models really did</h2>
    <div class="grid">
{chr(10).join(analysis_cards)}
    </div>
  </div>
</section>
"""

    meta_desc = intro or subtitle
    out = os.path.join(args.staging, "index.html")
    with open(out, "w") as f:
        f.write(PAGE.format(title=html.escape(title),
                            subtitle=html.escape(subtitle),
                            intro_html=intro_html,
                            nav_html=build_nav(site, entries),
                            about_html=build_about(site),
                            cards="\n".join(cards),
                            analysis_html=analysis_html,
                            meta_desc=html.escape(meta_desc)))
    print(f"index  generated: {os.path.relpath(out)} ({len(cards)} projects, "
          f"{len(analysis_cards)} analysis)")


if __name__ == "__main__":
    main()
