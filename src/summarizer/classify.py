"""Categorising visits: search-engine detection, site rules, keyword rules.

Order for a page:   ignored? -> your CUSTOM_DOMAINS -> built-in site list
                    -> keywords in the title -> label cached from Ollama -> Misc
Order for a search: engine default (Amazon -> Shopping) -> keywords in the
                    query -> label cached from Ollama -> Misc
"""
import re, urllib.parse
from collections import Counter
from .config import CUSTOM_DOMAINS, CUSTOM_KEYWORDS, IGNORE_DOMAINS

CATEGORIES = ['AI', 'Coding', 'Cloud/Infra', 'School', 'Work', 'Shopping', 'Finance',
              'Research', 'Reference', 'News', 'Video', 'Entertainment', 'Social',
              'Travel', 'Health', 'Home & DIY', 'Misc']

# (engine, host regex, path regex, query parameter)
SEARCH_ENGINES = [
    ('google',     r'(^|\.)google\.[a-z.]+$',   r'^/search$',       'q'),
    ('bing',       r'(^|\.)bing\.com$',         r'^/search$',       'q'),
    ('duckduckgo', r'(^|\.)duckduckgo\.com$',   r'^/(html/?)?$',    'q'),
    ('brave',      r'^search\.brave\.com$',     r'^/search$',       'q'),
    ('kagi',       r'(^|\.)kagi\.com$',         r'^/search$',       'q'),
    ('youtube',    r'(^|\.)youtube\.com$',      r'^/results$',      'search_query'),
    ('amazon',     r'(^|\.)amazon\.[a-z.]+$',   r'^/s/?$',          'k'),
]
_ENGINES = [(n, re.compile(h), re.compile(p), q) for n, h, p, q in SEARCH_ENGINES]
ENGINE_CATEGORY = {'amazon': 'Shopping'}

def extract_search_query(url):
    p = urllib.parse.urlsplit(url or '')
    host = (p.hostname or '').lower()
    for name, host_rx, path_rx, param in _ENGINES:
        if host_rx.search(host) and path_rx.search(p.path or '/'):
            q = urllib.parse.parse_qs(p.query).get(param, [''])[0].strip()
            if q: return name, q
    return None, None

