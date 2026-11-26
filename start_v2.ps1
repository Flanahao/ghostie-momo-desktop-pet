param(
 [string]$Repo = "",
 [ValidateSet("v2","rig","v1","live2d")][string]$Backend = "v2",
 [ValidateSet("interpolated","keys")][string]$Walk = "interpolated",
 [string]$Live2DModel = "",
 [switch]$Perf
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$Python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Run setup.ps1 first." }
$MainPy = Join-Path $PSScriptRoot "main.py"
if ((Test-Path $MainPy) -and (-not $Repo)) {
 $Params = @($MainPy, "--backend", $Backend, "--walk", $Walk)
 if ($Live2DModel) { $Params += @("--live2d-model", $Live2DModel) }
 if ($Perf) { $Params += "--perf" }
 & $Python @Params
 exit $LASTEXITCODE
}
if (-not $Repo) {
 $Saved = Join-Path $PSScriptRoot "repo_path.txt"
 if (Test-Path $Saved) { $Repo = (Get-Content $Saved -Raw).Trim() }
 else { $Repo = Join-Path $PSScriptRoot "upstream" }
}
$Params = @((Join-Path $PSScriptRoot "run_momo_v2.py"), "--repo", $Repo, "--walk", $Walk)
if ($Live2DModel) { $Params += @("--live2d-model", $Live2DModel) }
if ($Perf) { $Params += "--perf" }
& $Python @Params
exit $LASTEXITCODE
