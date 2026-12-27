"""The setup list and the tutorial."""
import threading
import customtkinter as ctk
import core, github, github_view, help_text, paths, setup_ai

IDEAS = ("Add a new weapon that shoots fireworks", "Make everything low gravity, with a key to turn it on and off",
         "Give me a small pet that follows me around", "Make the night darker and add a flashlight")


class SetupBox(ctk.CTkFrame):
    """What is needed to make mods, with a button for each missing thing."""
    def __init__(self, parent, app, look):
        super().__init__(parent, fg_color=look["CARD"], corner_radius=14)
        self.app, self.look, self.news, self.busy, self.round = app, look, None, None, 0
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(12, 4))
        self.title = ctk.CTkLabel(head, text="", font=("Segoe UI", 18, "bold"))
        self.title.pack(side="left")
        self.again = app.button(head, "Check again", self.check, icon="refresh")
        self.again.pack(side="right")
        self.rows = ctk.CTkFrame(self, fg_color="transparent")
        self.rows.pack(fill="x", padx=16)
        self.note = ctk.CTkLabel(self, text="", text_color=look["MUTED"], wraplength=760, justify="left", anchor="w")
        self.note.pack(fill="x", padx=16, pady=(4, 12))
        self.check()

    def work(self, action):
        """Run action on a worker thread; what it returns is a function for the window's thread."""
        self.round += 1
        mine = self.round

        def go():
            try:
                self.news = mine, action()
            except Exception as e:
                self.news = mine, lambda e=e: self.done(False, str(e))
        threading.Thread(target=go, daemon=True).start()
        self.after(100, self.wait)

    def wait(self):
        news, self.news = self.news, None
        if news and news[0] == self.round:
            news[1]()
        elif self.busy:
            self.after(100, self.wait)

    def check(self, note=""):
        ai = core.get_ai()
        self.busy = "check"
        self.title.configure(text="Checking your PC…")
        self.again.configure(state="disabled")
        self.note.configure(text=note)

        def look():
            items = setup_ai.check(ai)
            return lambda: self.show(ai, items)
        self.work(look)

    def show(self, ai, items):
        self.busy = None
        self.again.configure(state="normal")
        for w in self.rows.winfo_children():
            w.destroy()
        missing = setup_ai.needed(items)
        self.title.configure(text=f"Ready to make mods with {core.AIS[ai]}" if not missing else
                             f"{len(missing)} thing{'' if len(missing) == 1 else 's'} missing to make mods with {core.AIS[ai]}")
        for i in items:
            row = ctk.CTkFrame(self.rows, fg_color="transparent")
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text="✓" if i.ok else "✗" if i.required else "–", width=22, font=("Segoe UI", 16, "bold"),
                         text_color="#4caf6d" if i.ok else "#d9605a" if i.required else self.look["MUTED"]).pack(side="left")
            ctk.CTkLabel(row, text=i.label + ("" if i.required else " (optional)"), width=210, anchor="w").pack(side="left")
            if not i.ok:             # the order matters: signing in needs the AI, universal-modder needs Git
                first = {"login": "ai", "modder": "ai"}.get(i.key)
                ready = not first or next(x.ok for x in items if x.key == first)
                b = self.app.button(row, "Sign in" if i.key == "login" else "Install", lambda i=i: self.get(i), main=i.required)
                b.configure(state="normal" if ready else "disabled")
                b.pack(side="right")
            ctk.CTkLabel(row, text=i.detail + ("" if i.ok else f"\nFrom: {i.source}"), text_color=self.look["MUTED"], anchor="w",
                         justify="left", wraplength=430).pack(side="left", fill="x", expand=True)
        self.app.setup_known(ai, missing)

    def get(self, item):
        ai = core.get_ai()
        self.busy = item.key
        self.again.configure(state="disabled")
        for w in self.rows.winfo_children():
            for b in w.winfo_children():
                if isinstance(b, ctk.CTkButton):
                    b.configure(state="disabled")
        self.note.configure(text=f"{item.label}: working on it. This can take a few minutes, and Windows may ask for permission.")

        def install():
            ok, text = setup_ai.install(item.key, ai)
            return lambda: self.done(ok, f"{item.label}: {text}")
        self.work(install)

    def done(self, ok, text):
        self.check(text)


