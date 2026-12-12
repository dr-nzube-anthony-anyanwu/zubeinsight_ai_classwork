# Returns the folder that holds this project's OpenClaw program, settings, sessions,
# cache and temp files. Every script in this folder (and the backend) uses the same
# rule, so they always agree:
#   1. the ZANYRA_OPENCLAW_ROOT environment variable, if set;
#   2. otherwise the path in machine-root.txt next to this script (one line);
#   3. otherwise %LOCALAPPDATA%\zanyra-mini\openclaw (the original location).
# The root must be on an NTFS drive: OpenClaw refuses to keep its state on exFAT
# ("file identity changed or could not be verified"). On the teacher laptop the root
# stays at the default; only its big runtime and cache folders are junctions to the
# exFAT SSD (D:\zanyra-mini\openclaw), which works because those are only read.
# machine-root.txt is per computer and is not copied into the student project.
$rootOverride = [Environment]::GetEnvironmentVariable('ZANYRA_OPENCLAW_ROOT')
if (!$rootOverride) {
    $pointer = Join-Path $PSScriptRoot 'machine-root.txt'
    if (Test-Path -LiteralPath $pointer) { $rootOverride = ([IO.File]::ReadAllText($pointer)).Trim() }
}
if ($rootOverride) { [IO.Path]::GetFullPath($rootOverride) }
else { [IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'zanyra-mini\openclaw')) }