# A key matches that domain and all its subdomains.
DOMAIN_CATEGORIES = {
    'AI': ['openai.com', 'chatgpt.com', 'claude.ai', 'claude.com', 'anthropic.com', 'huggingface.co',
           'perplexity.ai', 'ollama.com', 'gemini.google.com', 'aistudio.google.com', 'mistral.ai',
           'together.ai', 'replicate.com', 'lmarena.ai', 'openrouter.ai'],
    'Coding': ['github.com', 'gitlab.com', 'bitbucket.org', 'stackoverflow.com', 'stackexchange.com',
               'superuser.com', 'serverfault.com', 'pypi.org', 'npmjs.com', 'developer.mozilla.org',
               'python.org', 'readthedocs.io', 'readthedocs.org', 'rust-lang.org', 'go.dev', 'crates.io',
               'developer.apple.com', 'w3schools.com', 'geeksforgeeks.org', 'leetcode.com', 'replit.com',
               'codepen.io', 'jsfiddle.net', 'regex101.com', 'brew.sh', 'code.visualstudio.com'],
    'Cloud/Infra': ['aws.amazon.com', 'console.aws.amazon.com', 'portal.azure.com', 'azure.microsoft.com',
                    'cloud.google.com', 'console.cloud.google.com', 'docker.com', 'kubernetes.io',
                    'cloudflare.com', 'vercel.com', 'netlify.com', 'digitalocean.com', 'heroku.com',
                    'fly.io', 'render.com', 'synology.com', 'tailscale.com'],
    'School': ['instructure.com', 'canvas.net', 'blackboard.com',
               'coursera.org', 'edx.org', 'khanacademy.org', 'udemy.com', 'chegg.com', 'quizlet.com',
               'gradescope.com', 'pearson.com', 'mheducation.com', 'cengage.com', 'zybooks.com'],
    'Work': ['office.com', 'microsoft365.com', 'sharepoint.com', 'onedrive.live.com', 'outlook.office.com',
             'outlook.live.com', 'outlook.office365.com', 'teams.microsoft.com', 'myapps.microsoft.com',
             'mail.google.com', 'docs.google.com', 'drive.google.com', 'calendar.google.com',
             'notion.so', 'slack.com', 'zoom.us', 'atlassian.net', 'trello.com', 'asana.com',
             'figma.com', 'canva.com', 'dropbox.com', 'box.com', 'icloud.com', 'linear.app'],
    'Shopping': ['amazon.com', 'ebay.com', 'bestbuy.com', 'walmart.com', 'target.com', 'costco.com',
                 'etsy.com', 'newegg.com', 'bhphotovideo.com', 'microcenter.com', 'aliexpress.com',
                 'temu.com', 'wayfair.com', 'apple.com/shop', 'samsclub.com',
                 'rei.com', 'zappos.com', 'nordstrom.com', 'macys.com', 'kohls.com', 'ikea.com',
                 'adorama.com', 'chewy.com', 'shopify.com', 'camelcamelcamel.com', 'slickdeals.net'],
    'Home & DIY': ['homedepot.com', 'lowes.com', 'acehardware.com', 'harborfreight.com', 'menards.com',
                   'houzz.com', 'thisoldhouse.com', 'familyhandyman.com'],
    'Finance': ['chase.com', 'bankofamerica.com', 'wellsfargo.com', 'capitalone.com', 'citi.com',
                'americanexpress.com', 'discover.com', 'paypal.com', 'venmo.com', 'fidelity.com',
                'vanguard.com', 'schwab.com', 'robinhood.com', 'coinbase.com', 'creditkarma.com',
                'irs.gov', 'turbotax.intuit.com', 'mint.intuit.com',
                'studentaid.gov', 'navient.com', 'nelnet.com', 'mohela.com',
                'finance.yahoo.com', 'marketwatch.com', 'morningstar.com', 'nerdwallet.com'],
    'Research': ['arxiv.org', 'scholar.google.com', 'researchgate.net', 'semanticscholar.org',
                 'pubmed.ncbi.nlm.nih.gov', 'ncbi.nlm.nih.gov', 'nature.com', 'sciencedirect.com',
                 'ieee.org', 'acm.org', 'jstor.org', 'springer.com', 'wiley.com', 'paperswithcode.com',
                 'ssrn.com', 'plos.org'],
    'Reference': ['wikipedia.org', 'wikihow.com', 'britannica.com', 'merriam-webster.com',
                  'dictionary.com', 'wolframalpha.com', 'archive.org', 'translate.google.com',
                  'maps.google.com', 'weather.com'],
    'News': ['nytimes.com', 'bbc.com', 'bbc.co.uk', 'cnn.com', 'reuters.com', 'bloomberg.com',
             'washingtonpost.com', 'apnews.com', 'npr.org', 'theverge.com', 'arstechnica.com',
             'techcrunch.com', 'wsj.com', 'news.ycombinator.com', 'ajc.com', 'theguardian.com',
             'axios.com', 'wired.com', 'engadget.com', '9to5mac.com', 'macrumors.com', 'news.google.com'],
    'Video': ['youtube.com', 'youtu.be', 'vimeo.com', 'twitch.tv'],
    'Entertainment': ['netflix.com', 'hulu.com', 'disneyplus.com', 'max.com', 'primevideo.com',
                      'spotify.com', 'imdb.com', 'rottentomatoes.com', 'steampowered.com', 'ign.com',
                      'music.apple.com', 'tv.apple.com', 'peacocktv.com', 'paramountplus.com'],
    'Social': ['reddit.com', 'twitter.com', 'x.com', 'facebook.com', 'instagram.com', 'linkedin.com',
               'threads.net', 'bsky.app', 'mastodon.social', 'discord.com', 'tiktok.com', 'pinterest.com',
               'quora.com', 'medium.com', 'substack.com'],
    'Travel': ['airbnb.com', 'booking.com', 'expedia.com', 'delta.com', 'southwest.com', 'united.com',
               'aa.com', 'tripadvisor.com', 'hotels.com', 'kayak.com', 'google.com/travel', 'marriott.com',
               'hilton.com', 'vrbo.com', 'flyfrontier.com', 'spirit.com'],
    'Health': ['webmd.com', 'mayoclinic.org', 'nih.gov', 'healthline.com', 'mychart.com',
               'clevelandclinic.org', 'cdc.gov', 'goodrx.com', 'zocdoc.com'],
}

