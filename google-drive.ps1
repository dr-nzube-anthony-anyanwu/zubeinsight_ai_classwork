# Week 12: the Google Drive helper. Run it from the project folder:
#   .\google-drive.ps1 connect --account "you@example.com"   sign in to Google once (opens the browser)
#   .\google-drive.ps1 status                                what is set up?
#   .\google-drive.ps1 bootstrap                             make the teaching folder + upload the CSV (once)
#   .\google-drive.ps1 check                                 download the CSV through the API
#   .\google-drive.ps1 update --file sample_data\clinic_daily_visits_updated.csv
#   .\google-drive.ps1 disconnect                            revoke and forget the Google permission
# It never prints a token.
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    throw "No Python environment at $python. Create it first (see README.md, 'First-time setup')."
}
# PYTHONPATH lets Python find the backend's 'app' package; the current folder
# stays the project folder, so --file sample_data\... works as typed.
$env:PYTHONPATH = Join-Path $PSScriptRoot 'backend'
& $python -m app.google_drive_cli @args
exit $LASTEXITCODE
