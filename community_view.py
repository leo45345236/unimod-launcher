"""The Community tab: mods from other people."""
import queue, threading, urllib.parse, webbrowser
from tkinter import messagebox
import customtkinter as ctk
import community, core, github, github_view, package, paths, picture, review, switch, version

WARNING = ("Mods are programs. This one was checked by a program and approved by a person, but nobody can promise that it is safe. "
           "Install it only if you trust it.")


def report_page(m):
    body = f"Mod: {m['title']} ({m['id']}, version {m['version']})\n\nWhat is wrong with it?\n\n"
    return f"https://github.com/{version.MODS}/issues/new?" + urllib.parse.urlencode({"title": f"[Report] {m['title']}", "body": body})


def find(mods, text, game, mine, games):
    """The mods that fit the search. `games` are the Steam numbers of the games on this PC."""
    words = text.lower().split()
    return [m for m in mods if all(w in " ".join([m["title"], m["summary"], m["owner"], m["game"]["name"]]).lower() for w in words)
            and (game in ("All games", m["game"]["name"])) and (not mine or m["game"]["appid"] in games)]


class Community(ctk.CTkFrame):
    SHOWN = 40              # drawing hundreds of cards would freeze the window

    def __init__(self, parent, app, look):
        super().__init__(parent, fg_color="transparent")
        self.app, self.look, self.news = app, look, queue.Queue()
        self.mods, self.pulled, self.problem, self.loading, self.asked, self.waiting = [], {}, "", False, False, None
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(4, 6))
        self.find = ctk.CTkEntry(bar, placeholder_text="Search", width=200, height=34, fg_color=look["CARD"], border_color=look["LINE"], border_width=1)
        self.find.pack(side="left", padx=(6, 10))
        self.find.bind("<KeyRelease>", lambda e: self.soon())
        self.game = ctk.CTkOptionMenu(bar, values=["All games"], width=190, height=34, fg_color=look["LINE"], button_color=look["LINE"], command=lambda _: self.show())
        self.game.pack(side="left", padx=(0, 10))
        self.mine = ctk.CTkSwitch(bar, text="Only games I have", progress_color=look["ACCENT"], command=self.show)
        self.mine.pack(side="left")
        app.button(bar, "Refresh", self.load, icon="refresh").pack(side="right", padx=(8, 6))
        app.button(bar, "Share a mod", self.how_to_share, icon="send").pack(side="right")
        if github.available():
            app.button(bar, "My uploads", self.my_uploads).pack(side="right", padx=(0, 8))
        self.owner = app.button(bar, "Waiting for you", app.show_waiting, main=True)       # packed for the owner only
        self.pictures, self.slots, self.wanted, self.arrived = {}, {}, set(), queue.Queue()     # by SHA-256
        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list.pack(fill="both", expand=True)
        self.after(200, self.tick)

    def first(self):
        """The list is only loaded once someone wants to see it."""
        if not self.asked:
            self.load()
        self.app.look_for_waiting()

    def load(self):
        if self.loading:
            return
        self.loading = self.asked = True
        self.show()

        def work():
            try:
                self.news.put(community.fetch())
            except Exception as e:
                self.news.put(e)
        threading.Thread(target=work, daemon=True).start()

    def tick(self):
        self.after(200, self.tick)              # first, so that one error can't stop it for good
        if not self.news.empty():
            news, self.loading = self.news.get(), False
            if isinstance(news, Exception):
                self.problem = str(news)
            else:
                (self.mods, self.pulled), self.problem = news, ""
                names = sorted({m["game"]["name"] for m in self.mods}, key=str.lower)
                self.game.configure(values=["All games"] + names)
                if self.game.get() not in names:
                    self.game.set("All games")
            self.show()
            self.warn()
        while not self.arrived.empty():
            sha, image = self.arrived.get()
            self.pictures[sha] = image and ctk.CTkImage(picture.fill(image, (460, 258)), size=(230, 129))
            self.put_picture(sha)

    def put_picture(self, sha):
        for slot in [s for s in self.slots.get(sha, ()) if self.pictures.get(sha) and s.winfo_exists()]:
            slot.configure(image=self.pictures[sha], text="", width=230, height=129, corner_radius=0, fg_color="transparent")

    def load_pictures(self, mods):
        mods = [m for m in mods if m["picture"] not in self.wanted]
        self.wanted |= {m["picture"] for m in mods}

        def work():
            for m in mods:
                try:
                    self.arrived.put((m["picture"], community.picture_of(m)))
                except (community.Offline, OSError):
                    self.wanted.discard(m["picture"])           # Refresh tries it again
        if mods:
            threading.Thread(target=work, daemon=True).start()

    def soon(self):
        if self.waiting:
            self.after_cancel(self.waiting)
        self.waiting = self.after(250, self.show)

    def how_to_share(self):
        self.app.tabs.set("Library")
        self.app.show_sharing()

    def my_uploads(self):
        github_view.ConnectWindow(self.app, self.look, self.app.show_uploads) if not github.name() else self.app.show_uploads()

    def show(self):
        for w in self.list.winfo_children():
            w.destroy()
        games = {g["appid"] for g in core.find_games() if g.get("appid")}
        found = find(self.mods, self.find.get(), self.game.get(), self.mine.get(), games)
        text = "Loading the list…" if self.loading and not self.mods else self.problem or ("" if found else "No mods match." if self.mods else "No mods here yet. Be the first to share one.")
        if text:
            ctk.CTkLabel(self.list, text=text, text_color=self.look["MUTED"], font=("Segoe UI", 16), wraplength=700).pack(pady=(60 if not found else 10, 10))
        self.slots = {}
        for m in found[:self.SHOWN]:
            self.card(m, m["game"]["appid"] in games)
        self.load_pictures([m for m in found[:self.SHOWN] if isinstance(m.get("picture"), str)])
        if len(found) > self.SHOWN:
            ctk.CTkLabel(self.list, text=f"{len(found) - self.SHOWN} more. Search to find them.", text_color=self.look["MUTED"]).pack(pady=8)

    def card(self, m, have):
        card = ctk.CTkFrame(self.list, fg_color=self.look["CARD"], corner_radius=14)
        card.pack(fill="x", pady=6, padx=(0, 6))
        card.grid_columnconfigure(1, weight=1)
        art = self.app.art(card, m["game"]["name"], m["game"]["appid"])
        art.grid(row=0, column=0, padx=14, pady=14, sticky="n")
        if isinstance(m.get("picture"), str):
            self.slots.setdefault(m["picture"], []).append(art)          # two mods can have the same picture
            self.put_picture(m["picture"])
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.grid(row=0, column=1, sticky="nsew", pady=12, padx=(0, 14))
        ctk.CTkLabel(body, text=m["title"], font=("Segoe UI", 18, "bold"), anchor="w").pack(fill="x")
        self.app.text(body, f"{m['game']['name']}   ·   by {m['owner']}   ·   version {m['version']}   ·   approved {m['approved']}", self.look["MUTED"])
        self.app.text(body, m["summary"])
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", pady=(8, 0))
        mod = community.installed(m, self.app.mods)
        if mod and mod["community"]["version"] >= m["version"]:
            ctk.CTkLabel(row, text="✓  In your library", text_color="#7fc796").pack(side="left", padx=(0, 12))
        else:
            b = self.app.button(row, f"Update to version {m['version']}" if mod else "Install", lambda: InstallWindow(self, m), main=have)
            if not have:
                b.configure(state="disabled", text="You don't have this game")
            b.pack(side="left", padx=(0, 8))
        self.app.button(row, "Report", lambda: webbrowser.open(report_page(m))).pack(side="left")

    def warn(self):
        """Tell the user once about each installed mod that was taken off the list."""
        seen = paths.settings().get("pulled_seen")
        seen = seen if isinstance(seen, list) else []
        for m in community.pulled_mods(self.app.mods, self.pulled):
            mark = f"{m['community']['id']} {m['community']['version']}"
            if mark in seen:
                continue
            seen.append(mark)
            paths.save_settings(pulled_seen=seen)
            text = f"“{m['title']}” was taken off the Community list. Something may be wrong with it."
            if switch.is_disabled(m):
                messagebox.showwarning("Mod taken off the list", text + " It is already turned off on this PC. Better leave it off.")
            elif messagebox.askyesno("Mod taken off the list", text + "\n\nTurn it off now? You can also delete it in the Library.", icon="warning"):
                self.app.toggle(m, self.app.chat(m)[0])


