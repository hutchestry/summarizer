"""Obsidian notes built from the archive: daily notes, weekly notes, Dashboard.md."""
import datetime, os, shutil
from collections import Counter, OrderedDict, defaultdict
from . import archive
from .classify import categorize, is_ignored, needs_label, normalize_query, words
from .config import (DAILY_DIR, WEEKLY_DIR, DASHBOARD_PATH, OBSIDIAN_VAULT, EXTERNAL_TAGGER,
                     AI_DAILY_DAYS, AI_WEEKLY_WEEKS, AI_MIN_ITEMS, IDLE_CAP_MINUTES)
from .privacy import clean_text, clean_link_target, clean_tag
from .utils import warn

STOPWORDS = set("""
a an the and or but of to in on at by for with from into onto as is are was were be been being it its
this that these those i me my we our you your he she they them their what which who whom whose when
where why how can could should would will shall may might must do does did done not no yes vs versus
about above after again all also any more most other some such than too very just only own same so
get got make made use used using new best top free online near me page home sign login log account
com www http https html php org net search results official site app web video watch youtube google
reddit amazon wikipedia github brave bing duckduckgo one two first last via per like
learn learning hour hours minute minutes guide homepage welcome dashboard overview introduction
day days week year today tips way ways
""".split())

SPARK = "▁▂▃▄▅▆▇█"

# ------------------------------------------------------------------ helpers
def _open_private(path):
    """Open for writing with mode 0600, also when overwriting an older 0644 file."""
    f = open(path, 'w', encoding='utf-8')
    os.chmod(path, 0o600)
    return f

def _week_key(d):
    y, w, _ = d.isocalendar()
    return y, w

def _week_name(y, w):
    return f"{y}-W{w:02d}"

def _week_bounds(y, w):
    return datetime.date.fromisocalendar(y, w, 1), datetime.date.fromisocalendar(y, w, 7)

def _fmt_day(d):
    return f"{d:%a %b} {d.day}"

def _slug(cat):
    return clean_tag(cat.lower().replace(' & ', '-and-').replace(' ', '-'))

def _link(title, url):
    return f"[{clean_text(title) or clean_text(url)}]({clean_link_target(url)})"

def _n(n, word, plural=None):
    return f"{n} {word if n == 1 else (plural or word + 's')}"

def _dur(secs):
    """Compact duration: 45s -> '<1m', 2700 -> '45m', 5400 -> '1h 30m'."""
    m = int(round(secs / 60))
    if m < 1: return "<1m"
    if m < 60: return f"{m}m"
    return f"{m // 60}h {m % 60:02d}m"

def _hours(secs):
    h = secs / 3600
    return "·" if secs < 180 else (f"{h:.1f}" if h < 10 else f"{h:.0f}")

def _bare(domain):
    return domain[4:] if domain.startswith('www.') else domain

def terms(texts, extra_stop=()):
    c = Counter()
    for t in texts:
        for w in set(words(t)):
            if len(w) > 2 and not w.isdigit() and w not in STOPWORDS and w not in extra_stop:
                c[w] += 1
    return c

# ------------------------------------------------------------------ time
def estimate_time(rows):
    """Estimate active seconds per visit (rows sorted by time): the gap to the
    next visit, capped at IDLE_CAP_MINUTES, and no longer than the browser's own
    record of how long the page stayed open. An estimate, not focus time."""
    cap = IDLE_CAP_MINUTES * 60
    for i, r in enumerate(rows):
        gap = rows[i + 1]['ts'] - r['ts'] if i + 1 < len(rows) else 60
        secs = max(0.0, min(gap, cap))
        if r.get('duration'): secs = min(secs, r['duration'])
        r['secs'] = secs

