"""The permanent archive: every visit a run has saved, with URLs already redacted.

Browser history can be cleared once a run has saved it; notes and the
dashboard are always rebuilt from here, never from the browser.
"""
import datetime, os, sqlite3, urllib.parse
from .config import ARCHIVE_PATH
from .classify import extract_search_query
from .privacy import allowed_url, redact_url

SCHEMA = """
CREATE TABLE IF NOT EXISTS visits(
    browser TEXT NOT NULL, ts REAL NOT NULL, day TEXT NOT NULL, hm TEXT NOT NULL,
    url TEXT NOT NULL, title TEXT NOT NULL, domain TEXT NOT NULL,
    engine TEXT, query TEXT,
    duration REAL,  -- seconds until the page was left/closed (Brave/Chrome only), not focus time
    PRIMARY KEY (browser, ts, url));
CREATE INDEX IF NOT EXISTS visits_day ON visits(day);
-- Ollama answers, keyed by a hash of model + prompt, so nothing is asked twice.
CREATE TABLE IF NOT EXISTS ai_cache(key TEXT PRIMARY KEY, response TEXT NOT NULL, created TEXT NOT NULL);
-- Categories Ollama gave to sites / searches the rules couldn't place.
CREATE TABLE IF NOT EXISTS ai_labels(kind TEXT NOT NULL, key TEXT NOT NULL, category TEXT NOT NULL,
    PRIMARY KEY (kind, key));
"""

def connect(path=None):
    path = path or ARCHIVE_PATH
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(visits)")}
    if 'duration' not in cols:   # archives made before time tracking
        conn.execute("ALTER TABLE visits ADD COLUMN duration REAL")
        conn.commit()
    os.chmod(path, 0o600)
    return conn

def last_ts(conn, browser):
    r = conn.execute("SELECT MAX(ts) FROM visits WHERE browser=?", (browser,)).fetchone()
    return r[0]

def ingest(conn, entries):
    """Save new visits. Returns (number saved, set of affected days)."""
    days, saved = set(), 0
    with conn:
        for e in entries:
            if not allowed_url(e['url']): continue
            engine, query = extract_search_query(e['url'])
            url = redact_url(e['url'])
            dt = datetime.datetime.fromtimestamp(e['ts'])
            domain = (urllib.parse.urlsplit(url).hostname or '').lower()
            dur = e.get('duration')
            cur = conn.execute(
                "INSERT OR IGNORE INTO visits(browser, ts, day, hm, url, title, domain, engine, query, duration) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (e['browser'], e['ts'], dt.date().isoformat(), dt.strftime('%H:%M'), url,
                 e['title'] or '', domain, engine, query, dur))
            if cur.rowcount:
                saved += 1
                days.add(dt.date())
            elif dur:
                # Already saved: fill in a duration that wasn't known yet (the tab
                # was still open last time, or the visit predates time tracking).
                if conn.execute("UPDATE visits SET duration=? WHERE browser=? AND ts=? AND url=? "
                                "AND (duration IS NULL OR duration=0)",
                                (dur, e['browser'], e['ts'], url)).rowcount:
                    days.add(dt.date())
    return saved, days

def rows(conn, start, end):
    """Visits with start <= day <= end (dates), oldest first."""
    return [dict(r) for r in conn.execute(
        "SELECT * FROM visits WHERE day BETWEEN ? AND ? ORDER BY ts",
        (start.isoformat(), end.isoformat()))]

def all_days(conn):
    return [datetime.date.fromisoformat(r[0]) for r in conn.execute("SELECT DISTINCT day FROM visits")]

def coverage(conn):
    """(first day, last saved datetime, number of visits) or None if empty."""
    r = conn.execute("SELECT MIN(day), MAX(ts), COUNT(*) FROM visits").fetchone()
    if not r[2]: return None
    return datetime.date.fromisoformat(r[0]), datetime.datetime.fromtimestamp(r[1]), r[2]

def labels(conn):
    return {(r['kind'], r['key']): r['category'] for r in conn.execute("SELECT * FROM ai_labels")}

def save_labels(conn, kind, mapping):
    with conn:
        conn.executemany("INSERT OR REPLACE INTO ai_labels(kind, key, category) VALUES (?,?,?)",
                         [(kind, k, v) for k, v in mapping.items()])

def cache_get(conn, key):
    r = conn.execute("SELECT response FROM ai_cache WHERE key=?", (key,)).fetchone()
    return r[0] if r else None

def cache_put(conn, key, response):
    with conn:
        conn.execute("INSERT OR REPLACE INTO ai_cache(key, response, created) VALUES (?,?,?)",
                     (key, response, datetime.datetime.now().isoformat(timespec='seconds')))
