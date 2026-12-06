"""Elgatino - tray.py

Icono de Elgatino junto al reloj de Windows (bandeja del sistema), con ctypes y sin librerias.
Al pulsarlo sale un menu: conectar un movil, mostrar u ocultar la ventana de actividad y cerrar
Elgatino. Lo usa server.py, que le pasa una funcion para cada opcion del menu.
"""
import ctypes
import ctypes.wintypes as wt
import os
import threading

u32 = ctypes.windll.user32
s32 = ctypes.windll.shell32
k32 = ctypes.windll.kernel32

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

WM_DESTROY, WM_CLOSE, WM_COMMAND, WM_NULL = 0x0002, 0x0010, 0x0111, 0x0000
WM_QUERYENDSESSION, WM_ENDSESSION = 0x0011, 0x0016
WM_LBUTTONUP, WM_RBUTTONUP, WM_LBUTTONDBLCLK = 0x0202, 0x0205, 0x0203
WM_APP = 0x8000
WM_TRAY = WM_APP + 1
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x1, 0x2, 0x4, 0x10
NIIF_USER, NIIF_LARGE_ICON = 0x4, 0x20
MF_STRING, MF_GRAYED, MF_SEPARATOR = 0x0, 0x1, 0x800
TPM_RIGHTBUTTON, TPM_RETURNCMD, TPM_NONOTIFY = 0x2, 0x100, 0x80
IMAGE_ICON, LR_LOADFROMFILE = 1, 0x10
SM_CXSMICON, SM_CXICON = 49, 11


class GUID(ctypes.Structure):
    _fields_ = [("a", wt.DWORD), ("b", wt.WORD), ("c", wt.WORD), ("d", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
                ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
                ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256),
                ("uVersion", wt.UINT), ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                ("guidItem", GUID), ("hBalloonIcon", wt.HICON)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HANDLE), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR)]


# Tipos de cada funcion: sin ellos, en Windows de 64 bits los punteros se cortarian.
u32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.DefWindowProcW.restype = LRESULT
u32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
u32.RegisterClassW.restype = wt.ATOM
u32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
u32.CreateWindowExW.restype = wt.HWND
u32.RegisterWindowMessageW.argtypes = [wt.LPCWSTR]
u32.RegisterWindowMessageW.restype = wt.UINT
u32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int, ctypes.c_int, wt.UINT]
u32.LoadImageW.restype = wt.HANDLE
u32.LoadIconW.argtypes = [wt.HINSTANCE, wt.LPVOID]
u32.LoadIconW.restype = wt.HICON
u32.CreatePopupMenu.restype = wt.HMENU
u32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
u32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.LPVOID]
u32.TrackPopupMenu.restype = ctypes.c_int
u32.DestroyMenu.argtypes = [wt.HMENU]
u32.SetForegroundWindow.argtypes = [wt.HWND]
u32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.DestroyWindow.argtypes = [wt.HWND]
u32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
u32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
u32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
u32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
u32.DispatchMessageW.restype = LRESULT
u32.MessageBoxW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.UINT]
s32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
s32.Shell_NotifyIconW.restype = wt.BOOL
k32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
k32.GetModuleHandleW.restype = wt.HMODULE


def message(title, text, error=False):
    """Ventana de aviso de Windows (para cuando Elgatino funciona sin ventana)."""
    u32.MessageBoxW(None, text, title, (0x10 if error else 0x40) | 0x10000 | 0x40000)


