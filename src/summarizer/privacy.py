"""Sanitising helpers: everything written to a summary passes through here."""
import datetime, re, urllib.parse
from .config import REDACT_URLS, RETENTION_DAYS, DAILY_DIR, WEEKLY_DIR
from .classify import SEARCH_ENGINES
from .utils import warn

# Query parameters that are safe and useful to keep: each search engine's query
# parameter, plus YouTube's video id.
KEEP_PARAMS = [(re.compile(h), {q}) for _, h, _, q in SEARCH_ENGINES]
KEEP_PARAMS.append((re.compile(r'(^|\.)youtube\.com$'), {'v', 'search_query'}))

def _keep(host):
    keep = set()
    for rx, params in KEEP_PARAMS:
        if rx.search(host): keep |= params
    return keep

def allowed_url(url):
    """Only http(s) pages are summarised: drops file:// (local paths),
    javascript:, data:, chrome:// and similar."""
    return urllib.parse.urlsplit(url or '').scheme in ('http', 'https')

def redact_url(url):
    if not REDACT_URLS: return url
    p = urllib.parse.urlsplit(url)
    host = (p.hostname or '').lower()
    try: port = p.port
    except ValueError: port = None
    netloc = host + (f":{port}" if port else '')   # drops user:password@
    keep = _keep(host)
    query = urllib.parse.urlencode([(k, v) for k, v in urllib.parse.parse_qsl(p.query) if k in keep])
    return urllib.parse.urlunsplit((p.scheme, netloc, p.path, query, ''))

_TAG_OK = re.compile(r'[^A-Za-z0-9/_-]+')

def clean_text(text):
    """Make page-controlled text (titles, search queries) inert in Markdown/Obsidian:
    one line, no raw HTML, no link/code syntax."""
    text = re.sub(r'\s+', ' ', text or '').strip()
    text = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    for ch in '\\[]`':
        text = text.replace(ch, '\\' + ch)
    return text

def clean_link_target(url):
    """Percent-encode anything that could end the (url) part of a link."""
    return urllib.parse.quote(url, safe=":/?#@!$&'*+,;=%~[]")

def clean_tag(tag):
    return _TAG_OK.sub('-', str(tag)).strip('-')

def prune_old_summaries(today=None):
    if not RETENTION_DAYS: return
    cutoff = (today or datetime.date.today()) - datetime.timedelta(days=RETENTION_DAYS)
    # Only files matching this tool's own naming scheme are ever deleted.
    for d, pat in ((DAILY_DIR, r'(\d{4}-\d{2}-\d{2})\.md'),
                   (WEEKLY_DIR, r'(\d{4}-W\d{2})\.md')):
        if not d.exists(): continue
        for f in d.iterdir():
            m = re.fullmatch(pat, f.name)
            if not m: continue
            try:
                key = m.group(1)
                if '-W' in key:   # a week note: compare the week's Sunday
                    y, w = key.split('-W')
                    end = datetime.date.fromisocalendar(int(y), int(w), 7)
                else:
                    end = datetime.date.fromisoformat(key)
                if end < cutoff:
                    f.unlink()
            except (ValueError, OSError) as e:
                warn(f"could not prune {f}: {e}")
