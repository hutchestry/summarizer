import argparse
from .service import service_install, service_remove


def cli():
    opts = argparse.ArgumentParser(add_help=False)
    opts.add_argument("--rebuild", action="store_true",
                      help="Re-read all browser history and regenerate every note from the archive")
    opts.add_argument("--no-ai", action="store_true",
                      help="Don't use Ollama; write rule-based summaries only")

    parser = argparse.ArgumentParser(prog="summarizer", parents=[opts],
                                     description="Save browser history to a permanent archive and "
                                                 "write Obsidian notes and a dashboard from it.")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("run", parents=[opts], help="Save new history and update notes (the default)")
    sub.add_parser("service-install", help="Install macOS LaunchAgent (3AM)")
    sub.add_parser("service-remove", help="Remove macOS LaunchAgent")

    args = parser.parse_args()

    if args.command == "service-install":
        return service_install()
    elif args.command == "service-remove":
        return service_remove()
    return run_once(rebuild=args.rebuild, use_ai=not args.no_ai)


def run_once(rebuild=False, use_ai=True):
    import os
    os.umask(0o077)  # every file this run writes is private (0600 / 0700)

    from . import archive
    from .ai import AI
    from .config import BROWSERS, ensure_dirs, ARCHIVE_PATH
    from .extractors import get_all_entries
    from .privacy import prune_old_summaries
    from .report import write_notes, write_dashboard

    ensure_dirs()
    conn = archive.connect()
    try:
        # Only read what's new since the last run (with an hour of overlap;
        # duplicates are ignored). An empty archive reads all available history.
        # --rebuild re-reads everything the browser still has, which also fills
        # in details added in newer versions (like visit durations).
        since = {}
        for b in BROWSERS:
            ts = None if rebuild else archive.last_ts(conn, b)
            since[b] = ts - 3600 if ts else None
        saved, days = archive.ingest(conn, get_all_entries(since))
        print(f"Saved {saved:,} new visits to {ARCHIVE_PATH}")

        if rebuild:
            days = set(archive.all_days(conn))
        ai = AI(conn, enabled=use_ai)
        n_days, n_weeks = write_notes(conn, ai, days)
        print(f"Updated {n_days} daily and {n_weeks} weekly notes")
        print("Dashboard:", write_dashboard(conn, ai))
        prune_old_summaries()

        cov = archive.coverage(conn)
        if cov:
            print(f"✅ Saved through {cov[1]:%a %b %d %H:%M}. It's safe to clear your browser history.")
    finally:
        conn.close()


if __name__ == "__main__":
    cli()
