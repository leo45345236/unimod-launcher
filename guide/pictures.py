"""Takes the guide's pictures with made-up games and mods, in see-through windows that let clicks pass.
Windows doesn't draw a window that is outside the screen, so it has to be on it."""
import ctypes, json, runpy, sys, tempfile, time
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import agent, community, core, github, paths, setup_ai
from PIL import ImageDraw

demo = Path(tempfile.mkdtemp())
paths.DATA, core.PROJECTS, core.HOME = demo / "data", demo / "mods", demo
GAMES = [{"name": n, "appid": i, "path": str(demo / n)} for i, n in enumerate(("Castle Quest", "Deep Sea Diner", "Robot Rally", "Space Farm", "Tiny Trains"), 1)]
core.find_games = lambda *a: GAMES
MODS = (("Firework crossbow", "Castle Quest", "A crossbow that shoots colourful fireworks.", "Open the chest next to the gate. Hold R to change the colour.", "done"),
        ("Low gravity", "Space Farm", "Everything floats, even the cows.", "Press G to turn it on and off.", "done"),
        ("Dragon pet", "Castle Quest", "A small dragon that follows you around.", "", "working"))
paths.save_settings(tutorial_done=True)
github.name = lambda: ""
SHARED = (("Rainbow trains", "Tiny Trains", "Every train gets its own colour.", "trainfan", 3), ("Double jump", "Castle Quest", "Press jump again in the air.", "pixelfox", 1),
          ("Night kitchen", "Deep Sea Diner", "The diner is open at night, with lanterns.", "moonbaker", 2))
def drawn(m):
    """A made-up picture for a made-up mod."""
    image = Image.new("RGB", (640, 360), {"rainbow-trains": "#8fd0f0", "night-kitchen": "#1b2350"}[m["id"]]); d = ImageDraw.Draw(image)
    if m["id"] == "rainbow-trains":
        d.rectangle((0, 270, 640, 360), fill="#6fae5c"); d.rectangle((0, 262, 640, 270), fill="#55504a")
        for i, c in enumerate(("#e0524d", "#eda03b", "#f0d64a", "#57b765", "#4a86e0")):
            x = 45 + i * 112; d.rounded_rectangle((x, 175, x + 102, 245), 12, fill=c); d.rectangle((x + 14, 190, x + 88, 214), fill="#eef6fa")
            for w in (x + 14, x + 66): d.ellipse((w, 236, w + 24, 260), fill="#2c2c34")
    else:
        d.ellipse((500, 35, 560, 95), fill="#f3eec0"); d.rectangle((0, 285, 640, 360), fill="#3a2c3f"); d.rectangle((130, 150, 510, 290), fill="#6b4152"); d.polygon([(110, 150), (530, 150), (470, 95), (170, 95)], fill="#a34f55")
        for x in (165, 285, 405): d.rectangle((x, 185, x + 70, 240), fill="#ffd77a"); d.ellipse((x + 25, 105, x + 45, 130), fill="#ffb84d")
    return image


community.picture_of = drawn
community.fetch = lambda: ([{"id": t.lower().replace(" ", "-"), "title": t, "summary": s, "how": "", "version": v, "owner": o, "approved": "2026-12-22", "license": "MIT",
                            "game": {"name": g, "appid": next(x["appid"] for x in GAMES if x["name"] == g)}, "loader": {"name": "MelonLoader", "version": "0.7.3.0"}, "files": [], "hints": [], "sha256": "", **({"picture": t} if t != "Double jump" else {})}
                           for t, g, s, o, v in SHARED], {})
for i, (title, game, summary, how, state) in enumerate(MODS):
    folder, file = demo / "mods" / title, demo / game / f"{i}.dll"
    folder.mkdir(parents=True); file.parent.mkdir(exist_ok=True); file.write_text("x")
    (folder / "modapp.json").write_text(json.dumps({"title": title, "games": [game], "summary": summary, "how": how, "state": state,
        "date": f"2026-12-{20 - i}", "files": [str(file)], "originals": {}, "play": [{"label": "Play", "exe": str(file)}]}))
