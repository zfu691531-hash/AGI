$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}

$SmokeArgs = @($args)
if ($SmokeArgs.Count -eq 0) {
    $SmokeArgs = @("--start-infra", "--start-api", "--cleanup")
}

Push-Location $ProjectRoot
try {
    & $Python "scripts\smoke_multistore.py" @SmokeArgs
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
