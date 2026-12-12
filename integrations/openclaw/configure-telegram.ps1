# Enter the token at the local masked prompt, never in chat or command history.
param([string]$ExpectedUsername = 'zubeinsight_bot')
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'initialize.ps1')
$machineRoot = & (Join-Path $PSScriptRoot 'machine-root.ps1')
$configPath = Join-Path $machineRoot 'state/openclaw.json'
$tokenPath = Join-Path $machineRoot 'state/telegram-token.txt'
$secureToken = Read-Host "Paste the BotFather token for @$ExpectedUsername (hidden)" -AsSecureString
$tokenPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)
try { $botToken = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($tokenPointer).Trim() }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($tokenPointer) }
try {
    if ($botToken -notmatch '^\d+:[A-Za-z0-9_-]+$') {
        throw "That does not look like a BotFather token (received $($botToken.Length) characters; a token is about 46, like 1234567890:ABC...). If the count is 0 or 1, the paste did not work: right-click to paste, or Ctrl+Shift+V in VS Code. No Telegram settings were changed."
    }
    # Telegram requires TLS 1.2; Windows PowerShell 5.1 may not enable it by default.
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    try {
        $identity = Invoke-RestMethod -Method Get -Uri ('https://api.telegram.org/bot' + $botToken + '/getMe') -TimeoutSec 30
    } catch {
        $status = if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { 0 }
        if ($status -eq 401) { throw "Telegram rejected this token (401 Unauthorized). It is incomplete, has extra characters, or was revoked/replaced in BotFather. Get the current token: BotFather -> /mybots -> @$ExpectedUsername -> API Token. No Telegram settings were changed." }
        if ($status -eq 404) { throw "Telegram does not recognise this token format (404). Copy the whole token again from BotFather. No Telegram settings were changed." }
        if ($status -ne 0) { throw "Telegram returned HTTP $status. Try again in a minute. No Telegram settings were changed." }
        throw "Could not reach Telegram ($($_.Exception.Message)). Check the internet connection, VPN or proxy. No Telegram settings were changed."
    }
    if (!$identity.ok -or !$identity.result.is_bot -or $identity.result.username -ine $ExpectedUsername.TrimStart('@')) {
        throw "The token does not belong to @$ExpectedUsername. No Telegram settings were changed."
    }
    $config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
    if (!$config.PSObject.Properties['channels']) { $config | Add-Member -NotePropertyName channels -NotePropertyValue ([pscustomobject]@{}) }
    if ($config.channels.PSObject.Properties['telegram']) {
        throw 'Telegram is already configured for this project. Existing settings were preserved.'
    }
    [IO.File]::WriteAllText($tokenPath, $botToken, (New-Object Text.UTF8Encoding($false)))
    $telegramConfig = [pscustomobject]@{
        enabled = $true
        tokenFile = $tokenPath
        dmPolicy = 'pairing'
        groupPolicy = 'disabled'
    }
    $config.channels | Add-Member -NotePropertyName telegram -NotePropertyValue $telegramConfig
    [IO.File]::WriteAllText($configPath, ($config | ConvertTo-Json -Depth 50), (New-Object Text.UTF8Encoding($false)))
    Write-Output "Verified and configured @$ExpectedUsername for this project. Direct messages require pairing; groups are disabled."
    Write-Output 'The gateway has not been started. Model configuration and a running gateway are required before the bot can reply.'
} finally {
    $botToken = $null
    $secureToken.Dispose()
}