class Help(ctk.CTkFrame):
    """The guide, one topic at a time."""
    def __init__(self, parent, app, look):
        super().__init__(parent, fg_color="transparent")
        self.look, self.topics, self.buttons = look, dict(help_text.guide()[1:]), {}
        side = ctk.CTkFrame(self, fg_color="transparent")
        side.pack(side="left", fill="y", padx=(6, 12), pady=8)
        for name in self.topics:
            b = app.button(side, name, lambda name=name: self.show(name))
            b.configure(width=220, anchor="w")
            b.pack(pady=3)
            self.buttons[name] = b
        self.text = ctk.CTkTextbox(self, wrap="word", fg_color=look["CARD"], font=("Segoe UI", 15), spacing1=3, spacing3=7, corner_radius=14)
        self.text.pack(side="left", fill="both", expand=True, pady=8)
        self.text._textbox.tag_configure("title", font=("Segoe UI", -round(26 * self.text._get_widget_scaling()), "bold"), spacing3=12)
        self.text._textbox.tag_configure("item", lmargin1=14, lmargin2=34)
        self.show(next(iter(self.topics)))

    def show(self, name):
        for n, b in self.buttons.items():
            b.configure(fg_color=self.look["ACCENT"] if n == name else self.look["LINE"])
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", name + "\n", "title")
        number = 0
        for kind, what in self.topics[name]:
            number = number + 1 if kind == "ol" else 0
            if kind == "p":
                self.text.insert("end", what + "\n")
            elif kind != "img":              # the pictures are in the web version
                self.text.insert("end", (f"{number}.  " if number else "•  ") + what + "\n", "item")
        self.text.configure(state="disabled")


class Steps(ctk.CTkToplevel):
    """A window with a few pages. The pages are methods of the class below it."""
    def __init__(self, app, look):
        super().__init__(app, fg_color=look["BG"])
        self.app, self.look, self.step = app, look, 0
        self.title(self.TITLE)
        self.geometry("860x600")
        self.minsize(820, 560)
        self.transient(app)
        self.pages = self.make_pages()
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=24, pady=18)
        app.button(bottom, "Skip", self.finish).pack(side="left")
        self.next = app.button(bottom, "Next", lambda: self.go(1), main=True)
        self.next.pack(side="right")
        self.back = app.button(bottom, "Back", lambda: self.go(-1))
        self.back.pack(side="right", padx=8)
        self.dots = ctk.CTkLabel(bottom, text="", text_color=look["TINT"], font=("Segoe UI", 16))
        self.dots.pack()
        self.body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=24, pady=(20, 0))
        self.protocol("WM_DELETE_WINDOW", self.finish)
        self.go(0)
        self.after(200, lambda: (self.lift(), self.focus()))

    def go(self, by):
        if self.step + by == len(self.pages):
            return self.finish()
        self.step += by
        for w in self.body.winfo_children():
            w.destroy()
        self.pages[self.step]()
        self.dots.configure(text="  ".join("●" if i == self.step else "○" for i in range(len(self.pages))))
        self.back.configure(state="normal" if self.step else "disabled")
        self.next.configure(text="Done" if self.step == len(self.pages) - 1 else "Next")

    def say(self, title, *lines):
        ctk.CTkLabel(self.body, text=title, font=("Segoe UI", 26, "bold"), anchor="w").pack(fill="x", pady=(0, 10))
        for line in lines:
            ctk.CTkLabel(self.body, text=line, font=("Segoe UI", 15), wraplength=760, justify="left", anchor="w").pack(fill="x", pady=4)

    def finish(self):
        self.app.tutorial = None
        self.destroy()