# ------------------------------------------------------------------ categorising
def prepare(conn, ai, rows):
    """Drop ignored rows, ask Ollama about anything the rules can't place
    (cached), and attach a 'category' to each row."""
    estimate_time(rows)   # before dropping sign-in pages, so they don't inflate their neighbours
    rows = [r for r in rows if r['engine'] or not is_ignored(r['domain'])]
    known = archive.labels(conn)
    if ai.enabled and not ai.down:
        queries, dom_count, dom_titles = OrderedDict(), Counter(), defaultdict(list)
        for r in rows:
            if not needs_label(r): continue
            if r['engine']:
                k = normalize_query(r['query'])
                if k and ('query', k) not in known: queries.setdefault(k, r['query'])
            elif ('domain', r['domain']) not in known:
                dom_count[r['domain']] += 1
                t = (r['title'] or '').strip()
                if t and t not in dom_titles[r['domain']] and len(dom_titles[r['domain']]) < 3:
                    dom_titles[r['domain']].append(t)
        # Only sites seen at least twice; one-off pages aren't worth a question.
        doms = [(d, f"{d} — " + " | ".join(dom_titles[d])) for d, n in dom_count.items() if n >= 2]
        if queries or doms:
            print(f"Asking Ollama to categorise {len(doms)} sites and {len(queries)} searches…", flush=True)
            ai.label('query', list(queries.items()))
            ai.label('domain', doms)
            known = archive.labels(conn)
    for r in rows:
        r['category'] = categorize(r, known)
    return rows

def group(rows):
    """{category: {'searches': {norm: info}, 'pages': {url: info}, 'domains': Counter}}"""
    cats = defaultdict(lambda: {'searches': OrderedDict(), 'pages': OrderedDict(), 'domains': Counter(),
                                'secs': 0.0, 'dom_secs': Counter()})
    for r in rows:
        g = cats[r['category']]
        g['secs'] += r.get('secs', 0)
        if r['engine']:
            k = normalize_query(r['query']) or r['query']
            s = g['searches'].get(k)
            if s:
                s['count'] += 1; s['last'] = r['day']
            else:
                g['searches'][k] = {'query': r['query'], 'engine': r['engine'], 'url': r['url'],
                                    'count': 1, 'first': r['day'], 'last': r['day'], 'hm': r['hm']}
        else:
            p = g['pages'].get(r['url'])
            if p:
                p['count'] += 1; p['last'] = r['day']; p['secs'] += r.get('secs', 0)
                if not p['title'] and r['title']: p['title'] = r['title']
            else:
                g['pages'][r['url']] = {'title': r['title'], 'url': r['url'], 'domain': r['domain'],
                                        'count': 1, 'first': r['day'], 'last': r['day'], 'hm': r['hm'],
                                        'secs': r.get('secs', 0)}
            g['domains'][_bare(r['domain'])] += 1
            g['dom_secs'][_bare(r['domain'])] += r.get('secs', 0)
    return dict(cats)

def _size(g):
    return len(g['searches']) + len(g['pages'])

def _ordered(cats):
    return sorted(cats.items(), key=lambda kv: (-_size(kv[1]), kv[0]))

def rule_bullets(g):
    out = []
    qs = [s['query'] for s in g['searches'].values()]
    if qs:
        more = f" (+{len(qs) - 8} more)" if len(qs) > 8 else ""
        out.append("You searched for: " + "; ".join(f"*{clean_text(q)}*" for q in qs[:8]) + more)
    if g['domains']:
        out.append("Mostly on: " + ", ".join(f"{clean_text(d)} ({n})" for d, n in g['domains'].most_common(4)))
    site_words = {w for d in g['domains'] for w in words(d)}
    common = [w for w, n in terms(qs + [p['title'] for p in g['pages'].values()], site_words).most_common(8) if n >= 2]
    if common:
        out.append("Recurring words: " + ", ".join(clean_text(w) for w in common))
    return out

