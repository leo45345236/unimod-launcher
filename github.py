"""Sharing mods without leaving the app: signing in to GitHub, sending a mod, seeing what became of it, deleting it.
The sign-in only allows reading and writing entries on the mods page. Everything here can take a moment: call it on a worker thread."""
import base64, binascii, ctypes, hashlib, html, json, os, re, threading, time, urllib.error, urllib.parse, urllib.request
from ctypes import wintypes
import package, paths, version

SIGN_IN = "https://github.com/login/device"
WHERE = "https://github.com/settings/apps/authorizations"          # where people can take the permission back
PART, PARTS = 60_000, 20                    # letters in one entry (GitHub takes 65,536), and entries for one mod
MOST = PART * PARTS // 4 * 3                # bytes of a mod that can be sent this way
BOT = "github-actions[bot]"
MARK = re.compile(r"<!-- unimod (\{[^\n]*\}) -->")
lock = threading.Lock()


class Problem(RuntimeError):
    pass


class SignedOut(Problem):
    pass


def available():
    return bool(version.CLIENT_ID)


def ask(method, url, body=None, token=None, form=False):
    data = None if body is None else urllib.parse.urlencode(body).encode() if form else json.dumps(body).encode()
    r = urllib.request.Request(url, data, method=method, headers={"User-Agent": "UnimodLauncher", "Accept": "application/json" if form else "application/vnd.github+json"})
    if token:
        r.add_unredirected_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(r, timeout=30) as answer:
            text = answer.read()
        return json.loads(text) if text else None
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise SignedOut("GitHub doesn't know this sign-in any more. Connect GitHub again.") from e
        raise Problem({403: "GitHub doesn't allow this right now. Wait a few minutes and try again.", 404: "The mods page can't be reached with this account.",
                       410: "The mods page takes no entries right now."}.get(e.code, f"GitHub answered with error {e.code}. Try again later.")) from e
    except OSError as e:
        raise Problem("GitHub can't be reached. Check your internet connection.") from e
    except ValueError as e:
        raise Problem("GitHub gave an answer that can't be read. Try again later.") from e


# ---- The sign-in, kept encrypted for this Windows user
class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def windows(name, data):
    box, out = ctypes.create_string_buffer(data, len(data)), Blob()
    if not getattr(ctypes.windll.crypt32, name)(ctypes.byref(Blob(len(data), box)), None, None, None, None, 1, ctypes.byref(out)):
        raise Problem("Windows couldn't protect the sign-in.")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(out.data, ctypes.c_void_p))


def load():
    try:
        return json.loads(windows("CryptUnprotectData", (paths.DATA / "github.bin").read_bytes()))
    except (OSError, ValueError, Problem):
        return None


def save(found):
    paths.DATA.mkdir(parents=True, exist_ok=True)
    tmp = paths.DATA / "github.tmp"
    tmp.write_bytes(windows("CryptProtectData", json.dumps(found).encode()))
    os.replace(tmp, paths.DATA / "github.bin")


def name():
    """The GitHub name that is signed in, or None."""
    return (load() or {}).get("name") if available() else None


def sign_out():
    (paths.DATA / "github.bin").unlink(missing_ok=True)


def keep(answer, who):
    save({"name": who, "token": answer["access_token"], "until": time.time() + answer.get("expires_in", 10 ** 9) - 300, "refresh": answer.get("refresh_token")})


def token():
    with lock:                              # a refresh works only once, so two threads must not do it together
        now = load()
        if not now:
            raise SignedOut("Connect GitHub first.")
        if time.time() < now["until"]:
            return now["token"]
        answer = ask("POST", "https://github.com/login/oauth/access_token", {"client_id": version.CLIENT_ID, "grant_type": "refresh_token", "refresh_token": now["refresh"] or ""}, form=True)
        if "access_token" not in answer:
            raise SignedOut("The connection to GitHub has run out. Connect GitHub again.")
        keep(answer, now["name"])
        return answer["access_token"]