class Tray:
    """Icono en la bandeja. items: lista de (texto, funcion) o None para una raya separadora.
    El texto puede ser una funcion que lo devuelve (por ejemplo, "Mostrar" u "Ocultar")."""

    def __init__(self, tip, icon_path, items, on_default=None, on_end_session=None):
        """on_end_session: se llama cuando Windows va a apagarse, reiniciarse o cerrar la sesion."""
        self.tip, self.icon_path, self.items, self.on_default = tip, icon_path, items, on_default
        self.on_end_session = on_end_session
        self.hwnd = None
        self._proc = WNDPROC(self._wndproc)  # se guarda para que Python no lo libere
        self._ready = threading.Event()

    # ---------------------------------------------------------------- uso desde server.py
    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()
        self._ready.wait(5)

    def notify(self, title, text):
        """Aviso que sale un momento junto al icono."""
        if not self.hwnd:
            return
        nid = self._nid(NIF_INFO)
        nid.szInfoTitle, nid.szInfo = title[:63], text[:255]
        nid.dwInfoFlags = NIIF_USER | NIIF_LARGE_ICON
        nid.hBalloonIcon = self.big_icon
        s32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def stop(self):
        if self.hwnd:
            u32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)

    # ---------------------------------------------------------------- interno
    def _icon(self, metric):
        size = u32.GetSystemMetrics(metric)
        h = None
        if self.icon_path and os.path.exists(self.icon_path):
            h = u32.LoadImageW(None, self.icon_path, IMAGE_ICON, size, size, LR_LOADFROMFILE)
        return h or u32.LoadIconW(None, ctypes.c_void_p(32512))  # icono generico de Windows

    def _nid(self, flags):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd, nid.uID, nid.uFlags = self.hwnd, 1, flags
        return nid

    def _add(self):
        nid = self._nid(NIF_MESSAGE | NIF_ICON | NIF_TIP)
        nid.uCallbackMessage, nid.hIcon, nid.szTip = WM_TRAY, self.small_icon, self.tip[:127]
        s32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))

    def _menu(self):
        menu = u32.CreatePopupMenu()
        for i, item in enumerate(self.items):
            if item is None:
                u32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            else:
                text, fn = item
                text = text() if callable(text) else text
                u32.AppendMenuW(menu, MF_STRING | (MF_GRAYED if fn is None else 0), i + 1, text)
        pt = wt.POINT()
        u32.GetCursorPos(ctypes.byref(pt))
        u32.SetForegroundWindow(self.hwnd)  # sin esto el menu no se cierra al pulsar fuera
        cmd = u32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY,
                                 pt.x, pt.y, 0, self.hwnd, None)
        u32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        u32.DestroyMenu(menu)
        if cmd:
            self._run(self.items[cmd - 1][1])

    @staticmethod
    def _run(fn):
        if fn:
            threading.Thread(target=fn, daemon=True).start()

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_TRAY:
            event = lparam & 0xFFFF
            if event in (WM_LBUTTONUP, WM_RBUTTONUP):
                self._menu()
            elif event == WM_LBUTTONDBLCLK:
                self._run(self.on_default)
            return 0
        if msg in (WM_QUERYENDSESSION, WM_ENDSESSION):
            # Windows se apaga: se avisa (sin esperar) para que no se abran mas programas, porque
            # Windows ya no los deja arrancar y mostraria un error. Se responde que si se puede cerrar.
            if self.on_end_session and (msg == WM_QUERYENDSESSION or wparam):
                try:
                    self.on_end_session()
                except Exception:
                    pass
            return 1 if msg == WM_QUERYENDSESSION else 0
        if msg == self.taskbar_created:  # el Explorador se ha reiniciado: hay que volver a poner el icono
            self._add()
            return 0
        if msg == WM_CLOSE:
            s32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid(0)))
            u32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            u32.PostQuitMessage(0)
            return 0
        return u32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _loop(self):
        hinst = k32.GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.lpfnWndProc, wc.hInstance, wc.lpszClassName = self._proc, hinst, "ElgatinoTray"
        u32.RegisterClassW(ctypes.byref(wc))
        self.taskbar_created = u32.RegisterWindowMessageW("TaskbarCreated")
        self.hwnd = u32.CreateWindowExW(0, "ElgatinoTray", "Elgatino", 0, 0, 0, 0, 0, None, None, hinst, None)
        self.small_icon, self.big_icon = self._icon(SM_CXSMICON), self._icon(SM_CXICON)
        self._add()
        self._ready.set()
        msg = wt.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u32.TranslateMessage(ctypes.byref(msg))
            u32.DispatchMessageW(ctypes.byref(msg))
