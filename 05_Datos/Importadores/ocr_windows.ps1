param(
    [Parameter(Mandatory=$true)][string]$ImageFolder,
    [ValidateSet('es-ES','en-US')][string]$Language = 'es-ES',
    [switch]$Coordinates
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]
$awaitMethod = [System.WindowsRuntimeSystemExtensions].GetMethods() |
    Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Length -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } |
    Select-Object -First 1

function Wait-Operation($Operation, [Type]$Type) {
    $task = $awaitMethod.MakeGenericMethod($Type).Invoke($null, @($Operation))
    $task.GetAwaiter().GetResult()
}

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($Language))
if ($null -eq $engine) {
    throw "Windows OCR language unavailable: $Language"
}
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
foreach ($image in Get-ChildItem -LiteralPath $ImageFolder -Filter '*.png' -File | Sort-Object Name) {
    $stream = $null
    $bitmap = $null
    try {
        $file = Wait-Operation ([Windows.Storage.StorageFile]::GetFileFromPathAsync($image.FullName)) ([Windows.Storage.StorageFile])
        $stream = Wait-Operation ($file.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
        $decoder = Wait-Operation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bitmap = Wait-Operation ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $result = Wait-Operation ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
        $entry = [ordered]@{ page = [int]$image.BaseName; text = $result.Text }
        if ($Coordinates) {
            $entry.lines = @(
                foreach ($line in $result.Lines) {
                    $words = @(
                        foreach ($word in $line.Words) {
                            $r = $word.BoundingRect
                            [ordered]@{ text = $word.Text; bbox = @($r.X,$r.Y,($r.X+$r.Width),($r.Y+$r.Height)) }
                        }
                    )
                    [ordered]@{ text = $line.Text; words = $words }
                }
            )
        }
        $entry | ConvertTo-Json -Compress -Depth 7
    } finally {
        if ($null -ne $bitmap) { $bitmap.Dispose() }
        if ($null -ne $stream) { $stream.Dispose() }
    }
}