def category_section(cat, g, ai, period, use_ai, daily):
    searches, pages = list(g['searches'].values()), list(g['pages'].values())
    out = [f"## {cat}", f"*{_n(len(searches), 'search', 'searches')} · {_n(len(pages), 'page')} · ~{_dur(g['secs'])}*", ""]
    bullets = None
    if use_ai and _size(g) >= AI_MIN_ITEMS:
        top_pages = sorted(pages, key=lambda p: -p['count'])
        bullets = ai.summarize(cat, period, [s['query'] for s in searches],
                               [(p['title'] or p['url'], _bare(p['domain'])) for p in top_pages])
    out += [f"- {b}" for b in (bullets or rule_bullets(g))]
    out.append("")
    if searches:
        out.append(f"**Searches ({len(searches)})**")
        for s in searches[:60]:
            when = s['hm'] if daily else _fmt_day(datetime.date.fromisoformat(s['first']))
            times = f" ×{s['count']}" if s['count'] > 1 else ""
            out.append(f"- {when} · [{clean_text(s['query'])}]({clean_link_target(s['url'])}){times}")
        out.append("")
    if pages:
        cap = 40 if daily else 30
        top = sorted(pages, key=lambda p: -p['count'])[:cap]
        out.append(f"> [!example]- Pages ({len(pages)}{', top ' + str(cap) if len(pages) > cap else ''})")
        for p in top:
            times = (f" ×{p['count']}" if p['count'] > 1 else "") + (f" · {_dur(p['secs'])}" if p['secs'] >= 60 else "")
            tags = ""
            if EXTERNAL_TAGGER:
                try: tags = " " + " ".join(f"`{clean_tag(t)}`" for t in (EXTERNAL_TAGGER(p['title'], p['url'], {}) or []))
                except Exception as e: warn(f"EXTERNAL_TAGGER failed: {e}")
            out.append(f"> - {_link(p['title'], p['url'])} — {clean_text(_bare(p['domain']))}{times}{tags}")
        out.append("")
    return out

# ------------------------------------------------------------------ notes
def write_daily(day, rows, ai, use_ai, existing_days, coverage_end):
    iso = day.isoformat()
    cats = group(rows)
    y, w = _week_key(day)
    prev = max((d for d in existing_days if d < day), default=None)
    nxt = min((d for d in existing_days if d > day), default=None)
    nav = [f"[[daily/{prev.isoformat()}|‹ {_fmt_day(prev)}]]" if prev else None,
           f"[[weekly/{_week_name(y, w)}|Week {w}]]", "[[Dashboard]]",
           f"[[daily/{nxt.isoformat()}|{_fmt_day(nxt)} ›]]" if nxt else None]
    n_s = sum(len(g['searches']) for g in cats.values()); n_p = sum(len(g['pages']) for g in cats.values())
    tags = ['browsing'] + [_slug(c) for c, _ in _ordered(cats)]
    out = ['---', f'date: {iso}', 'type: browser-activity', f"tags: [{', '.join(tags)}]", '---', '',
           f"# {day:%A, %B} {day.day}, {day.year}", ' · '.join(x for x in nav if x), '']
    if day == datetime.date.today():
        out += [f"> [!note] In progress — saved through {coverage_end:%H:%M}. This note is rebuilt on every run.", '']
    secs = sum(g['secs'] for g in cats.values())
    out += [f"**{_n(n_s, 'search', 'searches')} · {_n(n_p, 'page')} · ~{_dur(secs)} active** across "
            f"{_n(len(cats), 'category', 'categories')}", '']
    for cat, g in _ordered(cats):
        out += category_section(cat, g, ai, f"{day:%A %B} {day.day}, {day.year}", use_ai, daily=True)
    path = DAILY_DIR / f"{iso}.md"
    with _open_private(path) as f: f.write("\n".join(out) + "\n")
    if OBSIDIAN_VAULT:
        try: shutil.copy(path, OBSIDIAN_VAULT / f"{iso}.md")
        except OSError as e: warn(f"could not copy to Obsidian vault: {e}")
    return path

