param(
    [switch]$SkipChroma,
    [switch]$SkipNeo4j,
    [switch]$RunDemo
)

$repoRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$python = [System.IO.Path]::GetFullPath((Join-Path $repoRoot "..\.venv\Scripts\python.exe"))

if (-not (Test-Path $python)) {
    throw "Python interpreter not found at $python"
}

Push-Location $repoRoot
try {
    Write-Host "Repo root: $repoRoot"
    Write-Host "Python: $python"
    Write-Host "Note: if using Neo4j Desktop, start the DBMS before running this script."

    if (-not $SkipChroma) {
        Write-Host "Running Chroma ingestion..."
        & $python main.py ingest-chroma
        if ($LASTEXITCODE -ne 0) {
            throw "Chroma ingestion failed with exit code $LASTEXITCODE"
        }
    }

    if (-not $SkipNeo4j) {
        Write-Host "Running Neo4j ingestion..."
        & $python main.py ingest-neo4j
        if ($LASTEXITCODE -ne 0) {
            throw "Neo4j ingestion failed with exit code $LASTEXITCODE"
        }
    }

    Write-Host "Printing counts..."
    & $python main.py counts
    if ($LASTEXITCODE -ne 0) {
        throw "Counts command failed with exit code $LASTEXITCODE"
    }

    if ($RunDemo) {
        Write-Host "Running local demo case..."
        & $python main.py demo-case --tests 30 --no-evidence
        if ($LASTEXITCODE -ne 0) {
            throw "Demo command failed with exit code $LASTEXITCODE"
        }
    }
}
finally {
    Pop-Location
}