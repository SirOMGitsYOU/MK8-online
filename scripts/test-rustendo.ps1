$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Push-Location $projectRoot
try {
    $metadata = cargo metadata --no-deps --format-version 1 | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0) { throw 'Falha consultando a pasta de build do Cargo' }
} finally { Pop-Location }
$launcher = Join-Path $metadata.target_directory 'release/Launcher.exe'
if (-not (Test-Path -LiteralPath $launcher)) { throw 'Build the development launcher first.' }
$previous = $env:MK8_RUSTENDO_TEST
try {
    $env:MK8_RUSTENDO_TEST = '1'
    Start-Process -FilePath $launcher -WorkingDirectory $projectRoot
    Write-Host 'Rustendo test mode: Play solo, F1 > Online > Rustendo account. Sign in, select Rustendo and restart from the overlay after saving. Tokens last for this game process only.'
} finally {
    $env:MK8_RUSTENDO_TEST = $previous
}
