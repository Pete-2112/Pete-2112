#!/usr/bin/env python3
"""Morning Daily Intelligence Brief Generator
Fetches top news and NYC restaurant updates via RSS, outputs a self-contained HTML dashboard.
"""

import urllib.request
import xml.etree.ElementTree as ET
import html
import sys
from datetime import datetime, timezone
from pathlib import Path
from email.utils import parsedate_to_datetime

# ---------------------------------------------------------------------------
# Feed definitions
# ---------------------------------------------------------------------------

DOMESTIC_FEEDS = [
    ("NPR", "https://feeds.npr.org/1001/rss.xml"),
    ("AP News", "https://feeds.feedburner.com/UsaTodayComNation"),
    ("NYT US", "https://rss.nytimes.com/services/xml/rss/nyt/US.xml"),
]

INTERNATIONAL_FEEDS = [
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("NYT World", "https://rss.nytimes.com/services/xml/rss/nyt/World.xml"),
    ("Reuters", "https://feeds.reuters.com/reuters/worldNews"),
]

# Eater NY covers openings, closings, and restaurant news for NYC boroughs
RESTAURANT_FEEDS = [
    ("Eater NY", "https://ny.eater.com/rss/index.xml"),
    ("Grub Street", "https://www.grubstreet.com/rss/index.xml"),
]

OPENING_KEYWORDS = ["open", "opening", "opens", "debut", "launch", "new restaurant", "coming soon", "grand opening"]
CLOSING_KEYWORDS = ["clos", "shut", "last day", "farewell", "goodbye", "ending", "permanently"]
BOROUGH_KEYWORDS = {
    "Manhattan": ["manhattan", "midtown", "downtown", "upper east", "upper west", "harlem",
                  "soho", "tribeca", "chelsea", "flatiron", "village", "lower east side",
                  "les ", "hell's kitchen", "hells kitchen", "nomad", "nolita", "financial district"],
    "Brooklyn": ["brooklyn", "williamsburg", "park slope", "bushwick", "dumbo", "cobble hill",
                 "fort greene", "bed-stuy", "bedford-stuyvesant", "crown heights", "prospect heights",
                 "carroll gardens", "boerum hill", "greenpoint", "red hook", "flatbush"],
    "Queens": ["queens", "astoria", "long island city", "lic", "flushing", "jackson heights",
               "forest hills", "bayside", "woodside", "sunnyside", "ridgewood", "jamaica"],
}

OUTPUT_DIR = Path(__file__).parent / "output"
OUTPUT_FILE = OUTPUT_DIR / "brief.html"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; MorningBrief/1.0; +https://github.com/pete-2112/pete-2112)"
    )
}

# ---------------------------------------------------------------------------
# RSS helpers
# ---------------------------------------------------------------------------

def fetch_feed(url: str, timeout: int = 15) -> list[dict]:
    """Download and parse an RSS/Atom feed, returning a list of item dicts."""
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        root = ET.fromstring(raw)
    except Exception as exc:
        print(f"  [warn] Could not fetch {url}: {exc}", file=sys.stderr)
        return []

    # Support both RSS (<item>) and Atom (<entry>)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    items = root.findall(".//item") or root.findall(".//atom:entry", ns)

    results = []
    for item in items:
        def text(tag: str) -> str:
            el = item.find(tag) or item.find(f"atom:{tag}", ns)
            return html.unescape((el.text or "").strip()) if el is not None else ""

        title = text("title")
        link  = text("link") or (item.find("atom:link", ns) or {}).get("href", "")
        desc  = text("description") or text("summary")
        pub   = text("pubDate") or text("published") or text("updated")

        # Parse publication date for sorting
        try:
            pub_dt = parsedate_to_datetime(pub) if pub else datetime.now(timezone.utc)
        except Exception:
            pub_dt = datetime.now(timezone.utc)

        if title:
            results.append({"title": title, "link": link, "desc": desc, "pub_dt": pub_dt})

    # Newest first
    results.sort(key=lambda x: x["pub_dt"], reverse=True)
    return results


