"""Elgatino - instalar.py

Deja Elgatino listo en este PC: configuracion, cortafuegos, arranque con Windows y QR para el movil.

Lo abre instalar.bat. Se puede repetir sin problema: solo hace lo que falte.
Con --conectar (lo usa conectar-movil.bat) solo arranca el panel si hace falta y abre la pagina del QR.
"""
import base64
import os
import socket
import subprocess
import sys
import time
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)


def powershell(command, elevated=False):
    """Ejecuta PowerShell. Con elevated=True, Windows pide permiso de administrador (UAC)."""
    encoded = base64.b64encode(command.encode("utf-16-le")).decode()
    if elevated:
        command = ("Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden "
                   "-ArgumentList '-NoProfile','-EncodedCommand','%s'" % encoded)
        encoded = base64.b64encode(command.encode("utf-16-le")).decode()
    return subprocess.run(["powershell", "-NoProfile", "-EncodedCommand", encoded],
                          capture_output=True, text=True, encoding="oem", errors="replace")


def firewall_rule_exists(name):
    return powershell("if (Get-NetFirewallRule -DisplayName '%s' -ErrorAction SilentlyContinue) {exit 0} else {exit 1}"
                      % name.replace("'", "''")).returncode == 0


def unblock_files():
    """Quita la marca de "descargado de Internet" a los archivos de esta carpeta.

    Al descomprimir el ZIP de GitHub, Windows marca cada archivo como venido de Internet
    (un flujo oculto llamado Zone.Identifier). Con esa marca, al arrancar el PC sale
    "Advertencia de seguridad - Abrir archivo" para iniciar-panel.bat. Quitarla es lo mismo
    que desmarcar "Preguntar siempre" en ese aviso, pero para todos los archivos de Elgatino.
    Devuelve cuantos archivos tenian la marca.
    """
    count = 0
    for root, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if d != ".git"]
        for f in files:
            try:
                os.remove(os.path.join(root, f) + ":Zone.Identifier")
                count += 1
            except OSError:
                pass  # no tenia la marca (o el disco no es NTFS)
    return count


def ask(question, default=True):
    hint = "[S/n]" if default else "[s/N]"
    while True:
        a = input("  %s %s: " % (question, hint)).strip().lower()
        if not a:
            return default
        if a in ("s", "si", "y", "yes"):
            return True
        if a in ("n", "no"):
            return False


def title(text):
    print("\n== " + text + " " + "=" * max(3, 60 - len(text)))


def port_open(port):
    s = socket.socket()
    s.settimeout(0.5)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


def start_panel(port):
    """Arranca el panel (sin ventana, con icono junto al reloj) si no esta en marcha. Devuelve True si responde."""
    if port_open(port):
        return True
    bat = os.path.join(HERE, "iniciar-panel.bat")
    # El titulo va siempre entre comillas: si no, "start" lo toma por el programa a abrir.
    subprocess.Popen('cmd /c start "Elgatino" /min "%s"' % bat, cwd=HERE)
    for _ in range(30):
        if port_open(port):
            return True
        time.sleep(0.5)
    return False


def connect():
    """conectar-movil.bat: arranca el panel si hace falta y abre la pagina con el QR y la direccion."""
    import server
    cfg = server.load_config()
    port = int(cfg["port"])
    print("\n  ELGATINO - conectar un movil\n")
    if not start_panel(port):
        print("  El panel no ha arrancado. Abre iniciar-panel.bat para ver el error.")
        return
    print("  Direccion para el movil (misma Wi-Fi):\n")
    print("     http://%s:%d/?t=%s\n" % (server.lan_ip(), port, cfg["token"]))
    print("  Se abre en el navegador una pagina con el codigo QR.")
    print("  La primera vez, en este PC saldra una ventana para permitir el movil: pulsa Si.")
    webbrowser.open("http://127.0.0.1:%d/conectar" % port)


