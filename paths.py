"""Where the launcher keeps its things. The program folder is only read; everything it writes goes to DATA."""
import json, os, threading
from pathlib import Path

PROGRAM = Path(__file__).resolve().parent       # also right inside a PyInstaller folder
DATA = Path(os.environ.get("UNIMOD_DATA") or
            Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "UnimodLauncher")


def learned():
    """What the AI learned on this PC. In a folder of its own, because the AI gets access to that folder."""
    return DATA / "learned" / "notes.md"


lock = threading.Lock()            # worker threads save too


def settings():
    try:
        found = json.loads((DATA / "settings.json").read_text("utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def save_settings(**changes):
    with lock:
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = DATA / "settings.tmp"
        tmp.write_text(json.dumps({**settings(), **changes}, ensure_ascii=False, indent=1), "utf-8")
        os.replace(tmp, DATA / "settings.json")
