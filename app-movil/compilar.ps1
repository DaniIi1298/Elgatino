# Elgatino - app-movil/compilar.ps1
# Compila la mini app de Android sin Android Studio. Resultado: elgatino.apk
# Necesita la carpeta herramientas-android junto al proyecto (ver README, "Compilar la app de Android").
# Uso: powershell -ExecutionPolicy Bypass -File compilar.ps1
$ErrorActionPreference = 'Stop'
$here  = $PSScriptRoot
$tools = Join-Path $here '..\..\herramientas-android' | Resolve-Path
$env:JAVA_HOME = (Get-ChildItem (Join-Path $tools 'jdk') -Directory | Select-Object -First 1).FullName
$env:PATH = (Join-Path $env:JAVA_HOME 'bin') + ';' + $env:PATH
$bt  = (Get-ChildItem (Join-Path $tools 'build-tools') -Directory | Select-Object -First 1).FullName
$jar = (Get-ChildItem (Join-Path $tools 'android-19') -Recurse -Filter android.jar | Select-Object -First 1).FullName
$out = Join-Path $here 'build'

if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item -ItemType Directory -Force "$out\res", "$out\gen", "$out\classes", "$out\dex" | Out-Null

function Invoke-Tool([string]$exe, [string[]]$toolArgs) {
    # Los avisos que estas herramientas escriben por stderr no son errores: solo cuenta el codigo de salida.
    $ErrorActionPreference = 'Continue'
    & $exe @toolArgs 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -and $_ -notmatch '^\s*$' } | Write-Host
    if ($LASTEXITCODE -ne 0) { throw "Fallo: $exe" }
}

Write-Host '1/5 Recursos'
Invoke-Tool "$bt\aapt2.exe" @('compile', '--dir', (Join-Path $here 'res'), '-o', "$out\res")
$flats = @(Get-ChildItem "$out\res" -Filter *.flat | ForEach-Object { $_.FullName })
Invoke-Tool "$bt\aapt2.exe" (@('link', '-I', $jar, '--manifest', (Join-Path $here 'AndroidManifest.xml'),
    '--min-sdk-version', '19', '--target-sdk-version', '27', '--java', "$out\gen",
    '-o', "$out\base.apk") + $flats)

Write-Host '2/5 Java'
$src = @(Get-ChildItem (Join-Path $here 'src'), "$out\gen" -Recurse -Filter *.java | ForEach-Object { $_.FullName })
Invoke-Tool 'javac' (@('-nowarn', '-Xlint:-options', '-source', '8', '-target', '8', '-bootclasspath', $jar,
    '-encoding', 'UTF-8', '-d', "$out\classes") + $src)

Write-Host '3/5 Dex'
$classes = @(Get-ChildItem "$out\classes" -Recurse -Filter *.class | ForEach-Object { $_.FullName })
Invoke-Tool "$bt\d8.bat" (@('--release', '--min-api', '19', '--lib', $jar, '--output', "$out\dex") + $classes)

Write-Host '4/5 Empaquetar'
Copy-Item "$out\base.apk" "$out\sin-firmar.apk"
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::Open("$out\sin-firmar.apk", 'Update')
[void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, "$out\dex\classes.dex", 'classes.dex')
$zip.Dispose()
Invoke-Tool "$bt\zipalign.exe" @('-f', '-p', '4', "$out\sin-firmar.apk", "$out\alineado.apk")

Write-Host '5/5 Firmar'
# La contrasena de la llave de firma no se guarda en el codigo: se toma de ELGATINO_KEY_PASS o se pregunta.
$pass = $env:ELGATINO_KEY_PASS
if (-not $pass) {
    $sec = Read-Host 'Contrasena de la llave de firma (firma.keystore; si no existe, se crea con ella)' -AsSecureString
    $pass = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
}
if ($pass.Length -lt 6) { throw 'La contrasena debe tener al menos 6 caracteres.' }
$env:ELGATINO_KEY_PASS = $pass
$ks = Join-Path $here 'firma.keystore'
if (-not (Test-Path $ks)) {
    Invoke-Tool 'keytool' @('-genkeypair', '-keystore', $ks, '-storepass:env', 'ELGATINO_KEY_PASS', '-keypass:env', 'ELGATINO_KEY_PASS',
        '-alias', 'panel', '-keyalg', 'RSA', '-keysize', '2048', '-validity', '10000', '-dname', 'CN=Elgatino')
}
Invoke-Tool "$bt\apksigner.bat" @('sign', '--ks', $ks, '--ks-pass', 'env:ELGATINO_KEY_PASS', '--key-pass', 'env:ELGATINO_KEY_PASS',
    '--min-sdk-version', '19', '--out', (Join-Path $here 'elgatino.apk'), "$out\alineado.apk")
Write-Host ('Listo: ' + (Join-Path $here 'elgatino.apk'))