# Sign-in, redirect and browser-internal pages: never summarised.
IGNORED_DOMAINS = ['login.microsoftonline.com', 'login.live.com', 'accounts.google.com',
                   'appleid.apple.com', 'idmsa.apple.com', 'okta.com', 'auth0.com',
                   'duosecurity.com', 'login.gov', 'localhost', '127.0.0.1', 'search.brave.com',
                   'account.brave.com', 'consent.google.com', 'consent.youtube.com']
_IGNORED_PREFIXES = ('login.', 'signin.', 'sso.', 'auth.', 'idp.', 'device.login.')

def _build_domain_map():
    m = {}
    for cat, domains in DOMAIN_CATEGORIES.items():
        for d in domains: m[d] = cat
    m.update({k.lower(): v for k, v in CUSTOM_DOMAINS.items()})
    return m
_DOMAIN_MAP = _build_domain_map()

def _suffixes(domain):
    parts = domain.split('.')
    return ['.'.join(parts[i:]) for i in range(len(parts))]

def is_ignored(domain):
    domain = (domain or '').lower()
    if not domain or domain.startswith(_IGNORED_PREFIXES): return True
    ignored = set(IGNORED_DOMAINS) | {d.lower() for d in IGNORE_DOMAINS}
    return any(s in ignored for s in _suffixes(domain))

def domain_category(domain, path=''):
    domain = (domain or '').lower()
    if domain.startswith('www.'): domain = domain[4:]
    first = (path or '/').strip('/').split('/')[0]
    for s in _suffixes(domain):
        if first and f"{s}/{first}" in _DOMAIN_MAP: return _DOMAIN_MAP[f"{s}/{first}"]
        if s in _DOMAIN_MAP: return _DOMAIN_MAP[s]
    if domain.startswith('shop.') or domain.startswith('store.'): return 'Shopping'
    if domain.endswith('.edu'): return 'School'
    return None

