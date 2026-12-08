# Elgatino

Convierte un móvil Android (aunque sea muy antiguo) en un panel táctil para tu PC con Windows, por Wi‑Fi:
estadísticas, volumen y música, atajos, procesos, ratón y teclado, tiempo, mercados, temporizadores y notas.

- **En el PC** solo hace falta Python. No hay que instalar librerías.
- **En el móvil** basta con el navegador, o con una mini app opcional para verlo a pantalla completa.
  No hace falta root.
- Funciona solo dentro de tu red local, con código de acceso y aprobando cada aparato en el PC.

> **Probado en:** Primux Sigma con **Android 4.4.2** (navegador de serie y app), con Windows 11.
> El panel está escrito para el navegador de Android 4.4 (JavaScript ES5, sin librerías), así que debería
> funcionar en cualquier móvil con Android 4.4 o posterior y en navegadores modernos. Pero solo se ha probado a fondo en
> ese modelo: si lo usas en otro, cuéntanos en *Issues* qué tal va.

## Qué tiene

Ocho pestañas. En el tutorial eliges cuáles ver, y luego puedes cambiarlo en **Ajustes**:

| Pestaña | Qué hace |
|---|---|
| **Sistema** | CPU, GPU (carga y VRAM), memoria, red, discos, reloj y lo que suena. |
| **Sonido** | Lo que suena (Spotify, navegador…) con carátula y botones. Debajo, el **volumen real** del PC, en grande; con el icono de expandir se pone a pantalla completa, como un mando. |
| **Atajos** | 16 botones de colores con icono: teclas, programas, webs, texto o macros. Si mantienes pulsado uno, te dice qué hace. |
| **Procesos** | Los programas que más CPU o memoria usan, y un botón para cerrarlos (los de Windows están protegidos). |
| **Ratón y teclado** | El móvil hace de touchpad. También puedes escribir en el PC, incluido el dictado por voz del móvil. |
| **Tiempo y mercados** | Tiempo actual, próximas horas y días, calidad del aire y cotizaciones de bolsa y cripto. |
| **Foco** | Pomodoro, temporizador y cronómetro, y cuánto llevas del día, la semana, el mes y el año. |
| **Notas** | Una nota libre y una lista con casillas, guardadas en el PC. |

Para cambiar de pestaña, **desliza** a los lados o **arrastra el dedo por los puntos** de abajo.
La **rueda de abajo a la derecha** abre los Ajustes.

## Instalación

**Necesitas:** un PC con Windows 10 u 11 y un móvil conectado **a la misma red Wi‑Fi**.

1. Descarga el proyecto: botón verde **Code → Download ZIP** y descomprímelo donde quieras que se quede.
   También puedes usar `git clone`.
2. Haz doble clic en **`instalar.bat`** y responde a las preguntas. El instalador:
   - instala Python si no lo tienes (con winget, preguntando antes);
   - crea la configuración con un código de acceso único;
   - abre el puerto en el cortafuegos de Windows, solo para tu red local (Windows pedirá permiso);
   - si quieres, hace que el panel se abra solo al encender el PC;
   - arranca el panel y abre una página con un **código QR**.
3. En el móvil, **escanea el QR** o escribe la dirección que aparece (empieza por `http://`, sin la *s*).
4. En el PC saldrá una ventana *"Elgatino: aparato nuevo"*: pulsa **Sí**.
5. En el móvil se abre un **tutorial**: elige las pestañas, tu ciudad y los mercados que quieras seguir.

**¿Otro móvil, o se te ha olvidado la dirección?** Haz doble clic en **`conectar-movil.bat`**: arranca el panel si
hace falta y vuelve a mostrar el QR y la dirección.

### Pantalla completa en el móvil (opcional)

En el navegador se ven sus barras. Para verlo a pantalla completa, en horizontal y con la pantalla siempre
encendida, instala la app **Elgatino** (`elgatino.apk`, en la sección **Releases** de GitHub):

1. Pasa el `.apk` al móvil y ábrelo. Android pedirá permiso para instalar apps de fuera de la Play Store.
   Es posible que avise de que la app es "para una versión antigua": es normal, porque funciona desde Android 4.4.
2. Al abrirla, pega la dirección del panel. Truco: escanea el QR con la cámara y copia el enlace.
3. **Menú de la app** (recargar, cambiar la dirección, salir): desliza desde el borde y pulsa *Atrás*.

## Uso diario

- Arranca el panel con **`iniciar-panel.bat`**, o deja que se abra solo con Windows. Funciona **sin ventana**:
  aparece un **icono de Elgatino junto al reloj** de Windows. Al pulsarlo sale un menú para:
  - *Conectar un móvil* (QR y dirección);
  - *Mostrar u ocultar la ventana de actividad* (aparatos que se conectan, avisos…); también con doble clic.
    Cerrar esa ventana no cierra Elgatino;
  - *Cerrar Elgatino*.
