param(
    [string]$OutputDirectory = [System.Environment]::GetFolderPath([System.Environment+SpecialFolder]::Desktop),
    [string]$ProjectRoot = "D:\OntoL-Admin-Platform"
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path
$snapshotPath = Join-Path $projectRoot ".docker-package-data"
$python = Join-Path $env:LOCALAPPDATA "pypoetry\Cache\virtualenvs\langgraph-cluster-9zMcaQV9-py3.14\Scripts\python.exe"
$timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$tag = "offline-$timestamp"
$baseReference = "ontol:build-$tag"
$imageReference = "ontol:$tag"
$tarPath = Join-Path $OutputDirectory "ontol-manager-$timestamp.tar"

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Project Python not found: $python"
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker CLI is not available. Start Docker Desktop and retry."
}
if (Test-Path -LiteralPath $snapshotPath) {
    throw "Snapshot directory already exists: $snapshotPath. Inspect it before retrying."
}
docker image inspect python:3.14-slim *> $null
if ($LASTEXITCODE -ne 0) {
    throw "Local base image python:3.14-slim is missing. Prepare it before offline packaging."
}

try {
    & $python (Join-Path $projectRoot "scripts\snapshot-local-data.py") $projectRoot $snapshotPath
    if ($LASTEXITCODE -ne 0) { throw "Local data snapshot failed." }

    docker build --pull=false --file (Join-Path $projectRoot "deployments\docker\Dockerfile") --tag $baseReference $projectRoot
    if ($LASTEXITCODE -ne 0) { throw "Docker base image build failed." }
    docker build --pull=false --file (Join-Path $projectRoot "deployments\docker\Dockerfile.offline") --build-arg "BASE_IMAGE=$baseReference" --tag $imageReference $projectRoot
    if ($LASTEXITCODE -ne 0) { throw "Docker offline image build failed." }

    docker run --rm --entrypoint python $imageReference -c "import pathlib, sqlite3; p=pathlib.Path('/app'); dbs=[p/'infrastructure/db/ontol.db',p/'infrastructure/db/ontol_sys.db',p/'infrastructure/chromadb/data/chroma.sqlite3']; assert all(x.is_file() for x in dbs), dbs; assert all(sqlite3.connect(str(x)).execute('pragma quick_check').fetchone()[0]=='ok' for x in dbs); print('Verified local SQLite and Chroma data in image')"
    if ($LASTEXITCODE -ne 0) { throw "Image data verification failed." }

    New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
    docker save --output $tarPath $imageReference
    if ($LASTEXITCODE -ne 0) { throw "Docker image export failed." }
    Write-Host "Completed: $tarPath"
    Write-Host "Import on target host: docker load --input `"$tarPath`""
    Write-Host "Image: $imageReference"
}
finally {
    if (Test-Path -LiteralPath $snapshotPath) {
        Remove-Item -LiteralPath $snapshotPath -Recurse -Force
    }
}
