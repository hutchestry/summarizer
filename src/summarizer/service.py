import os
import subprocess
from pathlib import Path
import plistlib
import sys

from .config import LOG_DIR


PLIST_PATH = Path.home() / "Library/LaunchAgents/com.summarizer.agent.plist"


def detect_python():
    """Return the path of the active Python interpreter."""
    return sys.executable


def detect_summarizer_entrypoint():
    """Return path to the installed summarizer CLI script: the one next to the
    running Python (works without activating the venv), else the one on PATH."""
    from shutil import which
    beside = Path(sys.executable).parent / "summarizer"
    if beside.exists():
        return str(beside)
    exe = which("summarizer")
    if not exe:
        raise RuntimeError("Could not find 'summarizer' on PATH.")
    return exe


def generate_plist(python_path, summarizer_path, log_dir):
    """Return plist XML as bytes (plistlib escapes paths correctly)."""
    return plistlib.dumps({
        "Label": "com.summarizer.agent",
        "ProgramArguments": [str(python_path), str(summarizer_path)],
        "StartCalendarInterval": {"Hour": 3, "Minute": 0},
        # Logs live in the user's own Library, not world-writable /tmp.
        "StandardOutPath": str(log_dir / "summarizer.out"),
        "StandardErrorPath": str(log_dir / "summarizer.err"),
        "RunAtLoad": True,
    })


def service_install():
    """Install and load LaunchAgent."""
    python_path = detect_python()
    summarizer_path = detect_summarizer_entrypoint()

    print(f"🔍 Using python: {python_path}")
    print(f"🔍 Using summarizer: {summarizer_path}")
    print(f"📝 Writing plist: {PLIST_PATH}")

    LOG_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    LOG_DIR.chmod(0o700)
    PLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    PLIST_PATH.write_bytes(generate_plist(python_path, summarizer_path, LOG_DIR))

    print("🔄 Reloading LaunchAgent...")
    subprocess.run(["launchctl", "unload", str(PLIST_PATH)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["launchctl", "load", str(PLIST_PATH)])

    print("✅ Summarizer scheduled daily at 3AM.")
    print(f"✅ Logs: {LOG_DIR}/summarizer.out {LOG_DIR}/summarizer.err")


def service_remove():
    """Unload and remove LaunchAgent."""
    print(f"🗑 Removing LaunchAgent: {PLIST_PATH}")

    subprocess.run(["launchctl", "unload", str(PLIST_PATH)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if PLIST_PATH.exists():
        PLIST_PATH.unlink()

    print("✅ Summarizer LaunchAgent removed.")
    print("✅ Automation disabled.")
