# Tests the Week 10 migration and its access rules on a throw-away local
# PostgreSQL in Docker (no Supabase account needed, nothing is kept).
#   .\supabase\tests\run-local-rls-check.ps1
# It runs the migration TWICE (it must be safe to re-run), then rls_check.sql.
# 'Continue': Docker writes harmless notes to stderr, which Windows PowerShell
# 5.1 would otherwise treat as errors. Exit codes are checked by hand instead.
$ErrorActionPreference = 'Continue'
$image = 'postgres:17-alpine'
$name = 'zanyra-week10-rls-check'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$migration = Get-ChildItem (Join-Path $root 'supabase\migrations') -Filter '*.sql' | Sort-Object Name

docker rm -f $name 2>$null | Out-Null
docker run -d --name $name -e POSTGRES_PASSWORD=local-test-only $image | Out-Null
try {
    # The image first runs a temporary server for its own setup, so wait for
    # "init process complete" before asking whether the real server is ready.
    $ready = $false
    for ($i = 0; $i -lt 60 -and -not $ready; $i++) {
        Start-Sleep -Seconds 1
        $logs = (docker logs $name 2>&1) -join "`n"
        if ($logs -match 'init process complete') {
            docker exec $name pg_isready -U postgres -q 2>$null
            $ready = $LASTEXITCODE -eq 0
        }
    }
    if (-not $ready) { throw 'Local PostgreSQL did not start within 60 seconds.' }
    function Invoke-Sql([string]$path) {
        # client_min_messages=warning hides "already exists, skipping" notices.
        Get-Content -LiteralPath $path -Raw |
            docker exec -i -e PGOPTIONS='-c client_min_messages=warning' $name psql -U postgres -q -v ON_ERROR_STOP=1 -X 2>&1 |
            ForEach-Object { "$_" }
        if ($LASTEXITCODE -ne 0) { throw "SQL failed: $path" }
    }
    Invoke-Sql (Join-Path $PSScriptRoot 'local_supabase_stub.sql')
    foreach ($file in $migration) { Invoke-Sql $file.FullName }
    foreach ($file in $migration) { Invoke-Sql $file.FullName }   # re-run must also work
    Write-Output 'ok  migration applied twice without errors'
    Invoke-Sql (Join-Path $PSScriptRoot 'rls_check.sql')
    # Week 12: schedules and runs (uses rows made by rls_check.sql).
    Invoke-Sql (Join-Path $PSScriptRoot 'week12_rls_check.sql')
} finally {
    docker rm -f $name | Out-Null
}
