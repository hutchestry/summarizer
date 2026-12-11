# Summarizer

Keep a private, searchable journal of what you searched for, shopped for and researched —
then clear your browser history whenever you want a clean start.

Summarizer saves your browser history (Brave by default; also Chrome, Firefox, Safari) into a
permanent local archive and turns it into Obsidian notes: a daily note, a weekly note and a
**Dashboard** with trends. Once a run has saved your history, you can clear the browser's
history and lose nothing.

---

## 🚀 Quickstart

**Requirements**

- macOS (built and tested on macOS 26, Apple Silicon)
- Python 3.9 or newer (`python3`; Homebrew's is fine)
- Brave (the default). Chrome, Firefox and Safari also work; Safari needs Full Disk Access.
- Optional, for AI summaries: [Homebrew](https://brew.sh) and [Ollama](https://ollama.com) with a model
  (about 5 GB of disk; about 6 GB of memory while a run is using it)
- Optional: [Obsidian](https://obsidian.md) to read the notes (they are plain Markdown)

**Install**

```bash
git clone https://github.com/hutchestry/summarizer.git ~/Documents/_REPOS/summarizer
cd ~/Documents/_REPOS/summarizer
python3 -m venv .venv
.venv/bin/pip install -e .
```

Optional AI summaries:

```bash
brew install ollama
brew services start ollama
ollama pull llama3.1:8b     # any model works; or import a GGUF you have (see Installation)
```

Then set `OLLAMA_MODEL` in `src/summarizer/config.py` to that model's name (shown by `ollama list`).

**First run**

```bash
.venv/bin/summarizer          # add --no-ai to skip Ollama
```

The first run saves all the history your browser still has and writes every note. With AI this can
take an hour or more; later runs take seconds. Then open `~/Documents/browser-summaries/Summarizer`
as a vault in Obsidian and start from **Dashboard.md**.

**Start and stop** (run from the project folder)

| | Start | Stop |
|---|---|---|
| Daily runs (3 AM and at login) | `.venv/bin/summarizer service-install` | `.venv/bin/summarizer service-remove` |
| Ollama (local AI) | `brew services start ollama` | `brew services stop ollama` |
| One run right now | `.venv/bin/summarizer` | — |

If macOS asks whether `python3` may access your Documents folder, click **Allow**; the scheduled
runs need it. More detail: [Starting and Stopping](#-starting-and-stopping).

---

## ✅ Features

* **Permanent archive** — every visit is saved once (URLs redacted) in
  `~/Documents/browser-summaries/archive.sqlite3`, outside the vault. Notes are rebuilt from it,
  never from the browser.
* **Search detection** — Brave Search, Google, Bing, DuckDuckGo, Kagi, YouTube and Amazon searches.
* **Categories** — AI, Coding, Cloud/Infra, School, Work, Shopping, Home & DIY, Finance, Research,
  Reference, News, Video, Entertainment, Social, Travel, Health, Misc. Built-in site and keyword rules,
  plus your own `CUSTOM_DOMAINS`; sign-in pages are left out.
* **Local AI summaries (optional)** — [Ollama](https://ollama.com) running on your Mac writes a few
  bullet points per category ("You compared two laptops and read reviews of both…") and labels
  sites/searches the rules can't place. Answers are cached; nothing leaves your Mac. Without Ollama,
  notes use rule-based bullets.
* **Time estimates** — active browsing time per category, site and day. Each visit gets the time until
  your next page visit, capped at `IDLE_CAP_MINUTES` (10) and at Brave's own record of how long the
  page was open, so tabs left open in the background don't count. An estimate, not exact focus time.
* **Dashboard.md** — last 7 days at a glance, 8-week trend tables (activity and hours) per category,
  where your time went in the last 30 days (pie chart and top sites), recent searches by category,
  topics you keep coming back to, and what you've been shopping for.
* **Daily and weekly notes** — per category: summary, every search, and the pages you visited
  (folded), linked to each other and to the dashboard.

---

## 📦 Installation

```bash
cd summarizer
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Optional, for AI summaries (runs locally). To use a GGUF file you already have instead of
downloading a model, import it under the name set in `OLLAMA_MODEL` (`gemma4-e4b` here):

```bash
brew upgrade ollama && brew services start ollama   # start Ollama now and at login
printf 'FROM %s\nPARAMETER num_ctx 8192\n' /Users/Shared/MODELS/gemma-4-E4B-it-GGUF/gemma-4-E4B-it-Q4_K_M.gguf > /tmp/Modelfile
ollama create gemma4-e4b -f /tmp/Modelfile
```

Or download any model instead (e.g. `ollama pull llama3.1:8b`) and set `OLLAMA_MODEL` to its name.

---

## ▶️ Running the Summarizer

```bash
summarizer              # save new history, update notes and the dashboard
summarizer --rebuild    # re-read all browser history and rebuild every note (e.g. after installing Ollama)
summarizer --no-ai      # skip Ollama for this run
```

The first run saves all the history your browser still has (Brave keeps about 90 days). With
Ollama it can take an hour or more for a few months of history, since every site and search is
labelled and summarized once; the answers are cached. Later runs
only read what's new and take seconds to a few minutes.

**Starting clean:** run `summarizer`, check the dashboard's "Safe to clear" line, then clear your
browser history. Everything up to that time stays in your notes.

---

## 📂 Output Locations

```
~/Documents/browser-summaries/
    archive.sqlite3         # the permanent archive (not in the vault)
    Summarizer/             # the Obsidian vault
        Dashboard.md
        daily/2026-12-10.md
        weekly/2026-W50.md
```

All settings are in `src/summarizer/config.py`: browsers, categories (`CUSTOM_DOMAINS`,
`CUSTOM_KEYWORDS`, `IGNORE_DOMAINS`), the Ollama model and how far back AI summaries go, URL
redaction and retention.

Personal settings you don't want on GitHub (your school, employer, bank…) go in
`src/summarizer/config_local.py`, which git ignores; anything set there overrides `config.py`.
Copy `config_local.example.py` to start.

---

## 🧠 LLM-Based Tagging (Optional)

You can inject a custom classifier:

```python
def my_llm_tagger(text, url, meta):
    # return list of tags based on model inference
    return ["AI", "DeepSearch"]

LLM_TAGGER = my_llm_tagger
```

Or external rules:

```python
EXTERNAL_TAGGER = lambda text, url, meta: ["CustomTag"]
```

---

## ⏱ Starting and Stopping

Two background services are involved. Neither needs a terminal window to stay open.

### The summarizer (runs daily at 3 AM and at login)

The commands work from any folder without activating the venv:

```bash
S=~/Documents/_REPOS/summarizer/.venv/bin/summarizer

$S service-install    # start: install the LaunchAgent (also runs once right away)
$S service-remove     # stop: remove it; no more automatic runs
$S                    # run once by hand, any time (also fine while the service is installed)

launchctl kickstart gui/$(id -u)/com.summarizer.agent   # make the installed service run now
launchctl print gui/$(id -u)/com.summarizer.agent | grep -E "state|last exit"   # status
tail ~/Library/Logs/summarizer/summarizer.out ~/Library/Logs/summarizer/summarizer.err  # logs
```

Each run saves new browser history to the archive and updates the notes and dashboard.
If the Mac is asleep or you're logged out at 3 AM, the next login runs it instead; nothing is missed
as long as Brave still has the history.

**Documents permission:** the project and the vault are in `~/Documents`, which macOS protects from
background programs. On the first scheduled run macOS may ask whether `python3.15` may access your
Documents folder: click **Allow**. If runs fail with "Operation not permitted" in `summarizer.err`,
turn it on under System Settings → Privacy & Security → Files and Folders.

### Ollama (local AI, optional)

```bash
brew services start ollama     # start now and at every login
brew services stop ollama      # stop, and don't start at login
brew services list | grep ollama   # status
ollama ps                      # which model is loaded in memory right now
ollama stop gemma4-e4b         # unload the model now (it also unloads on its own 1 min after a run)
```

Ollama listens only on `127.0.0.1:11434`. Other accounts on this Mac can use it while your session is
active (including after switching users). Models are stored in `/Users/Shared/MODELS/ollama`,
readable by every account. If Ollama is stopped, the summarizer still runs and writes rule-based
summaries; run `summarizer --rebuild` later to redo them with AI.

---

## 🌐 Choosing Browsers

Set which browsers are read in `src/summarizer/config.py`:

```python
BROWSERS = ["Brave"]   # any of "Brave", "Chrome", "Firefox", "Safari"
```

Only the `Default` profile of Brave/Chrome and the first `*.default*` Firefox profile are read.
Safari requires Full Disk Access.

---

## 🔒 Privacy

Everything stays on this Mac by default:

- `REDACT_URLS = True` — query strings, `#fragments` and `user:password@` are stripped before a URL is
  saved (they often hold reset tokens, OAuth codes and session ids). Search queries and YouTube video ids
  are kept. Non-web URLs (`file://`, `javascript:`, `chrome://`…) are never saved.
- **Ollama only on localhost** — `OLLAMA_URL` must point at this Mac; any other host is refused.
- `RETENTION_DAYS = None` — notes are kept forever. Set a number of days to delete older notes; the
  archive is never pruned, so `summarizer --rebuild` can recreate them.
- `~/Documents/browser-summaries/` and its subfolders are `700`; the archive, notes and logs are `600`,
  so other accounts on this Mac can't read them.
- Page titles, search queries and AI output are escaped, so a malicious page title can't inject HTML or
  links into your notes.
- An Obsidian vault that syncs, or a tagger that calls a remote API, sends your history off this Mac.
- Reading Safari history needs **Full Disk Access**, which macOS grants to the underlying Python binary —
  every script run by that interpreter gets the same access. Brave, Chrome and Firefox don't need it.

---

## 🧪 Testing

You can write tests using pytest:

```
tests/
    test_extractors.py
    test_classify.py
    test_markdown.py
```

Run tests:

```bash
pytest
```

---

## 📝 License

MIT License.

---

## ✅ Next Steps

If you'd like, I can also add:

* A richer CLI with subcommands (`summarizer daily`, `summarizer weekly`, etc.)
* A proper `tests/` suite scaffold
* A launchctl installer script
* A Homebrew formula to install via `brew install summarizer`
* A GUI wrapper using Swift or Python + PyObjC

