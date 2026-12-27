"""The window behind the Share button. It shows what would become public; nothing is sent before the user presses Upload."""
import json, os, queue, threading, urllib.parse, webbrowser
import customtkinter as ctk
import core, github, github_view, package, paths, review, share, version

LICENSES = {"Others may use it and change it (MIT)": "MIT", "Others may only use it": "All rights reserved"}
VERDICTS = {"OK": ("found nothing that doesn't fit the description", "#7fc796"), "UNSURE": ("isn't sure about this mod", "#d9a441"), "PROBLEM": ("found a problem", "#d9605a")}
# GitHub shows the part between <!-- and --> only while the text is being written, not in the finished entry
BODY = """<!--
1. Go back to Unimod Launcher, click Show the file, and drag {name} onto this box.
2. Wait until its link shows up below.
3. Press the green button. You don't need to change anything else.
-->



By sending this I say that I made this mod or may share it, and that everything in the file may be public.
"""


def page(info, name):
    """The GitHub page to send a mod in, already filled out."""
    return f"https://github.com/{version.MODS}/issues/new?" + urllib.parse.urlencode({"title": f"[Mod] {info['title']}, version {info['version']}", "body": BODY.format(name=name)})


def last_version(mod):
    try:
        return int(json.loads((core.chat_dir(mod["folder"]) / "shared.json").read_text("utf-8"))["version"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def save(mod, data, info):
    """Put the package where the user can drag it from, and remember its version."""
    folder = paths.DATA / "shared" / f"{info['id']}-{info['version']}"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"{info['id']}-{info['version']}.zip"
    file.write_bytes(data)
    memory = core.chat_dir(mod["folder"])
    memory.mkdir(parents=True, exist_ok=True)
    (memory / "shared.json").write_text(json.dumps({"id": info["id"], "version": info["version"]}), "utf-8")
    return file


class ShareWindow(ctk.CTkToplevel):
    def __init__(self, app, mod, key, look):
        super().__init__(app, fg_color=look["BG"])
        self.app, self.mod, self.key, self.look = app, mod, key, look
        self.news, self.job, self.data, self.info, self.fix = queue.Queue(), None, None, None, None
        self.title("Share: " + mod["title"])
        self.geometry("720x640")
        self.minsize(620, 520)
        pad = dict(padx=16)
        ctk.CTkLabel(self, text=f"Share “{mod['title']}”", font=("Segoe UI", 20, "bold"), wraplength=680).pack(anchor="w", pady=(14, 2), **pad)
        ctk.CTkLabel(self, text="1. The launcher packs the mod and looks for private things.   2. Your AI reads it.   3. You upload it.\n"
                     "Nothing goes online before step 3. Every mod is looked at before others can get it. You need a free GitHub account.",
                     text_color=look["MUTED"], justify="left", wraplength=680).pack(anchor="w", **pad)
        self.license = ctk.CTkOptionMenu(self, values=list(LICENSES), fg_color=look["LINE"], button_color=look["LINE"], width=320)
        self.license.pack(anchor="w", pady=(10, 6), **pad)
        self.mine = ctk.CTkCheckBox(self, text="I made this mod or may share it, and it holds nothing taken from a game or from someone else",
                                    fg_color=look["ACCENT"], command=self.show)
        self.mine.pack(anchor="w", pady=4, **pad)
        self.seen = ctk.CTkCheckBox(self, text="I looked at everything below. Nothing in it is private, and it may become public.",
                                    fg_color=look["ACCENT"], command=self.show)         # shown once there is something to look at
        self.box = ctk.CTkTextbox(self, wrap="word", fg_color=look["CARD"], font=("Segoe UI", 13), state="disabled")
        self.box.pack(fill="both", expand=True, pady=8, **pad)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", pady=(0, 14), **pad)
        self.status = ctk.CTkLabel(row, text="", text_color=look["MUTED"], anchor="w", justify="left", wraplength=420)
        self.status.pack(side="left", fill="x", expand=True)
        self.go = app.button(row, "Check the mod", self.start, main=True)
        self.go.pack(side="right")
        self.second = app.button(row, "Show the file", self.show_file)      # only for sending in the browser
        self.file, self.sent = None, False
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.write([("This uses a little of your " + core.AIS[core.get_ai()] + " limit.", None)])
        self.show()
        self.after(200, self.tick)
        self.after(150, self.lift)

    def write(self, parts):
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        for i, (text, colour) in enumerate(parts):
            self.box.tag_config(str(i), foreground=colour or "#e4e6ea")
            self.box.insert("end", text + "\n\n", str(i))
        self.box.configure(state="disabled")

    def show(self):
        """The button does the next step."""
        if self.job:
            self.go.configure(text="Stop", state="normal", command=self.job.stop)
        elif self.sent:
            self.go.configure(text="My uploads", state="normal", command=self.app.show_uploads)
        elif self.file:
            self.go.configure(text="Open the GitHub page", state="normal", command=self.open_page)
        elif self.fix:
            self.go.configure(text=f"Let {core.AIS[core.get_ai()]} fix it", state="normal", command=self.let_ai_fix)
        elif self.data:
            self.go.configure(text="Upload", state="normal" if self.mine.get() and self.seen.get() else "disabled", command=self.send)
        else:
            self.go.configure(text="Check the mod", state="normal" if self.mine.get() else "disabled", command=self.start)
        busy = "disabled" if self.job or self.data else "normal"
        self.license.configure(state=busy)

    def start(self):
        self.job, license, number = review.Review(), LICENSES[self.license.get()], last_version(self.mod) + 1
        self.status.configure(text="Packing and checking… This can take a few minutes.")
        job = self.job

        def work():
            try:
                data = share.pack(self.mod, license, number)
                verdict, reasons, ai = job.run(data)
                files, info, hints = package.check(data, share.names())
                if verdict == "OK":
                    data = package.build({**{k: v for k, v in info.items() if k != "files"}, "ai": ai}, files)
                    files, info, hints = package.check(data, share.names())
                self.news.put((data, info, files, hints, verdict, reasons, ai))
            except Exception as e:
                self.news.put(e)
        threading.Thread(target=work, daemon=True).start()
        self.show()

    def tick(self):
        if not self.news.empty():
            news, self.job = self.news.get(), None
            self.status.configure(text="")
            if isinstance(news, Exception):
                self.failed(news)
            elif news[0] in ("sent", "not sent"):
                self.uploaded(*news[1:])
            else:
                self.checked(*news)
            self.show()
        self.after(200, self.tick)

    def failed(self, problem):
        self.fix = problem.job if isinstance(problem, share.Fixable) else None
        self.write([("Not ready yet. Nothing went online.", "#d9a441"), (str(problem), None)])

    def checked(self, data, info, files, hints, verdict, reasons, ai):
        said, colour = VERDICTS[verdict]
        parts = [(f"{ai} {said}:", colour), (reasons, None)]
        if verdict == "PROBLEM":
            self.fix = share.REVIEWED.format(found=reasons)
        else:
            self.data, self.info = data, info
            parts += [("This becomes public:", self.look["TINT"]),
                      (f"{info['title']}, version {info['version']}, for {info['game']['name']}. Needs {info['loader']['name']} {info['loader']['version']}.\n{info['summary']}\n{info['how']}".strip(), None),
                      ("\n".join(files), self.look["MUTED"]), ("Your GitHub name is public too.", None)]
            if any(f.lower().endswith((".png", ".jpg", ".jpeg", ".wav", ".ogg", ".mp3")) for f in files):
                parts.append(("Look at your pictures and listen to your sounds yourself: nobody checked what can be seen or heard in them.", "#d9a441"))
            if hints:
                parts.append(("The reviewer will be told that this mod " + ", ".join(hints) + ". That can be fine.", None))
            parts += self.everything(files)
            self.seen.pack(anchor="w", padx=16, pady=4, before=self.box)
        self.write(parts)

    def let_ai_fix(self):
        if self.app.ask(self.key, self.fix):
            self.app.open_chat(self.key)
            self.close()

    def everything(self, files):
        """All of the text that becomes public, so that the user can really look at it."""
        parts = [("Everything that becomes public, word for word:", self.look["TINT"])]
        for path, content in sorted(files.items()):
            if path.lower().endswith(tuple(package.TEXT)):
                parts += [(path, self.look["TINT"]), (content.decode("utf-8-sig"), None)]
        return parts

    def send(self):
        if not (self.data and self.mine.get() and self.seen.get()):
            return
        if not github.available() or len(self.data) > github.MOST:
            return self.by_hand()
        if not github.name():
            return github_view.ConnectWindow(self.app, self.look, lambda: self.winfo_exists() and self.send())
        data, info = self.data, self.info
        self.go.configure(text="Uploading…", state="disabled")
        self.mine.configure(state="disabled")

        def work():
            try:
                github.upload(data, info)
                save(self.mod, data, info)
                self.news.put(("sent",))
            except Exception as e:
                self.news.put(("not sent", e))
        threading.Thread(target=work).start()       # not a daemon: closing the window lets it finish

    def uploaded(self, problem=None):
        self.mine.configure(state="normal")
        if problem:
            self.status.configure(text=f"Not uploaded. {problem}")
        else:
            self.sent = True
            self.write([("Uploaded!", "#7fc796"), ("Now a program checks your mod. That takes a few minutes. Then a person looks at it, and once it is approved, everyone finds it in the Community tab.", None),
                        ("Under My uploads you can see how far it is, and delete it again.", None)])

    def by_hand(self):
        """For mods that are too large to be sent from here. First the steps are shown; nothing opens by itself."""
        def go():
            self.file = save(self.mod, self.data, self.info)
        if self.app.safely(go):
            large = "This mod is too large to be uploaded from here, so" if github.available() else "For now"
            self.write([(f"{large} you send it on the GitHub website. It takes a minute:", self.look["TINT"]),
                        ("1. Click Open the GitHub page, and sign in there if it asks.\n\n2. Come back here and click Show the file. A small folder opens.\n\n"
                         f"3. Drag {self.file.name} from the folder into the large text box on the page.\n\n4. Wait until a link with its name shows up there, then press the green button.", None)])
            self.second.pack(side="right", padx=8)
            self.show()

    def open_page(self):
        webbrowser.open(page(self.info, self.file.name))

    def show_file(self):
        self.app.safely(lambda: os.startfile(self.file.parent))

    def close(self):
        if self.job:
            self.job.stop()
        self.app.sharing.pop(self.key, None)
        self.destroy()