- Si el icono no se ve, puede estar escondido en la flecha **^** junto al reloj. Para dejarlo siempre a la vista,
  arrástralo desde ahí a la barra de tareas.
- ¿Prefieres la ventana de antes? Arráncalo con `python server.py --consola`.
- El punto de abajo a la derecha está **verde** si hay conexión con el PC y **rojo** si no la hay.
- Para que la pantalla del móvil no se apague mientras carga: *Opciones de desarrollador →
  Pantalla activa*. Con la app no hace falta.

## Seguridad

- El panel **no se ve desde Internet**: solo responde dentro de tu red local y con el código `?t=...`
  de la dirección. **No compartas esa dirección**: con ella se puede controlar el PC (teclado, ratón, programas).
- **Cada aparato nuevo hay que aprobarlo en el PC**, aunque tenga el código. Los aprobados aparecen en
  *Ajustes → Más*, donde también puedes quitarlos.
- Si una IP falla el código 10 veces, queda bloqueada 15 minutos.
- La conexión va por `http` sin cifrar. En casa no suele ser un problema, pero no lo uses en redes
  públicas ni compartidas.
- Para cambiar el código, borra el valor de `"token"` en `config.json` y reinicia el panel.
- Los procesos de Windows, Python y el antivirus no se pueden cerrar desde el panel.

## Si no conecta

- **"No se ha podido establecer una conexión segura"**: el navegador ha añadido `https://`. Escribe la
  dirección a mano empezando por **`http://`**.
- **El móvil no carga nada**:
  - comprueba que está en la misma Wi‑Fi que el PC y que Elgatino está en marcha (icono junto al reloj);
  - vuelve a pasar `instalar.bat` para crear la regla del cortafuegos;
  - en Windows, tu red tiene que estar marcada como **privada** (*Configuración → Red e Internet →
    tu red → Tipo de perfil de red*).
- **Windows pregunta si Python puede usar las redes privadas o públicas**: marca solo **Redes privadas** y pulsa
  **Permitir**. No pulses *Cancelar*, porque Windows lo toma como "bloquear" y el móvil no podrá conectar. Si ya lo
  pulsaste: *Firewall de Windows Defender → Permitir una aplicación a través del firewall → Cambiar la
  configuración*, y marca la casilla *Privada* de las entradas de Python (`pythonw.exe`).
- **Al encender el PC sale "Advertencia de seguridad - Abrir archivo" para `iniciar-panel.bat`**: Windows marca
  como "descargado de Internet" todo lo que viene del ZIP. `instalar.bat` quita esa marca a los archivos de
  Elgatino, así que basta con volver a pasarlo (o desmarcar *Preguntar siempre antes de abrir este archivo* y pulsar
  *Ejecutar*). Al abrir `instalar.bat` la primera vez, Windows puede preguntar también: es normal.
- **"Esperando permiso en el PC…"**: busca la ventana "Elgatino: aparato nuevo" en el PC y pulsa **Sí**.
- **"Este aparato está rechazado"**: borra su IP de `denied` en `dispositivos.json` y reinicia el panel.
- **Cambió la IP del PC** (por ejemplo, al reiniciar el router): `conectar-movil.bat` y la ventana de actividad muestran
  la dirección nueva. Para evitarlo, fija la IP del PC y del móvil en el router.

## Configuración avanzada (`config.json`)

Las pestañas, la ciudad, los mercados y el ratón se cambian desde **Ajustes** en el móvil. El resto se cambia
en `config.json`: cierra el panel, edita el archivo y vuelve a abrirlo.

**Atajos** (`shortcuts`). Hay cinco tipos:

```json
{"label": "Escritorio", "keys": ["win", "d"]}
{"label": "Calculadora", "run": "calc.exe"}
{"label": "YouTube", "url": "https://www.youtube.com"}
{"label": "Saludo", "text": "¡Hola! Ahora vuelvo."}
{"label": "Bloc de notas", "macro": [{"keys": ["win"]}, {"wait": 600}, {"text": "bloc de notas"}, {"wait": 400}, {"keys": ["enter"]}]}
```

Cada atajo puede llevar además `icon`, `color` y `hint`:

```json
{"label": "Copiar", "keys": ["ctrl", "c"], "icon": "copy", "color": "verde", "hint": "Ctrl + C"}
```

- `icon`: `desktop`, `switch`, `tasks`, `lock`, `copy`, `paste`, `undo`, `screenshot`, `tab-new`,
  `tab-close`, `youtube`, `chat`, `folder`, `calc`, `notepad`, `sound`, `web`, `app`, `key`, `text`,
  `macro`, `star`, `power`, `music`, `settings`, `mail`, `game`, `mouse`, `sun`, `timer`.