def main():
    if sys.platform != "win32":
        sys.exit("Elgatino solo funciona en Windows.")
    print("\n  ELGATINO - instalacion\n")
    print("  Convierte un movil (aunque sea antiguo) en un panel para este PC, por Wi-Fi.")

    import server  # crea config.json con un codigo de acceso nuevo si no existe
    cfg = server.load_config()
    port = int(cfg["port"])
    rule = "Elgatino (puerto %d)" % port

    title("1. Configuracion")
    print("  config.json listo. Puerto %d, codigo de acceso generado." % port)
    print("  Pestanas, ciudad y mercados se eligen luego desde el movil (tutorial).")
    if unblock_files():
        print("  Quitada la marca de 'descargado de Internet' a los archivos de Elgatino,")
        print("  para que Windows no pregunte cada vez que se abren al encender el PC.")

    title("2. Cortafuegos de Windows")
    # Dos reglas, las dos solo para la red local y solo en redes privadas:
    # - el puerto del panel (para cualquier programa, por ejemplo con python server.py --consola);
    # - pythonw.exe en ese puerto: Elgatino funciona sin ventana con pythonw y, sin una regla para el
    #   programa, Windows pregunta la primera vez (y si se pulsa Cancelar, lo bloquea).
    rules = {rule: "-LocalPort %d" % port}
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if os.path.exists(pythonw):
        rules[rule + " - pythonw"] = "-LocalPort %d -Program '%s'" % (port, pythonw.replace("'", "''"))
    missing = [name for name in rules if not firewall_rule_exists(name)]
    if not missing:
        print("  Las reglas del cortafuegos ya existen.")
    else:
        print("  Para que el movil pueda conectar hace falta abrir el puerto %d," % port)
        print("  solo para tu red local y solo en redes marcadas como privadas.")
        if ask("Crear las reglas? (Windows pedira permiso de administrador una vez)"):
            powershell("; ".join(
                "New-NetFirewallRule -DisplayName '%s' -Direction Inbound -Action Allow -Protocol TCP %s "
                "-Profile Private -RemoteAddress LocalSubnet | Out-Null" % (name.replace("'", "''"), rules[name])
                for name in missing), elevated=True)
            ok = all(firewall_rule_exists(name) for name in missing)
            print("  Reglas creadas." if ok else "  No se han creado (quizas se cancelo el permiso). Puedes repetir instalar.bat.")
        else:
            print("  Sin las reglas, es probable que el movil no pueda conectar.")

    r = powershell("Get-NetConnectionProfile | Where-Object { $_.IPv4Connectivity -ne 'Disconnected' } | "
                   "ForEach-Object { $_.Name + '|' + $_.NetworkCategory }")
    for line in r.stdout.splitlines():
        if line.strip().endswith("|Public"):
            name = line.rsplit("|", 1)[0]
            print("\n  AVISO: tu red '%s' esta marcada como PUBLICA y el panel no funcionara en ella." % name)
            print("  Si es la red de tu casa, cambiala a privada: Configuracion > Red e Internet >")
            print("  (Wi-Fi o Ethernet) > tu red > Tipo de perfil de red: Privada.")

    title("3. Arranque con Windows")
    startup = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
    link = os.path.join(startup, "Elgatino.lnk")
    bat = os.path.join(HERE, "iniciar-panel.bat")
    if os.path.exists(link):
        print("  Ya arranca solo al iniciar sesion.")
    elif ask("Que el panel se abra solo (sin ventana) al encender el PC?"):
        powershell("$s = (New-Object -ComObject WScript.Shell).CreateShortcut('%s'); $s.TargetPath = '%s'; "
                   "$s.WorkingDirectory = '%s'; $s.WindowStyle = 7; $s.Description = 'Elgatino'; $s.Save()"
                   % (link.replace("'", "''"), bat.replace("'", "''"), HERE.replace("'", "''")))
        print("  Hecho." if os.path.exists(link) else "  No se pudo crear el acceso directo.")
        print("  Para quitarlo: Win+R, escribe shell:startup y borra 'Elgatino'.")

    title("4. Arrancar el panel")
    if port_open(port):
        print("  El panel ya esta en marcha.")
    else:
        print("  En marcha, sin ventana: busca el icono de Elgatino junto al reloj de Windows."
              if start_panel(port) else "  No ha arrancado. Abre iniciar-panel.bat para ver el error.")

    url = "http://%s:%d/?t=%s" % (server.lan_ip(), port, cfg["token"])
    title("5. Conectar el movil")
    print("  Se abre en el navegador una pagina con un codigo QR para el movil.")
    print("  O escribe en el navegador del movil (misma Wi-Fi):\n\n     %s\n" % url)
    print("  La primera vez, en este PC saldra una ventana para permitir el movil: pulsa Si.")
    print("  Para conectar otro movil o volver a ver la direccion: conectar-movil.bat")
    if port_open(port) and "--sin-navegador" not in sys.argv:
        webbrowser.open("http://127.0.0.1:%d/conectar" % port)
    print("\n  Listo. Ya puedes cerrar esta ventana.")


if __name__ == "__main__":
    try:
        connect() if "--conectar" in sys.argv else main()
    except KeyboardInterrupt:
        print("\n  Cancelado.")
