import shutil, sys, datetime
from pathlib import Path

# Seconds between each browser's epoch and the Unix epoch (1970-01-01 UTC).
CHROME_EPOCH_OFFSET = 11644473600   # Chrome/Brave: microseconds since 1601-01-01 UTC
SAFARI_EPOCH_OFFSET = 978307200     # Safari: seconds since 2001-01-01 UTC

def warn(msg):
    print(f"summarizer: {msg}", file=sys.stderr)

def copy_sqlite(src, dst_dir):
    """Copy a SQLite db plus its -wal/-shm files (so recent, uncheckpointed
    visits are included). Returns the copied db path, or None on failure."""
    src = Path(src)
    dst = Path(dst_dir) / src.name
    try:
        shutil.copy(src, dst)
    except OSError as e:
        warn(f"could not copy {src}: {e} (Full Disk Access may be required)")
        return None
    for suffix in ('-wal', '-shm'):
        side = src.with_name(src.name + suffix)
        if side.exists():
            try: shutil.copy(side, dst.with_name(dst.name + suffix))
            except OSError as e: warn(f"could not copy {side}: {e}")
    return dst

# All converters return Unix timestamps (seconds), so every browser is comparable.
def chrome_to_unix(ts):
    return ts / 1_000_000 - CHROME_EPOCH_OFFSET

def safari_to_unix(ts):
    return ts + SAFARI_EPOCH_OFFSET

def firefox_to_unix(ts):
    return ts / 1_000_000
