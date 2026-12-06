"""Elgatino - server.py

Programa principal del PC: usa un movil (aunque sea viejo) como panel del PC con Windows, por Wi-Fi.
- Servidor web en la red local que entrega el panel (index.html) y responde a sus peticiones (/api/...).
- Seguridad: codigo de acceso en la direccion, aprobacion de cada aparato nuevo y bloqueo tras fallos.
- Acciones: volumen, musica, atajos de teclado, programas, procesos, raton y teclado (con winsys.py).
- Datos de Internet (los pide el PC, no el movil): tiempo y mercados.
- Guarda la configuracion en config.json, las notas en notas.json y los aparatos en dispositivos.json.

- Funciona sin ventana, con un icono junto al reloj (tray.py); lo que pasa se apunta en elgatino.log.

Solo usa la biblioteca estandar de Python. Ejecuta:  python server.py  (o iniciar-panel.bat).
Con --consola se queda en la ventana de la consola, como en las primeras versiones.
"""
import base64
import hmac
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import winsound
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import qr
import tray
import winsys as W

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")
NOTES_PATH = os.path.join(HERE, "notas.json")
INDEX_PATH = os.path.join(HERE, "index.html")
MEDIA_PS1 = os.path.join(HERE, "media.ps1")
DEVICES_PATH = os.path.join(HERE, "dispositivos.json")
LOG_PATH = os.path.join(HERE, "elgatino.log")
# Se activa cuando Windows se apaga o cierra la sesion: a partir de ahi no se abre ningun programa.
SHUTTING_DOWN = threading.Event()
ICON_PATH = os.path.join(HERE, "elgatino.ico")

# Cuatro filas de cuatro, una por tipo y cada una de un color, para encontrarlos sin leer.
DEFAULT_SHORTCUTS = [
    # Ventanas y sistema (azul)
    {"label": "Escritorio", "keys": ["win", "d"], "icon": "desktop", "color": "azul"},
    {"label": "Cambiar ventana", "keys": ["alt", "tab"], "icon": "switch", "color": "azul"},
    {"label": "Admin. tareas", "keys": ["ctrl", "shift", "esc"], "icon": "tasks", "color": "azul"},
    {"label": "Bloquear PC", "run": "rundll32.exe user32.dll,LockWorkStation", "icon": "lock", "color": "azul",
     "hint": "Bloquea Windows (como Win + L)"},
    # Edicion (verde)
    {"label": "Copiar", "keys": ["ctrl", "c"], "icon": "copy", "color": "verde"},
    {"label": "Pegar", "keys": ["ctrl", "v"], "icon": "paste", "color": "verde"},
    {"label": "Deshacer", "keys": ["ctrl", "z"], "icon": "undo", "color": "verde"},
    {"label": "Captura", "keys": ["win", "shift", "s"], "icon": "screenshot", "color": "verde"},
    # Navegador (naranja)
    {"label": "Nueva pestaña", "keys": ["ctrl", "t"], "icon": "tab-new", "color": "naranja"},
    {"label": "Cerrar pestaña", "keys": ["ctrl", "w"], "icon": "tab-close", "color": "naranja"},
    {"label": "YouTube", "url": "https://www.youtube.com", "icon": "youtube", "color": "naranja"},
    {"label": "Saludo", "text": "¡Hola! Ahora mismo no estoy, vuelvo enseguida.", "icon": "chat", "color": "naranja"},
    # Programas (morado)
    {"label": "Explorador", "run": "explorer.exe", "icon": "folder", "color": "morado"},
    {"label": "Calculadora", "run": "calc.exe", "icon": "calc", "color": "morado"},
    {"label": "Bloc de notas", "macro": [
        {"keys": ["win"]}, {"wait": 600}, {"text": "bloc de notas"}, {"wait": 400},
        {"keys": ["enter"]}], "icon": "notepad", "color": "morado",
        "hint": "Lo busca en Inicio y lo abre"},
    {"label": "Ajustes sonido", "url": "ms-settings:sound", "icon": "sound", "color": "morado"},
]
# Pestanas del panel, en orden: (id, nombre). En config.json, "pages" dice cuales se ven.
PAGES = [("sistema", "Sistema"), ("sonido", "Sonido"), ("atajos", "Atajos"), ("procesos", "Procesos"),
         ("raton", "Rat\u00f3n y teclado"), ("tiempo", "Tiempo y mercados"), ("foco", "Foco"),
         ("notas", "Notas")]
PAGE_IDS = [p[0] for p in PAGES]
CFG_LOCK = threading.Lock()

OLD_DEFAULT_LABELS = ["Escritorio", "Admin. tareas", "Captura", "Explorador",
                      "Calculadora", "Bloquear PC"]

DEFAULT_CONFIG = {
    "port": 8770,
    "token": "",
    # False hasta que se completa el tutorial del primer uso en el movil.
    "setup_done": False,
    "pages": PAGE_IDS,
    "weather": {"city": "", "lat": None, "lon": None},
    "markets": {"base": "EUR", "currencies": [], "crypto": [], "stocks": []},
    "librehardwaremonitor": "http://127.0.0.1:8085/data.json",
    "trackpad": True,
    # Cada aparato nuevo (aunque tenga el codigo) se aprueba una vez en el PC.
    "approve_devices": True,
    "shortcuts": DEFAULT_SHORTCUTS,
}


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    changed = False
    # Si los atajos siguen siendo los 6 de la primera version, se cambian por los nuevos.
    if [s.get("label") for s in cfg["shortcuts"]] == OLD_DEFAULT_LABELS:
        cfg["shortcuts"] = DEFAULT_SHORTCUTS
        changed = True
    if not cfg.get("token"):
        cfg["token"] = secrets.token_urlsafe(9)
        changed = True
    for k in DEFAULT_CONFIG:
        if k not in cfg:
            cfg[k] = DEFAULT_CONFIG[k]
            changed = True
    if changed or not os.path.exists(CONFIG_PATH):
        save_json(CONFIG_PATH, cfg)
    return cfg


