# Optional: checks the backend's database queries against a real PostgREST
# (the REST server Supabase uses) on a throw-away local database. Docker only.
#   .\supabase\tests\run-local-rest-check.ps1
$ErrorActionPreference = 'Continue'   # see run-local-rls-check.ps1
$network = 'zanyra-week10-rest'
$db = 'zanyra-week10-rest-db'
$api = 'zanyra-week10-rest-api'
$secret = 'local-test-only-secret-at-least-32-characters'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$python = Join-Path $root '.venv\Scripts\python.exe'

docker rm -f $db $api 2>$null | Out-Null
docker network rm $network 2>$null | Out-Null
docker network create $network | Out-Null
docker run -d --name $db --network $network -e POSTGRES_PASSWORD=local-test-only postgres:17-alpine | Out-Null
try {
    $ready = $false
    for ($i = 0; $i -lt 60 -and -not $ready; $i++) {
        Start-Sleep -Seconds 1
        if (((docker logs $db 2>&1) -join "`n") -match 'init process complete') {
            docker exec $db pg_isready -U postgres -q 2>$null
            $ready = $LASTEXITCODE -eq 0
        }
    }
    if (-not $ready) { throw 'Local PostgreSQL did not start.' }

    $files = @((Join-Path $PSScriptRoot 'local_supabase_stub.sql')) +
        @(Get-ChildItem (Join-Path $root 'supabase\migrations') -Filter '*.sql' | Sort-Object Name | ForEach-Object FullName)
    foreach ($file in $files) {
        Get-Content -LiteralPath $file -Raw |
            docker exec -i -e PGOPTIONS='-c client_min_messages=warning' $db psql -U postgres -q -v ON_ERROR_STOP=1 -X 2>&1 |
            ForEach-Object { "$_" }
        if ($LASTEXITCODE -ne 0) { throw "SQL failed: $file" }
    }
    "insert into auth.users (id, email, raw_user_meta_data) values ('aaaaaaaa-0000-4000-8000-000000000001', 'a@example.com', '{""display_name"": ""Account A""}'), ('bbbbbbbb-0000-4000-8000-000000000002', 'b@example.com', '{}');" |
        docker exec -i $db psql -U postgres -q -X | Out-Null

    docker run -d --name $api --network $network -p 127.0.0.1:3999:3000 `
        -e PGRST_DB_URI="postgres://postgres:local-test-only@${db}:5432/postgres" `
        -e PGRST_DB_SCHEMAS=public -e PGRST_DB_ANON_ROLE=anon -e PGRST_JWT_SECRET=$secret `
        postgrest/postgrest:v12.2.12 | Out-Null
    $up = $false
    for ($i = 0; $i -lt 30 -and -not $up; $i++) {
        Start-Sleep -Seconds 1
        try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:3999/ -TimeoutSec 2 | Out-Null; $up = $true } catch { if ($_.Exception.Response) { $up = $true } }
    }
    if (-not $up) { throw 'PostgREST did not start.' }

    & $python (Join-Path $PSScriptRoot 'rest_query_check.py') 'http://127.0.0.1:3999' $secret
    if ($LASTEXITCODE -ne 0) { throw 'REST query check failed.' }
} finally {
    docker rm -f $api $db 2>$null | Out-Null
    docker network rm $network 2>$null | Out-Null
}
