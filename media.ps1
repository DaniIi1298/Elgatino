# Elgatino - media.ps1
# Lee lo que suena en los controles multimedia de Windows (Spotify, navegadores,
# Reproductor...) y escribe una linea JSON por segundo. La lanza server.py.
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, [Type]$type) {
    $t = $asTaskGeneric.MakeGenericMethod($type).Invoke($null, @($op))
    if (-not $t.Wait(3000)) { return $null }
    $t.Result
}

$null = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType = WindowsRuntime]
$mgrType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]
$propsType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties]
$streamType = [Windows.Storage.Streams.IRandomAccessStreamWithContentType]

$mgr = Await ($mgrType::RequestAsync()) $mgrType
$lastKey = ''
while ($true) {
    $out = @{ ok = $false }
    $s = $mgr.GetCurrentSession()
    if ($s) {
        $p = Await ($s.TryGetMediaPropertiesAsync()) $propsType
        $pb = $s.GetPlaybackInfo()
        $tl = $s.GetTimelineProperties()
        $playing = [string]$pb.PlaybackStatus -eq 'Playing'
        $pos = $tl.Position.TotalSeconds
        if ($playing -and $tl.LastUpdatedTime.Year -gt 2000) {
            $pos += ([DateTimeOffset]::Now - $tl.LastUpdatedTime).TotalSeconds
        }
        $dur = ($tl.EndTime - $tl.StartTime).TotalSeconds
        $app = $s.SourceAppUserModelId -replace '\.exe$', '' -replace '^.*[!\\]', ''
        $out = @{ ok = $true; title = $p.Title; artist = $p.Artist; album = $p.AlbumTitle
                  app = $app; playing = $playing; pos = [math]::Round([math]::Max(0, [math]::Min($pos, [math]::Max($dur, $pos))), 1)
                  dur = [math]::Round([math]::Max(0, $dur), 1) }
        $key = "$($p.Title)|$($p.Artist)|$app"
        if ($key -ne $lastKey) {
            $lastKey = $key
            $out.art = ''
            if ($p.Thumbnail) {
                $st = Await ($p.Thumbnail.OpenReadAsync()) $streamType
                if ($st) {
                    $net = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($st)
                    $ms = New-Object System.IO.MemoryStream
                    $net.CopyTo($ms)
                    if ($ms.Length -lt 3000000) { $out.art = [Convert]::ToBase64String($ms.ToArray()) }
                    $net.Dispose(); $ms.Dispose()
                }
            }
        }
    } else { $lastKey = '' }
    [Console]::Out.WriteLine(($out | ConvertTo-Json -Compress))
    [Console]::Out.Flush()
    Start-Sleep -Milliseconds 1000
}
