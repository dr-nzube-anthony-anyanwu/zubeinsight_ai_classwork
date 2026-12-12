# Week 13: checks that the ZANYRA Mini on the internet is wired up correctly.
# It only READS: it never signs in, uploads or changes anything.
#   .\check-deployment.ps1 -Backend https://zanyra-mini-api.onrender.com -Frontend https://zanyra-mini.vercel.app
# Each line says PASS or FAIL, and every FAIL says what to fix.
param(
    [Parameter(Mandatory = $true)][string]$Backend,
    [Parameter(Mandatory = $true)][string]$Frontend
)
$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1 needs this to talk to modern HTTPS websites.
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Backend = $Backend.Trim().TrimEnd('/')
$Frontend = $Frontend.Trim().TrimEnd('/')
$failures = 0

function Write-Result([bool]$ok, [string]$what, [string]$fix) {
    if ($ok) {
        Write-Output "PASS  $what"
    } else {
        Write-Output "FAIL  $what"
        Write-Output "      Fix: $fix"
        $script:failures++
    }
}

# Returns @{ Status = 200; Headers = ...; Body = '...' } even for 4xx/5xx answers,
# or $null when there is no answer at all.
function Invoke-Check([string]$url, [string]$method = 'GET', [hashtable]$headers = @{}, [int]$timeout = 90) {
    try {
        $r = Invoke-WebRequest -Uri $url -Method $method -Headers $headers -UseBasicParsing -TimeoutSec $timeout
        return @{ Status = [int]$r.StatusCode; Headers = $r.Headers; Body = $r.Content }
    } catch [System.Net.WebException] {
        $response = $_.Exception.Response
        if ($null -eq $response) { return $null }
        return @{ Status = [int]$response.StatusCode; Headers = $response.Headers; Body = '' }
    }
}

foreach ($address in @($Backend, $Frontend)) {
    if ($address -notmatch '^https://') {
        Write-Result $false "$address starts with https://" "Copy the address from the Render / Vercel page; it must start with https://"
    }
}

Write-Output "Checking the backend at $Backend (a sleeping free server can take up to a minute to wake up)..."
$health = $null
foreach ($try in 1..3) {
    $health = Invoke-Check "$Backend/health"
    if ($health -and $health.Status -eq 200) { break }
    Start-Sleep -Seconds 10
}
$healthy = $health -and $health.Status -eq 200 -and $health.Body -match '"status"\s*:\s*"ok"'
Write-Result $healthy "Backend answers /health with status ok" `
    "Open the service on Render and read its Logs. It must say 'Application startup complete'. Check the address too."

$signedOut = Invoke-Check "$Backend/app/me"
Write-Result ($signedOut -and $signedOut.Status -eq 401) "Signed-in pages refuse visitors who are not signed in (401)" `
    "Check SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in Render -> Environment, then redeploy."

$demo = Invoke-Check "$Backend/history"
Write-Result ($demo -and $demo.Status -eq 404) "Routes without a sign-in are switched off (404)" `
    "In Render -> Environment set OPEN_DEMO_ROUTES to false, save, and wait for the redeploy."

$preflight = Invoke-Check "$Backend/app/me" 'OPTIONS' @{
    'Origin' = $Frontend
    'Access-Control-Request-Method' = 'GET'
    'Access-Control-Request-Headers' = 'authorization'
}
$allowed = if ($preflight) { $preflight.Headers['Access-Control-Allow-Origin'] } else { $null }
Write-Result ($allowed -eq $Frontend) "Backend lets the dashboard at $Frontend call it (CORS)" `
    "In Render -> Environment set FRONTEND_ORIGIN to exactly $Frontend (https, no slash at the end), save, and wait for the redeploy."

Write-Output "Checking the dashboard at $Frontend ..."
$page = Invoke-Check "$Frontend/login" 'GET' @{} 60
Write-Result ($page -and $page.Status -eq 200) "Dashboard login page opens" `
    "Open the project on Vercel -> Deployments and read the build log of the latest one."

Write-Output ""
if ($failures -eq 0) {
    Write-Output "All checks passed. Open $Frontend in your browser and sign in."
} else {
    Write-Output "$failures check(s) failed. Fix the first one, then run this again."
}
exit $failures
