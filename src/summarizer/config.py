from pathlib import Path

# ---------------------------------------------------------------- locations
DATA_DIR = Path.home()/ 'Documents/browser-summaries'
# Permanent archive of every saved visit (URLs redacted). Kept OUTSIDE the vault
# so it is never synced with it. Notes and the dashboard are rebuilt from this,
# so browser history can be cleared once a run has saved it.
ARCHIVE_PATH = DATA_DIR/'archive.sqlite3'
BASE_OUTPUT = DATA_DIR/'Summarizer'  # an Obsidian vault
DAILY_DIR = BASE_OUTPUT/'daily'
WEEKLY_DIR = BASE_OUTPUT/'weekly'
DASHBOARD_PATH = BASE_OUTPUT/'Dashboard.md'
LOG_DIR = Path.home()/ 'Library/Logs/summarizer'

# ---------------------------------------------------------------- browsers
# Browsers to read. Any of: "Brave", "Chrome", "Firefox", "Safari".
# (Safari also needs Full Disk Access; leaving it out avoids that warning.)
BROWSERS=["Brave"]

# ---------------------------------------------------------------- local AI (Ollama)
# Writes the summaries and labels sites the built-in rules don't know.
# Runs on this Mac: start it with `brew services start ollama`. The model is
# imported from ~/MODELS (see README); any model in `ollama list` works.
# If Ollama isn't running, notes fall back to rule-based summaries.
AI_ENABLED=True
OLLAMA_URL="http://localhost:11434"   # must be localhost; anything else is refused
OLLAMA_MODEL="gemma4-e4b"
# How long Ollama keeps the model in memory after the summarizer's last request
# (Ollama's own default is 5m). Short, so the ~6 GB is freed right after a run.
OLLAMA_KEEP_ALIVE="1m"
# Let the model "think" before answering. Off: ~10x faster with Gemma 4 and the
# summaries were just as good in testing. None = the model's own default.
OLLAMA_THINK=False
AI_DAILY_DAYS=14     # AI-summarize daily notes this many days back (older: rules only)
AI_WEEKLY_WEEKS=8    # AI-summarize this many recent weekly notes
AI_MIN_ITEMS=3       # categories with fewer searches+pages get rule-based bullets

# ---------------------------------------------------------------- time estimates
# Active time is estimated: each visit gets the time until your next page visit,
# at most this many minutes (a longer gap means you were away), and no more than
# Brave/Chrome's own record of how long the page stayed open.
IDLE_CAP_MINUTES=10

# ---------------------------------------------------------------- categories
# Your own site -> category rules; they win over the built-in ones.
# A key matches that domain and its subdomains, e.g. "example.com".
CUSTOM_DOMAINS={
    # "example.com": "Shopping",
}
# Your own keywords per category (whole words), added to the built-in ones.
CUSTOM_KEYWORDS={
    # "School": ["mycollege"],
}
# Extra domains to leave out of summaries entirely (sign-in pages etc. are built in).
IGNORE_DOMAINS=[]

# ---------------------------------------------------------------- privacy
# PRIVACY: the vault holds your browsing summaries. If the vault is synced
# (iCloud, Obsidian Sync, Dropbox, a git remote...), your history leaves this Mac.
OBSIDIAN_VAULT=None   # optional *second* vault that daily notes are copied into
OBSIDIAN_DAILY_TEMPLATE=None
SYNC_TO_OBSIDIAN=False

# PRIVACY: a tagger receives every page title and URL you visited. If it calls a
# remote service (an LLM API, a web classifier...), your browsing history is
# sent to that service. Prefer local models/rules.
LLM_TAGGER=None
EXTERNAL_TAGGER=None  # optional hook: EXTERNAL_TAGGER(text, url, meta) -> [tags...]

# Strip query strings, fragments and credentials from URLs before they are saved
# (they often hold reset tokens, OAuth codes, session ids, signed share links).
# Search queries (?q=, Amazon ?k=, YouTube search) and YouTube video ids are kept.
REDACT_URLS=True

# Delete notes older than this many days (None = keep forever). The archive
# itself is never pruned, so deleted notes can be rebuilt with --rebuild.
RETENTION_DAYS=None

DAYS_FOR_DAILY=1
DAYS_FOR_WEEKLY=7
TOP_N_TOPICS=2
MAX_WEEKLY_ITEMS=1000

# ---------------------------------------------------------------- personal settings
# Settings you don't want in git (your school, employer, bank...) go in
# config_local.py next to this file; git ignores it. Anything defined there
# overrides the values above. See config_local.example.py.
try:
    from .config_local import *  # noqa: F401,F403
except ImportError:
    pass

def ensure_dirs():
    # Summaries contain browsing history: only this user may open the folders.
    # chmod as well as mkdir, so folders created by older versions get fixed too.
    for d in (DATA_DIR, BASE_OUTPUT, DAILY_DIR, WEEKLY_DIR):
        d.mkdir(mode=0o700, parents=True, exist_ok=True)
        d.chmod(0o700)