# Whole-word keywords (a trailing "s" plural also matches).
KEYWORDS = {
    'AI': ['ai', 'llm', 'llms', 'gpt', 'chatgpt', 'claude', 'openai', 'anthropic', 'llama', 'ollama',
           'gemini', 'mistral', 'huggingface', 'langchain', 'transformer', 'rag', 'embedding',
           'prompt', 'agent', 'mcp', 'diffusion', 'neural', 'machine learning', 'deep learning'],
    'Coding': ['python', 'javascript', 'typescript', 'java', 'golang', 'rust', 'swift', 'kotlin',
               'c++', 'csharp', 'sql', 'regex', 'git', 'github', 'npm', 'pip', 'venv', 'conda',
               'react', 'vue', 'django', 'flask', 'fastapi', 'node', 'nodejs', 'bash', 'zsh',
               'shell', 'vscode', 'xcode', 'api', 'json', 'yaml', 'html', 'css', 'stackoverflow',
               'function', 'compile', 'debug', 'exception', 'traceback', 'syntax', 'library',
               'framework', 'homebrew', 'brew', 'cli', 'sqlite', 'pandas', 'numpy'],
    'Cloud/Infra': ['aws', 'azure', 'gcp', 'docker', 'kubernetes', 'k8s', 'terraform', 'nginx',
                    'linux', 'ubuntu', 'server', 'dns', 'vpn', 'nas', 'synology', 'homelab',
                    'proxmox', 'tailscale', 'ssh'],
    'School': ['course', 'syllabus', 'assignment', 'exam', 'quiz', 'homework', 'lecture',
               'semester', 'professor', 'tuition', 'degree', 'transcript', 'd2l', 'canvas',
               'registration', 'enroll', 'enrollment', 'gpa', 'financial aid'],
    'Shopping': ['price', 'buy', 'deal', 'deals', 'coupon', 'discount', 'sale', 'cart',
                 'checkout', 'order', 'shipping', 'cheapest'],
    'Home & DIY': ['drywall', 'plumbing', 'wiring', 'lumber', 'deck', 'flooring', 'tile',
                   'cabinet', 'paint', 'renovation', 'remodel', 'faucet', 'hvac', 'roof', 'drill',
                   'saw', 'cordless', 'ryobi', 'makita', 'workbench', 'garage'],
    'Finance': ['bank', 'loan', 'mortgage', 'credit', 'tax', 'taxes', 'invest', 'stock', 'stocks',
                'refund', 'budget', 'insurance', 'ira', '401k'],
    'Research': ['paper', 'arxiv', 'study', 'journal', 'research', 'survey', 'thesis'],
    'Reference': ['wikipedia', 'definition', 'meaning', 'docs', 'documentation', 'manual'],
    'News': ['news', 'breaking', 'election'],
    'Video': ['youtube', 'video', 'vimeo', 'twitch'],
    'Travel': ['flight', 'flights', 'hotel', 'airport', 'itinerary', 'trip'],
    'Health': ['symptom', 'symptoms', 'doctor', 'medication', 'pharmacy', 'diet', 'workout'],
}
_KW = {cat: [kw.split() for kw in kws + list(CUSTOM_KEYWORDS.get(cat, []))]
       for cat, kws in KEYWORDS.items()}
for _cat, _kws in CUSTOM_KEYWORDS.items():   # categories only you use
    _KW.setdefault(_cat, [kw.split() for kw in _kws])

def words(text):
    return re.findall(r'[a-z0-9+#]+', (text or '').lower())

def keyword_category(text):
    ws = words(text)
    have = set(ws) | {w[:-1] for w in ws if w.endswith('s')}
    joined = ' ' + ' '.join(ws) + ' '
    scores = Counter()
    for cat, kws in _KW.items():
        for kw in kws:
            if (len(kw) == 1 and kw[0] in have) or (len(kw) > 1 and f" {' '.join(kw)} " in joined):
                scores[cat] += 1
    if not scores: return None
    best = max(scores.values())
    # Ties go to the earlier (more specific) category in CATEGORIES order.
    return next(c for c in CATEGORIES if scores.get(c) == best)

def normalize_query(q):
    return ' '.join(words(q))

def categorize(row, labels):
    """row: dict with domain, url, title, engine, query. labels: {(kind, key): category}."""
    if row.get('engine'):
        q = row['query']
        return (ENGINE_CATEGORY.get(row['engine']) or keyword_category(q)
                or labels.get(('query', normalize_query(q))) or 'Misc')
    path = urllib.parse.urlsplit(row['url']).path
    return (domain_category(row['domain'], path) or keyword_category(row['title'])
            or labels.get(('domain', row['domain'])) or 'Misc')

def needs_label(row):
    """True if rules can't place this row, so Ollama should be asked."""
    if row.get('engine'):
        return not (ENGINE_CATEGORY.get(row['engine']) or keyword_category(row['query']))
    path = urllib.parse.urlsplit(row['url']).path
    return not (domain_category(row['domain'], path) or keyword_category(row['title']))
