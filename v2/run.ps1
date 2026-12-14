param([switch]$NoBrowser)
$ErrorActionPreference='Stop'
$site='http://127.0.0.1:8742'
$exe=Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'web\dist\index.html'))) {throw 'Build the dashboard first'}
function Test-AlgoLoopReady {
    try {return ((Invoke-RestMethod "$site/openapi.json" -TimeoutSec 2).info.title -eq 'AlgoLoop')}
    catch {return $false}
}
if (-not (Test-AlgoLoopReady)) {
    $server=Start-Process -WindowStyle Hidden -FilePath $exe -WorkingDirectory $PSScriptRoot -ArgumentList '-m','uvicorn','algoloop.api:app','--host','127.0.0.1','--port','8742' -PassThru -RedirectStandardError (Join-Path $PSScriptRoot 'desk.log')
    for ($i=0; $i -lt 30; $i++) {
        if ($server.HasExited) {throw 'AlgoLoop did not start. Check api.log'}
        if (Test-AlgoLoopReady) {break}
        Start-Sleep -Milliseconds 300
    }
    if (-not (Test-AlgoLoopReady)) {throw 'AlgoLoop startup timed out'}
}
if (-not $NoBrowser) {Start-Process -FilePath $site}
