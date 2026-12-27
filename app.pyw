import ctypes, os, queue, tkinter, sys, threading, time, webbrowser
from tkinter import filedialog, messagebox
import customtkinter as ctk
from PIL import Image
import agent, community, community_view, core, github, github_view, icons, library, owner_view, paths, share_window, switch, tray, updates, version, views

BG, CARD, LINE, MUTED, ACCENT = "#12121b", "#1b1b29", "#2a2a3f", "#a0a0b8", "#6a45f5"
LINE_HOVER, ACCENT_HOVER, TINT = "#393955", "#5a35e0", "#9d8bff"
LOOK = dict(BG=BG, CARD=CARD, LINE=LINE, MUTED=MUTED, ACCENT=ACCENT, TINT=TINT)
ctk.set_appearance_mode("dark")
APP_ID = "Unimod.Launcher"         # the same id is on the desktop shortcut, so a pinned icon and the window are one


def picture(name, size=18, white=False):
    return ctk.CTkImage(icons.draw(name, size * 3, white), size=(size, size))


def set_icon(window):
    icon = paths.PROGRAM / "icon.ico"
    if icon.is_file():
        window.iconbitmap(str(icon))


class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        self.title("Unimod Launcher")
        set_icon(self)
        self.geometry("1120x760")
        self.minsize(1100, 560)
        self.chats, self.windows, self.cards, self.results, self.finished = {}, {}, {}, {}, queue.Queue()
        self.sharing = {}       # the open Share windows
        self.uploads = self.waiting_window = None
        self.menu = None
        self.told = None        # the mod that the last message from Windows was about
        self.waiting_news, self.waiting_button = queue.Queue(), None      # how many mods wait for the owner of the mods page
        self.missing, self.tutorial = {}, None      # {ai: what its setup still needs}
        self.jobs, self.switching, self.game = queue.Queue(), {}, None      # turning mods on and off
        colours = ctk.CTkImage(icons.bar(1600, 4), size=(1120, 4))
        ctk.CTkLabel(self, text="", height=4, image=colours).place(x=0, y=0)
        self.bind("<Configure>", lambda e: e.widget is self and self.fit_strip(colours, e.width))
        self.tabs = ctk.CTkTabview(self, fg_color=BG, segmented_button_fg_color=LINE, segmented_button_unselected_color=LINE,
                                   segmented_button_unselected_hover_color=LINE_HOVER, segmented_button_selected_color=ACCENT,
                                   segmented_button_selected_hover_color=ACCENT_HOVER)
        self.tabs.pack(fill="both", expand=True, padx=14, pady=(8, 14))
        self.build_mods(self.tabs.add("Library"))
        self.community = community_view.Community(self.tabs.add("Community"), self, LOOK)
        self.community.pack(fill="both", expand=True)
        self.tabs.configure(command=lambda: self.tabs.get() == "Community" and self.community.first())
        self.build_new(self.tabs.add("Make a mod"))
        self.build_settings(self.tabs.add("Settings"))
        self.help = views.Help(self.tabs.add("Help"), self, LOOK)
        self.help.pack(fill="both", expand=True)
        self.protocol("WM_DELETE_WINDOW", self.close)
        if any(m.get("community") for m in self.mods):          # was one of them taken off the list?
            self.community.load()
        self.after(200, self.tick)
        self.after(300, self.recover)
        self.after(1500, self.keep_looking)
        self.tray, self.hidden = None, []         # the icon next to the clock; the windows that come back with it
        self.update_found = None
        if paths.settings().get("check_updates", True):
            threading.Thread(target=self.look_for_update, daemon=True).start()
        if not paths.settings().get("tutorial_done"):
            self.after(400, self.show_tutorial)
        elif not paths.settings().get("upload_asked"):          # people who had the app before mods could be shared
            self.after(400, self.ask_upload)

    # ---- Updates
    def look_for_update(self):                          # on a worker thread; tick() shows the result
        self.update_found = updates.newer(version.REPO, version.VERSION)

    def show_update(self):
        number, page = self.update_found
        self.update_found = None
        self.button(self.top, f"Get version {number}", lambda: webbrowser.open(page), main=True).pack(side="right", padx=8)

    # ---- Setup and tutorial
    def show_tutorial(self):
        if self.tutorial:
            return self.tutorial.lift()
        self.tutorial = views.Tutorial(self, LOOK)
        set_icon(self.tutorial)

    def ask_upload(self):
        if not self.tutorial:
            self.tutorial = views.ShareTutorial(self, LOOK, ask=True)
            set_icon(self.tutorial)

    def show_sharing(self):
        if self.tutorial:
            return self.tutorial.lift()
        self.tutorial = views.ShareTutorial(self, LOOK)
        set_icon(self.tutorial)

    def show_uploads(self):
        if self.uploads and self.uploads.winfo_exists():
            return self.uploads.lift()
        self.uploads = github_view.Uploads(self, LOOK)
        set_icon(self.uploads)

    # ---- For the owner of the mods page
    def keep_looking(self):
        self.look_for_waiting()
        self.after(15 * 60_000, self.keep_looking)

    def look_for_waiting(self):
        if not github.is_owner():
            return

        def work():
            try:
                self.waiting_news.put(sum(map(len, github.waiting())))
            except github.Problem:
                pass                                    # it is only a number; the window says what is wrong
        threading.Thread(target=work, daemon=True).start()

    def waiting_known(self, n):
        text = f"{n} waiting for you" if n else "Waiting for you"
        self.community.owner.configure(text=text)
        self.community.owner.pack(side="right", padx=(0, 8))
        if self.waiting_button:
            self.waiting_button.destroy()
        self.waiting_button = self.button(self.top, text, self.show_waiting, main=True) if n else None
        if self.waiting_button:
            self.waiting_button.pack(side="right", padx=8)

    def show_waiting(self):
        if self.waiting_window and self.waiting_window.winfo_exists():
            return self.waiting_window.lift()
        self.waiting_window = owner_view.Waiting(self, LOOK)
        set_icon(self.waiting_window)

    def look_at(self, entry):
        window = owner_view.Decide(self, LOOK, entry)
        set_icon(window)
        return window

    def decided(self):
        if self.waiting_window and self.waiting_window.winfo_exists():
            self.waiting_window.load()
        else:
            self.look_for_waiting()

    def setup_known(self, ai, missing):
        self.missing[ai] = missing
        self.update_new()

    def idea(self, text):
        self.wish.delete("1.0", "end")
        self.wish.insert("1.0", text)
        self.tabs.set("Make a mod")
        self.update_new()

    # ---- Library
    def build_mods(self, tab):
        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.pack(fill="x", pady=(4, 8))
        self.top = top
        ctk.CTkLabel(top, text="  Unimod Launcher", font=("Segoe UI", 20, "bold"), image=picture("logo", 30), compound="left"
                     ).pack(side="left", padx=(6, 10))
        self.count = ctk.CTkLabel(top, text="", text_color=MUTED)
        self.count.pack(side="left", padx=6)
        self.button(top, "Refresh", self.refresh, icon="refresh").pack(side="right")
        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 6))
        look = dict(fg_color=LINE, unselected_color=LINE, unselected_hover_color=LINE_HOVER, selected_color=ACCENT, selected_hover_color=ACCENT_HOVER)
        self.view = ctk.CTkSegmentedButton(bar, values=["All mods", "By game"], command=lambda _: self.open_game(None), height=34, **look)
        self.view.set("All mods")
        self.view.pack(side="left", padx=(6, 10))
        self.find = ctk.CTkEntry(bar, placeholder_text="Search", width=260, height=34, fg_color=CARD, border_color=LINE, border_width=1)
        self.find.pack(side="left", padx=(0, 10))
        self.find.bind("<KeyRelease>", lambda e: self.search_soon())
        self.state_filter = ctk.CTkSegmentedButton(bar, values=list(library.STATES), command=lambda _: self.refresh(), height=34, **look)
        self.state_filter.set("All")
        self.state_filter.pack(side="right", padx=(0, 6))
        self.list = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        self.list.pack(fill="both", expand=True)
        self.refresh()

    def fit_strip(self, colours, width):
        width = round(width / self._get_window_scaling())
        if colours.cget("size")[0] != width:
            colours.configure(size=(width, 4))

    def button(self, parent, text, command, main=False, icon=None):
        return ctk.CTkButton(parent, text=text, command=command, width=60, height=34, corner_radius=9, image=picture(icon, white=main) if icon else None,
                             fg_color=ACCENT if main else LINE, hover_color=ACCENT_HOVER if main else LINE_HOVER)

    def refresh(self):
        where = self.list._parent_canvas.yview()[0]
        if self.menu:                           # it belongs to a card that is drawn anew now
            self.menu.destroy()
            self.menu = None
        for w in self.list.winfo_children():
            w.destroy()
        self.cards = {}
        self.mods = core.load_mods()
        n = len(self.mods)
        self.count.configure(text=f"{n} mod{'' if n == 1 else 's'} on this PC")
        text, state = self.find.get(), self.state_filter.get()
        if self.view.get() == "By game":
            games = library.by_game(self.mods, core.find_games())
            game = next((g for g in games if g["name"] == self.game), None)
            self.game_page(game, text, state) if game else self.game_list(games, text, state)
        else:
            self.show_mods(library.search(self.mods, text, state), n)
        self.after(60, lambda: self.list._parent_canvas.yview_moveto(where))

    def search_soon(self):
        """Search when the typing pauses, because drawing all cards takes a moment."""
        if getattr(self, "waiting", None):
            self.after_cancel(self.waiting)
        self.waiting = self.after(250, self.refresh)

    def show_mods(self, mods, total, game=None):
        for m in mods:
            self.card(m)
        if not mods:
            box = ctk.CTkFrame(self.list, fg_color="transparent")
            box.pack(pady=70)
            if total:
                ctk.CTkLabel(box, text="No mods match.", text_color=MUTED, font=("Segoe UI", 16)).pack()
            else:
                ctk.CTkLabel(box, text="No mods yet", font=("Segoe UI", 22, "bold")).pack()
                ctk.CTkLabel(box, text="Pick a game, type what you want, and your AI builds it.", text_color=MUTED,
                             font=("Segoe UI", 14)).pack(pady=(4, 16))
                self.button(box, "Make your first mod" if not self.mods else "Make a mod for this game",
                            lambda: self.make_for(game), main=True, icon="send").pack()

    def open_game(self, name):
        self.game = name
        if self.find.get():
            self.find.delete(0, "end")
        self.refresh()

    def make_for(self, game):
        self.fill_games([game] if game else [])
        self.update_new()
        self.tabs.set("Make a mod")

    def art(self, parent, name, appid, size=(230, 107)):
        art = core.artwork(appid)
        try:
            if art:
                return ctk.CTkLabel(parent, text="", image=ctk.CTkImage(Image.open(art).convert("RGB"), size=size))
        except (OSError, ValueError, SyntaxError):          # Steam is just writing it, or it is damaged
            pass
        return ctk.CTkLabel(parent, text=name or "?", width=size[0], height=size[1], fg_color=LINE, corner_radius=6,
                            font=("Segoe UI", 16, "bold"), wraplength=size[0] - 20)

    def game_list(self, games, text, state):
        grid = ctk.CTkFrame(self.list, fg_color="transparent")
        grid.pack(fill="x")
        rest, n = [], 0
        for g in games:
            mods = library.search(g["mods"], "", state)
            if text.lower().strip() not in g["name"].lower():
                continue
            if not mods:
                rest.append(g)
                continue
            tile = ctk.CTkFrame(grid, fg_color=CARD, corner_radius=14)
            tile.grid(row=n // 4, column=n % 4, padx=6, pady=6, sticky="n")
            art = self.art(tile, g["name"], g["appid"])
            art.pack(padx=12, pady=(12, 6))
            name = ctk.CTkLabel(tile, text=g["name"], font=("Segoe UI", 15, "bold"), wraplength=225)
            name.pack(padx=12)
            count = ctk.CTkLabel(tile, text=f"{len(mods)} mod{'' if len(mods) == 1 else 's'}", text_color=MUTED)
            count.pack(pady=(0, 10))
            for w in (tile, art, name, count):
                w.bind("<Button-1>", lambda e, g=g: self.open_game(g["name"]))
                w.configure(cursor="hand2")
            n += 1
        if state != "All" or not rest:
            return
        ctk.CTkLabel(self.list, text="Games without mods yet", text_color=MUTED, anchor="w").pack(fill="x", padx=8, pady=(16, 4))
        more = ctk.CTkFrame(self.list, fg_color="transparent")
        more.pack(fill="x")
        for i, g in enumerate(rest):
            b = self.button(more, g["name"][:30], lambda g=g: self.open_game(g["name"]))
            b.configure(width=250, fg_color=CARD, anchor="w")
            b.grid(row=i // 4, column=i % 4, padx=6, pady=4)

    def game_page(self, g, text, state):
        top = ctk.CTkFrame(self.list, fg_color="transparent")
        top.pack(fill="x", pady=(4, 10))
        self.button(top, "All games", lambda: self.open_game(None), icon="undo").pack(side="left", padx=(6, 14))
        ctk.CTkLabel(top, text=g["name"], font=("Segoe UI", 22, "bold")).pack(side="left")
        if g["installed"]:
            self.button(top, "Make a mod for this game", lambda: self.make_for(g["name"]), main=True, icon="send").pack(side="right", padx=(8, 6))
        else:
            ctk.CTkLabel(top, text="This game isn't installed", text_color=MUTED).pack(side="right", padx=8)
        start = {"steam": g["appid"]} if g["appid"] else {"exe": g["exe"]} if g["exe"] else None
        if start and g["installed"]:
            self.button(top, "Play", lambda: self.safely(lambda: core.play(start)), icon="play").pack(side="right")
        self.show_mods(library.search(g["mods"], text, state), len(g["mods"]), g["name"] if g["installed"] else None)

    # ---- Disable, enable, delete
    def recover(self):
        titles = switch.recover()
        if titles:
            self.refresh()
            messagebox.showinfo("Put back", "The launcher was closed while turning these mods on or off, so they are back "
                                "as they were before: " + ", ".join(titles))

    def switch(self, m, key, word, action):
        """Run action on a worker thread; big mods take a while to copy."""
        if self.switching or self.chats[key].busy:      # one at a time, because mods can share files
            return messagebox.showinfo("Please wait", "Something is still being changed. Try again in a moment.")
        self.switching[key] = word
        self.show_state(key)

        def work():
            try:
                action()
                self.jobs.put((key, None))
            except Exception as e:
                self.jobs.put((key, e))
        threading.Thread(target=work).start()           # not a daemon: closing the window lets it finish

    def offer_facts(self, key, problem):
        ai = core.AIS[core.get_ai()]
        if messagebox.askyesno("One step first", f"{problem} Nothing was changed.\n\nLet {ai} find out now? It only looks and writes a list, "
                               f"and uses a little of your {ai} limit. When it's done, try again."):
            if self.ask(key, agent.FACTS):
                self.open_chat(key)

    def toggle(self, m, key):
        off = switch.is_disabled(m)
        self.switch(m, key, "Enabling…" if off else "Disabling…", lambda: (switch.enable if off else switch.disable)(m, self.mods))

    def ask_delete(self, m, key):
        win = ctk.CTkToplevel(self, fg_color=BG)
        win.title("Delete mod")
        set_icon(win)
        win.geometry("620x420")
        win.transient(self)
        ctk.CTkLabel(win, text=f"Delete “{m['title']}”?", font=("Segoe UI", 18, "bold"), wraplength=580).pack(padx=16, pady=(16, 4))
        ctk.CTkLabel(win, text="These files leave the game and go to the Recycle Bin. Files that another mod needs stay. "
                     "Saves made with the mod may not load without it.", text_color=MUTED, wraplength=580).pack(padx=16)
        box = ctk.CTkTextbox(win, fg_color=CARD, wrap="none")
        box.pack(fill="both", expand=True, padx=16, pady=10)
        box.insert("1.0", "\n".join(switch.listed(m).values()) or "This mod has no files in a game.")
        box.configure(state="disabled")
        project = ctk.CTkCheckBox(win, text="Also delete the project folder (the mod's source and notes)", fg_color=ACCENT, hover_color=ACCENT_HOVER)
        project.pack(anchor="w", padx=16)
        ctk.CTkLabel(win, text=str(core.expand(m["folder"])), text_color=MUTED, wraplength=560, justify="left").pack(anchor="w", padx=46)
        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(8, 14))

        def go():
            too = bool(project.get())
            win.destroy()
            self.switch(m, key, "Deleting…", lambda: switch.delete(m, self.mods, too))
        yes = self.button(row, "Delete", go, icon="delete")
        yes.configure(fg_color="#8f2f3a", hover_color="#a93a47")
        yes.pack(side="right")
        self.button(row, "Cancel", win.destroy).pack(side="right", padx=8)
        win.after(150, lambda: (win.lift(), win.focus(), win.grab_set()))

    # ---- Change and Fix
    def chat(self, m):
        key = str(core.chat_dir(m["folder"]))
        if key not in self.chats:
            self.chats[key] = agent.Chat(m)
        elif not self.chats[key].busy:
            self.chats[key].update(m)
        return key, self.chats[key]

    def ask(self, key, text, fix=False):
        self.results.pop(key, None)
        ok = self.safely(lambda: agent.work(self.chats[key], text, fix,
                                            lambda ok, reply: self.finished.put((key, fix, ok, reply))))
        self.show_state(key)
        return ok

    def tick(self):
        """Bring news from the worker threads to the screen."""
        self.after(200, self.tick)              # first, so that one error can't stop it for good
        try:
            while True:
                key, fix, ok, reply = self.finished.get_nowait()
                if fix:
                    self.results[key] = (ok, reply)
                self.refresh()
                if key in self.windows:
                    self.windows[key].draw()
                self.tell(key, ok)
        except queue.Empty:
            pass
        if self.update_found:
            self.show_update()
        while self.tray and not self.tray.news.empty():
            news = self.tray.news.get()
            if news != "quit":
                self.show()
                if news == "told" and self.told in self.chats:
                    self.open_chat(self.told)
            elif self.quit_app():
                return
        while not self.waiting_news.empty():
            self.waiting_known(self.waiting_news.get())
        while not self.jobs.empty():
            key, problem = self.jobs.get()
            if self.switching.pop(key, None) == "Deleting…" and not problem:
                for window in (self.windows.get(key), self.sharing.get(key)):
                    if window:
                        window.close()
            self.refresh()
            self.community.show()
            if isinstance(problem, switch.Unknown):
                self.offer_facts(key, problem)
            elif problem:
                messagebox.showwarning("Nothing was changed" if "nothing" in str(problem).lower() else "That didn't work", str(problem))
        for key, chat in self.chats.items():
            if chat.busy and key in self.windows:
                self.windows[key].show_status()

    def tell(self, key, ok):
        """Say that a job is over, if the user is doing something else. What was said stays in the app."""
        try:
            looking = self.focus_displayof() is not None
        except KeyError:                        # an open list of choices has no name that Tk knows
            looking = True
        if self.tray and not looking:
            chat, name = self.chats[key], core.AIS[self.chats[key].ai]
            what = "has a question for you." if chat.state.get("answers") else "has answered." if ok and chat.unfinished() else "is done." if ok else "couldn't finish."
            self.told = key
            self.tray.tell(chat.mod["title"], f"{name} {what} Click here to see it.")

    def show_state(self, key):
        if key not in self.cards:
            return
        busy, (change, line, toggle, off) = self.chats[key].busy, self.cards[key]
        word = self.switching.get(key)
        unfinished = self.chats[key].mod.get("state") == "working"
        change.configure(text={"change": "Changing…", "make": "Making…", "fix": "Fixing…"}.get(busy) or ("Continue" if unfinished else "Change"), state="disabled" if off or word else "normal")
        toggle.configure(text=word or ("Enable" if off else "Disable"), state="disabled" if busy or word else "normal")
        if key in self.results:
            ok, reply = self.results[key]
            line.configure(text=reply, text_color="#7fc796" if ok else "#d9605a")
            line.pack(fill="x", pady=(8, 0))
        else:
            line.pack_forget()
        if key in self.windows:
            self.windows[key].draw()

    def open_chat(self, key):
        if key in self.windows:
            self.windows[key].lift()
            self.windows[key].focus()
        else:
            self.windows[key] = ChatWindow(self, key)

    def close(self):
        """The X: go next to the clock and stay there, unless the user doesn't want that or there is no icon to come back with."""
        if not (self.tray and self.tray.ok and paths.settings().get("background", True)):
            return self.quit_app()
        self.hidden = [x for x in self.winfo_children() if isinstance(x, ctk.CTkToplevel) and x.state() == "normal"]
        for x in [*self.hidden, self]:
            x.withdraw()

    def show(self):
        for x in [self, *self.hidden]:
            if x.winfo_exists():
                x.deiconify()
                x.lift()
        self.hidden = []
        self.focus_force()

    def destroy(self):
        if self.tray:
            self.tray.remove()
        super().destroy()

    def quit_app(self):
        """Really close. False if the user would rather let a job finish."""
        if any(c.busy for c in self.chats.values()):
            self.show()
        busy = [c for c in self.chats.values() if c.busy]
        if busy and not messagebox.askyesno("Still working", "Still working on: "
                                            + ", ".join(c.mod["title"] for c in busy) + ".\n\nStop it and close?"):
            return False
        for c in busy:
            c.stop()
        self.destroy()
        return True

    def card(self, m):
        card = ctk.CTkFrame(self.list, fg_color=CARD, corner_radius=14)
        card.pack(fill="x", pady=6, padx=(0, 6))
        card.grid_columnconfigure(1, weight=1)
        self.art(card, "\n".join(m["games"]), m.get("appid")).grid(row=0, column=0, padx=14, pady=14, sticky="n")
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.grid(row=0, column=1, sticky="nsew", pady=12, padx=(0, 14))
        head = ctk.CTkFrame(body, fg_color="transparent")
        head.pack(fill="x")
        ctk.CTkLabel(head, text=m["title"], font=("Segoe UI", 18, "bold")).pack(side="left")
        label, colour = core.status(m)
        key, _ = self.chat(m)
        off = label == "Disabled"
        ctk.CTkLabel(head, text="●  " + label, text_color=colour).pack(side="right", padx=(0, 6))
        self.text(body, "  +  ".join(m["games"]) + ("   ·   " + m["date"] if m["date"] else ""), MUTED)
        self.text(body, m["summary"])
        if not m["files"] and m.get("state") != "working":
            self.text(body, "The launcher doesn't know this mod's files yet. Choose Fix under “…” and your AI writes them down.", "#d9a441")
        if m["how"]:
            self.text(body, "How to play: " + m["how"], MUTED)
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", pady=(8, 0))
        gone = label in ("Not installed", "Disabled")
        for i, a in enumerate(m["play"]):
            b = self.button(row, a.get("label", "Play"), lambda a=a: self.safely(lambda: core.play(a)), main=i == 0, icon="play")
            if gone:
                b.configure(state="disabled", fg_color=LINE, image=picture("play"))
            b.pack(side="left", padx=(0, 8))
        change = self.button(row, "Change", lambda: self.open_chat(key), icon="change")
        change.pack(side="left", padx=(0, 8))
        toggle = self.button(row, "Disable", lambda: self.toggle(m, key), icon="power")
        toggle.pack(side="left", padx=(0, 8))
        more = self.button(row, "⋯", lambda: self.pop_up(more, self.more(m, key, label, details)))
        more.configure(width=38, font=("Segoe UI", 16, "bold"))
        more.pack(side="left", padx=(0, 8))
        self.cards[key] = change, ctk.CTkLabel(body, text="", wraplength=640, justify="left", anchor="w"), toggle, off
        self.show_state(key)
        details = ctk.CTkFrame(card, fg_color="transparent")       # filled when someone wants to see it, because drawing takes a while

    def more(self, m, key, label, details):
        """What is behind the "…" of a mod: (text, action, whether it works right now)."""
        busy, folder = self.chats[key].busy or key in self.switching, core.expand(m["folder"])
        notes, shown = folder / m.get("notes", "MODLOG.md"), bool(details.winfo_manager())
        found = [("Fix", lambda: self.ask(key, "", fix=True), not busy and label != "Disabled"),
                 ("Hide what changed" if shown else "What changed", details.grid_forget if shown else
                  lambda: self.show_details(details, m), True)]
        if label == "Installed" and not m.get("community"):
            found.append(("Share", lambda: self.share(m, key), not busy))
        if os.path.isfile(notes):
            found.append(("Notes", lambda: self.show_notes(m["title"], notes), True))
        if os.path.isdir(folder):
            found.append(("Open the folder", lambda: os.startfile(folder), True))
        return found + [("Delete", lambda: self.ask_delete(m, key), not busy)]

    def pop_up(self, button, entries):
        if self.menu:
            self.menu.destroy()
        menu = self.menu = tkinter.Menu(self, tearoff=0, bg=LINE, fg="#e4e6ea", activebackground=ACCENT, activeforeground="white", disabledforeground="#6c6c80",
                            bd=0, activeborderwidth=6, relief="flat", font=("Segoe UI", 11))
        for text, action, works in entries:
            if text == "Delete":
                menu.add_separator()
            menu.add_command(label=f"  {text}  ", command=action, state="normal" if works else "disabled")
        menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height() + 4)
        menu.grab_release()

    def share(self, m, key):
        if self.chats[key].busy or key in self.switching:
            return messagebox.showinfo("Please wait", "This mod is being changed right now. Try again when that is done.")
        if key in self.sharing:
            return self.sharing[key].lift()
        self.sharing[key] = share_window.ShareWindow(self, m, key, LOOK)
        set_icon(self.sharing[key])

    def text(self, parent, text, colour="#e4e6ea", wrap=640):
        ctk.CTkLabel(parent, text=text, text_color=colour, wraplength=wrap, justify="left", anchor="w").pack(fill="x")

    def show_details(self, box, m):
        if not box.winfo_children():
            self.fill_details(box, m)
        box.grid(row=1, column=0, columnspan=2, sticky="ew", padx=16, pady=(0, 14))

    def fill_details(self, box, m):
        for c in m["changes"] or ["Nothing written down yet."]:
            self.text(box, "•  " + str(c), wrap=900)
        if m["files"]:
            self.text(box, "\nFiles", MUTED)
        for f in m["files"]:
            p = core.expand(f)
            ok = os.path.exists(p)
            self.text(box, ("✓  " if ok else "✗  missing:  ") + str(p), "#7fc796" if ok else "#d9605a", wrap=900)

    def show_notes(self, title, path):
        win = ctk.CTkToplevel(self, fg_color=BG)
        win.title(title)
        set_icon(win)
        win.geometry("860x640")
        box = ctk.CTkTextbox(win, wrap="word", fg_color=CARD, font=("Segoe UI", 13))
        box.pack(fill="both", expand=True, padx=12, pady=12)
        box.insert("1.0", path.read_text("utf-8", "replace"))
        box.configure(state="disabled")
        win.after(150, win.lift)

    def safely(self, action):
        try:
            action()
            return True
        except Exception as e:
            messagebox.showerror("That didn't work", str(e))

    # ---- Make a mod
    def build_new(self, tab):
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(1, weight=1)
        self.search = ctk.CTkEntry(tab, placeholder_text="Search games", width=300, height=34, fg_color=CARD,
                                   border_color=LINE, border_width=1)
        self.search.grid(row=0, column=0, sticky="ew", pady=8, padx=(0, 14))
        self.search.bind("<KeyRelease>", lambda e: self.filter())
        self.picked = ctk.CTkLabel(tab, text="", text_color=MUTED, anchor="w", justify="left", wraplength=640)
        self.picked.grid(row=0, column=1, sticky="ew")
        self.target = ctk.CTkOptionMenu(tab, values=[""], fg_color=LINE, button_color=LINE, button_hover_color=LINE_HOVER,
                                        command=lambda _: self.update_new())
        self.games = ctk.CTkScrollableFrame(tab, fg_color=CARD, width=300)
        self.games.grid(row=1, column=0, rowspan=2, sticky="nsew", padx=(0, 14))
        self.checks = []
        self.fill_games()
        self.button(tab, "Add a game that isn't listed", self.add_game).grid(row=3, column=0, sticky="ew", padx=(0, 14), pady=(8, 0))
        self.wish = ctk.CTkTextbox(tab, wrap="word", fg_color=CARD, font=("Segoe UI", 15))
        self.wish.grid(row=1, column=1, columnspan=2, sticky="nsew")
        self.wish.bind("<KeyRelease>", lambda e: self.update_new())
        bottom = ctk.CTkFrame(tab, fg_color="transparent")
        bottom.grid(row=2, column=1, rowspan=2, columnspan=2, sticky="ew", pady=(12, 0))
        self.hint = ctk.CTkLabel(bottom, text="", text_color=MUTED, justify="left", anchor="w", wraplength=460)
        self.hint.pack(side="left", fill="x", expand=True)
        self.go = self.button(bottom, "Let Claude do it", self.submit, main=True, icon="send")
        self.go.configure(width=170, height=42)
        self.go.pack(side="right")
        self.update_new()

    def fill_games(self, tick=()):
        """List the games again. Games that were ticked stay ticked."""
        tick = {g["name"] for g in self.selected()} | set(tick)
        for _, c in self.checks:
            c.destroy()
        self.checks = []
        for g in core.find_games():
            c = ctk.CTkCheckBox(self.games, text=g["name"], fg_color=ACCENT, hover_color=ACCENT_HOVER, command=self.update_new)
            self.checks.append((g, c))
            if g["name"] in tick:
                c.select()
        self.filter()

    def add_game(self, parent=None):
        exe = filedialog.askopenfilename(parent=parent or self, title="Choose the game's program", filetypes=[("Programs", "*.exe")])
        if exe and self.safely(lambda: core.add_game(exe)):
            self.search.delete(0, "end")
            self.fill_games([os.path.splitext(os.path.basename(exe))[0]])
            self.update_new()

    # ---- Settings
    def build_settings(self, tab):
        tab = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        tab.pack(fill="both", expand=True)
        box = ctk.CTkFrame(tab, fg_color=CARD, corner_radius=14)
        box.pack(fill="x", pady=8, padx=6)
        ctk.CTkLabel(box, text="Who works on your mods?", font=("Segoe UI", 18, "bold")).pack(anchor="w", padx=16, pady=(14, 2))
        ctk.CTkLabel(box, text="Used by Change, Fix and Make a mod. You can switch at any time; a job that is already "
                     "running is finished by the one that started it.", text_color=MUTED, wraplength=860, justify="left"
                     ).pack(anchor="w", padx=16, pady=(0, 8))
        self.ai = ctk.StringVar(value=core.get_ai())
        self.ai_choices = {}
        for ai, name in core.AIS.items():
            r = ctk.CTkRadioButton(box, text=name, value=ai, variable=self.ai, command=lambda: (self.pick_ai(), self.setup.check()),
                                   fg_color=ACCENT, hover_color=ACCENT_HOVER)
            r.pack(anchor="w", padx=16, pady=6)
            self.ai_choices[ai] = r
        ctk.CTkLabel(box, text="Each one uses its own login and its own usage limit.", text_color=MUTED
                     ).pack(anchor="w", padx=16, pady=(4, 14))
        mine = ctk.CTkFrame(tab, fg_color=CARD, corner_radius=14)
        mine.pack(fill="x", pady=8, padx=6)
        ctk.CTkLabel(mine, text="About your games", font=("Segoe UI", 18, "bold")).pack(anchor="w", padx=16, pady=(14, 2))
        ctk.CTkLabel(mine, text=agent.MY_GAMES, justify="left", anchor="w", wraplength=860).pack(anchor="w", padx=16, pady=(0, 6))
        self.my_games = ctk.CTkCheckBox(mine, text="This is true. Tell the AI before every job", fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                        command=lambda: self.safely(lambda: paths.save_settings(my_games=bool(self.my_games.get()))))
        if paths.settings().get("my_games") is True:
            self.my_games.select()
        self.my_games.pack(anchor="w", padx=16, pady=(0, 4))
        ctk.CTkLabel(mine, text="The AI still decides by itself what it does.", text_color=MUTED).pack(anchor="w", padx=16, pady=(0, 14))
        self.build_teach(tab)
        self.setup = views.SetupBox(tab, self, LOOK)
        self.setup.pack(fill="x", pady=8, padx=6)
        more = ctk.CTkFrame(tab, fg_color="transparent")
        more.pack(fill="x", pady=8, padx=6)
        self.button(more, "Show the tutorial again", self.show_tutorial, icon="play").pack(side="left")
        self.button(more, "How to share a mod", self.show_sharing, icon="send").pack(side="left", padx=(8, 0))
        if github_view.github.available():
            git = ctk.CTkFrame(tab, fg_color="transparent")
            git.pack(fill="x", pady=8, padx=6, before=more)
            ctk.CTkLabel(git, text="GitHub, for sharing your mods", font=("Segoe UI", 18, "bold")).pack(anchor="w", padx=16)
            github_view.ConnectBox(git, self, LOOK).pack(fill="x", pady=(6, 0))
        look = ctk.CTkSwitch(more, text="Tell me about new versions", progress_color=ACCENT,
                             command=lambda: self.safely(lambda: paths.save_settings(check_updates=bool(look.get()))))
        if paths.settings().get("check_updates", True):
            look.select()
        look.pack(side="left", padx=16)
        stay = ctk.CTkSwitch(more, text="Keep running next to the clock when closed", progress_color=ACCENT,
                             command=lambda: self.safely(lambda: paths.save_settings(background=bool(stay.get()))))
        if paths.settings().get("background", True):
            stay.select()
        stay.pack(side="left")
        ctk.CTkLabel(tab, text=f"Version {version.VERSION} (beta). Unofficial app, made with universal-modder.", text_color=MUTED).pack(anchor="w", padx=8)

    def build_teach(self, tab):
        box = ctk.CTkFrame(tab, fg_color=CARD, corner_radius=14)
        box.pack(fill="x", pady=8, padx=6)
        ctk.CTkLabel(box, text="Teach your AI", font=("Segoe UI", 18, "bold")).pack(anchor="w", padx=16, pady=(14, 2))
        ctk.CTkLabel(box, text="Write what your AI should know in every job: what it may do with your games, what you like, how you want to be asked. "
                     "It reads this before it starts.", text_color=MUTED, wraplength=860, justify="left").pack(anchor="w", padx=16, pady=(0, 6))
        self.words = ctk.CTkTextbox(box, height=90, wrap="word", fg_color=LINE, font=("Segoe UI", 13))
        self.words.insert("1.0", agent.words())
        self.words.pack(fill="x", padx=16)
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(8, 4))
        self.words_saved = ctk.CTkLabel(row, text="", text_color=MUTED)
        self.button(row, "Save", self.save_words, main=True).pack(side="left")
        self.button(row, "What it learned", self.show_learned, icon="notes").pack(side="left", padx=8)
        self.button(row, "Forget it", self.forget_learned).pack(side="left")
        self.words_saved.pack(side="left", padx=12)
        ctk.CTkLabel(box, text="After each mod your AI also writes down what worked, and reads it next time. These notes stay on this PC.",
                     text_color=MUTED, wraplength=860, justify="left").pack(anchor="w", padx=16, pady=(0, 14))

    def save_words(self):
        text = self.words.get("1.0", "end").strip()
        if len(text) > agent.MAX_WORDS:
            return self.words_saved.configure(text=f"Too long by {len(text) - agent.MAX_WORDS} letters. Nothing was saved.")
        if self.safely(lambda: paths.save_settings(words=text)):
            self.words_saved.configure(text="Saved. Your AI reads it from the next job on.")

    def show_learned(self):
        if not agent.learned().is_file():
            return messagebox.showinfo("What it learned", "Nothing yet. Your AI writes its first notes when it finishes a mod.")
        self.show_notes("What your AI learned", agent.learned())

    def forget_learned(self):
        if agent.learned().is_file() and messagebox.askyesno("Forget what it learned?", "The notes go to the Recycle Bin. Your mods and chats stay."):
            self.safely(lambda: switch.recycle(agent.learned()))

    def pick_ai(self):
        if not self.safely(lambda: core.set_ai(self.ai.get())):
            self.ai.set(core.get_ai())
        self.update_new()
        for w in self.windows.values():
            w.show_status()

    def filter(self):
        q = self.search.get().lower().strip()
        for _, c in self.checks:
            c.pack_forget()
        for g, c in self.checks:
            if q in g["name"].lower():
                c.pack(fill="x", pady=4, padx=4)

    def selected(self):
        return [g for g, c in self.checks if c.get()]

    def update_new(self):
        games, text = self.selected(), self.wish.get("1.0", "end").strip()
        names = [g["name"] for g in games]
        if len(games) > 1:                   # which one gets changed, and started by Play
            self.target.configure(values=names)
            if self.target.get() not in names:
                self.target.set(names[0])
            self.target.grid(row=0, column=2, padx=(10, 0))
            self.picked.configure(text="Games: " + ", ".join(names) + "\nWhich one should be modded?")
        else:
            self.target.grid_forget()
            self.picked.configure(text="Game: " + names[0] if names else "Tick one or more games, then type what you want below.")
        self.hint.configure(text=core.AIS[core.get_ai()] + " works in a chat here in the app. Answer its questions there."
                            + ("\nA mod with models, pictures or maps from another game is only for you and can't be shared. The AI may offer to make its own instead." if len(games) > 1 else ""))
        if self.missing.get(core.get_ai()):
            self.hint.configure(text="Something is still missing before mods can be made. Your text stays here.")
            self.go.configure(text="Finish the setup", state="normal", command=lambda: self.tabs.set("Settings"))
        else:
            self.go.configure(text=f"Let {core.AIS[core.get_ai()]} do it", state="normal" if games and text else "disabled", command=self.submit)

    def ask_my_games(self):
        """Once, before the first mod with two games. The job starts with either answer."""
        true = messagebox.askyesno("About your games", agent.MY_GAMES + "\n\nIs all of this true? With Yes, the AI reads it before every job. You can change it in Settings.")
        if self.safely(lambda: paths.save_settings(my_games=true)) and true:
            self.my_games.select()

    def submit(self):
        games, text = self.selected(), self.wish.get("1.0", "end").strip()

        names = [g["name"] for g in games]
        target = names.index(self.target.get()) if len(games) > 1 else 0
        if len(games) > 1 and "my_games" not in paths.settings():
            self.ask_my_games()

        def start():
            self.folder = core.new_project(games, text, target=target)
        if not self.safely(start):
            return self.refresh()
        self.refresh()
        mod = next(m for m in self.mods if core.expand(m["folder"]) == self.folder)
        key, _ = self.chat(mod)
        self.ask(key, agent.MAKE)
        self.open_chat(key)
        self.wish.delete("1.0", "end")
        for _, c in self.checks:
            c.deselect()
        self.update_new()
        self.hint.configure(text="Started. The chat shows what is happening. You find the mod in your Library.")
        self.refresh()