def write_weekly(y, w, rows, ai, use_ai, existing_days):
    start, end = _week_bounds(y, w)
    cats = group(rows)
    period = f"week of {start:%B} {start.day}, {start.year}"
    out = ['---', f'week: {_week_name(y, w)}', f'start: {start.isoformat()}', f'end: {end.isoformat()}',
           'type: browser-weekly', '---', '',
           f"# Week {w}, {y} — {_fmt_day(start)} to {_fmt_day(end)}", '[[Dashboard]]', '',
           f"**~{_dur(sum(g['secs'] for g in cats.values()))} of active browsing** · "
           + " · ".join(f"{c} {_dur(g['secs'])}" for c, g in sorted(cats.items(), key=lambda kv: -kv[1]['secs'])[:5]), '']
    if use_ai and cats:
        by_cat = {c: ([s['query'] for s in g['searches'].values()],
                      [p['title'] for p in sorted(g['pages'].values(), key=lambda p: -p['count']) if p['title']])
                  for c, g in _ordered(cats)}
        overview = ai.overview(period, by_cat)
        if overview:
            out += ['## Overview'] + [f"- {b}" for b in overview] + ['']
    days = sorted(d for d in existing_days if start <= d <= end)
    if days:
        out.append("**Days:** " + " · ".join(f"[[daily/{d.isoformat()}|{_fmt_day(d)}]]" for d in days))
        out.append('')
    for cat, g in _ordered(cats):
        out += category_section(cat, g, ai, period, use_ai, daily=False)
    path = WEEKLY_DIR / f"{_week_name(y, w)}.md"
    with _open_private(path) as f: f.write("\n".join(out) + "\n")
    return path

def write_notes(conn, ai, days, today=None):
    """Rebuild the daily notes for `days` and the weekly notes containing them."""
    today = today or datetime.date.today()
    if not days: return 0, 0
    weeks = sorted({_week_key(d) for d in days})
    start = min(_week_bounds(*weeks[0])[0], min(days))
    end = max(_week_bounds(*weeks[-1])[1], max(days))
    rows = prepare(conn, ai, archive.rows(conn, start, end))
    existing = set(archive.all_days(conn))
    cov = archive.coverage(conn)
    by_day = defaultdict(list)
    for r in rows: by_day[r['day']].append(r)
    use_ai = ai.enabled and not ai.down
    if use_ai:
        print(f"Writing {len(days)} daily and {len(weeks)} weekly notes with Ollama "
              "(the first run can take a while; one dot per note) ", end='', flush=True)
    for d in sorted(days):
        write_daily(d, by_day.get(d.isoformat(), []), ai, (today - d).days < AI_DAILY_DAYS, existing, cov[1])
        if use_ai: print('.', end='', flush=True)
    this_week = _week_key(today)
    for y, w in weeks:
        s, e = _week_bounds(y, w)
        wrows = [r for r in rows if s.isoformat() <= r['day'] <= e.isoformat()]
        weeks_ago = (_week_bounds(*this_week)[0] - s).days // 7
        write_weekly(y, w, wrows, ai, weeks_ago < AI_WEEKLY_WEEKS, existing)
        if use_ai: print('.', end='', flush=True)
    if use_ai: print()
    return len(days), len(weeks)

