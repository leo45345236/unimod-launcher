"""Connecting GitHub, and the list of what the user has shared."""
import queue, threading, webbrowser
from tkinter import messagebox
import customtkinter as ctk
import github, version

ABOUT = ("GitHub is a free website. Unimod Launcher uses it only to upload and delete the mods you share. It never sees your password, and it can only read "
         "and write entries on the mods page, nothing else on your account.\n\nGood to know: what you share is public. Everyone can see the mod, its source code and your GitHub name.")
STATES = {"checking": ("Being checked. This takes a few minutes.", "#a0a0b8"), "waiting": ("Passed the checks. Waiting for approval.", "#d9a441"), "online": ("Online", "#7fc796"),
          "error": ("The check on GitHub broke off. Your mod is not the reason. Delete this entry and share the mod again, or wait until it is checked again.", "#d9a441"),
          "problem": ("Can't go online like this. Fix it, then share the mod again.", "#d9605a"), "rejected": ("Not accepted", "#d9605a"), "removed": ("Not online any more", "#a0a0b8")}


class Worker:
    """Runs things on a worker thread and hands the result to the window."""
    def work(self, action, then):
        if not hasattr(self, "news"):
            self.news = queue.Queue()
            self.after(150, self.listen)

        def run():
            try:
                self.news.put((then, action(), None))
            except Exception as e:
                self.news.put((then, None, e))
        threading.Thread(target=run, daemon=True).start()

    def listen(self):
        while not self.news.empty():
            then, result, problem = self.news.get()
            then(result, problem)
            if not self.winfo_exists():
                return
        self.after(150, self.listen)


class ConnectBox(ctk.CTkFrame, Worker):
    def __init__(self, parent, app, look, changed=lambda: None):
        super().__init__(parent, fg_color=look["CARD"], corner_radius=14)
        self.app, self.look, self.changed, self.stop, self.code = app, look, changed, threading.Event(), None
        self.bind("<Destroy>", lambda e: self.stop.set())
        self.show()

    def show(self, note=""):
        for w in self.winfo_children():
            w.destroy()
        say = lambda text, colour="#e4e6ea", size=14: ctk.CTkLabel(self, text=text, text_color=colour, font=("Segoe UI", size), wraplength=700, justify="left", anchor="w").pack(fill="x", padx=16, pady=(12, 0))
        row = ctk.CTkFrame(self, fg_color="transparent")
        who = github.name()
        if self.code:
            say("1. Click the button. It copies this code and opens GitHub.\n2. Sign in there, paste the code (Ctrl+V) and confirm.\n3. Come back here.")
            ctk.CTkLabel(self, text=self.code["user_code"], font=("Consolas", 34, "bold"), text_color=self.look["TINT"]).pack(anchor="w", padx=16, pady=(10, 0))
            self.app.button(row, "Copy the code and open GitHub", self.open, main=True).pack(side="left")
            self.app.button(row, "Cancel", self.cancel).pack(side="left", padx=8)
        elif who:
            say(f"✓  GitHub is connected as {who}", "#7fc796", 16)
            self.app.button(row, "Disconnect", self.disconnect).pack(side="left")
            self.app.button(row, "See it on GitHub", lambda: webbrowser.open(github.WHERE)).pack(side="left", padx=8)
        else:
            say(ABOUT)
            self.app.button(row, "Connect GitHub", self.start, main=True).pack(side="left")
        if note:
            say(note, "#d9a441")
        row.pack(fill="x", padx=16, pady=14)

    def start(self):
        self.stop = threading.Event()
        self.work(github.start, self.got_code)

    def got_code(self, code, problem):
        if problem:
            return self.show(str(problem))
        self.code, stop = code, self.stop
        self.show()
        self.work(lambda: github.wait(code, stop), lambda who, e: stop.is_set() or self.done(e))

    def open(self):
        self.clipboard_clear()
        self.clipboard_append(self.code["user_code"])
        webbrowser.open(github.SIGN_IN)

    def cancel(self):
        self.stop.set()
        self.code = None
        self.show()

    def done(self, problem):
        self.code = None
        self.show(str(problem) if problem else "")
        if not problem:
            self.winfo_toplevel().lift()
            self.changed()

    def disconnect(self):
        github.sign_out()
        self.show("Disconnected on this PC. To take the permission back completely, open “See it on GitHub” after connecting, or your GitHub settings under Applications.")


class ConnectWindow(ctk.CTkToplevel):
    """Asks to connect GitHub, and then goes on with what the user wanted."""
    def __init__(self, app, look, then):
        super().__init__(app, fg_color=look["BG"])
        self.title("Connect GitHub")
        self.geometry("780x360")
        self.then = then
        self.box = ConnectBox(self, app, look, self.go_on)
        self.box.pack(fill="both", expand=True, padx=16, pady=16)
        self.after(150, self.lift)

    def go_on(self):
        self.destroy()
        self.then()


class Uploads(ctk.CTkToplevel, Worker):
    def __init__(self, app, look):
        super().__init__(app, fg_color=look["BG"])
        self.app, self.look = app, look
        self.title("My uploads")
        self.geometry("760x560")
        self.minsize(640, 400)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(14, 6))
        ctk.CTkLabel(top, text="My uploads", font=("Segoe UI", 20, "bold")).pack(side="left")
        app.button(top, "Refresh", self.load, icon="refresh").pack(side="right")
        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.load()
        self.after(150, self.lift)

    def load(self):
        self.say("Loading…")
        self.work(github.uploads, self.show)

    def say(self, text):
        for w in self.list.winfo_children():
            w.destroy()
        if text:
            ctk.CTkLabel(self.list, text=text, text_color=self.look["MUTED"], font=("Segoe UI", 15), wraplength=640).pack(pady=50)

    def show(self, found, problem):
        self.say(str(problem) if problem else "" if found else "You haven't shared a mod yet. Click “…” on a mod in your Library, then Share.")
        for entry in found or []:
            card = ctk.CTkFrame(self.list, fg_color=self.look["CARD"], corner_radius=14)
            card.pack(fill="x", pady=5, padx=(0, 6))
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(side="right", padx=12, pady=12)
            text, colour = STATES[entry["state"]]
            self.app.button(row, "See it on GitHub", lambda n=entry["number"]: webbrowser.open(f"https://github.com/{version.MODS}/issues/{n}")).pack(side="right")
            if entry["state"] not in ("removed", "rejected"):
                self.app.button(row, "Delete", lambda entry=entry: self.delete(entry), icon="delete").pack(side="right", padx=8)
            box = ctk.CTkFrame(card, fg_color="transparent")
            box.pack(side="left", fill="x", expand=True, padx=14, pady=10)
            ctk.CTkLabel(box, text=entry["title"], font=("Segoe UI", 16, "bold"), anchor="w", justify="left", wraplength=380).pack(fill="x")
            ctk.CTkLabel(box, text=text + ("\n" + entry["more"] if entry["more"] else ""), text_color=colour, anchor="w", justify="left", wraplength=380).pack(fill="x")

    def delete(self, entry):
        more = "It is taken off the Community list within a few minutes." if entry["state"] == "online" else "It is taken back and won't go online."
        if messagebox.askyesno("Delete this upload?", f"“{entry['title']}”\n\n{more} People who already have it keep their copy, and GitHub keeps the old entry.\n\nThe mod on your PC stays.", parent=self):
            self.say("Deleting…")
            self.work(lambda: github.delete(entry), lambda _, e: self.say(str(e)) if e else
                      self.say("Sent. The mod disappears from the list in a few minutes.") if entry["state"] == "online" else self.load())
