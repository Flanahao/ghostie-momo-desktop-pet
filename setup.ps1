param(
 [string]$Repo = "",
 [switch]$WithLive2D
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not $Repo) { $Repo = Join-Path $PSScriptRoot "upstream" }
$Repo = [System.IO.Path]::GetFullPath($Repo)
if (-not (Test-Path (Join-Path $Repo "main.py"))) {
 if (Test-Path $Repo) {
   if ((Get-ChildItem -Force $Repo | Measure-Object).Count -ne 0) { throw "Repo directory is not empty: $Repo" }
 }
 git clone https://github.com/Flanahao/ghostie-momo-desktop-pet.git $Repo
 if ($LASTEXITCODE -ne 0) { throw "Git clone failed; pass -Repo with your existing local checkout." }
}
$Python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
 py -3.12 -m venv (Join-Path $PSScriptRoot ".venv")
 if ($LASTEXITCODE -ne 0) { throw "Python 3.12 installation required." }
}
& $Python -m pip install -r (Join-Path $Repo "requirements.txt") -r (Join-Path $PSScriptRoot "requirements-v2.txt")
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
if ($WithLive2D) {
 & $Python -m pip install -r (Join-Path $PSScriptRoot "requirements-live2d.txt")
 if ($LASTEXITCODE -ne 0) { throw "Optional Live2D dependency installation failed." }
}
$Repo | Set-Content -Encoding UTF8 (Join-Path $PSScriptRoot "repo_path.txt")
& $Python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Unit tests failed." }
Write-Host "Setup finished. Close the original desktop pet, then run start_v2.ps1."