def collect_top(feeds: list[tuple[str, str]], n: int = 5) -> list[dict]:
    """Merge multiple feeds, deduplicate by title, return top-n."""
    seen: set[str] = set()
    merged: list[dict] = []
    for source, url in feeds:
        for item in fetch_feed(url):
            key = item["title"].lower()
            if key not in seen:
                seen.add(key)
                item["source"] = source
                merged.append(item)

    merged.sort(key=lambda x: x["pub_dt"], reverse=True)
    return merged[:n]


# ---------------------------------------------------------------------------
# Restaurant classification helpers
# ---------------------------------------------------------------------------

def _lower(item: dict) -> str:
    return (item["title"] + " " + item["desc"]).lower()


def _borough_match(text_lower: str) -> list[str]:
    return [b for b, kws in BOROUGH_KEYWORDS.items() if any(kw in text_lower for kw in kws)]


def _is_nyc(text_lower: str) -> bool:
    return bool(_borough_match(text_lower)) or any(
        kw in text_lower for kw in ["new york", "nyc", "brooklyn", "queens", "manhattan"]
    )


def classify_restaurant_items(feeds: list[tuple[str, str]]) -> dict:
    """
    Returns:
        {
          "news": [items],            # general NYC restaurant news
          "openings": {borough: [items], ...},
          "closings": {borough: [items], ...},
        }
    """
    all_items: list[dict] = []
    seen: set[str] = set()
    for source, url in feeds:
        for item in fetch_feed(url):
            key = item["title"].lower()
            if key not in seen:
                seen.add(key)
                item["source"] = source
                all_items.append(item)

    all_items.sort(key=lambda x: x["pub_dt"], reverse=True)

    news_items: list[dict] = []
    openings: dict[str, list[dict]] = {"Manhattan": [], "Brooklyn": [], "Queens": []}
    closings: dict[str, list[dict]] = {"Manhattan": [], "Brooklyn": [], "Queens": []}
    news_seen: set[str] = set()

    for item in all_items:
        tl = _lower(item)
        if not _is_nyc(tl):
            continue

        boroughs = _borough_match(tl) or ["Manhattan"]  # default to Manhattan for generic NYC items
        is_opening = any(kw in tl for kw in OPENING_KEYWORDS)
        is_closing = any(kw in tl for kw in CLOSING_KEYWORDS)

        placed = False
        for borough in boroughs:
            if borough not in openings:
                continue
            if is_closing:
                closings[borough].append(item)
                placed = True
            elif is_opening:
                openings[borough].append(item)
                placed = True

        # Add to general news feed regardless (limit to 10 unique)
        key = item["title"].lower()
        if key not in news_seen and len(news_items) < 10:
            news_seen.add(key)
            news_items.append(item)

    # Cap borough lists
    for b in openings:
        openings[b] = openings[b][:8]
        closings[b] = closings[b][:8]

    return {"news": news_items, "openings": openings, "closings": closings}


# ---------------------------------------------------------------------------
# HTML rendering helpers
# ---------------------------------------------------------------------------

def _esc(s: str) -> str:
    return html.escape(s, quote=True)


def render_news_card(item: dict, index: int) -> str:
    num   = index + 1
    title = _esc(item["title"])
    link  = _esc(item.get("link", "#"))
    desc  = _esc((item.get("desc") or "")[:220])
    src   = _esc(item.get("source", ""))
    ts    = item.get("pub_dt")
    time_str = ts.strftime("%-I:%M %p %Z") if ts else ""

    return f"""
      <article class="news-card">
        <div class="card-num">{num}</div>
        <div class="card-body">
          <h3><a href="{link}" target="_blank" rel="noopener">{title}</a></h3>
          {f'<p class="desc">{desc}{"…" if len(item.get("desc","")) > 220 else ""}</p>' if desc else ""}
          <div class="meta"><span class="source">{src}</span>{f'<span class="time">{time_str}</span>' if time_str else ""}</div>
        </div>
      </article>"""