def start():
    """The code that the user types in on GitHub."""
    answer = ask("POST", SIGN_IN + "/code", {"client_id": version.CLIENT_ID}, form=True)
    if not answer.get("user_code"):
        raise Problem("GitHub didn't give a code. Try again later.")
    return answer


def wait(code, stop):
    """Wait until the user has typed in the code. Returns their GitHub name, or None when stopped (a threading.Event)."""
    pause, end = code.get("interval", 5), time.time() + code.get("expires_in", 900)
    while time.time() < end:
        if stop.wait(pause):
            return None
        answer = ask("POST", "https://github.com/login/oauth/access_token", {"client_id": version.CLIENT_ID, "device_code": code["device_code"],
                     "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}, form=True)
        if "access_token" in answer:
            who = ask("GET", "https://api.github.com/user", token=answer["access_token"])["login"]
            if stop.is_set():
                return None
            keep(answer, who)
            return who
        if answer.get("error") == "slow_down":
            pause = answer.get("interval", pause + 5)
        elif answer.get("error") == "access_denied":
            raise Problem("You didn't allow it on GitHub, so nothing was connected.")
        elif answer.get("error") != "authorization_pending":
            break
    raise Problem("The code has run out. Try again.")


# ---- Mods
def page(method, path, body=None):
    return ask(method, f"https://api.github.com/repos/{version.MODS}/{path}", body, token())


def upload(data, info):
    """Send a packed mod. GitHub lets programs attach no files, so it goes as text that people don't see. Returns the entry's number."""
    text = base64.b64encode(data).decode()
    parts = [text[i:i + PART] for i in range(0, len(text), PART)]
    if len(parts) > PARTS:
        raise Problem("This mod is too large to be sent from the app.")
    part = lambda i: f"<!-- unimod-file {i + 1}/{len(parts)}\n{parts[i]}\n-->"
    title = f"{info['title']}, version {info['version']}"
    # the check starts with the title [Mod], so a mod in several parts gets it at the end
    number = page("POST", "issues", {"title": ("[Mod] " if len(parts) == 1 else "[Upload] ") + title, "body":
                  "Sent with Unimod Launcher.\n\nBy sending this I say that I made this mod or may share it, and that everything in the file may be public.\n\n" + part(0)})["number"]
    if len(parts) > 1:
        try:
            for i in range(1, len(parts)):
                time.sleep(1)               # GitHub asks for a pause between entries
                page("POST", f"issues/{number}/comments", {"body": part(i)})
            page("PATCH", f"issues/{number}", {"title": "[Mod] " + title})
        except Problem:
            try:
                page("PATCH", f"issues/{number}", {"state": "closed"})
            except Problem:
                pass
            raise
    return number


def state(issue, comments):
    """(what became of an entry, more about it, the id of the mod if it passed the check)."""
    now, more, mod = "checking", "", None
    for c in comments:
        text = c["body"] or ""
        if c["user"]["login"] != BOT:
            continue
        if m := MARK.match(text):
            now, more, mod = "waiting", "", json.loads(m[1])["id"]
        elif text.startswith("This mod is online now"):
            now, more = "online", ""
        elif text.startswith("This mod was taken off the list"):
            now, more = "removed", ""
        elif text.startswith("This mod was not accepted"):
            now, more = "rejected", ""
        elif text.startswith("Something went wrong"):
            now, more = "error", ""
        elif text.startswith(("## This can't go online yet", "Not published", "The file in this issue was changed")):
            now, more = "problem", html.unescape(text.removeprefix("## This can't go online yet").split("\n\nYou can edit your text")[0]).strip()
    if issue["state"] != "open" and now in ("checking", "waiting", "problem", "error"):
        now, more = "removed", ""
    return now, more, mod


def uploads():
    """What the user has sent, newest first. Of a mod with updates only the newest one that was online is shown."""
    who, found, seen = name(), [], set()
    issues = page("GET", "issues?" + urllib.parse.urlencode({"creator": who or "", "state": "all", "per_page": 100}))
    for i in [i for i in issues if i["title"].startswith(("[Mod] ", "[Upload] ")) and "pull_request" not in i][:30]:
        now, more, mod = state(i, page("GET", f"issues/{i['number']}/comments?per_page=100"))
        if now in ("online", "removed") and mod:
            if mod in seen:
                continue
            if now == "online" or i.get("state_reason") == "completed":
                seen.add(mod)
        found.append({"number": i["number"], "title": i["title"].split("] ", 1)[1], "state": now, "more": more, "mod": mod})
    return found


# ---- For the owner of the mods page. GitHub itself makes sure that nobody else can set a label there.
FILE = re.compile(r"https://github\.com/user-attachments/files/\d+/[A-Za-z0-9._-]+\.zip")
SENT = re.compile(r"<!-- unimod-file (\d{1,2})/(\d{1,2})\r?\n([A-Za-z0-9+/=]+)\r?\n-->")


def is_owner():
    return (name() or "").lower() == version.MODS.split("/")[0].lower()


def waiting():
    """(mods that wait for a decision, everything else that people wrote), oldest first."""
    mods, reports = [], []
    for i in page("GET", "issues?state=open&direction=asc&per_page=100"):
        title, number, owner = i["title"], i["number"], i["user"]["login"]
        if "pull_request" in i or title.startswith(("[Upload] ", "[Remove]")):
            continue
        if not title.startswith("[Mod] "):
            text = i["body"] or ""
            about = re.search(r"\(([a-z0-9-]{1,48}), version \d+\)", text)
            reports.append({"number": number, "title": title[:150], "owner": owner, "text": text.strip()[:1200], "mod": about and about[1]})
            continue
        comments = page("GET", f"issues/{number}/comments?per_page=100")
        now = state(i, comments)[0]
        decided = {x["name"] for x in i.get("labels", [])} & {"approved", "rejected"}
        if now == "error" or now == "waiting" and not decided:
            mark = next((m for c in comments if c["user"]["login"] == BOT and (m := MARK.match(c["body"] or ""))), None)
            mods.append({"number": number, "title": title[6:150], "owner": owner, "state": now, "sha256": mark and json.loads(mark[1])["sha256"]})
    return mods, reports


def package_of(entry):
    """The file of an entry. It must be the one that was checked, because the approval holds for exactly that one."""
    issue, comments = page("GET", f"issues/{entry['number']}"), page("GET", f"issues/{entry['number']}/comments?per_page=100")
    texts = [issue["body"] or ""] + [c["body"] or "" for c in comments if c["user"].get("id") == issue["user"]["id"]]
    parts = [m[2] for t in texts for m in SENT.findall(t)]
    try:
        if parts:
            data = base64.b64decode("".join(parts), validate=True)
        elif link := FILE.search(texts[0]):
            with urllib.request.urlopen(urllib.request.Request(link[0], headers={"User-Agent": "UnimodLauncher"}), timeout=60) as answer:
                data = answer.read(package.MAX_ZIP + 1)
        else:
            raise Problem("There is no file in this entry.")
    except binascii.Error as e:
        raise Problem("The file in this entry is damaged.") from e
    except OSError as e:
        raise Problem("The file can't be loaded from GitHub right now.") from e
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise Problem("The file in this entry is not the one that was checked.")
    return data


def decide(number, word):
    """Set the label that the mods page acts on. An old one of the same name goes first, because only a new one is noticed."""
    try:
        page("DELETE", f"issues/{number}/labels/{word}")
    except SignedOut:
        raise
    except Problem:
        pass                                # it wasn't there
    page("POST", f"issues/{number}/labels", {"labels": [word]})


def close(number):
    page("PATCH", f"issues/{number}", {"state": "closed"})


def delete(entry):
    """Take back something that was sent. A mod that is online is taken off the list by the page itself, after it checked whose it is."""
    if entry["state"] == "online":
        page("POST", "issues", {"title": "[Remove] " + entry["title"], "body": f"I want my mod taken off the list.\n\n<!-- unimod-remove {entry['mod']} -->"})
    else:
        page("PATCH", f"issues/{entry['number']}", {"state": "closed"})