def shortcut_info(s):
    """Lo que el movil necesita para dibujar un atajo: nombre, icono, color y que hace."""
    if "keys" in s:
        hint = " + ".join(k.capitalize() if len(k) > 1 else k.upper() for k in s["keys"])
        kind = "key"
    elif "run" in s:
        hint, kind = "Abre " + s["run"], "app"
    elif "url" in s:
        hint, kind = "Abre " + s["url"].replace("https://", "").replace("www.", ""), "web"
    elif "text" in s:
        t = s["text"]
        hint, kind = "Escribe «" + (t if len(t) <= 40 else t[:40] + "…") + "»", "text"
    elif "macro" in s:
        hint, kind = "Macro de %d pasos" % len(s["macro"]), "macro"
    else:
        hint, kind = "", "key"
    return {"label": s.get("label", "?"), "icon": s.get("icon") or kind,
            "color": s.get("color", ""), "hint": s.get("hint") or hint}


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def http_json(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": "elgatino/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


# ============================================================ muestreadores
class Sampler(threading.Thread):
    """CPU, red, GPU, volumen y temperaturas, cada 1,5 s."""

    def __init__(self, cfg):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.lock = threading.Lock()
        self.data = {"cpu": 0.0, "down": 0.0, "up": 0.0, "gpu": None, "volume": None, "temps": {}}
        self.gpu_name = ""

    def run(self):
        W.ole32.CoInitializeEx(None, 2)
        gpu = W.GpuCounters()
        self.gpu_name = W.gpu_name()
        prev_cpu, prev_net, prev_t = W.cpu_times(), W.net_bytes(), time.time()
        lhm_next = 0
        while True:
            time.sleep(1.5)
            try:
                idle, total = W.cpu_times()
                di, dt_cpu = idle - prev_cpu[0], total - prev_cpu[1]
                prev_cpu = (idle, total)
                cpu = max(0.0, min(100.0, 100.0 * (1 - di / dt_cpu))) if dt_cpu else 0.0
                now_net, now_t = W.net_bytes(), time.time()
                down = up = 0.0
                if now_net and prev_net:
                    dt = now_t - prev_t
                    down = max(0, now_net[0] - prev_net[0]) / dt
                    up = max(0, now_net[1] - prev_net[1]) / dt
                prev_net, prev_t = now_net, now_t
                g = gpu.sample()
                if g:
                    g["name"] = self.gpu_name
                vol = W.get_volume()
                temps = self.data["temps"]
                if time.time() >= lhm_next and self.cfg.get("librehardwaremonitor"):
                    try:
                        temps = W.lhm_temps(self.cfg["librehardwaremonitor"])
                        lhm_next = time.time() + 3
                    except Exception:
                        temps, lhm_next = {}, time.time() + 30
                with self.lock:
                    self.data = {"cpu": round(cpu, 1), "down": down, "up": up, "gpu": g,
                                 "volume": vol, "temps": temps}
            except Exception:
                pass  # una lectura fallida no debe parar el panel

    def snapshot(self):
        with self.lock:
            return dict(self.data)


APP_NAMES = [("spotify", "Spotify"), ("opera", "Opera"), ("chrome", "Chrome"),
             ("msedge", "Edge"), ("firefox", "Firefox"), ("zunemusic", "Reproductor"),
             ("vlc", "VLC"), ("brave", "Brave"), ("youtube", "YouTube"),
             ("applemusic", "Apple Music"), ("deezer", "Deezer"), ("tidal", "Tidal")]


def pretty_app(app_id):
    low = (app_id or "").lower()
    for k, v in APP_NAMES:
        if k in low:
            return v
    parts = [p for p in (app_id or "").split(".") if p and not p.isdigit()]
    return parts[-1] if parts else ""


class MediaReader(threading.Thread):
    """Mantiene abierto media.ps1 y guarda lo ultimo que dice."""

    def __init__(self):
        super().__init__(daemon=True)
        self.lock = threading.Lock()
        self.state = {"ok": False}
        self.art = b""
        self.art_ver = 0
        self.proc = None

    def run(self):
        while not SHUTTING_DOWN.is_set():
            try:
                p = self.proc = subprocess.Popen(
                    ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", MEDIA_PS1],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=W.NO_WINDOW)
                for line in p.stdout:
                    try:
                        d = json.loads(line.decode("utf-8-sig", "replace"))
                    except ValueError:
                        continue
                    with self.lock:
                        if "art" in d:
                            self.art = base64.b64decode(d.pop("art") or b"")
                            self.art_ver += 1
                        d["app"] = pretty_app(d.get("app"))
                        d["t"] = time.time()
                        self.state = d
                p.wait()
            except Exception:
                pass
            with self.lock:
                self.state = {"ok": False}
            SHUTTING_DOWN.wait(5)  # espera 5 s antes de reabrirlo, salvo si Windows se esta apagando

    def snapshot(self):
        with self.lock:
            d = dict(self.state)
            if d.get("ok"):
                if d.get("playing"):  # avanzar la posicion desde la ultima lectura
                    d["pos"] = min(d.get("pos", 0) + time.time() - d["t"], d.get("dur") or 1e9)
                d["art"] = self.art_ver if self.art else 0
            d.pop("t", None)
            return d


class Processes:
    """Uso de CPU por proceso calculado entre dos lecturas."""

    def __init__(self):
        self.lock = threading.Lock()
        self.prev = None
        self.ncpu = os.cpu_count() or 1

    def top(self, limit=40):
        with self.lock:
            now = time.time()
            cur = W.process_list()
            times = {pid: t for pid, _, t, _ in cur}
            groups = {}
            for pid, name, t, mem in cur:
                if pid in (0, 4):
                    continue
                g = groups.setdefault(name, {"name": name, "cpu": 0.0, "mem": 0, "count": 0})
                g["mem"] += mem
                g["count"] += 1
                if self.prev and pid in self.prev[1]:
                    dt = now - self.prev[0]
                    g["cpu"] += max(0, t - self.prev[1][pid]) / 1e7 / dt / self.ncpu * 100
            self.prev = (now, times)
            items = sorted(groups.values(), key=lambda g: (-g["cpu"], -g["mem"]))
            for g in items:
                g["cpu"] = round(g["cpu"], 1)
                g["protected"] = g["name"].lower() in W.PROTECTED
            return {"total": len(cur), "items": items[:limit]}


# ========================================================= datos de internet
WEATHER_TXT = {0: "Despejado", 1: "Casi despejado", 2: "Parcialmente nuboso", 3: "Nublado",
               45: "Niebla", 48: "Niebla helada", 51: "Llovizna débil", 53: "Llovizna",
               55: "Llovizna intensa", 56: "Llovizna helada", 57: "Llovizna helada",
               61: "Lluvia débil", 63: "Lluvia", 65: "Lluvia fuerte", 66: "Lluvia helada",
               67: "Lluvia helada", 71: "Nieve débil", 73: "Nieve", 75: "Nieve fuerte",
               77: "Granizo fino", 80: "Chubascos", 81: "Chubascos", 82: "Chubascos fuertes",
               85: "Chubascos de nieve", 86: "Chubascos de nieve", 95: "Tormenta",
               96: "Tormenta con granizo", 99: "Tormenta con granizo"}


class WebData:
    """Tiempo (Open-Meteo), calidad del aire y mercados. Lo pide el PC, no el movil,
    porque el navegador de Android 4.4 ya no puede abrir esas webs seguras."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.data = {}
        self.updated = 0
        self.busy = False

    def get(self):
        with self.lock:
            if not self.busy and time.time() - self.updated > 300:
                self.busy = True
                threading.Thread(target=self.refresh, daemon=True).start()
            return dict(self.data)

    def invalidate(self):
        """Tras cambiar ciudad o mercados en Ajustes: se vuelve a pedir todo enseguida."""
        with self.lock:
            self.updated = 0
            self.data = {}

    def refresh(self):
        out = {}
        try:
            out["weather"] = self.weather()
        except Exception as e:
            out["weather"] = {"error": "No se pudo cargar el tiempo (%s)" % type(e).__name__}
        try:
            out["markets"] = self.markets()
        except Exception as e:
            out["markets"] = {"error": "No se pudieron cargar los mercados (%s)" % type(e).__name__}
        with self.lock:
            self.data = out
            self.updated = time.time() if "error" not in out["weather"] else time.time() - 480
            self.busy = False

    def location(self):
        w = self.cfg.get("weather") or {}
        if w.get("lat") is not None and w.get("lon") is not None:
            return w["lat"], w["lon"], w.get("city") or ""
        if not w.get("city"):
            return None
        g = http_json("https://geocoding-api.open-meteo.com/v1/search?count=1&language=es&name="
                      + urllib.parse.quote(w["city"]))
        r = (g.get("results") or [None])[0]
        if not r:
            raise ValueError("ciudad no encontrada")
        w["lat"], w["lon"] = r["latitude"], r["longitude"]
        w["city"] = r["name"]
        with CFG_LOCK:
            save_json(CONFIG_PATH, self.cfg)
        return w["lat"], w["lon"], w["city"]

    def weather(self):
        loc = self.location()
        if not loc:
            return {"error": "Elige tu ciudad en Ajustes (rueda de abajo a la derecha)"}
        lat, lon, city = loc
        f = http_json(
            "https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&timezone=auto"
            "&forecast_days=6&current=temperature_2m,apparent_temperature,relative_humidity_2m,"
            "weather_code,wind_speed_10m,is_day&hourly=temperature_2m,weather_code,"
            "precipitation_probability&daily=weather_code,temperature_2m_max,temperature_2m_min,"
            "sunrise,sunset,uv_index_max,precipitation_probability_max" % (lat, lon))
        c, h, d = f["current"], f["hourly"], f["daily"]
        start = 0
        for i, t in enumerate(h["time"]):
            if t[:13] >= c["time"][:13]:
                start = i
                break
        hours = [{"h": h["time"][i][11:16], "temp": h["temperature_2m"][i],
                  "code": h["weather_code"][i], "pop": h["precipitation_probability"][i]}
                 for i in range(start, min(start + 8, len(h["time"])))]
        days = [{"date": d["time"][i], "max": d["temperature_2m_max"][i],
                 "min": d["temperature_2m_min"][i], "code": d["weather_code"][i],
                 "pop": d["precipitation_probability_max"][i]} for i in range(len(d["time"]))]
        out = {"city": city, "temp": c["temperature_2m"], "feels": c["apparent_temperature"],
               "hum": c["relative_humidity_2m"], "wind": c["wind_speed_10m"],
               "code": c["weather_code"], "day": c["is_day"],
               "text": WEATHER_TXT.get(c["weather_code"], ""), "hours": hours, "days": days,
               "sunrise": d["sunrise"][0][11:16], "sunset": d["sunset"][0][11:16],
               "uv": d["uv_index_max"][0]}
        try:
            a = http_json("https://air-quality-api.open-meteo.com/v1/air-quality?latitude=%s"
                          "&longitude=%s&current=european_aqi,pm2_5,pm10" % (lat, lon))["current"]
            out["aqi"] = {"eu": a.get("european_aqi"), "pm25": a.get("pm2_5"), "pm10": a.get("pm10")}
        except Exception:
            out["aqi"] = None
        return out

    @staticmethod
    def quote(item):
        """Precio y cambio del dia de una accion, ETF o cripto (Yahoo Finance, sin clave)."""
        out = {"name": item.get("name") or item["symbol"], "symbol": item["symbol"]}
        try:
            req = urllib.request.Request(
                "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=1d&interval=1d"
                % urllib.parse.quote(item["symbol"]), headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as r:
                meta = json.load(r)["chart"]["result"][0]["meta"]
            price, prev = meta.get("regularMarketPrice"), meta.get("chartPreviousClose")
            out.update(price=price, currency=meta.get("currency", ""),
                       change=(price / prev - 1) * 100 if price and prev else None)
        except Exception:
            out.update(price=None, currency="", change=None)
        return out

    def markets(self):
        m = self.cfg.get("markets") or {}
        base = m.get("base", "EUR")
        out = {"base": base, "rates": {}, "crypto": [], "stocks": []}
        stocks = m.get("stocks") or []
        if stocks:
            results = [None] * len(stocks)

            def work(i):
                results[i] = self.quote(stocks[i])
            threads = [threading.Thread(target=work, args=(i,)) for i in range(len(stocks))]
            for t in threads:
                t.start()
            for t in threads:
                t.join(15)
            out["stocks"] = [r for r in results if r]
        if m.get("currencies"):
            r = http_json("https://api.frankfurter.app/latest?from=%s&to=%s"
                          % (base, ",".join(m["currencies"])))
            out["rates"] = r.get("rates", {})
        if m.get("crypto"):
            c = http_json("https://api.coingecko.com/api/v3/simple/price?ids=%s&vs_currencies=%s"
                          "&include_24hr_change=true" % (",".join(m["crypto"]), base.lower()))
            for cid in m["crypto"]:
                if cid in c:
                    out["crypto"].append({"id": cid, "price": c[cid].get(base.lower()),
                                          "change": c[cid].get(base.lower() + "_24h_change")})
        return out


# ================================================================= acciones
def run_shortcut(sc):
    if "keys" in sc:
        W.press(sc["keys"])
    elif "run" in sc:
        subprocess.Popen('start "" ' + sc["run"], shell=True, creationflags=W.NO_WINDOW)
    elif "text" in sc:
        W.type_text(sc["text"])
    elif "url" in sc:
        os.startfile(sc["url"])
    elif "macro" in sc:
        for step in sc["macro"][:50]:
            if "wait" in step:
                time.sleep(min(10000, int(step["wait"])) / 1000.0)
            else:
                run_shortcut(step)
    else:
        raise ValueError("atajo sin accion")


def do_action(cfg, d):
    a = d.get("action")
    if a == "media":
        W.press([d["key"]] if d["key"] in ("playpause", "next", "prev", "mute", "volup", "voldown")
                else [])
    elif a == "volume":
        W.set_volume(level=d.get("level"), mute=d.get("mute"))
    elif a == "shortcut":
        run_shortcut(cfg["shortcuts"][int(d["index"])])
    elif a == "kill":
        return {"closed": W.kill_by_name(str(d["name"]))}
    elif a == "type":
        W.type_text(str(d.get("text", "")))
        if d.get("enter"):
            W.press(["enter"])
    elif a == "keys":
        W.press([str(k) for k in d["keys"]][:6])
    elif a == "mouse":
        if not cfg.get("trackpad", True):
            raise ValueError("el ratón está desactivado en config.json")
        if "move" in d:
            dx, dy = d["move"]
            W.mouse_move(max(-500, min(500, dx)), max(-500, min(500, dy)))
        if "scroll" in d:
            W.mouse_scroll(max(-20, min(20, int(d["scroll"]))))
        if "click" in d:
            W.mouse_click(d["click"], bool(d.get("double")))
        if "button" in d:
            W.mouse_button(d["button"], bool(d.get("pressed")))
    elif a == "beep":
        winsound.MessageBeep(winsound.MB_ICONASTERISK)
    else:
        raise ValueError("acción desconocida")
    return {}


def load_notes():
    try:
        with open(NOTES_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"note": "", "items": []}


# ============================================================ dispositivos
def describe_agent(ua):
    """'Mozilla/5.0 (Linux; U; Android 4.4.2; es-es; Primux_Sigma Build/KOT49H) ...' -> 'Android 4.4.2 · Primux_Sigma'."""
    ua = ua or ""
    inside = ua[ua.find("(") + 1:ua.find(")")] if "(" in ua and ")" in ua else ""
    parts = [x.strip() for x in inside.split(";") if x.strip()]
    android = [x for x in parts if x.startswith("Android")]
    if android:
        model = [x for x in parts if "Build/" in x]
        name = model[0].split("Build/")[0].strip() if model else ""
        return android[0] + (" \u00b7 " + name if name else "")
    for key, label in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Windows", "Windows"),
                       ("Macintosh", "Mac"), ("Linux", "Linux")):
        if key in inside:
            return label
    return (ua[:60] + "\u2026") if len(ua) > 60 else (ua or "desconocido")


class Devices:
    """Que aparatos pueden usar el panel.

    - Un aparato nuevo con el codigo correcto no entra hasta que se aprueba en el PC
      (ventana de Windows). La decision se guarda en dispositivos.json, por IP.
    - Una IP que falla el codigo muchas veces queda bloqueada un rato.
    """
    MAX_FAILS, FAIL_WINDOW, BLOCK_TIME = 10, 600, 900
    LOCAL = ("127.0.0.1", "::1")

    def __init__(self, enabled, path=DEVICES_PATH, ask=None):
        self.enabled, self.path = enabled, path
        self.ask_fn = ask or (lambda title, text: W.ask_yes_no(title, text))
        self.lock = threading.Lock()
        self.pending, self.fails, self.blocked = set(), {}, {}
        try:
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}
        self.data.setdefault("allowed", {})
        self.data.setdefault("denied", {})

    def status(self, ip):
        """'ok', 'pending' (esperando respuesta en el PC), 'denied' o 'new'."""
        if not self.enabled or ip in self.LOCAL:
            return "ok"
        with self.lock:
            if ip in self.data["allowed"]:
                return "ok"
            if ip in self.data["denied"]:
                return "denied"
            return "pending" if ip in self.pending else "new"

    def ask(self, ip, user_agent):
        with self.lock:
            if ip in self.pending or ip in self.data["allowed"] or ip in self.data["denied"]:
                return
            self.pending.add(ip)
        threading.Thread(target=self._dialog, args=(ip, describe_agent(user_agent)), daemon=True).start()

    def _dialog(self, ip, device):
        print(time.strftime("%H:%M:%S"), "aparato nuevo", ip, "(" + device + "): esperando tu respuesta en el PC", flush=True)
        try:
            ok = self.ask_fn("Elgatino: aparato nuevo",
                             "Un aparato quiere usar Elgatino:\n\n"
                             "      " + ip + "\n      " + device + "\n\n"
                             "Tiene el c\u00f3digo de acceso correcto. Si lo permites, podr\u00e1 "
                             "controlar este PC (teclado, rat\u00f3n, programas).\n\n"
                             "\u00bfLo permites?  S\u00ed = siempre.  No = rechazarlo.")
        except Exception:
            ok = False
        entry = {"device": device, "date": time.strftime("%Y-%m-%d %H:%M")}
        with self.lock:
            self.pending.discard(ip)
            self.data["allowed" if ok else "denied"][ip] = entry
            save_json(self.path, self.data)
        print(time.strftime("%H:%M:%S"), ip, "PERMITIDO" if ok else "RECHAZADO",
              "(se guarda en dispositivos.json)", flush=True)

    def is_blocked(self, ip):
        with self.lock:
            return self.blocked.get(ip, 0) > time.time()

    def failed(self, ip):
        """Anota un codigo incorrecto; demasiados seguidos bloquean esa IP un rato."""
        if ip in self.LOCAL:
            return
        now = time.time()
        with self.lock:
            hits = [t for t in self.fails.get(ip, []) if now - t < self.FAIL_WINDOW] + [now]
            self.fails[ip] = hits
            if len(hits) >= self.MAX_FAILS:
                self.blocked[ip] = now + self.BLOCK_TIME
                self.fails.pop(ip, None)
                print(time.strftime("%H:%M:%S"), "AVISO:", ip, "ha fallado el c\u00f3digo", self.MAX_FAILS,
                      "veces; bloqueado", self.BLOCK_TIME // 60, "minutos", flush=True)



# ================================================================== ajustes
SYMBOL_OK = re.compile(r"^[A-Za-z0-9.^=\-]{1,24}$")


def public_settings(cfg, devices, ip):
    """Lo que el panel necesita para pintar los ajustes y el tutorial."""
    w = cfg.get("weather") or {}
    with devices.lock:
        allowed = dict(devices.data["allowed"])
    return {
        "setup_done": bool(cfg.get("setup_done")),
        "pages": [p for p in cfg.get("pages") or PAGE_IDS if p in PAGE_IDS] or PAGE_IDS,
        "all_pages": [{"id": i, "name": n} for i, n in PAGES],
        "weather": {"city": w.get("city") or "", "lat": w.get("lat"), "lon": w.get("lon"),
                    "label": w.get("label") or w.get("city") or ""},
        "stocks": (cfg.get("markets") or {}).get("stocks") or [],
        "trackpad": cfg.get("trackpad", True),
        "devices": [{"ip": k, "device": v.get("device", ""), "date": v.get("date", ""), "you": k == ip}
                    for k, v in sorted(allowed.items())],
        "approve_devices": bool(cfg.get("approve_devices", True)),
    }


def apply_settings(cfg, web, devices, ip, d):
    """Valida y guarda lo que llega desde Ajustes o el tutorial."""
    if "pages" in d:
        pages = [p for p in PAGE_IDS if p in (d["pages"] or [])]
        if not pages:
            raise ValueError("deja al menos una pesta\u00f1a")
        cfg["pages"] = pages
    if "weather" in d:
        w = d["weather"] or {}
        lat, lon = w.get("lat"), w.get("lon")
        if lat is None or lon is None:
            cfg["weather"] = {"city": "", "lat": None, "lon": None}
        else:
            lat, lon = float(lat), float(lon)
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("coordenadas no v\u00e1lidas")
            cfg["weather"] = {"city": str(w.get("city") or "")[:80], "label": str(w.get("label") or "")[:120],
                              "lat": lat, "lon": lon}
    if "stocks" in d:
        stocks = []
        for it in (d["stocks"] or [])[:15]:
            sym = str(it.get("symbol") or "").strip()
            if not SYMBOL_OK.match(sym):
                raise ValueError("s\u00edmbolo no v\u00e1lido: " + sym[:24])
            stocks.append({"name": str(it.get("name") or sym).strip()[:40], "symbol": sym})
        cfg.setdefault("markets", {})["stocks"] = stocks
    if "trackpad" in d:
        cfg["trackpad"] = bool(d["trackpad"])
    if "setup_done" in d:
        cfg["setup_done"] = bool(d["setup_done"])
    revoke = [str(x) for x in (d.get("revoke") or []) if str(x) != ip]
    with CFG_LOCK:
        save_json(CONFIG_PATH, cfg)
    if revoke:
        with devices.lock:
            for x in revoke:
                devices.data["allowed"].pop(x, None)
            save_json(devices.path, devices.data)
    if "weather" in d or "stocks" in d:
        web.invalidate()


def search_cities(q):
    g = http_json("https://geocoding-api.open-meteo.com/v1/search?count=8&language=es&name="
                  + urllib.parse.quote(q[:80]))
    out = []
    for r in g.get("results") or []:
        parts = [r.get("name"), r.get("admin1"), r.get("country")]
        out.append({"city": r.get("name"), "label": ", ".join(x for x in parts if x),
                    "lat": r.get("latitude"), "lon": r.get("longitude")})
    return out


def search_symbols(q):
    req = urllib.request.Request(
        "https://query1.finance.yahoo.com/v1/finance/search?quotesCount=10&newsCount=0&listsCount=0&q="
        + urllib.parse.quote(q[:60]), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        d = json.load(r)
    out = []
    for x in d.get("quotes") or []:
        sym = x.get("symbol") or ""
        if not SYMBOL_OK.match(sym):
            continue
        out.append({"symbol": sym, "name": x.get("shortname") or x.get("longname") or sym,
                    "long": x.get("longname") or "", "where": x.get("exchDisp") or "",
                    "type": x.get("typeDisp") or x.get("quoteType") or ""})
    return out


def connect_page(url):
    """Pagina que abre el instalador en el PC: direccion del panel y QR para el movil."""
    return """<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>Conectar el m\u00f3vil - Elgatino</title>
<style>body{background:#0e1116;color:#e6e8eb;font-family:Segoe UI,Arial,sans-serif;margin:0;padding:32px}
.w{max-width:900px;margin:auto;display:flex;gap:40px;align-items:flex-start;flex-wrap:wrap}
.qr{background:#fff;padding:12px;border-radius:12px}.qr svg{display:block;width:280px;height:280px}
h1{margin:0 0 6px}p,li{color:#a9b0bc;line-height:1.55}ol{padding-left:20px}b{color:#e6e8eb}
code{display:block;background:#171b22;border-radius:8px;padding:12px 14px;font-size:20px;color:#4ea1ff;
word-break:break-all;margin:10px 0 4px}.warn{color:#f2a33a}</style></head><body><div class="w">
<div class="qr">%(qr)s</div><div style="flex:1;min-width:300px">
<h1>Conecta tu m\u00f3vil</h1><p>El panel ya est\u00e1 en marcha en este PC.</p>
<ol><li>Conecta el m\u00f3vil a <b>la misma Wi-Fi</b> que este PC.</li>
<li><b>Escanea el QR</b> con la c\u00e1mara del m\u00f3vil, o escribe esta direcci\u00f3n en su navegador
(empieza por <b>http://</b>, sin la s):<code>%(url)s</code></li>
<li>En este PC saldr\u00e1 una ventana: pulsa <b>S\u00ed</b> para permitir el m\u00f3vil.</li>
<li>En el m\u00f3vil se abrir\u00e1 un tutorial para elegir pesta\u00f1as, ciudad y mercados.</li></ol>
<p>Para verlo a pantalla completa y en horizontal, instala la app <b>Elgatino</b> (archivo .apk) y pega
esa direcci\u00f3n cuando la pida.</p>
<p class="warn">No compartas esta direcci\u00f3n: con ella se puede controlar este PC.</p>
</div></div></body></html>""" % {"qr": qr.svg(url, scale=6), "url": url}



# ===================================================================== HTTP
_PAGE = ("<!DOCTYPE html><html><head><meta charset='utf-8'>%s"
         "<meta name='viewport' content='width=device-width'><title>Elgatino</title></head>"
         "<body style='background:#0e1116;color:#a9b0bc;font-family:sans-serif;text-align:center;padding-top:14%%'>"
         "<h2 style='color:#e6e8eb'>%s</h2><p>%s</p></body></html>")
WAIT_PAGE = _PAGE % ("<meta http-equiv='refresh' content='3'>", "Esperando permiso en el PC&hellip;",
                     "En el PC ha salido una ventana para permitir este aparato. Pulsa <b>S&iacute;</b> "
                     "y el panel se abrir&aacute; solo.")
DENIED_PAGE = _PAGE % ("", "Este aparato est&aacute; rechazado",
                       "Se rechaz&oacute; en el PC. Para permitirlo, borra su IP de la lista "
                       "<b>denied</b> en <code>dispositivos.json</code> y reinicia el panel.")


def make_handler(cfg, sampler, media, procs, web, devices):
    token = cfg["token"]
    panel_url = "http://%s:%s/?t=%s" % (lan_ip(), cfg["port"], token)
    notes_lock = threading.Lock()

    class H(BaseHTTPRequestHandler):
        seen = set()

        def log_message(self, fmt, *args):
            ip = self.client_address[0]
            if ip == "127.0.0.1":
                return
            line = getattr(self, "requestline", "") or ""
            if line.startswith("\x16\x03"):
                key = (ip, "https")
                msg = ("ese dispositivo intenta entrar con https://  ->  "
                       "escribe la direccion empezando por http://")
            else:
                path = (getattr(self, "path", "") or "").split("?")[0]
                key = (ip, path, args[1] if len(args) > 1 else "")
                msg = "%s %s -> %s" % (getattr(self, "command", "?"), path, key[-1])
            if key not in H.seen:
                H.seen.add(key)
                print(time.strftime("%H:%M:%S"), "conexion de", ip + ":", msg, flush=True)

        def authed(self, q):
            t = q.get("t", [""])[0]
            return hmac.compare_digest(t.encode(), token.encode())

        def gate(self, q, page=False):
            """Codigo y aparato aprobado. Devuelve True si puede seguir; si no, ya ha respondido."""
            ip = self.client_address[0]
            if devices.is_blocked(ip):
                self.send(429, {"error": "demasiados intentos; espera unos minutos"})
                return False
            if not self.authed(q):
                devices.failed(ip)
                if page:
                    self.send(403, "<h1>Falta el codigo de acceso en la direccion</h1>", "text/html; charset=utf-8")
                else:
                    self.send(403, {"error": "prohibido"})
                return False
            st = devices.status(ip)
            if st == "ok":
                return True
            if st == "new":
                devices.ask(ip, self.headers.get("User-Agent", ""))
                st = "pending"
            if page:
                # 200 para que navegadores y la app muestren la pagina sin tratarla como error.
                self.send(200, WAIT_PAGE if st == "pending" else DENIED_PAGE, "text/html; charset=utf-8")
            else:
                self.send(403, {"error": "pendiente de aprobar en el PC" if st == "pending" else "aparato rechazado"})
            return False

        def send(self, code, body, ctype="application/json; charset=utf-8", cache=False):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, ensure_ascii=False)
            if isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=86400" if cache else "no-store")
            self.end_headers()
            self.wfile.write(body)

        def body(self):
            n = int(self.headers.get("Content-Length", "0"))
            return json.loads(self.rfile.read(min(n, 65536)) or b"{}")

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == "/favicon.ico":
                return self.send(404, b"", "image/x-icon")
            if u.path == "/conectar":
                # Solo desde el propio PC: ensena la direccion con el codigo y su QR.
                if self.client_address[0] not in Devices.LOCAL:
                    return self.send(403, "<h1>Solo se puede abrir en el propio PC</h1>", "text/html; charset=utf-8")
                return self.send(200, connect_page(panel_url), "text/html; charset=utf-8")
            if not self.gate(q, page=u.path in ("/", "/index.html")):
                return
            ip = self.client_address[0]
            if u.path in ("/", "/index.html"):
                with open(INDEX_PATH, encoding="utf-8") as f:
                    page = f.read()
                # Los ajustes van dentro de la pagina para poder montar las pestanas al cargar.
                settings = json.dumps(public_settings(cfg, devices, ip), ensure_ascii=False).replace("</", "<\\/")
                page = page.replace("var SETTINGS = null;", "var SETTINGS = " + settings + ";", 1)
                return self.send(200, page, "text/html; charset=utf-8")
            if u.path == "/api/settings":
                return self.send(200, public_settings(cfg, devices, ip))
            if u.path in ("/api/cities", "/api/symbols"):
                text = (q.get("q") or [""])[0].strip()
                if len(text) < 2:
                    return self.send(200, [])
                try:
                    return self.send(200, (search_cities if u.path == "/api/cities" else search_symbols)(text))
                except Exception as e:
                    return self.send(502, {"error": "no se pudo buscar (%s)" % type(e).__name__})
            if u.path == "/manifest.json":
                return self.send(200, {
                    "name": "Elgatino", "short_name": "Elgatino",
                    "start_url": "/?t=" + token, "display": "fullscreen",
                    "orientation": "landscape", "background_color": "#0e1116",
                    "theme_color": "#0e1116"}, "application/manifest+json")
            if u.path == "/api/stats":
                s = sampler.snapshot()
                return self.send(200, {
                    "host": socket.gethostname(), "cpu": s["cpu"], "mem": W.memory(),
                    "disks": W.disks(), "net": {"down": s["down"], "up": s["up"]},
                    "gpu": s["gpu"], "temps": s["temps"], "volume": s["volume"],
                    "battery": W.battery(), "uptime": W.uptime(), "media": media.snapshot(),
                    "shortcuts": [shortcut_info(x) for x in cfg["shortcuts"]],
                    "trackpad": cfg.get("trackpad", True)})
            if u.path == "/api/art":
                with media.lock:
                    art = media.art
                if not art:
                    return self.send(404, b"", "image/png")
                kind = "image/png" if art[:4] == b"\x89PNG" else "image/jpeg"
                return self.send(200, art, kind, cache=True)
            if u.path == "/api/procs":
                return self.send(200, procs.top())
            if u.path == "/api/web":
                return self.send(200, web.get())
            if u.path == "/api/notes":
                with notes_lock:
                    return self.send(200, load_notes())
            self.send(404, {"error": "no encontrado"})

        def do_POST(self):
            u = urlparse(self.path)
            if not self.gate(parse_qs(u.query)):
                return
            try:
                data = self.body()
                if u.path == "/api/action":
                    return self.send(200, dict(ok=True, **(do_action(cfg, data) or {})))
                if u.path == "/api/settings":
                    apply_settings(cfg, web, devices, self.client_address[0], data)
                    return self.send(200, {"ok": True})
                if u.path == "/api/notes":
                    clean = {"note": str(data.get("note", ""))[:20000],
                             "items": [{"t": str(i.get("t", ""))[:200], "d": bool(i.get("d"))}
                                       for i in (data.get("items") or [])[:100]]}
                    with notes_lock:
                        save_json(NOTES_PATH, clean)
                    return self.send(200, {"ok": True})
            except Exception as e:
                return self.send(400, {"error": str(e)})
            self.send(404, {"error": "no encontrado"})

    return H


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no envia nada; solo elige la interfaz
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


HEADER = """Elgatino en marcha.
Abre esta direccion en el navegador del movil (misma red Wi-Fi):

   %s

Esta ventana solo muestra la actividad: puedes cerrarla y Elgatino sigue funcionando.
Opciones (conectar un movil, cerrar Elgatino...): icono de Elgatino junto al reloj de Windows.
"""


class Log:
    """Lo que el panel escribe va a elgatino.log (y a la consola, si la hay).
    La ventana de actividad muestra ese archivo. Si crece mucho, se vacia y se vuelve a empezar."""

    MAX = 2 * 1024 * 1024

    def __init__(self, header, console):
        self.header, self.console, self.lock = header, console, threading.Lock()
        self.f = open(LOG_PATH, "w", encoding="utf-8")
        self.write(header + "\n")

    def write(self, text):
        with self.lock:
            try:
                if self.f.tell() > self.MAX:
                    self.f.close()
                    self.f = open(LOG_PATH, "w", encoding="utf-8")
                    self.f.write(self.header + "\n(registro anterior borrado por tamano)\n\n")
                self.f.write(text)
                self.f.flush()
            except (OSError, ValueError):
                pass
        if self.console:
            try:
                self.console.write(text)
            except (OSError, ValueError):
                pass

    def flush(self):
        if self.console:
            try:
                self.console.flush()
            except (OSError, ValueError):
                pass


class ActivityWindow:
    """Ventana que muestra elgatino.log en directo. Cerrarla no para el panel."""

    def __init__(self):
        self.proc = None

    def visible(self):
        return self.proc is not None and self.proc.poll() is None

    def show(self):
        if self.visible():
            return
        ps = ("$host.UI.RawUI.WindowTitle = 'Elgatino - actividad'; "
              "Get-Content -LiteralPath '%s' -Wait -Encoding UTF8" % LOG_PATH.replace("'", "''"))
        args = ["powershell", "-NoProfile", "-Command", ps]
        try:  # conhost: ventana clasica, aunque el terminal por defecto sea otro
            self.proc = subprocess.Popen(["conhost.exe"] + args)
        except OSError:
            self.proc = subprocess.Popen(args, creationflags=subprocess.CREATE_NEW_CONSOLE)

    def hide(self):
        if self.visible():
            if SHUTTING_DOWN.is_set():  # al apagar no se puede abrir taskkill: se cierra la ventana sin mas
                self.proc.kill()
            else:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)],
                               capture_output=True, creationflags=W.NO_WINDOW)
        self.proc = None

    def toggle(self):
        self.hide() if self.visible() else self.show()


def port_in_use(port):
    s = socket.socket()
    s.settimeout(0.5)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


def start_in_background(cfg):
    """Vuelve a abrir el panel con pythonw (sin ventana) y termina. Devuelve False si no se puede."""
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pythonw):
        return False
    if port_in_use(int(cfg["port"])):
        print("Elgatino ya esta en marcha: busca su icono junto al reloj de Windows.")
        sys.exit(1)
    subprocess.Popen([pythonw, os.path.abspath(__file__), "--fondo"], cwd=HERE, close_fds=True,
                     creationflags=0x00000008 | 0x00000200)  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    print("Elgatino se ha abierto en segundo plano: busca su icono junto al reloj de Windows.")
    return True


def main():
    if sys.platform != "win32":
        sys.exit("Este servidor es solo para Windows.")
    cfg = load_config()
    background = "--fondo" in sys.argv
    # Normalmente se reabre sin ventana (pythonw). Con --consola se queda en esta ventana, como antes.
    if not background and "--consola" not in sys.argv and start_in_background(cfg):
        return
    port = int(cfg["port"])
    url = "http://%s:%s/?t=%s" % (lan_ip(), port, cfg["token"])
    sys.stdout = sys.stderr = Log(HEADER % url, None if background else sys.__stdout__)
    try:
        srv = ThreadingHTTPServer(("0.0.0.0", port), None)
    except OSError:
        text = "Elgatino ya esta en marcha, o el puerto %d lo usa otro programa." % port
        print(text)
        tray.message("Elgatino", text, error=True)
        sys.exit(1)
    sampler, media = Sampler(cfg), MediaReader()
    sampler.start()
    media.start()
    devices = Devices(cfg.get("approve_devices", True))
    srv.RequestHandlerClass = make_handler(cfg, sampler, media, Processes(), WebData(cfg), devices)

    window = ActivityWindow()

    def connect():
        os.startfile("http://127.0.0.1:%d/conectar" % port)

    def close():
        window.hide()
        icon.stop()
        srv.shutdown()

    def windows_shutting_down():
        if SHUTTING_DOWN.is_set():  # Windows avisa dos veces (pregunta y confirmacion)
            return
        SHUTTING_DOWN.set()
        print(time.strftime("%H:%M:%S"), "Windows se esta apagando o cerrando la sesion: Elgatino se cierra.", flush=True)
        if media.proc:
            media.proc.kill()
        window.hide()

    icon = tray.Tray("Elgatino: en marcha", ICON_PATH, [
        ("Elgatino en marcha", None),
        None,
        ("Conectar un m\u00f3vil (QR y direcci\u00f3n)", connect),
        (lambda: "Ocultar la ventana de actividad" if window.visible() else "Mostrar la ventana de actividad",
         window.toggle),
        ("Abrir la carpeta de Elgatino", lambda: os.startfile(HERE)),
        None,
        ("Cerrar Elgatino", close),
    ], on_default=window.toggle, on_end_session=windows_shutting_down)
    icon.start()
    icon.notify("Elgatino est\u00e1 en marcha",
                "Sigue funcionando aqu\u00ed, sin ventana. Pulsa este icono para conectar un m\u00f3vil, "
                "ver la actividad o cerrar Elgatino.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        window.hide()
        icon.stop()
        if media.proc:
            media.proc.kill()
    os._exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        if "--fondo" in sys.argv:  # sin ventana: se avisa con un mensaje para que el error no pase desapercibido
            tray.message("Elgatino", "Elgatino se ha cerrado por un error. Los detalles estan en elgatino.log, "
                         "y puedes ver el error en pantalla abriendo:  python server.py --consola", error=True)
        sys.exit(1)
