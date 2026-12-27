"""Only for the owner of the mods page: the mods that wait for a decision, and what people reported."""
import webbrowser
from tkinter import messagebox
import customtkinter as ctk
import community, core, github, package, picture, review, share_window, version
from github_view import Worker


def on_github(number):
    webbrowser.open(f"https://github.com/{version.MODS}/issues/{number}")


def show_picture(parent, look, data, most=(640, 300)):
    """The picture of a mod as a label, or None if there is none that can be shown."""
    image = data and picture.read(data)
    return image and ctk.CTkLabel(parent, text="", image=ctk.CTkImage(image, size=picture.fit(image, most)))


class Waiting(ctk.CTkToplevel, Worker):
    def __init__(self, app, look):
        super().__init__(app, fg_color=look["BG"])
        self.app, self.look = app, look
        self.title("Waiting for you")
        self.geometry("820x600")
        self.minsize(700, 420)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(14, 6))
        ctk.CTkLabel(top, text="Waiting for you", font=("Segoe UI", 20, "bold")).pack(side="left")
        app.button(top, "Refresh", self.load, icon="refresh").pack(side="right")
        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.load()
        self.after(150, self.lift)

    def load(self):
        self.say("Loading…")
        self.work(github.waiting, self.show)

    def say(self, text):
        for w in self.list.winfo_children():
            w.destroy()
        if text:
            ctk.CTkLabel(self.list, text=text, text_color=self.look["MUTED"], font=("Segoe UI", 15), wraplength=700).pack(pady=50)

    def show(self, found, problem):
        if problem:
            return self.say(str(problem))
        mods, reports = found
        self.app.waiting_known(len(mods) + len(reports))
        self.say("" if mods or reports else "Nothing is waiting. New mods and reports show up here.")
        for e in mods:
            row = self.card(e["title"], f"by {e['owner']}" + ("" if e["state"] == "waiting" else "   ·   the check broke off, start it again on GitHub"), "")
            self.app.button(row, "See it on GitHub", lambda e=e: on_github(e["number"])).pack(side="right")
            if e["state"] == "waiting":
                self.app.button(row, "Look at it", lambda e=e: self.app.look_at(e), main=True).pack(side="right", padx=8)
        for r in reports:
            row = self.card(r["title"], f"message from {r['owner']}", r["text"])
            self.app.button(row, "Done", lambda r=r: self.done(r)).pack(side="right")
            self.app.button(row, "See it on GitHub", lambda r=r: on_github(r["number"])).pack(side="right", padx=8)
            if r["mod"]:
                self.app.button(row, "Take the mod off the list", lambda r=r: self.take_off(r)).pack(side="right")

    def card(self, title, line, text):
        card = ctk.CTkFrame(self.list, fg_color=self.look["CARD"], corner_radius=14)
        card.pack(fill="x", pady=5, padx=(0, 6))
        for t, colour, size, weight in ((title, "#e4e6ea", 16, "bold"), (line, self.look["MUTED"], 13, "normal"), (text, "#e4e6ea", 13, "normal")):
            if t:
                ctk.CTkLabel(card, text=t, text_color=colour, font=("Segoe UI", size, weight), anchor="w", justify="left", wraplength=700).pack(fill="x", padx=14, pady=(8 if t == title else 2, 0))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=10)
        return row

    def done(self, r):
        self.say("One moment…")
        self.work(lambda: github.close(r["number"]), lambda _, e: self.say(str(e)) if e else self.load())

    def take_off(self, r):
        def go():
            entry = next((m for m in community.fetch()[0] if m["id"] == r["mod"]), None)
            if not entry or type(entry.get("issue")) is not int:
                raise github.Problem("This mod is not in the list any more.")
            github.decide(entry["issue"], "pulled")
        if messagebox.askyesno("Take it off the list?", f"“{r['mod']}” leaves the Community tab, and everyone who has it gets a warning.", icon="warning", parent=self):
            self.say("One moment…")
            self.work(go, lambda _, e: self.say(str(e) if e else "Sent. The mod leaves the list in a few minutes. Press Done on the message when you are finished."))


