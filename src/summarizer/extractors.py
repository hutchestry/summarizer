"""Read individual visits from each browser's history database.

Every function takes `since` (a Unix timestamp, or None for all history) and
returns dicts: browser, url, title, ts (Unix seconds).
"""
import sqlite3, tempfile
from pathlib import Path
from .utils import (copy_sqlite, warn, chrome_to_unix, safari_to_unix, firefox_to_unix,
                    CHROME_EPOCH_OFFSET, SAFARI_EPOCH_OFFSET)
from .config import BROWSERS

def safari_history_path(): return Path.home()/ 'Library/Safari/History.db'
def chrome_history_path(): return Path.home()/ 'Library/Application Support/Google/Chrome/Default/History'
def brave_history_path(): return Path.home()/ 'Library/Application Support/BraveSoftware/Brave-Browser/Default/History'
def firefox_history_path():
    base=Path.home()/ 'Library/Application Support/Firefox/Profiles'
    prof=list(base.glob('*.default*'))
    return prof[0]/'places.sqlite' if prof else None

def _query(name, path, sql, params):
    """Copy the db to a temp dir (never write into the browser's own folder) and run sql."""
    if not path or not path.exists(): return []
    with tempfile.TemporaryDirectory() as tmp:
        dst=copy_sqlite(path, tmp)
        if not dst: return []
        try:
            conn=sqlite3.connect(dst)
            try: return conn.execute(sql, params).fetchall()
            finally: conn.close()
        except sqlite3.Error as e:
            warn(f"{name}: could not read history: {e}")
            return []

def _entries(browser, rows, to_unix):
    """rows: (url, title, time[, duration in microseconds])"""
    out=[]
    for r in rows:
        u,t,ts=r[0],r[1],r[2]
        if not (u and ts): continue
        dur=r[3]/1_000_000 if len(r)>3 and r[3] else None
        out.append({"browser":browser,"url":u,"title":t or "","ts":to_unix(ts),"duration":dur})
    return out

def extract_chrome_like(name, path, since=None):
    cutoff=int((since+CHROME_EPOCH_OFFSET)*1_000_000) if since else 0
    # One row per visit. Skip subframes (3, 4) and reloads (8).
    rows=_query(name, path,
        "SELECT u.url, u.title, v.visit_time, v.visit_duration FROM visits v JOIN urls u ON u.id=v.url "
        "WHERE v.visit_time>? AND (v.transition & 255) NOT IN (3,4,8)", (cutoff,))
    return _entries(name, rows, chrome_to_unix)

def extract_safari(since=None):
    cutoff=(since-SAFARI_EPOCH_OFFSET) if since else 0
    rows=_query("Safari", safari_history_path(),
        "SELECT history_items.url, history_visits.title, history_visits.visit_time FROM history_items "
        "JOIN history_visits ON history_items.id=history_visits.history_item WHERE visit_time > ?", (cutoff,))
    return _entries("Safari", rows, safari_to_unix)

def extract_firefox(since=None):
    cutoff=int(since*1_000_000) if since else 0
    # One row per visit. Skip redirects (5, 6) and reloads (9).
    rows=_query("Firefox", firefox_history_path(),
        "SELECT p.url, p.title, v.visit_date FROM moz_historyvisits v JOIN moz_places p ON p.id=v.place_id "
        "WHERE v.visit_date>? AND v.visit_type NOT IN (5,6,9)", (cutoff,))
    return _entries("Firefox", rows, firefox_to_unix)

EXTRACTORS={
    'Brave':   lambda since: extract_chrome_like('Brave', brave_history_path(), since),
    'Chrome':  lambda since: extract_chrome_like('Chrome', chrome_history_path(), since),
    'Safari':  extract_safari,
    'Firefox': extract_firefox,
}

def get_all_entries(since=None):
    """since: {browser name: Unix timestamp or None}."""
    since=since or {}
    ents=[]
    for name in BROWSERS:
        extract=EXTRACTORS.get(name)
        if not extract:
            warn(f"unknown browser {name!r} in BROWSERS (choose from {', '.join(EXTRACTORS)})")
            continue
        ents+=extract(since.get(name))
    return ents
