#!/usr/bin/env python3
"""
Generate the central index.html for the lab4t-web site.

Reads the manifest (site title, subtitle, optional `about` block, source
list) and per-source metadata (<source>/site.json) and writes
build/site/index.html: an about-the-lab intro, a card per project, and an
optional "coming soon" strip. Sources without site.json still get a card
(name + link); metadata is optional enrichment.

Manifest `about` block (all optional):

    site:
      title: "lab4t.xyz"
      subtitle: "..."
      about:
        intro: "One or two sentences under the title."
        sections:
          - title: "What this lab is"
            body: "Paragraph text."
          - title: "..."
            body: "..."
        coming_soon:
          - title: "Games"
            note: "What it will be."
        hardware: "One-line infrastructure summary."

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
     Shares the design language of the project pages (Space
     Grotesk + JetBrains Mono, deep-navy ground, warm accent) so
     the index reads as the front door to the siblings.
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
    --font-display:"Space Grotesk",system-ui,-apple-system,sans-serif;
    --font-body:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
    --font-mono:"JetBrains Mono",ui-monospace,SFMono-Regular,Menlo,monospace;
  }}
  *{{margin:0;padding:0;box-sizing:border-box}}
  html{{scroll-behavior:smooth}}
  body{{font-family:var(--font-body);background:var(--bg-0);color:var(--ink);line-height:1.6;-webkit-font-smoothing:antialiased}}
  ::selection{{background:var(--accent);color:#141005}}
  a{{color:inherit;text-decoration:none}}
  .wrap{{max-width:1000px;margin:0 auto;padding:0 24px}}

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

  .soon{{display:grid;grid-template-columns:repeat(auto-fill,minmax(15rem,1fr));gap:16px}}
  .soon-card{{padding:1.2rem 1.25rem;border:1px dashed var(--line);border-radius:var(--radius);opacity:.85}}
  .soon-card .tag{{font-family:var(--font-mono);font-size:.68rem;letter-spacing:.12em;text-transform:uppercase;color:var(--accent);border:1px solid var(--line);border-radius:999px;padding:3px 10px;display:inline-block;margin-bottom:10px}}
  .soon-card h3{{font-family:var(--font-display);font-size:1.02rem;font-weight:600;margin-bottom:6px}}
  .soon-card p{{font-size:.88rem;color:var(--ink-dim)}}

  footer{{border-top:1px solid var(--line-soft);padding:36px 0;color:var(--ink-faint);font-size:.85rem}}
  .foot{{display:flex;gap:16px;flex-wrap:wrap;align-items:center}}
  .foot .sp{{margin-left:auto;font-family:var(--font-mono);font-size:.76rem}}

  @media (max-width:760px){{
    .about-grid{{grid-template-columns:1fr}}
    .hero-inner{{padding:60px 0 56px}}
  }}
</style>
</head>
<body>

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

{soon_html}

<footer>
  <div class="wrap foot">
    <span>{title} — a home lab, fronted by Macaddy.</span>
    <span class="sp">Generated by lab4t-web from sources.yaml — edit the manifest, not this file.</span>
  </div>
</footer>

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

SOON_CARD = """    <div class="soon-card">
      <span class="tag">coming soon</span>
      <h3>{title}</h3>
      <p>{note}</p>
    </div>"""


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


def build_soon(site: dict) -> str:
    soon = (site.get("about") or {}).get("coming_soon") or []
    if not soon:
        return ""
    cards = "\n".join(
        SOON_CARD.format(title=html.escape(s.get("title", "")),
                         note=html.escape(s.get("note", "")))
        for s in soon)
    return f"""
<section id="soon" style="background:var(--bg-1);border-top:1px solid var(--line-soft)">
  <div class="wrap">
    <div class="kicker">On the workbench</div>
    <h2>Coming soon</h2>
    <div class="soon">
{cards}
    </div>
  </div>
</section>
"""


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

    cards = []
    for e in entries:
        meta = e.get("meta") or {}
        name = meta.get("title") or e["name"]
        desc = meta.get("description") or "No description — add site.json to the source."
        href = meta.get("href") or e["url"]
        cards.append(CARD.format(href=html.escape(href), name=html.escape(name),
                                 desc=html.escape(desc)))

    meta_desc = intro or subtitle
    out = os.path.join(args.staging, "index.html")
    with open(out, "w") as f:
        f.write(PAGE.format(title=html.escape(title),
                            subtitle=html.escape(subtitle),
                            intro_html=intro_html,
                            about_html=build_about(site),
                            cards="\n".join(cards),
                            soon_html=build_soon(site),
                            meta_desc=html.escape(meta_desc)))
    print(f"index  generated: {os.path.relpath(out)} ({len(entries)} projects)")


if __name__ == "__main__":
    main()