class InstallWindow(ctk.CTkToplevel):
    """Shows what a mod brings along before anything is changed."""
    def __init__(self, page, entry):
        super().__init__(page.app, fg_color=page.look["BG"])
        self.app, self.look, self.entry, self.news = page.app, page.look, entry, queue.Queue()
        self.data, self.job, self.said, self.lines = None, None, "", []
        self.old = community.installed(entry, self.app.mods)
        self.title(("Update: " if self.old else "Install: ") + entry["title"])
        self.geometry("700x600")
        self.minsize(600, 460)
        ctk.CTkLabel(self, text=entry["title"], font=("Segoe UI", 20, "bold"), wraplength=660).pack(anchor="w", padx=16, pady=(14, 0))
        ctk.CTkLabel(self, text=f"by {entry['owner']}, version {entry['version']}, for {entry['game']['name']}", text_color=self.look["MUTED"]).pack(anchor="w", padx=16)
        ctk.CTkLabel(self, text=WARNING, text_color="#d9a441", wraplength=660, justify="left").pack(anchor="w", padx=16, pady=(8, 0))
        self.box = ctk.CTkTextbox(self, wrap="word", fg_color=self.look["CARD"], font=("Segoe UI", 13), state="disabled")
        self.box.pack(fill="both", expand=True, padx=16, pady=10)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 14))
        self.go = self.app.button(row, "Update" if self.old else "Install", self.install, main=True)
        self.go.pack(side="right")
        self.ask = self.app.button(row, "", self.check)
        self.ask.pack(side="right", padx=8)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.lines = ["Downloading…"]
        self.work(lambda: ("ready", community.plan(entry), community.download(entry)))
        self.show()
        self.after(200, self.tick)
        self.after(150, self.lift)

    def work(self, action):
        def run():
            try:
                self.news.put(action())
            except Exception as e:
                self.news.put(("failed", e))
        threading.Thread(target=run, daemon=True).start()

    def show(self):
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        self.box.insert("1.0", "\n\n".join(self.lines + ([self.said] if self.said else [])))
        self.box.configure(state="disabled")
        ready = "normal" if self.data and not self.job else "disabled"
        self.go.configure(state=ready)
        ai = core.AIS[core.get_ai()]
        self.ask.configure(text="Stop" if self.job else f"Let {ai} check it first", state="normal" if self.job else ready, command=self.job.stop if self.job else self.check)

    def tick(self):
        if not self.news.empty():
            what, *rest = self.news.get()
            if what == "ready":
                how, self.data = rest
                files, info, hints = package.check(self.data)
                self.lines = [info["summary"]] + ([info["how"]] if info["how"] else [])
                self.lines.append(f"Files that go into {how['root']}:\n" + "\n".join("•  " + p[5:] for p in sorted(files) if p.startswith("game/")))
                name = info["loader"]["name"]
                self.lines.append(f"It also needs {name}. The launcher gets version {how['loader']} from its makers' page on GitHub and adds it to the game." if how["loader"] else f"It uses the {name} that is already in your game.")
                self.lines += [how["note"]] if how["note"] else []
                self.lines += ["Good to know: this mod " + ", ".join(hints) + ". That can be fine, but it should fit what the mod does."] if hints else []
                self.lines += ["If you changed this mod yourself, your changes are replaced. Its old source is kept."] if self.old else []
                self.lines.append(f"License: {info['license']}")
            elif what == "said":
                verdict, reasons, ai = rest
                self.job = None
                self.said = {"OK": f"{ai} found nothing that doesn't fit the description:", "UNSURE": f"{ai} isn't sure about this mod:", "PROBLEM": f"{ai} found a problem. Better don't install it:"}[verdict] + "\n" + reasons
            else:
                self.job, text = None, str(rest[0])
                if self.data:
                    self.said = text
                else:
                    self.lines = ["This can't be installed right now. Nothing was changed.", text]
            self.show()
            self.box.see("end" if self.said else "1.0")
        self.after(200, self.tick)

    def check(self):
        self.job, self.said = review.Review(), f"{core.AIS[core.get_ai()]} is reading the mod… This uses a little of your limit."
        job, data = self.job, self.data
        self.work(lambda: ("said", *job.run(data, "installs it on their own PC", private=False)))
        self.show()
        self.box.see("end")

    def install(self):
        if self.app.switching or any(c.busy for c in self.app.chats.values()):
            return messagebox.showinfo("Please wait", "Something is still being changed. Try again in a moment.", parent=self)
        app, entry, data, key = self.app, self.entry, self.data, "community"
        action = community.update if self.old else community.install
        app.switching[key] = "Installing…"
        self.go.configure(text="Installing…", state="disabled")
        self.ask.configure(state="disabled")

        def work():
            try:
                action(entry, data, core.load_mods())
                app.jobs.put((key, None))
            except Exception as e:
                app.jobs.put((key, e))
        threading.Thread(target=work).start()       # not a daemon: closing the window lets it finish
        self.after(100, self.close)

    def close(self):
        if self.job:
            self.job.stop()
        self.destroy()
