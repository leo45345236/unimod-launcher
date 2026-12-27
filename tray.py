"""The small icon next to the clock, so the launcher can stay open without a window. Uses only Windows itself."""
import ctypes, queue, threading, time
from ctypes import wintypes as w

NAME = "UnimodLauncherTray"            # the installer and a second start look for a window of this kind
ICON, OPEN, QUIT = 0x8001, 0x8002, 0x8003      # messages to that window; installer.iss sends QUIT too
user, shell, kernel = (ctypes.WinDLL(n, use_last_error=True) for n in ("user32", "shell32", "kernel32"))
PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class Data(ctypes.Structure):          # NOTIFYICONDATAW
    _fields_ = [("size", w.DWORD), ("hwnd", w.HWND), ("id", w.UINT), ("flags", w.UINT), ("message", w.UINT), ("icon", w.HICON),
                ("tip", w.WCHAR * 128), ("state", w.DWORD), ("mask", w.DWORD), ("info", w.WCHAR * 256), ("version", w.UINT),
                ("title", w.WCHAR * 64), ("info_flags", w.DWORD), ("guid", ctypes.c_byte * 16), ("balloon", w.HICON)]


class Class(ctypes.Structure):         # WNDCLASSW
    _fields_ = [("style", w.UINT), ("proc", PROC), ("a", ctypes.c_int), ("b", ctypes.c_int), ("instance", w.HINSTANCE), ("icon", w.HICON),
                ("cursor", w.HANDLE), ("brush", w.HBRUSH), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]


def declare(f, result, *args):
    f.restype, f.argtypes = result, args


declare(kernel.GetModuleHandleW, w.HMODULE, w.LPCWSTR)
declare(user.RegisterClassW, w.ATOM, ctypes.POINTER(Class))
declare(user.CreateWindowExW, w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID)
declare(user.DefWindowProcW, ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
declare(user.LoadImageW, w.HANDLE, w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT)
declare(user.GetMessageW, ctypes.c_int, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
declare(user.DispatchMessageW, ctypes.c_ssize_t, ctypes.POINTER(w.MSG))
declare(user.PostMessageW, w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
declare(user.FindWindowW, w.HWND, w.LPCWSTR, w.LPCWSTR)
declare(user.SetForegroundWindow, w.BOOL, w.HWND)
declare(user.GetWindowThreadProcessId, w.DWORD, w.HWND, ctypes.POINTER(w.DWORD))
declare(user.CreatePopupMenu, w.HMENU)
declare(user.AppendMenuW, w.BOOL, w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR)
declare(user.SetMenuDefaultItem, w.BOOL, w.HMENU, w.UINT, w.UINT)
declare(user.TrackPopupMenu, ctypes.c_int, w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, w.LPVOID)
declare(user.DestroyMenu, w.BOOL, w.HMENU)
declare(user.DestroyWindow, w.BOOL, w.HWND)
declare(shell.Shell_NotifyIconW, w.BOOL, w.DWORD, ctypes.POINTER(Data))


class Tray:
    """Puts "open" or "quit" in self.news when the user asks for it. self.ok is False if Windows gave us no icon."""
    def __init__(self, icon, tip, name=NAME):
        self.icon, self.tip, self.name = str(icon), tip, name
        self.news, self.ok, self.hwnd = queue.Queue(), False, None
        ready = threading.Event()
        self.thread = threading.Thread(target=self.loop, args=(ready,), daemon=True)
        self.thread.start()
        ready.wait(5)

    def loop(self, ready):             # a window belongs to the thread that made it, so everything happens here
        try:
            self.proc = PROC(self.handle)          # kept, or Python would throw it away while Windows still uses it
            here = kernel.GetModuleHandleW(None)
            user.RegisterClassW(ctypes.byref(Class(proc=self.proc, instance=here, name=self.name)))
            self.restarted = user.RegisterWindowMessageW("TaskbarCreated")
            self.hwnd = user.CreateWindowExW(0, self.name, self.name, 0, 0, 0, 0, 0, None, None, here, None)
            size = user.GetSystemMetrics(49)       # small icons, in this screen's size
            self.picture = user.LoadImageW(None, self.icon, 1, size, size, 0x10)
            self.ok = bool(self.hwnd) and self.add()
        finally:
            ready.set()
        msg = w.MSG()
        while self.hwnd and user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user.DispatchMessageW(ctypes.byref(msg))

    def data(self, flags):
        return Data(size=ctypes.sizeof(Data), hwnd=self.hwnd, id=1, flags=flags, message=ICON, icon=self.picture, tip=self.tip)

    def add(self):
        return bool(shell.Shell_NotifyIconW(0, ctypes.byref(self.data(7))))

    def tell(self, title, text):
        """A message from Windows in the corner of the screen. A click on it gives "told"."""
        if self.ok:
            told = self.data(0x10)
            told.title, told.info, told.info_flags = title[:63], text[:255], 4       # with our icon
            told.balloon = self.picture
            return bool(shell.Shell_NotifyIconW(1, ctypes.byref(told)))
        return False

    def handle(self, hwnd, message, wparam, lparam):
        if message == ICON and lparam == 0x202:                  # a click on the icon
            self.news.put("open")
        elif message == ICON and lparam == 0x405:                # a click on the message from tell()
            self.news.put("told")
        elif message == ICON and lparam == 0x205:
            self.menu(hwnd)
        elif message == OPEN:
            self.news.put("open")
        elif message == QUIT:
            self.news.put("quit")
        elif message == 0x10:                                    # WM_CLOSE, from remove()
            shell.Shell_NotifyIconW(2, ctypes.byref(self.data(0)))
            user.DestroyWindow(hwnd)
        elif message == 2:
            user.PostQuitMessage(0)
        elif message == getattr(self, "restarted", None):        # the taskbar crashed and came back without our icon
            self.ok = self.add()
        else:
            return user.DefWindowProcW(hwnd, message, wparam, lparam)
        return 0

    def menu(self, hwnd):
        menu, at = user.CreatePopupMenu(), w.POINT()
        user.AppendMenuW(menu, 0, 1, "Open Unimod Launcher")
        user.AppendMenuW(menu, 0, 2, "Quit")
        user.SetMenuDefaultItem(menu, 1, 0)
        user.GetCursorPos(ctypes.byref(at))
        user.SetForegroundWindow(hwnd)                           # or the menu stays when you click somewhere else
        picked = user.TrackPopupMenu(menu, 0x182, at.x, at.y, 0, hwnd, None)
        user.DestroyMenu(menu)
        if picked:
            self.news.put("open" if picked == 1 else "quit")

    def remove(self):
        if self.hwnd:
            user.PostMessageW(self.hwnd, 0x10, 0, 0)
            self.thread.join(3)
            self.hwnd, self.ok = None, False


def show_running(name=NAME, seconds=3):
    """Bring the launcher that is already running to the front. False if there is none that can."""
    end = time.time() + seconds
    while not (hwnd := user.FindWindowW(name, None)):
        if time.time() > end:
            return False
        time.sleep(.1)
    pid = w.DWORD()
    user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    user.AllowSetForegroundWindow(pid)
    return bool(user.PostMessageW(hwnd, OPEN, 0, 0))