def render_restaurant_item(item: dict) -> str:
    title = _esc(item["title"])
    link  = _esc(item.get("link", "#"))
    src   = _esc(item.get("source", ""))
    ts    = item.get("pub_dt")
    time_str = ts.strftime("%-m/%-d") if ts else ""
    return f"""
        <li class="rest-item">
          <a href="{link}" target="_blank" rel="noopener">{title}</a>
          <span class="rest-meta">{src}{f' · {time_str}' if time_str else ''}</span>
        </li>"""


def render_borough_section(title: str, icon: str, openings: list[dict], closings: list[dict]) -> str:
    open_html  = "".join(render_restaurant_item(i) for i in openings) or "<li class='rest-item empty'>No recent openings found</li>"
    close_html = "".join(render_restaurant_item(i) for i in closings) or "<li class='rest-item empty'>No recent closings found</li>"

    return f"""
    <section class="borough-section">
      <h2 class="section-title">{icon} {_esc(title)}</h2>
      <div class="borough-grid">
        <div class="borough-col">
          <h3 class="col-title open-title">&#x1F511; New Openings</h3>
          <ul class="rest-list">{open_html}</ul>
        </div>
        <div class="borough-col">
          <h3 class="col-title close-title">&#x1F510; Closings</h3>
          <ul class="rest-list">{close_html}</ul>
        </div>
      </div>
    </section>"""


# ---------------------------------------------------------------------------
# Full dashboard HTML
# ---------------------------------------------------------------------------

