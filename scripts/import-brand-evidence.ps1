param(
    [string]$Container = 'folio-backend',
    [string]$TrialDirectory = '.local/scenario-trial-20261202',
    [switch]$RestartBackend
)
$ErrorActionPreference = 'Stop'
$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$localRoot = [IO.Path]::GetFullPath((Join-Path $repoRoot '.local'))
$trialRoot = (Resolve-Path -LiteralPath (Join-Path $repoRoot $TrialDirectory)).Path
if (-not $trialRoot.StartsWith($localRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'TrialDirectory must be inside this repository .local directory.'
}
$evidencePath = Join-Path $localRoot 'scenario-evidence.json'
$evidence = Get-Content -LiteralPath $evidencePath -Raw | ConvertFrom-Json
foreach ($record in $evidence.records) {
    foreach ($artifact in $record.artifacts) {
        $artifactPath = (Resolve-Path -LiteralPath (Join-Path $repoRoot $artifact)).Path
        if (-not $artifactPath.StartsWith($trialRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
            throw "Evidence references an artifact outside this trial: $artifact"
        }
    }
}
# Copy this isolated trial only; never copy all .local or environment files.
foreach ($file in (Get-ChildItem -LiteralPath $trialRoot -Recurse -File)) {
    if ($file.Extension -notin @('.json', '.sqlite3')) { throw "Unexpected trial file: $($file.Name)" }
}
$relative = $trialRoot.Substring($repoRoot.Length + 1).Replace([char]92, [char]47)
& docker exec $Container mkdir -p "/app/$relative"
if ($LASTEXITCODE -ne 0) { throw 'Cannot access the backend container.' }
& docker cp "$trialRoot/." "${Container}:/app/$relative"
if ($LASTEXITCODE -ne 0) { throw 'Cannot copy trial artifacts.' }
& docker exec $Container python -c "from pathlib import Path; import time; p=Path('/app/.local/scenario-evidence.json'); p.exists() and p.with_name('scenario-evidence.previous-'+str(time.time_ns())+'.json').write_bytes(p.read_bytes())"
if ($LASTEXITCODE -ne 0) { throw 'Cannot preserve previous evidence.' }
& docker cp $evidencePath "${Container}:/app/.local/scenario-evidence.json"
if ($LASTEXITCODE -ne 0) { throw 'Cannot copy the evidence report.' }
if ($RestartBackend) {
    & docker restart $Container
    if ($LASTEXITCODE -ne 0) { throw 'Cannot restart backend.' }
}
& docker exec $Container python -m backend.tools.evaluations.offline
if ($LASTEXITCODE -ne 0) { throw 'Offline eval failed; inspect its output.' }
Write-Host 'Imported scenario evidence. Reload Admin > UC evaluation.'
