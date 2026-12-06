"""Elgatino - winsys.py

Acceso a Windows con ctypes (sin librerias externas): CPU, memoria, discos, red, GPU, volumen,
procesos, teclado, raton y ventanas de aviso. Lo usa server.py.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import shutil
import subprocess
import urllib.request
import winreg

k32 = ctypes.windll.kernel32
u32 = ctypes.windll.user32
k32.GetTickCount64.restype = ctypes.c_ulonglong
NO_WINDOW = 0x08000000


# =================================================================== sistema
class FILETIME(ctypes.Structure):
    _fields_ = [("lo", wt.DWORD), ("hi", wt.DWORD)]

    def val(self):
        return (self.hi << 32) | self.lo


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", wt.DWORD), ("BatteryFullLifeTime", wt.DWORD),
    ]


def cpu_times():
    idle, kern, user = FILETIME(), FILETIME(), FILETIME()
    k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
    return idle.val(), kern.val() + user.val()  # kernel incluye idle


def memory():
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    k32.GlobalMemoryStatusEx(ctypes.byref(m))
    return {"total": m.ullTotalPhys, "used": m.ullTotalPhys - m.ullAvailPhys,
            "pct": m.dwMemoryLoad}


def disks():
    out = []
    mask = k32.GetLogicalDrives()
    for i in range(26):
        if not mask & (1 << i):
            continue
        root = chr(65 + i) + ":\\"
        if k32.GetDriveTypeW(root) != 3:  # disco fijo
            continue
        try:
            u = shutil.disk_usage(root)
        except OSError:
            continue
        out.append({"name": root[:2], "total": u.total, "used": u.used,
                    "pct": round(u.used * 100.0 / u.total, 1) if u.total else 0})
    return out


def battery():
    s = SYSTEM_POWER_STATUS()
    if not k32.GetSystemPowerStatus(ctypes.byref(s)) or s.BatteryFlag & 128 or s.BatteryLifePercent == 255:
        return None
    return {"pct": s.BatteryLifePercent, "charging": s.ACLineStatus == 1}


def uptime():
    return k32.GetTickCount64() // 1000


class _MIB_IF_ROW2(ctypes.Structure):
    """Una fila de GetIfTable2 (iphlpapi): datos y contadores de una tarjeta de red. Ocupa 1352 bytes."""
    _fields_ = [("InterfaceLuid", ctypes.c_uint64), ("InterfaceIndex", wt.ULONG), ("InterfaceGuid", ctypes.c_byte * 16),
                ("Alias", wt.WCHAR * 257), ("Description", wt.WCHAR * 257), ("PhysicalAddressLength", wt.ULONG),
                ("PhysicalAddress", ctypes.c_ubyte * 32), ("PermanentPhysicalAddress", ctypes.c_ubyte * 32),
                ("Mtu", wt.ULONG), ("Type", wt.ULONG), ("TunnelType", ctypes.c_int), ("MediaType", ctypes.c_int),
                ("PhysicalMediumType", ctypes.c_int), ("AccessType", ctypes.c_int), ("DirectionType", ctypes.c_int),
                ("Flags", ctypes.c_ubyte), ("OperStatus", ctypes.c_int), ("AdminStatus", ctypes.c_int),
                ("MediaConnectState", ctypes.c_int), ("NetworkGuid", ctypes.c_byte * 16), ("ConnectionType", ctypes.c_int),
                ("TransmitLinkSpeed", ctypes.c_uint64), ("ReceiveLinkSpeed", ctypes.c_uint64),
                ("InOctets", ctypes.c_uint64), ("InUcastPkts", ctypes.c_uint64), ("InNUcastPkts", ctypes.c_uint64),
                ("InDiscards", ctypes.c_uint64), ("InErrors", ctypes.c_uint64), ("InUnknownProtos", ctypes.c_uint64),
                ("InUcastOctets", ctypes.c_uint64), ("InMulticastOctets", ctypes.c_uint64),
                ("InBroadcastOctets", ctypes.c_uint64), ("OutOctets", ctypes.c_uint64), ("OutUcastPkts", ctypes.c_uint64),
                ("OutNUcastPkts", ctypes.c_uint64), ("OutDiscards", ctypes.c_uint64), ("OutErrors", ctypes.c_uint64),
                ("OutUcastOctets", ctypes.c_uint64), ("OutMulticastOctets", ctypes.c_uint64),
                ("OutBroadcastOctets", ctypes.c_uint64), ("OutQLen", ctypes.c_uint64)]


_iphlp = ctypes.windll.iphlpapi
_iphlp.GetIfTable2.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
_iphlp.GetIfTable2.restype = wt.ULONG
_iphlp.FreeMibTable.argtypes = [ctypes.c_void_p]


def net_bytes():
    """Bytes totales recibidos/enviados por las tarjetas de red fisicas (GetIfTable2, sin admin).
    Antes se usaba "netstat -e", pero abrir un programa cada segundo daba error al apagar el PC
    (Windows ya no deja arrancar programas) y en algunos equipos netstat da cifras 10 veces mas altas."""
    table = ctypes.c_void_p()
    if _iphlp.GetIfTable2(ctypes.byref(table)) != 0 or not table.value:
        return None
    try:
        count = ctypes.c_ulong.from_address(table.value).value
        rows = (_MIB_IF_ROW2 * count).from_address(table.value + 8)  # la tabla empieza tras NumEntries (alineado a 8)
        received = sent = 0
        for row in rows:
            # Flags: bit 0 = tarjeta fisica, bit 1 = capa de filtro (repetiria los mismos bytes). Tipo 24 = loopback.
            if row.Flags & 1 and not row.Flags & 2 and row.Type != 24:
                received += row.InOctets
                sent += row.OutOctets
        return received, sent
    finally:
        _iphlp.FreeMibTable(table)


# ======================================================= GPU (contadores PDH)
pdh = ctypes.windll.pdh
pdh.PdhOpenQueryW.argtypes = [wt.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
pdh.PdhAddEnglishCounterW.argtypes = [ctypes.c_void_p, wt.LPCWSTR, ctypes.c_void_p,
                                      ctypes.POINTER(ctypes.c_void_p)]
pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
pdh.PdhGetFormattedCounterArrayW.argtypes = [ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD),
                                             ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
for _f in (pdh.PdhOpenQueryW, pdh.PdhAddEnglishCounterW, pdh.PdhCollectQueryData,
           pdh.PdhGetFormattedCounterArrayW):
    _f.restype = ctypes.c_long


class PDH_VALUE(ctypes.Structure):
    _fields_ = [("CStatus", wt.DWORD), ("value", ctypes.c_double)]


class PDH_ITEM(ctypes.Structure):
    _fields_ = [("szName", wt.LPWSTR), ("FmtValue", PDH_VALUE)]


class GpuCounters:
    """Carga de la GPU como la calcula el Administrador de tareas (cualquier marca)."""

    def __init__(self):
        self.ok = False
        self.q = ctypes.c_void_p()
        self.eng = ctypes.c_void_p()
        self.mem = ctypes.c_void_p()
        if pdh.PdhOpenQueryW(None, None, ctypes.byref(self.q)) != 0:
            return
        a = pdh.PdhAddEnglishCounterW(self.q, r"\GPU Engine(*)\Utilization Percentage", None,
                                      ctypes.byref(self.eng))
        b = pdh.PdhAddEnglishCounterW(self.q, r"\GPU Adapter Memory(*)\Dedicated Usage", None,
                                      ctypes.byref(self.mem))
        self.ok = a == 0 and b == 0
        if self.ok:
            pdh.PdhCollectQueryData(self.q)
        self.vram_total = _vram_total()

    @staticmethod
    def _array(counter):
        size, count = wt.DWORD(0), wt.DWORD(0)
        fmt = 0x200 | 0x8000  # double, sin tope en 100
        pdh.PdhGetFormattedCounterArrayW(counter, fmt, ctypes.byref(size), ctypes.byref(count), None)
        if not size.value:
            return []
        buf = (ctypes.c_byte * size.value)()
        if pdh.PdhGetFormattedCounterArrayW(counter, fmt, ctypes.byref(size), ctypes.byref(count), buf) != 0:
            return []
        items = ctypes.cast(buf, ctypes.POINTER(PDH_ITEM * count.value)).contents
        return [(it.szName, it.FmtValue.value) for it in items if it.FmtValue.CStatus in (0, 1)]

    def sample(self):
        if not self.ok or pdh.PdhCollectQueryData(self.q) != 0:
            return None
        per = {}
        for name, v in self._array(self.eng):
            m = re.search(r"(luid_\w+?_\w+?)_.*engtype_(\w+)", name)
            if m:
                key = (m.group(1), m.group(2))
                per[key] = per.get(key, 0.0) + v
        load = min(100.0, max(per.values())) if per else 0.0
        used = max([v for _, v in self._array(self.mem)] or [0])
        return {"load": round(load, 1), "vram_used": int(used), "vram_total": self.vram_total}


def _vram_total():
    best = 0
    base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base)
    except OSError:
        return 0
    for i in range(32):
        try:
            sub = winreg.OpenKey(root, "%04d" % i)
            val, _ = winreg.QueryValueEx(sub, "HardwareInformation.qwMemorySize")
            if isinstance(val, bytes):
                val = int.from_bytes(val, "little")
            best = max(best, int(val))
        except OSError:
            continue
    return best


def gpu_name():
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-CimInstance Win32_VideoController).Name"],
                             capture_output=True, timeout=15, creationflags=NO_WINDOW).stdout
        names = [n.strip() for n in out.decode("utf-8", "replace").splitlines() if n.strip()]
        real = [n for n in names if "virtual" not in n.lower() and "basic" not in n.lower()]
        return (real or names or [""])[0]
    except Exception:
        return ""


# ====================== temperaturas (opcional: LibreHardwareMonitor abierto)
def lhm_temps(url):
    """Lee CPU/GPU de LibreHardwareMonitor si su servidor web esta activo."""
    with urllib.request.urlopen(url, timeout=0.7) as r:
        tree = json.load(r)
    found = {}

    def walk(node, hw):
        sid = node.get("SensorId") or ""
        hw = hw or ("cpu" if re.search(r"/(amd|intel)cpu/", sid) else
                    "gpu" if re.search(r"/gpu-", sid) else None)
        if "/temperature/" in sid and hw and hw not in found:
            m = re.match(r"\s*([\d.,]+)", node.get("Value") or "")
            if m:
                found[hw] = float(m.group(1).replace(",", "."))
        for ch in node.get("Children") or []:
            walk(ch, hw if "/" in sid else None)

    walk(tree, None)
    return found


# ============================================== volumen (Core Audio por COM)
ole32 = ctypes.windll.ole32


class GUID(ctypes.Structure):
    _fields_ = [("a", wt.DWORD), ("b", wt.WORD), ("c", wt.WORD), ("d", ctypes.c_ubyte * 8)]


def _guid(s):
    g = GUID()
    ole32.CLSIDFromString(s, ctypes.byref(g))
    return g


CLSID_ENUM = _guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
IID_ENUM = _guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
IID_VOL = _guid("{5CDF2C82-841E-4546-9722-0CF74078229A}")


def _method(ptr, index, *argtypes):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)(vtbl[index])


def _release(ptr):
    if ptr:
        vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])(ptr)


def _with_volume(fn):
    """Abre el volumen del altavoz por defecto, ejecuta fn y lo libera."""
    ole32.CoInitializeEx(None, 2)  # apartamento; si ya estaba iniciado no pasa nada
    enum, dev, vol = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    try:
        ole32.CoCreateInstance(ctypes.byref(CLSID_ENUM), None, 23, ctypes.byref(IID_ENUM),
                               ctypes.byref(enum))
        _method(enum, 4, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(
            enum, 0, 1, ctypes.byref(dev))
        _method(dev, 3, ctypes.POINTER(GUID), wt.DWORD, ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_void_p))(dev, ctypes.byref(IID_VOL), 23, None,
                                                 ctypes.byref(vol))
        return fn(vol)
    finally:
        _release(vol)
        _release(dev)
        _release(enum)
        ole32.CoUninitialize()


def get_volume():
    def f(vol):
        level, mute = ctypes.c_float(), wt.BOOL()
        _method(vol, 9, ctypes.POINTER(ctypes.c_float))(vol, ctypes.byref(level))
        _method(vol, 15, ctypes.POINTER(wt.BOOL))(vol, ctypes.byref(mute))
        return {"level": round(level.value * 100), "muted": bool(mute.value)}
    try:
        return _with_volume(f)
    except OSError:
        return None


def set_volume(level=None, mute=None):
    def f(vol):
        if level is not None:
            _method(vol, 7, ctypes.c_float, ctypes.c_void_p)(
                vol, max(0.0, min(1.0, level / 100.0)), None)
        if mute is not None:
            _method(vol, 14, wt.BOOL, ctypes.c_void_p)(vol, bool(mute), None)
    _with_volume(f)


# ================================================================= procesos
class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD),
                ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD)] + [
        (n, ctypes.c_size_t) for n in (
            "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
            "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
            "PagefileUsage", "PeakPagefileUsage")]


k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.OpenProcess.restype = wt.HANDLE
k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
k32.GetProcessTimes.argtypes = [wt.HANDLE] + [ctypes.POINTER(FILETIME)] * 4
k32.K32GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wt.DWORD]
k32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
k32.CloseHandle.argtypes = [wt.HANDLE]

# Procesos que no se dejan cerrar desde el movil (cerrarlos cuelga o reinicia Windows).
PROTECTED = {"system", "idle", "registry", "smss.exe", "csrss.exe", "wininit.exe",
             "winlogon.exe", "services.exe", "lsass.exe", "svchost.exe", "dwm.exe",
             "fontdrvhost.exe", "memory compression", "secure system", "python.exe",
             "pythonw.exe", "conhost.exe", "explorer.exe", "msmpeng.exe"}


def process_list():
    """[(pid, nombre, tiempo_cpu_100ns, memoria_bytes)] de los procesos accesibles."""
    out = []
    snap = k32.CreateToolhelp32Snapshot(2, 0)
    if not snap or snap == wt.HANDLE(-1).value:
        return out
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            pid, name = e.th32ProcessID, e.szExeFile
            h = k32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
            if h:
                c, x, kt, ut = FILETIME(), FILETIME(), FILETIME(), FILETIME()
                pmc = PROCESS_MEMORY_COUNTERS()
                pmc.cb = ctypes.sizeof(pmc)
                t = kt.val() + ut.val() if k32.GetProcessTimes(h, c, x, kt, ut) else 0
                mem = pmc.WorkingSetSize if k32.K32GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb) else 0
                k32.CloseHandle(h)
                out.append((pid, name, t, mem))
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return out


def kill_by_name(name):
    """Cierra todos los procesos con ese nombre. Devuelve cuantos se cerraron."""
    if name.lower() in PROTECTED:
        raise ValueError("ese proceso es del sistema y no se cierra desde el panel")
    n = 0
    for pid, pname, _, _ in process_list():
        if pname.lower() == name.lower() and pid != os.getpid():
            h = k32.OpenProcess(0x0001, False, pid)  # PROCESS_TERMINATE
            if h:
                if k32.TerminateProcess(h, 1):
                    n += 1
                k32.CloseHandle(h)
    if not n:
        raise ValueError("no se pudo cerrar (puede necesitar permisos de administrador)")
    return n


# ======================================================== teclado y raton
ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


u32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]

VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "esc": 0x1B,
      "tab": 0x09, "enter": 0x0D, "space": 0x20, "backspace": 0x08,
      "delete": 0x2E, "printscreen": 0x2C, "left": 0x25, "up": 0x26,
      "right": 0x27, "down": 0x28, "home": 0x24, "end": 0x23,
      "pageup": 0x21, "pagedown": 0x22, "playpause": 0xB3, "next": 0xB0,
      "prev": 0xB1, "mute": 0xAD, "voldown": 0xAE, "volup": 0xAF}
VK.update({"f%d" % n: 0x6F + n for n in range(1, 13)})
EXTENDED = {0x5B, 0x2E, 0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x21, 0x22,
            0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB3}


def _send(inputs):
    arr = (INPUT * len(inputs))(*inputs)
    u32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _key(vk=0, scan=0, flags=0):
    i = INPUT(type=1)
    i.u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return i


def vk_of(name):
    name = name.lower()
    if name in VK:
        return VK[name]
    if len(name) == 1 and name.isalnum():
        return ord(name.upper())
    raise ValueError("tecla desconocida: " + name)


def press(names):
    codes = [vk_of(n) for n in names]
    seq = [_key(c, 0, 1 if c in EXTENDED else 0) for c in codes]
    seq += [_key(c, 0, (1 if c in EXTENDED else 0) | 2) for c in reversed(codes)]
    _send(seq)


def type_text(text):
    seq = []
    for ch in text[:2000]:
        if ch == "\n":
            seq += [_key(0x0D), _key(0x0D, 0, 2)]
            continue
        data = ch.encode("utf-16-le")
        for i in range(0, len(data), 2):
            unit = int.from_bytes(data[i:i + 2], "little")
            seq += [_key(0, unit, 4), _key(0, unit, 4 | 2)]  # KEYEVENTF_UNICODE
    if seq:
        _send(seq)


def _mouse(flags, dx=0, dy=0, data=0):
    i = INPUT(type=0)
    i.u.mi = MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, 0)
    return i


def mouse_move(dx, dy):
    _send([_mouse(0x0001, int(dx), int(dy))])


def mouse_click(button="left", double=False):
    down, up = {"left": (0x2, 0x4), "right": (0x8, 0x10), "middle": (0x20, 0x40)}[button]
    seq = [_mouse(down), _mouse(up)]
    _send(seq * (2 if double else 1))


def mouse_button(button, pressed):
    down, up = {"left": (0x2, 0x4), "right": (0x8, 0x10)}[button]
    _send([_mouse(down if pressed else up)])


def mouse_scroll(amount):
    _send([_mouse(0x0800, 0, 0, int(amount) * 120)])


# ================================================================ ventanas
def ask_yes_no(title, text):
    """Pregunta en una ventana de Windows por encima de todo. True si se pulsa Si."""
    MB_YESNO, MB_ICONQUESTION, MB_DEFBUTTON2 = 0x4, 0x20, 0x100
    MB_SYSTEMMODAL, MB_SETFOREGROUND, MB_TOPMOST = 0x1000, 0x10000, 0x40000
    flags = MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2 | MB_SYSTEMMODAL | MB_SETFOREGROUND | MB_TOPMOST
    return u32.MessageBoxW(None, text, title, flags) == 6  # IDYES
