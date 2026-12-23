param(
    [Parameter(Mandatory)]
    [string]$Portable
)

$ErrorActionPreference = 'Stop'
$portableRoot = (Resolve-Path -LiteralPath $Portable).Path
$required = @(
    'Python/python.exe', 'Python/pythonw.exe', 'PIL/__init__.py',
    'motor/ffmpeg/ffmpeg.exe', 'motor/whisper/whisper-cli.exe',
    'motor/models/ggml-base-q5_1.bin'
)
foreach ($file in $required) {
    $path = Join-Path $portableRoot $file
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Falta $file. Indica la carpeta completa extraída del ZIP portable."
    }
}
# El lanzador CMD lee la ruta en la misma página de códigos de Windows.
$codePage = [System.Globalization.CultureInfo]::CurrentCulture.TextInfo.OEMCodePage
if ($PSVersionTable.PSEdition -eq 'Core') {
    [System.Text.Encoding]::RegisterProvider([System.Text.CodePagesEncodingProvider]::Instance)
}
$encoding = [System.Text.Encoding]::GetEncoding($codePage, [System.Text.EncoderExceptionFallback]::new(), [System.Text.DecoderExceptionFallback]::new())
[System.IO.File]::WriteAllText((Join-Path $PSScriptRoot '.dev-portable'), $portableRoot + [Environment]::NewLine, $encoding)
Write-Output "Entorno preparado. Abre Iniciar Pasarela Video.cmd desde el clon."