CSS = """
  :root {
    --bg:       #0d1117;
    --surface:  #161b22;
    --surface2: #21262d;
    --border:   #30363d;
    --text:     #e6edf3;
    --muted:    #8b949e;
    --accent:   #58a6ff;
    --green:    #3fb950;
    --red:      #f85149;
    --gold:     #d29922;
    --radius:   10px;
    --shadow:   0 4px 16px rgba(0,0,0,.45);
  }
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif;
    font-size: 15px;
    line-height: 1.6;
    min-height: 100vh;
  }

  /* Header */
  .site-header {
    background: linear-gradient(135deg, #1a1f2e 0%, #0d1117 100%);
    border-bottom: 1px solid var(--border);
    padding: 24px 40px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    position: sticky;
    top: 0;
    z-index: 100;
    box-shadow: var(--shadow);
  }
  .site-header h1 {
    font-size: 1.5rem;
    font-weight: 700;
    color: var(--text);
    letter-spacing: -0.3px;
  }
  .site-header h1 span { color: var(--accent); }
  .header-meta {
    font-size: 0.82rem;
    color: var(--muted);
    text-align: right;
  }
  .header-meta strong { color: var(--text); display: block; font-size: 1rem; }

  /* Nav pills */
  .nav-bar {
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 0 40px;
    display: flex;
    gap: 4px;
    overflow-x: auto;
  }
  .nav-bar a {
    color: var(--muted);
    text-decoration: none;
    font-size: 0.875rem;
    font-weight: 500;
    padding: 12px 16px;
    border-bottom: 2px solid transparent;
    white-space: nowrap;
    transition: color .15s, border-color .15s;
  }
  .nav-bar a:hover { color: var(--text); border-color: var(--border); }
  .nav-bar a.active { color: var(--accent); border-color: var(--accent); }

  /* Main layout */
  main {
    max-width: 1400px;
    margin: 0 auto;
    padding: 32px 40px 64px;
  }

  /* Section titles */
  .section-title {
    font-size: 1.2rem;
    font-weight: 700;
    color: var(--text);
    margin-bottom: 16px;
    padding-bottom: 8px;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .section-title .badge {
    font-size: 0.7rem;
    font-weight: 600;
    background: var(--surface2);
    color: var(--muted);
    padding: 2px 8px;
    border-radius: 20px;
    border: 1px solid var(--border);
    letter-spacing: .5px;
    text-transform: uppercase;
  }

  /* Two-col news grid */
  .news-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 32px;
    margin-bottom: 48px;
  }
  @media (max-width: 900px) { .news-grid { grid-template-columns: 1fr; } }

  .news-panel {}

  /* News cards */
  .news-card {
    display: flex;
    gap: 14px;
    padding: 16px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    margin-bottom: 10px;
    transition: border-color .15s, box-shadow .15s;
  }
  .news-card:hover { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent)20; }
  .card-num {
    flex-shrink: 0;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: var(--surface2);
    border: 1px solid var(--border);
    color: var(--muted);
    font-size: 0.78rem;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    margin-top: 2px;
  }
  .card-body { flex: 1; min-width: 0; }
  .card-body h3 { font-size: 0.95rem; font-weight: 600; line-height: 1.4; margin-bottom: 6px; }
  .card-body h3 a { color: var(--text); text-decoration: none; }
  .card-body h3 a:hover { color: var(--accent); text-decoration: underline; }
  .desc { font-size: 0.83rem; color: var(--muted); margin-bottom: 8px; }
  .meta { display: flex; gap: 10px; align-items: center; font-size: 0.78rem; color: var(--muted); }
  .source {
    background: var(--surface2);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 1px 7px;
    font-weight: 600;
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: .4px;
  }
  .time { color: var(--muted); }

  /* Divider */
  .divider {
    border: none;
    border-top: 1px solid var(--border);
    margin: 48px 0;
  }

  /* Restaurant sections */
  .borough-section {
    margin-bottom: 40px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 24px;
  }
  .borough-section .section-title { font-size: 1.05rem; }

  .borough-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 24px;
  }
  @media (max-width: 700px) { .borough-grid { grid-template-columns: 1fr; } }

  .col-title {
    font-size: 0.88rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: .7px;
    margin-bottom: 12px;
    padding: 6px 10px;
    border-radius: 6px;
  }
  .open-title  { color: var(--green); background: rgba(63,185,80,.08); border: 1px solid rgba(63,185,80,.2); }
  .close-title { color: var(--red);   background: rgba(248,81,73,.08);  border: 1px solid rgba(248,81,73,.2); }

  .rest-list { list-style: none; display: flex; flex-direction: column; gap: 8px; }
  .rest-item {
    padding: 10px 12px;
    background: var(--surface2);
    border: 1px solid var(--border);
    border-radius: 6px;
    font-size: 0.88rem;
    display: flex;
    flex-direction: column;
    gap: 3px;
  }
  .rest-item a { color: var(--text); text-decoration: none; font-weight: 500; line-height: 1.4; }
  .rest-item a:hover { color: var(--accent); text-decoration: underline; }
  .rest-meta { font-size: 0.75rem; color: var(--muted); }
  .rest-item.empty { color: var(--muted); font-style: italic; border-style: dashed; }

  /* General restaurant news */
  .rest-news-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
    gap: 12px;
    margin-bottom: 48px;
  }
  .rest-news-card {
    padding: 14px 16px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    transition: border-color .15s;
  }
  .rest-news-card:hover { border-color: var(--gold); }
  .rest-news-card h3 { font-size: 0.9rem; font-weight: 600; line-height: 1.4; margin-bottom: 6px; }
  .rest-news-card h3 a { color: var(--text); text-decoration: none; }
  .rest-news-card h3 a:hover { color: var(--gold); text-decoration: underline; }

  /* Footer */
  footer {
    text-align: center;
    padding: 24px 40px;
    font-size: 0.8rem;
    color: var(--muted);
    border-top: 1px solid var(--border);
  }
  footer a { color: var(--accent); text-decoration: none; }
"""