class ChatWindow(ctk.CTkToplevel):
    COLOURS = {"you": TINT, "claude": "#7fc796", "grok": "#7db4e8", "problem": "#d9605a", "note": MUTED}
    NAMES = {"you": "You", **core.AIS, "problem": "Didn't work", "note": "Launcher"}

    def __init__(self, app, key):
        super().__init__(app, fg_color=BG)
        self.app, self.key, self.chat = app, key, app.chats[key]
        self.title(("Make: " if self.chat.unfinished() else "Change: ") + self.chat.mod["title"])
        set_icon(self)
        self.geometry("720x620")
        self.minsize(480, 360)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.log = ctk.CTkTextbox(self, wrap="word", fg_color=CARD, font=("Segoe UI", 14), state="disabled")
        self.log.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=12, pady=(12, 6))
        for who, colour in self.COLOURS.items():
            self.log.tag_config(who, foreground=colour)
        self.status = ctk.CTkLabel(self, text="", text_color=MUTED, anchor="w")
        self.status.grid(row=1, column=0, sticky="ew", padx=16)
        self.undo = app.button(self, "Undo last change", self.undo_last, icon="undo")
        self.undo.grid(row=1, column=1, padx=12)
        self.answers = ctk.CTkFrame(self, fg_color="transparent")
        self.entry = ctk.CTkTextbox(self, height=76, wrap="word", fg_color=CARD, font=("Segoe UI", 14))
        self.entry.grid(row=3, column=0, sticky="ew", padx=(12, 0), pady=12)
        self.entry.bind("<Return>", self.enter)
        self.send = app.button(self, "Send", self.press, main=True, icon="send")
        self.send.grid(row=3, column=1, padx=12, pady=12, sticky="ew")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.draw()
        self.after(150, lambda: (self.lift(), self.entry.focus()))

    def draw(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        for who, text in self.chat.state["messages"]:
            self.log.insert("end", self.NAMES.get(who, who) + "\n", who)
            self.log.insert("end", text + "\n\n")
        self.log.configure(state="disabled")
        self.log.see("end")
        self.send.configure(text="Stop" if self.chat.busy else "Send",
                            image=picture("stop" if self.chat.busy else "send", white=True))
        self.undo.configure(state="normal" if self.chat.can_undo() else "disabled")
        for w in self.answers.winfo_children():
            w.destroy()
        given = [] if self.chat.busy else self.chat.state.get("answers") or []
        for i, a in enumerate(given):            # what the AI suggests as an answer to its question
            b = self.app.button(self.answers, a, lambda a=a: self.app.ask(self.key, a))
            b.grid(row=i // 2, column=i % 2, padx=(0, 8), pady=3, sticky="w")
        self.answers.grid(row=2, column=0, columnspan=2, sticky="w", padx=12, pady=(4, 0)) if given else self.answers.grid_forget()
        self.show_status()

    def show_status(self):
        minutes = int((time.time() - self.chat.since) // 60)
        self.status.configure(text=self.chat.status + "…" + (f"  ({minutes} min)" if minutes else "") if self.chat.busy else
                              "Click an answer, or type your own." if self.chat.state.get("answers") else
                              "Not finished yet. Answer, or press Send with an empty box to go on." if self.chat.unfinished() else
                              f"Enter sends to {core.AIS[core.get_ai()]}.")

    def enter(self, event):
        if event.state & 1:       # Shift+Enter makes a new line
            return None
        if not self.chat.busy:
            self.press()
        return "break"

    def press(self):
        if self.chat.busy:
            self.chat.stop()
            return self.show_status()
        text = self.entry.get("1.0", "end").strip() or (agent.GO_ON if self.chat.unfinished() else "")
        if text and self.app.ask(self.key, text):
            self.entry.delete("1.0", "end")

    def undo_last(self):
        if messagebox.askyesno("Undo last change", "Put this mod's files back as they were before the last change?", parent=self):
            self.app.safely(self.chat.undo)
            self.app.results.pop(self.key, None)
            self.app.refresh()
            self.draw()

    def close(self):              # a running job goes on; reopening shows it again
        self.app.windows.pop(self.key, None)
        self.destroy()


if __name__ == "__main__":
    # without its own id Windows shows the Python icon in the taskbar
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    test = sys.argv[2] if sys.argv[1:2] == ["--self-test"] else None
    if not test:
        running = ctypes.windll.kernel32.CreateMutexW(None, False, "UnimodLauncherRunning")     # the installer waits for it
        if ctypes.windll.kernel32.GetLastError() == 183 and tray.show_running():       # already open: show that one instead
            sys.exit()
    app = App()
    if getattr(sys, "frozen", False):    # programs started from here must not load our Python's files
        ctypes.windll.kernel32.SetDllDirectoryW(None)
        for name in ("TCL_LIBRARY", "TK_LIBRARY"):
            os.environ.pop(name, None)
    if test:                             # used by build.py: open the main parts once, then say so
        app.attributes("-alpha", 0)

        def finish():
            app.show_tutorial()
            app.update()
            with open(test, "w", encoding="utf-8") as f:
                f.write("ok" if len(app.help.topics) > 5 else "the guide is missing")
            app.destroy()
        app.after(1500, finish)
    else:
        app.tray = tray.Tray(paths.PROGRAM / "icon.ico", "Unimod Launcher")
    app.mainloop()