# ------------------------------------------------------------------ dashboard
def write_dashboard(conn, ai, today=None, n_weeks=8):
    today = today or datetime.date.today()
    cov = archive.coverage(conn)
    out = ['---', 'type: browser-dashboard', '---', '', '# Browsing Dashboard',
           f"*Updated {datetime.datetime.now():%a %b %d, %H:%M}*", '']
    if not cov:
        out.append("Nothing saved yet. Run `summarizer` to save your browser history.")
        with _open_private(DASHBOARD_PATH) as f: f.write("\n".join(out) + "\n")
        return DASHBOARD_PATH
    first, last, n = cov
    out += ["> [!success] Safe to clear your browser history",
            f"> Everything up to **{last:%a %b} {last.day}, {last:%H:%M}** is saved — {n:,} visits since "
            f"{first:%b} {first.day}, {first.year}. Clearing Brave's history now loses nothing; "
            "these notes are rebuilt from the archive.", '']

    this_week = _week_key(today)
    weeks = []
    y, w = this_week
    for i in range(n_weeks):
        weeks.insert(0, (y, w))
        prev = _week_bounds(y, w)[0] - datetime.timedelta(days=1)
        y, w = _week_key(prev)
    start = _week_bounds(*weeks[0])[0]
    rows = prepare(conn, ai, archive.rows(conn, start, today))
    recent = [r for r in rows if r['day'] >= (today - datetime.timedelta(days=6)).isoformat()]
    month = [r for r in rows if r['day'] >= (today - datetime.timedelta(days=29)).isoformat()]

    # --- this week at a glance
    out.append("## Last 7 days")
    cats7 = group(recent)
    bullets = None
    if cats7 and ai.enabled:
        by_cat = {c: ([s['query'] for s in g['searches'].values()],
                      [p['title'] for p in sorted(g['pages'].values(), key=lambda p: -p['count']) if p['title']])
                  for c, g in _ordered(cats7)}
        bullets = ai.overview(f"the 7 days ending {today:%B} {today.day}", by_cat)
    if not bullets:
        bullets = []
        for c, g in _ordered(cats7)[:6]:
            qs = [clean_text(s['query']) for s in g['searches'].values()][:4]
            bullets.append(f"**{c}** — {_n(len(g['searches']), 'search', 'searches')}, {_n(len(g['pages']), 'page')}"
                           + (": " + "; ".join(f"*{q}*" for q in qs) if qs else ""))
    out += [f"- {b}" for b in bullets] or ["- No activity saved in the last 7 days."]
    secs7 = sum(g['secs'] for g in cats7.values())
    if secs7:
        out += ['', f"*About {_dur(secs7)} of active browsing in the last 7 days (≈{_dur(secs7 / 7)} a day): "
                + ", ".join(f"{c} {_dur(g['secs'])}" for c, g in sorted(cats7.items(), key=lambda kv: -kv[1]['secs'])[:5]) + ".*"]
    yw = _week_name(*this_week)
    out += ['', f"[[weekly/{yw}|This week's note]] · [[daily/{(today - datetime.timedelta(days=1)).isoformat()}|Yesterday]]", '']

    # --- trends table
    week_of = {}
    for r in rows:
        week_of.setdefault(r['day'], _week_key(datetime.date.fromisoformat(r['day'])))
    activity = defaultdict(lambda: defaultdict(set))   # cat -> week -> {(day, item)}
    for r in rows:
        item = ('q', normalize_query(r['query'])) if r['engine'] else ('p', r['url'])
        activity[r['category']][week_of[r['day']]].add((r['day'], item))
    totals = {c: sum(len(v) for v in wk.values()) for c, wk in activity.items()}
    out += [f"## Trends — last {n_weeks} weeks", "*Distinct pages + searches per day, summed per week.*", '',
            "| Category | " + " | ".join(f"[[weekly/{_week_name(*k)}\\|W{k[1]}]]" for k in weeks) + " | Trend |",
            "|---|" + "---:|" * len(weeks) + "---|"]
    for c in sorted(totals, key=lambda c: -totals[c])[:12]:
        counts = [len(activity[c].get(k, ())) for k in weeks]
        top = max(counts) or 1
        spark = "".join(SPARK[min(7, round(v / top * 7))] if v else "·" for v in counts)
        out.append(f"| {c} | " + " | ".join(str(v) if v else "·" for v in counts) + f" | `{spark}` |")
    out.append('')

    secs_by = defaultdict(lambda: defaultdict(float))   # cat -> week -> seconds
    for r in rows:
        secs_by[r['category']][week_of[r['day']]] += r.get('secs', 0)
    week_tot = [sum(secs_by[c].get(k, 0) for c in secs_by) for k in weeks]
    out += [f"## Time — hours per week", f"*Estimated active time: gaps between page visits, each capped at "
            f"{IDLE_CAP_MINUTES} min. Background tabs don't count.*", '',
            "| Category | " + " | ".join(f"W{k[1]}" for k in weeks) + " | Trend |",
            "|---|" + "---:|" * len(weeks) + "---|"]
    for c in sorted(secs_by, key=lambda c: -sum(secs_by[c].values()))[:12]:
        vals = [secs_by[c].get(k, 0) for k in weeks]
        top = max(vals) or 1
        spark = "".join(SPARK[min(7, round(v / top * 7))] if v >= 180 else "·" for v in vals)
        out.append(f"| {c} | " + " | ".join(_hours(v) for v in vals) + f" | `{spark}` |")
    out.append("| **Total** | " + " | ".join(f"**{_hours(v)}**" for v in week_tot) + " | |")
    out.append('')

    # --- 30-day mix
    cats30 = group(month)
    if cats30:
        out += ["## Last 30 days — where your time went", "```mermaid", "pie showData", '    title Hours by category']
        for c, g in sorted(cats30.items(), key=lambda kv: -kv[1]['secs'])[:9]:
            if g['secs'] >= 180: out.append(f'    "{c}" : {g["secs"] / 3600:.1f}')
        out += ["```", '']
        sites, site_cats = Counter(), defaultdict(Counter)
        for c, g in cats30.items():
            for d, v in g['dom_secs'].items():
                sites[d] += v
                site_cats[d][c] += v
        site_cat = {d: cs.most_common(1)[0][0] for d, cs in site_cats.items()}
        if sites:
            out += ["**Top sites by time:**", '', "| Site | Time | Category |", "|---|---:|---|"]
            for d, v in sites.most_common(12):
                out.append(f"| {clean_text(d)} | {_dur(v)} | {site_cat[d]} |")
            out.append('')

    # --- searches by category
    out += ["## What you searched — last 30 days", '']
    for c, g in _ordered(cats30):
        qs = sorted(g['searches'].values(), key=lambda s: s['last'], reverse=True)
        if not qs: continue
        out.append(f"### {c} ({len(qs)})")
        for s in qs[:12]:
            times = f" ×{s['count']}" if s['count'] > 1 else ""
            out.append(f"- [{clean_text(s['query'])}]({clean_link_target(s['url'])}) · "
                       f"{_fmt_day(datetime.date.fromisoformat(s['last']))}{times}")
        if len(qs) > 12: out.append(f"- *…and {len(qs) - 12} more in the weekly notes*")
        out.append('')

    # --- recurring interests
    by_term_days = defaultdict(set)
    for r in rows:
        if r['category'] == 'Misc' and not r['engine']: continue
        text = r['query'] if r['engine'] else r['title']
        site = set(words(r['domain']))
        for t in terms([text], site):
            by_term_days[t].add(r['day'])
    recurring = sorted(((t, ds) for t, ds in by_term_days.items() if len(ds) >= 3),
                       key=lambda x: (-len(x[1]), x[0]))[:15]
    if recurring:
        out += ["## Topics you keep coming back to",
                f"*Words in your searches and page titles on 3+ different days (last {n_weeks} weeks).*", '',
                "| Topic | Days | Last seen |", "|---|---:|---|"]
        for t, ds in recurring:
            out.append(f"| {clean_text(t)} | {len(ds)} | {_fmt_day(datetime.date.fromisoformat(max(ds)))} |")
        out.append('')

    # --- shopping
    shop_pages = []
    for c in ('Shopping', 'Home & DIY'):
        if c in cats30: shop_pages += [p for p in cats30[c]['pages'].values() if p['title']]
    shop_q = [s for c in ('Shopping', 'Home & DIY') if c in cats30 for s in cats30[c]['searches'].values()]
    if shop_pages or shop_q:
        out += ["## Shopping — what you looked at (last 30 days)", '']
        if shop_q:
            out.append("**Searched:** " + "; ".join(f"*{clean_text(s['query'])}*" for s in shop_q[:15]))
            out.append('')
        for p in sorted(shop_pages, key=lambda p: (-p['count'], p['last']))[:15]:
            times = f" ×{p['count']}" if p['count'] > 1 else ""
            out.append(f"- {_link(p['title'], p['url'])} — {clean_text(_bare(p['domain']))}{times}")
        out.append('')

    # --- recent days
    out += ["## Recent days", '']
    days = sorted({r['day'] for r in rows}, reverse=True)[:10]
    for d in days:
        g = group([r for r in rows if r['day'] == d])
        n_s = sum(len(x['searches']) for x in g.values()); n_p = sum(len(x['pages']) for x in g.values())
        top = ", ".join(c for c, _ in sorted(g.items(), key=lambda kv: -kv[1]['secs'])[:3])
        secs = sum(x['secs'] for x in g.values())
        out.append(f"- [[daily/{d}|{_fmt_day(datetime.date.fromisoformat(d))}]] — ~{_dur(secs)} · "
                   f"{_n(n_s, 'search', 'searches')}, {_n(n_p, 'page')} · {top}")
    out.append('')
    with _open_private(DASHBOARD_PATH) as f: f.write("\n".join(out) + "\n")
    return DASHBOARD_PATH