def build_html(
    domestic: list[dict],
    international: list[dict],
    rest_data: dict,
    generated_at: datetime,
) -> str:
    today_str = generated_at.strftime("%A, %B %-d, %Y")
    gen_str   = generated_at.strftime("Generated %-I:%M %p %Z")

    dom_cards  = "".join(render_news_card(i, n) for n, i in enumerate(domestic))
    intl_cards = "".join(render_news_card(i, n) for n, i in enumerate(international))

    rest_news_html = "".join(
        f"""<div class="rest-news-card">
              <h3><a href="{_esc(i.get('link','#'))}" target="_blank" rel="noopener">{_esc(i['title'])}</a></h3>
              <div class="meta">
                <span class="source">{_esc(i.get('source',''))}</span>
                {'<span class="time">' + i['pub_dt'].strftime("%-m/%-d") + '</span>' if i.get('pub_dt') else ''}
              </div>
            </div>"""
        for i in rest_data["news"]
    ) or "<p style='color:var(--muted)'>No restaurant news found.</p>"

    manhattan_html = render_borough_section(
        "Manhattan", "&#x1F5FD;",
        rest_data["openings"]["Manhattan"],
        rest_data["closings"]["Manhattan"],
    )
    brooklyn_html = render_borough_section(
        "Brooklyn", "&#x1F309;",
        rest_data["openings"]["Brooklyn"],
        rest_data["closings"]["Brooklyn"],
    )
    queens_html = render_borough_section(
        "Queens", "&#x1F451;",
        rest_data["openings"]["Queens"],
        rest_data["closings"]["Queens"],
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>Morning Brief — {today_str}</title>
  <style>{CSS}</style>
</head>
<body>

<header class="site-header">
  <h1>&#x2600;&#xFE0F; Morning <span>Intelligence Brief</span></h1>
  <div class="header-meta">
    <strong>{today_str}</strong>
    {gen_str}
  </div>
</header>

<nav class="nav-bar">
  <a href="#domestic"      class="active">&#x1F1FA;&#x1F1F8; Domestic</a>
  <a href="#international">&#x1F30D; International</a>
  <a href="#restaurant-news">&#x1F374; NYC Restaurant News</a>
  <a href="#manhattan">&#x1F5FD; Manhattan</a>
  <a href="#brooklyn">&#x1F309; Brooklyn</a>
  <a href="#queens">&#x1F451; Queens</a>
</nav>

<main>

  <!-- ── NEWS ─────────────────────────────────────────── -->
  <div class="news-grid">
    <div class="news-panel" id="domestic">
      <h2 class="section-title">
        &#x1F1FA;&#x1F1F8; Top Domestic Stories
        <span class="badge">Top 5</span>
      </h2>
      {dom_cards or "<p style='color:var(--muted)'>No stories loaded.</p>"}
    </div>
    <div class="news-panel" id="international">
      <h2 class="section-title">
        &#x1F30D; Top International Stories
        <span class="badge">Top 5</span>
      </h2>
      {intl_cards or "<p style='color:var(--muted)'>No stories loaded.</p>"}
    </div>
  </div>

  <hr class="divider"/>

  <!-- ── RESTAURANT NEWS ────────────────────────────── -->
  <section id="restaurant-news">
    <h2 class="section-title">
      &#x1F374; NYC Metro Restaurant News
      <span class="badge">Latest</span>
    </h2>
    <div class="rest-news-grid">
      {rest_news_html}
    </div>
  </section>

  <!-- ── BOROUGH OPENINGS / CLOSINGS ───────────────── -->
  <section id="manhattan">{manhattan_html}</section>
  <section id="brooklyn">{brooklyn_html}</section>
  <section id="queens">{queens_html}</section>

</main>

<footer>
  Morning Brief &mdash; updated daily at 7:00 AM &mdash;
  Sources: NPR, NYT, BBC, Reuters &bull; Eater NY &bull; Grub Street &nbsp;|&nbsp;
  <a href="https://github.com/pete-2112/pete-2112">pete-2112/pete-2112</a>
</footer>

</body>
</html>"""


# ---------------------------------------------------------------------------
# Demo data (used when --demo flag is passed or all live feeds fail)
# ---------------------------------------------------------------------------

def _demo_item(title: str, link: str, desc: str, source: str, offset_hours: int = 0) -> dict:
    from datetime import timedelta
    return {
        "title": title,
        "link": link,
        "desc": desc,
        "source": source,
        "pub_dt": datetime.now(timezone.utc) - timedelta(hours=offset_hours),
    }


DEMO_DOMESTIC = [
    _demo_item("Senate Passes Bipartisan Infrastructure Maintenance Bill",
               "https://apnews.com", "The bill, backed by members of both parties, allocates $85 billion toward road, bridge, and rail upgrades across 42 states.", "AP News", 1),
    _demo_item("Fed Signals Possible Rate Hold Through Summer Amid Cooling Inflation",
               "https://wsj.com", "Federal Reserve officials suggested they may pause rate adjustments after new CPI data showed inflation easing to a two-year low.", "WSJ", 2),
    _demo_item("Supreme Court Hears Arguments on Social Media Content Moderation Case",
               "https://npr.org", "Justices questioned both sides in a landmark case that could reshape how platforms police speech online.", "NPR", 3),
    _demo_item("Wildfire Season Begins Early in Southern California; Evacuations Ordered",
               "https://latimes.com", "High winds and dry conditions prompted mandatory evacuations in parts of Los Angeles and San Bernardino counties.", "LA Times", 4),
    _demo_item("US Manufacturing Output Rises 0.8% in April, Beating Forecasts",
               "https://reuters.com", "Factory production expanded for the third consecutive month, driven by automotive and electronics sectors.", "Reuters", 5),
]

DEMO_INTERNATIONAL = [
    _demo_item("G7 Leaders Agree on New Framework for AI Governance",
               "https://bbc.com/news/world", "Finance and tech ministers reached a non-binding accord on transparency requirements for large AI models deployed in critical sectors.", "BBC World", 1),
    _demo_item("Ceasefire Holds in Regional Conflict as UN Monitors Deploy",
               "https://reuters.com/world", "United Nations peacekeepers moved into buffer zones after a 72-hour ceasefire appeared to hold, with both sides withdrawing heavy weapons.", "Reuters", 2),
    _demo_item("European Central Bank Cuts Rates for Third Time This Year",
               "https://ft.com", "The ECB trimmed its benchmark rate by 25 basis points, citing sluggish growth across the eurozone's largest economies.", "FT", 3),
    _demo_item("Taiwan Strait Tensions Ease After Diplomatic Talks in Singapore",
               "https://nytimes.com/world", "Back-channel negotiations between US and Chinese envoys produced a joint statement pledging to avoid provocative military maneuvers.", "NYT World", 4),
    _demo_item("India Launches Ambitious Lunar Mission to Explore South Pole Water Ice",
               "https://bbc.com/science", "The ISRO mission, carrying six instruments, is targeting a permanently shadowed crater believed to contain significant ice deposits.", "BBC Science", 5),
]

DEMO_REST_DATA = {
    "news": [
        _demo_item("Eater NY's Most Anticipated Restaurant Openings of the Month",
                   "https://ny.eater.com", "From a buzzy Yemeni spot in Brooklyn to a sleek omakase counter on the Upper West Side, here's what to book now.", "Eater NY", 2),
        _demo_item("NYC's Hottest New Restaurants Right Now, Ranked",
                   "https://ny.eater.com", "Our critics weigh in on the newest tables in town across all five boroughs.", "Eater NY", 5),
        _demo_item("The Best New Bars and Restaurants in New York This Week",
                   "https://ny.grubstreet.com", "A natural-wine bar opens in Cobble Hill and a chef-driven taqueria debuts in Astoria.", "Grub Street", 8),
        _demo_item("James Beard Award Nominees Include Several NYC Chefs",
                   "https://ny.eater.com", "Three Manhattan restaurants and two Brooklyn spots earned nods in the Outstanding Chef and Best New Restaurant categories.", "Eater NY", 12),
        _demo_item("NYC Health Department Releases Spring Restaurant Inspection Scores",
                   "https://ny.grubstreet.com", "Dozens of beloved spots earned A grades; a handful of notable eateries received B or C ratings.", "Grub Street", 18),
    ],
    "openings": {
        "Manhattan": [
            _demo_item("Hiraeth Opens in the West Village, Bringing Modern Welsh Cuisine to NYC",
                       "https://ny.eater.com", "Chef Iwan Rhys brings leek-braised lamb and laverbread to a cozy 40-seat room on Bleecker.", "Eater NY", 6),
            _demo_item("Souk Opens on the Upper East Side with Levantine Small Plates",
                       "https://ny.grubstreet.com", "A lively new spot featuring mezze, wood-fired flatbreads, and a curated arak list.", "Grub Street", 24),
            _demo_item("Nomad's Newest: Botanica Opens with Garden-to-Table Tasting Menu",
                       "https://ny.eater.com", "", "Eater NY", 36),
        ],
        "Brooklyn": [
            _demo_item("Beso Opens in Park Slope, a Neighborhood Spot for Spanish Tapas",
                       "https://ny.eater.com", "Patatas bravas, jamón, and a sherry list anchor this warm newcomer on 7th Avenue.", "Eater NY", 10),
            _demo_item("Crown Heights Welcomes Bake & Stew, a Trinidadian-American Bakery",
                       "https://ny.grubstreet.com", "The new bakery serves doubles, roti, and a rotating selection of Caribbean-inspired pastries.", "Grub Street", 30),
        ],
        "Queens": [
            _demo_item("Astoria Gets a New Greek Seafood Taverna: Thalassa on Ditmars",
                       "https://ny.eater.com", "The family-run spot serves whole grilled fish and freshly made taramasalata steps from the N/W trains.", "Eater NY", 14),
            _demo_item("Flushing's Latest: Sichuan Noodle House Grand Opening on Main St",
                       "https://ny.grubstreet.com", "Hand-pulled noodles in numbing broth are the draw at this new counter-service spot.", "Grub Street", 48),
        ],
    },
    "closings": {
        "Manhattan": [
            _demo_item("After 22 Years, Perilla in the West Village Closes Its Doors",
                       "https://ny.eater.com", "Harold Dieterle's pioneering Village restaurant served its last guests on Sunday.", "Eater NY", 20),
            _demo_item("Soho's Mercer Kitchen Announces It Will Close at End of Month",
                       "https://ny.grubstreet.com", "The Jean-Georges classic cites rising rents and lease expiration for the closure.", "Grub Street", 48),
        ],
        "Brooklyn": [
            _demo_item("Beloved Williamsburg Ramen Shop Yuji Ramen to Close After 11 Years",
                       "https://ny.eater.com", "Owner cites burnout and staffing challenges in a heartfelt goodbye letter to regulars.", "Eater NY", 72),
        ],
        "Queens": [
            _demo_item("Long-Running Jackson Heights Indian Restaurant Spice Garden Closes",
                       "https://ny.grubstreet.com", "The family-owned spot served the neighborhood for over 15 years before shuttering quietly last week.", "Grub Street", 96),
        ],
    },
}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Morning Daily Intelligence Brief generator")
    parser.add_argument("--demo", action="store_true",
                        help="Use built-in sample data instead of fetching live feeds (for testing)")
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    print(f"Morning Brief — {now.strftime('%A %B %-d, %Y  %-I:%M %p UTC')}")

    if args.demo:
        print("Demo mode: using sample data.")
        domestic      = DEMO_DOMESTIC
        international = DEMO_INTERNATIONAL
        rest_data     = DEMO_REST_DATA
    else:
        print("Fetching domestic news …")
        domestic = collect_top(DOMESTIC_FEEDS, n=5)
        print(f"  {len(domestic)} stories")

        print("Fetching international news …")
        international = collect_top(INTERNATIONAL_FEEDS, n=5)
        print(f"  {len(international)} stories")

        print("Fetching NYC restaurant news …")
        rest_data = classify_restaurant_items(RESTAURANT_FEEDS)
        print(
            f"  {len(rest_data['news'])} news items | "
            f"openings M={len(rest_data['openings']['Manhattan'])} "
            f"B={len(rest_data['openings']['Brooklyn'])} "
            f"Q={len(rest_data['openings']['Queens'])} | "
            f"closings M={len(rest_data['closings']['Manhattan'])} "
            f"B={len(rest_data['closings']['Brooklyn'])} "
            f"Q={len(rest_data['closings']['Queens'])}"
        )

        # Fallback to demo if all feeds failed
        if not domestic and not international and not rest_data["news"]:
            print("All live feeds failed — falling back to demo data.")
            domestic      = DEMO_DOMESTIC
            international = DEMO_INTERNATIONAL
            rest_data     = DEMO_REST_DATA

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    dashboard = build_html(domestic, international, rest_data, now)
    OUTPUT_FILE.write_text(dashboard, encoding="utf-8")
    print(f"Dashboard written → {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