setup_ai.check = lambda ai: [setup_ai.Item(k, l, ok, d, s, r) for k, l, ok, d, s, r in (
    ("git", "Git", True, "Downloads universal-modder.", "", True), ("python", "Python 3.10 or newer", True, "Runs universal-modder's tools.", "", True),
    ("ai", "Claude", True, "The AI that makes your mods.", "", True), ("login", "Signed in to Claude", False, setup_ai.ACCOUNT["claude"], "Claude's own sign-in", True),
    ("modder", "universal-modder", False, "Teaches the AI how to mod games. Free and made by its own community.", "github.com/" + setup_ai.MODDER, True),
    ("ffmpeg", "FFmpeg", False, "Only for videos and sound in mods.", "gyan.dev, through winget", False))]

user, gdi = ctypes.windll.user32, ctypes.windll.gdi32
for f in (user.GetWindowDC, gdi.CreateCompatibleDC, gdi.CreateCompatibleBitmap, gdi.SelectObject, user.GetAncestor):
    f.restype = ctypes.c_void_p


def hide(window, size):
    """Nearly invisible, behind everything else, and clicks go through it."""
    window.attributes("-alpha", .01)
    window.geometry(size + "+0+0")
    window.update()
    hwnd = ctypes.c_void_p(user.GetAncestor(ctypes.c_void_p(window.winfo_id()), 2))
    user.SetWindowLongW(hwnd, -20, user.GetWindowLongW(hwnd, -20) | 0x80000 | 0x20)
    window.lower()


def picture(window, name, wait=1.0):
    end = time.time() + wait
    while time.time() < end:
        window.update(); time.sleep(.02)
    V, w, h = ctypes.c_void_p, window.winfo_width(), window.winfo_height()
    hwnd = V(user.GetAncestor(V(window.winfo_id()), 2))
    dc = V(user.GetWindowDC(hwnd)); mem = V(gdi.CreateCompatibleDC(dc)); bmp = V(gdi.CreateCompatibleBitmap(dc, w, h))
    gdi.SelectObject(mem, bmp)
    user.PrintWindow(hwnd, mem, 3)                    # only the inside, as Windows composes it
    head = (ctypes.c_uint32 * 10)(40, w, ctypes.c_uint32(-h).value, 1 | 32 << 16)
    data = ctypes.create_string_buffer(w * h * 4)
    gdi.GetDIBits(mem, bmp, 0, h, data, head, 0)
    image = Image.frombuffer("RGB", (w, h), data, "raw", "BGRX", 0, 1)
    gdi.DeleteObject(bmp); gdi.DeleteDC(mem); user.ReleaseDC(hwnd, dc)
    assert len(set(image.resize((40, 40)).getdata())) > 5, name + " is empty"
    image.save(HERE / "images" / f"{name}.png", optimize=True)


ns = runpy.run_path(str(HERE.parent / "app.pyw"), run_name="pictures")
app = ns["App"](); hide(app, "1120x760")
picture(app, "library", 1.5)
app.make_for("Castle Quest"); app.missing = {}; app.idea("A crossbow that shoots fireworks. Hold R to change the colour."); picture(app, "make")
app.tabs.set("Community"); app.community.first(); picture(app, "community", 2.5)
app.tabs.set("Settings"); picture(app, "setup")
app.tabs.set("Help"); picture(app, "help")
mod = next(m for m in app.mods if m["title"] == "Low gravity"); key, chat = app.chat(mod)
chat.state["messages"] = [["you", "Make the jumps a bit higher, and only float outside the barn."],
    ["claude", "Done. Jumps are about a third higher, and gravity is normal inside the barn. Please check in the game: walk into the barn while you float."]]
ns["ChatWindow"].lift = ns["ChatWindow"].focus = lambda self, *a: None
app.open_chat(key); w = app.windows[key]; hide(w, "720x480"); picture(w, "chat")
app.destroy()
