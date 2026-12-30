param([switch]$Stop, [switch]$Conductor, [switch]$Full, [switch]$Simple, [string]$Distribution)
$ErrorActionPreference = 'Stop'
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    throw 'RoomDeck requires WSL2. See the Windows installation steps in the source AGENTS.md, then rerun this launcher.'
}
Push-Location -LiteralPath $PSScriptRoot
try {
    $distroArgs = @()
    if ($Distribution) { $distroArgs = @('-d', $Distribution) }
    $kernel = wsl.exe @distroArgs --exec uname -r
    if ($LASTEXITCODE -ne 0 -or ($kernel -join '') -notmatch '(?i)microsoft.*(wsl2|standard)') {
        throw 'Check wsl -l -v. From this folder, an existing WSL2 distribution can run wsl -d <name> --exec sh ./launch.sh. See AGENTS.md for a new distribution.'
    }
    $launchArgs = @()
    if ($Stop) { $launchArgs += '--stop' }
    if ($Conductor) { $launchArgs += '--conductor' }
    if ($Full) { $launchArgs += '--full' }
    if ($Simple) { $launchArgs += '--simple' }
    wsl.exe @distroArgs --exec sh ./launch.sh @launchArgs
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