class Tutorial(Steps):
    TITLE = "Welcome"

    def make_pages(self):
        return self.welcome, self.games, self.connect, self.first

    def welcome(self):
        self.say("Welcome to Unimod Launcher", "Type what you want in your game, and an AI builds the mod for you.",
                 "•  Library: all your mods. Play, change, fix, disable or delete them.",
                 "•  Community: mods from other people.",
                 "•  Make a mod: pick a game, describe your idea, and answer the AI's questions in the chat.",
                 "•  Change and Fix: chat with the AI about a mod. You can undo its last change.",
                 "Please keep in mind: play modded games offline or in private matches, because online games can ban you. "
                 "Mods can break a game or a save, so keep a copy of saves you care about. The AI works on your real files "
                 "by itself, so only ask for things you really want.")
        ctk.CTkLabel(self.body, text="Unofficial app, made with universal-modder.", text_color=self.look["MUTED"], anchor="w").pack(fill="x", pady=(14, 0))

    def games(self):
        found = core.find_games()
        names = ", ".join(g["name"] for g in found[:12]) + (f" and {len(found) - 12} more" if len(found) > 12 else "")
        self.say("Your games", f"Found {len(found)} game{'' if len(found) == 1 else 's'}: {names}." if found else
                 "No games found yet. Steam games show up by themselves once they are installed.",
                 "Is one missing? Add it by choosing the program that starts it.")
        self.app.button(self.body, "Add a game", lambda: (self.app.add_game(self), self.go(0))).pack(anchor="w", pady=12)

    def connect(self):
        self.say("Connect your AI", "Making mods needs one of these. Everything is installed only when you click its button.")
        pick = ctk.CTkSegmentedButton(self.body, values=list(core.AIS.values()), height=34, selected_color=self.look["ACCENT"],
                                      command=lambda name: self.choose(name))
        pick.set(core.AIS[core.get_ai()])
        pick.pack(anchor="w", pady=(6, 10))
        self.box = SetupBox(self.body, self.app, self.look)
        self.box.pack(fill="x")

    def choose(self, name):
        self.app.ai.set(next(ai for ai, n in core.AIS.items() if n == name))
        self.app.pick_ai()
        self.box.check()

    def first(self):
        self.say("Your first mod", "Start small: one weapon, one creature or one new rule works best. Click an idea, or write your own.")
        for idea in IDEAS:
            b = self.app.button(self.body, idea, lambda idea=idea: self.use(idea))
            b.configure(anchor="w", height=42)
            b.pack(fill="x", pady=4)
        ctk.CTkLabel(self.body, text="This only fills in the text. Nothing starts until you pick a game and press the button.",
                     text_color=self.look["MUTED"], anchor="w").pack(fill="x", pady=8)

    def use(self, idea):
        self.app.idea(idea)
        self.finish()

    def finish(self):
        paths.save_settings(tutorial_done=True)
        super().finish()
        if not paths.settings().get("upload_asked"):
            self.app.after(500, self.app.ask_upload)


class ShareTutorial(Steps):
    """How to put a mod online. With ask=True it first asks whether the user wants to do that at all."""
    TITLE = "Share your mods"

    def __init__(self, app, look, ask=False):
        self.asking = ask
        super().__init__(app, look)

    def make_pages(self):
        return ((self.question,) if self.asking else ()) + ((self.connect,) if github.available() else ()) + (self.finished, self.check, self.send, self.after_that)

    def question(self):
        self.say("Do you want to make mods and upload them?", "Then a short tutorial shows you how to share a mod with other people. It takes about a minute.")
        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(anchor="w", pady=16)
        self.app.button(row, "Yes, show me", lambda: self.go(1), main=True).pack(side="left")
        self.app.button(row, "No, not now", self.no).pack(side="left", padx=10)

    def no(self):
        for w in self.body.winfo_children():
            w.destroy()
        self.pages, self.step = (self.later,), 0
        self.go(0)

    def later(self):
        self.say("All right", "You can read all of this at any time in the Help tab, under “Share your mod”.",
                 "Mods from other people are in the Community tab.")

    def connect(self):
        self.say("Connect GitHub", "This is needed once, so that you can upload mods with one click. You can also do it later.")
        github_view.ConnectBox(self.body, self.app, self.look).pack(fill="x", pady=(10, 0))

    def finished(self):
        self.say("1. Finish your mod", "Make a mod in the Make a mod tab and try it in the game. Only share it when you like how it works.",
                 "•  For now you can share mods for Steam games that use BepInEx or MelonLoader. The AI usually picks one of them if it fits the game.",
                 "•  Mods that change the game's own files can't be shared, because those files belong to the game's makers.",
                 "•  Share only what you made yourself. No pictures, sounds or models taken from a game or from someone else.")

    def check(self):
        self.say("2. Press Share", "In the Library, click “…” on a finished mod of yours, then Share. It opens a window that does the work:",
                 "•  You choose what others may do with your mod.",
                 "•  The launcher packs the mod and looks for private things, like your Windows name. If it finds some, your AI can take them out.",
                 "•  Your AI reads the mod and says what it does. This uses a little of your limit.",
                 "•  You see everything that would become public. Nothing is online yet.")

    def send(self):
        self.say("3. Press Upload", "The mods are kept on GitHub, a free website. Your name there is shown with your mod.",
                 "•  If GitHub isn't connected yet, the app helps you with that first.",
                 "•  Very large mods can't be sent from the app. Then it shows you step by step how to send the mod on the website.")

    def after_that(self):
        self.say("4. What happens then", "A program checks your mod. That takes a few minutes. If something is wrong, it tells you what.",
                 "Then a person looks at it. Once it is approved, everyone finds it in the Community tab.",
                 "•  Update: change your mod, then choose Share again. Updates are checked the same way.",
                 "•  In the Community tab, My uploads shows how far your mods are. You can delete them there too.",
                 "You can read all of this again in the Help tab.")

    def finish(self):
        paths.save_settings(upload_asked=True)
        super().finish()