- `color`: `azul`, `verde`, `naranja`, `morado`, `rojo`, `rosa`, `amarillo`, `gris` o un color como `#ff8800`.
- `hint`: lo que se ve al mantener pulsado el atajo. Si no lo pones, se genera solo.
- Se colocan de 4 en 4, en el orden del archivo: pon juntos los del mismo color.
- `keys`: `ctrl`, `shift`, `alt`, `win`, `esc`, `tab`, `enter`, `space`, `f1`…`f12`, flechas (`left`, `up`…),
  letras y números.
- `url`: también vale `ms-settings:...` para abrir ajustes de Windows.
- `macro`: lista de pasos; `wait` va en milisegundos.

**Otras opciones:**
- `"port"`: el puerto (8770 por defecto). Si lo cambias, vuelve a pasar `instalar.bat` para abrirlo en el cortafuegos.
- `"approve_devices": false` desactiva la aprobación de aparatos. No es recomendable.
- `"markets"`: además de `stocks` (símbolos de Yahoo Finance), admite `"currencies": ["USD"]`
  (tipos de cambio) y `"crypto": ["ethereum"]` (CoinGecko).

**Temperaturas (opcional):** Windows no da la temperatura de la CPU sin permisos de administrador. Si abres
[LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) y activas
*Options → Remote Web Server*, el panel muestra las temperaturas de CPU y GPU.

## Archivos

Cada archivo empieza con un comentario que explica qué hace.

| Archivo | Para qué |
|---|---|
| `instalar.bat` / `instalar.py` | Instalación guiada; se puede repetir sin problema. |
| `iniciar-panel.bat` | Arranca el panel. |
| `conectar-movil.bat` | Muestra el QR y la dirección para conectar un móvil (y arranca el panel si hace falta). |
| `server.py` | El programa del PC: servidor web y acciones. Solo usa la biblioteca estándar de Python. |
| `winsys.py` | Acceso a Windows con ctypes: CPU, GPU, volumen, procesos, teclado y ratón. |
| `media.ps1` | Lee lo que suena en los controles multimedia de Windows. |
| `tray.py` | El icono junto al reloj y su menú. |
| `elgatino.ico` | El icono de Elgatino en Windows. |
| `qr.py` | Genera el código QR de la página `/conectar`. |
| `index.html` | El panel que abre el móvil. |
| `app-movil/` | Código de la mini app de Android. |
| `config.json`, `notas.json`, `dispositivos.json` | Se crean al usarlo. Son tuyos, no los compartas. |
| `elgatino.log` | Lo que muestra la ventana de actividad. Se vacía en cada arranque. |

## Desinstalar

1. Cierra Elgatino: icono junto al reloj → *Cerrar Elgatino*.
2. Pulsa Win+R, escribe `shell:startup` y borra "Elgatino".
3. Quita la regla del cortafuegos, en PowerShell como administrador:
   `Remove-NetFirewallRule -DisplayName 'Elgatino (puerto 8770)', 'Elgatino (puerto 8770) - pythonw'`
4. Borra la carpeta.

## Compilar la app de Android

La app es un único `WebView` (`app-movil/src`) y se compila sin Android Studio con
`powershell -ExecutionPolicy Bypass -File app-movil\compilar.ps1`. El script busca una carpeta
`herramientas-android` junto a la del proyecto con:

- `jdk/<cualquier JDK 17 o superior>`, por ejemplo [Temurin](https://adoptium.net);
- `build-tools/<versión>`, el paquete *build-tools* del SDK de Android (aapt2, d8, zipalign, apksigner);
- `android-19/…/android.jar`, la plataforma *android-19* del SDK.

Al compilar pide la contraseña de la llave de firma, o la toma de la variable `ELGATINO_KEY_PASS`. La primera vez
crea esa llave (`app-movil/firma.keystore`) con la contraseña que elijas. Guárdala y no la publiques: las
actualizaciones de la app tienen que firmarse con la misma llave.

## Aviso

Elgatino es un proyecto personal, abierto y **sin ánimo de lucro**. Se comparte gratis por si a alguien
le sirve; no se vende, no tiene publicidad y no recoge datos de nadie.

- Se ofrece **tal cual, sin garantías de ningún tipo**. Úsalo bajo tu propia responsabilidad.
- El autor **no se hace responsable** de daños, pérdidas de datos, problemas de seguridad ni de cualquier
  otro perjuicio derivado de su uso, ni del uso que terceros hagan de él.
- Permite controlar un PC a distancia: úsalo solo en tus propios equipos o con permiso de su dueño,
  y respetando la ley.
- Las cotizaciones y el tiempo vienen de servicios externos gratuitos (Yahoo Finance, CoinGecko, Frankfurter, Open-Meteo) y pueden
  estar incompletos o retrasados. **No son asesoramiento financiero.**
- No está afiliado a Microsoft, Google, Yahoo ni a ningún otro servicio o marca que se mencione.

## Licencia

MIT: mira [LICENSE](LICENSE). La licencia incluye la misma exención de garantías y de responsabilidad.

*Inspirado en [PhoneBox](https://github.com/ersinkoc/phonebox).*