class Decide(ctk.CTkToplevel, Worker):
    """Everything about one mod, and the two buttons."""
    def __init__(self, app, look, entry):
        super().__init__(app, fg_color=look["BG"])
        self.app, self.look, self.entry, self.data, self.job, self.parts, self.said = app, look, entry, None, None, [], []
        self.title("Decide: " + entry["title"])
        self.geometry("820x780")
        self.minsize(700, 520)
        ctk.CTkLabel(self, text=entry["title"], font=("Segoe UI", 20, "bold"), wraplength=780, justify="left").pack(anchor="w", padx=16, pady=(14, 0))
        ctk.CTkLabel(self, text=f"by {entry['owner']}. It passed the checks and the virus scan. That is no promise that it is safe.", text_color=look["MUTED"]).pack(anchor="w", padx=16)
        self.box = ctk.CTkTextbox(self, wrap="word", fg_color=look["CARD"], font=("Segoe UI", 13), state="disabled")
        self.box.pack(fill="both", expand=True, padx=16, pady=10)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 14))
        self.yes = app.button(row, "Approve", lambda: self.decide("approved"), main=True)
        self.no = app.button(row, "Reject", lambda: self.decide("rejected"))
        self.ask = app.button(row, "", self.check)
        for b in (self.yes, self.no, self.ask):
            b.pack(side="right", padx=(8, 0))
        app.button(row, "See it on GitHub", lambda: on_github(entry["number"])).pack(side="left")
        self.parts = [("Loading…", None)]
        self.show()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.work(lambda: github.package_of(entry), self.loaded)
        self.after(150, self.lift)

    def show(self):
        share_window.write(self.box, self.said + self.parts)
        ai, ready = core.AIS[core.get_ai()], "normal" if self.data and not self.job else "disabled"
        self.yes.configure(state=ready)
        self.no.configure(state=ready)
        self.ask.configure(text="Stop" if self.job else f"Let {ai} check it", state="normal" if self.job else ready, command=self.job.stop if self.job else self.check)

    def loaded(self, data, problem):
        try:
            if problem:
                raise problem
            files, info, hints = package.check(data)
        except Exception as e:
            self.parts = [("This mod can't be shown, so it can't be approved from here.", "#d9a441"), (str(e), None)]
            return self.show()
        self.data, tint = data, self.look["TINT"]
        label = show_picture(self, self.look, files.get(package.PICTURE))
        if label:
            label.pack(padx=16, pady=(8, 0), before=self.box)
        self.parts = [("What the maker says", tint), (f"{info['title']}, version {info['version']}, for {info['game']['name']}. Needs {info['loader']['name']} {info['loader']['version']}. License: {info['license']}\n{info['summary']}\n{info['how']}".strip(), None)]
        if hints:
            self.parts.append(("Look at this first: the mod " + ", ".join(hints) + ". That can be fine, but it should fit what the mod does.", "#d9a441"))
        self.parts += [("Files that go into the game", tint), ("\n".join(p[5:] for p in sorted(files) if p.startswith("game/")), None)] + share_window.everything(files, tint)
        self.show()

    def check(self):
        self.job, ai = review.Review(), core.AIS[core.get_ai()]
        self.said = [(f"{ai} is reading the mod… This uses a little of your limit.", self.look["MUTED"])]
        self.show()
        job, data = self.job, self.data

        def then(found, problem):
            self.job = None
            if problem:
                self.said = [(str(problem), "#d9a441")]
            else:
                words, colour = share_window.VERDICTS[found[0]]
                self.said = [(f"{found[2]} {words}:", colour), (found[1], None)]
            self.show()
        self.work(lambda: job.run(data, "puts it on a public list for everyone"), then)

    def decide(self, word):
        question = "It goes online for everyone in a few minutes." if word == "approved" else "It doesn't go online, and the sender sees that it was not accepted."
        if not messagebox.askyesno("Approve this mod?" if word == "approved" else "Reject this mod?", f"“{self.entry['title']}”\n\n{question}", parent=self):
            return
        for b in (self.yes, self.no, self.ask):
            b.configure(state="disabled")

        def then(_, problem):
            if problem:
                self.said = [(f"That didn't work. {problem}", "#d9605a")]
                return self.show()
            self.close()
            self.app.decided()
        self.work(lambda: github.decide(self.entry["number"], word), then)

    def close(self):
        if self.job:
            self.job.stop()
        self.destroy()
