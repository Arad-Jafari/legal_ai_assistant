#Requires -Version 5.1
<#
.SYNOPSIS
  Safely prepare a Docker volume copy of the host ChromaDB for BaTax.

.DESCRIPTION
  Copies the existing embedded legal vector store into the Compose-managed
  chroma_data volume WITHOUT re-embedding or recreating the collection.

  Default mode is -Preflight (no volume mutation). Use -Execute only after
  reviewing a successful preflight. Migration is NOT complete until the owner
  runs containerized check_vector_store.

.NOTES
  Bash scripts are written to temporary files so PowerShell never evaluates
  Linux $(...) expressions such as $(ls -A ...).
#>

[CmdletBinding()]
param(
  [string]$Source = 'storage/chroma',
  [string]$BackupRoot = 'storage/chroma_backups',
  [string]$ComposeFile = 'docker-compose.yml',
  [string]$ExpectedVolumeLogicalName = 'chroma_data',
  [string]$BackendService = 'backend',
  [string]$RuntimeUid = '10001',
  [string]$RuntimeGid = '10001',
  [int]$ExpectedRecordCount = 2661,
  [switch]$Preflight,
  [switch]$Execute,
  [switch]$SkipHostIntegrityCheck
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# Explicit script-scoped state (safe even if fragments are reviewed manually).
$script:RepoRoot = $null
$script:SourcePath = $null
$script:BackupRootPath = $null
$script:ComposePath = $null
$script:VolumeFullName = $null
$script:VolumeLogicalName = $null
$script:ComposeProjectName = $null
$script:VolumeExists = $false
$script:SourceInventory = @()
$script:SqliteSha256 = $null
$script:SqliteSize = $null

function Write-Step([string]$Message) {
  Write-Host ''
  Write-Host "==> $Message" -ForegroundColor Cyan
}

function Write-Ok([string]$Message) {
  Write-Host "OK: $Message" -ForegroundColor Green
}

function Write-WarnMsg([string]$Message) {
  Write-Host "WARN: $Message" -ForegroundColor Yellow
}

function Assert-NativeSuccess {
  param(
    [Parameter(Mandatory)][string]$CommandName,
    [Parameter(Mandatory)][int]$ExitCode,
    [int[]]$AllowedExitCodes = @(0)
  )
  if ($AllowedExitCodes -notcontains $ExitCode) {
    throw "$CommandName failed with exit code $ExitCode (allowed: $($AllowedExitCodes -join ', '))."
  }
}

function Invoke-Docker {
  param(
    [Parameter(Mandatory)][string[]]$ArgumentList,
    [int[]]$AllowedExitCodes = @(0),
    [switch]$CaptureOutput
  )
  Write-Host ('RUN: docker {0}' -f ($ArgumentList -join ' '))
  $prevEap = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    if ($CaptureOutput) {
      $output = & docker @ArgumentList 2>&1
      $code = $LASTEXITCODE
      Assert-NativeSuccess -CommandName 'docker' -ExitCode $code -AllowedExitCodes $AllowedExitCodes
      return $output
    }
    & docker @ArgumentList
    Assert-NativeSuccess -CommandName 'docker' -ExitCode $LASTEXITCODE -AllowedExitCodes $AllowedExitCodes
  }
  finally {
    $ErrorActionPreference = $prevEap
  }
}

function New-TempBashScript {
  param([Parameter(Mandatory)][string]$Content)
  $path = Join-Path $env:TEMP ('batax_chroma_{0}.sh' -f ([guid]::NewGuid().ToString('N')))
  # UTF-8 without BOM; LF line endings for Alpine/BusyBox sh.
  $normalized = ($Content -replace "`r`n", "`n" -replace "`r", "`n")
  $utf8NoBom = New-Object System.Text.UTF8Encoding $false
  [System.IO.File]::WriteAllText($path, $normalized, $utf8NoBom)
  return $path
}

function Get-FileInventory {
  param([Parameter(Mandatory)][string]$RootPath)
  $files = @(Get-ChildItem -LiteralPath $RootPath -Recurse -File -Force | Sort-Object FullName)
  # Use a generic List so callers receive a stable collection (avoid PowerShell array unwrapping bugs).
  $rows = New-Object 'System.Collections.Generic.List[object]'
  foreach ($file in $files) {
    $rel = $file.FullName.Substring($RootPath.Length).TrimStart('\', '/')
    $rows.Add([PSCustomObject]@{
      RelativePath = $rel.Replace('\', '/')
      Length       = [int64]$file.Length
      Sha256       = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    }) | Out-Null
  }
  return $rows
}

function Compare-Inventories {
  param(
    [Parameter(Mandatory)]$Left,
    [Parameter(Mandatory)]$Right,
    [Parameter(Mandatory)][string]$LeftLabel,
    [Parameter(Mandatory)][string]$RightLabel
  )
  $leftMap = @{}
  foreach ($row in @($Left)) { $leftMap[$row.RelativePath] = $row }
  $rightMap = @{}
  foreach ($row in @($Right)) { $rightMap[$row.RelativePath] = $row }

  $missingRight = @($leftMap.Keys | Where-Object { -not $rightMap.ContainsKey($_) } | Sort-Object)
  $missingLeft = @($rightMap.Keys | Where-Object { -not $leftMap.ContainsKey($_) } | Sort-Object)
  $mismatched = @()
  foreach ($key in @($leftMap.Keys | Sort-Object)) {
    if (-not $rightMap.ContainsKey($key)) { continue }
    $a = $leftMap[$key]
    $b = $rightMap[$key]
    if (($a.Length -ne $b.Length) -or ($a.Sha256 -ne $b.Sha256)) {
      $mismatched += $key
    }
  }
  if ($missingRight.Count -or $missingLeft.Count -or $mismatched.Count) {
    throw ("Inventory mismatch between {0} and {1}. MissingIn{1}={2}; ExtraIn{1}={3}; HashOrSizeMismatch={4}" -f `
      $LeftLabel, $RightLabel, ($missingRight -join ', '), ($missingLeft -join ', '), ($mismatched -join ', '))
  }
}

function Get-ComposeVolumeFullName {
  param(
    [Parameter(Mandatory)][string]$ComposePath,
    [Parameter(Mandatory)][string]$LogicalName,
    [Parameter(Mandatory)][string]$BackendServiceName
  )
  if (-not (Test-Path -LiteralPath $ComposePath)) {
    throw "Compose file not found: $ComposePath"
  }
  $composeDir = Split-Path -Parent $ComposePath
  $savedDbPassword = $env:DATABASE_PASSWORD
  $savedSecret = $env:DJANGO_SECRET_KEY
  $prevEap = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  Push-Location -LiteralPath $composeDir
  try {
    if ([string]::IsNullOrWhiteSpace($env:DATABASE_PASSWORD)) {
      $env:DATABASE_PASSWORD = 'compose-config-placeholder-not-for-runtime'
    }
    if ([string]::IsNullOrWhiteSpace($env:DJANGO_SECRET_KEY)) {
      $env:DJANGO_SECRET_KEY = 'compose-config-placeholder-not-for-runtime-32b'
    }
    $jsonText = & docker compose -f $ComposePath config --format json 2>&1
    $code = $LASTEXITCODE
  }
  finally {
    if ($null -eq $savedDbPassword) { Remove-Item Env:DATABASE_PASSWORD -ErrorAction SilentlyContinue }
    else { $env:DATABASE_PASSWORD = $savedDbPassword }
    if ($null -eq $savedSecret) { Remove-Item Env:DJANGO_SECRET_KEY -ErrorAction SilentlyContinue }
    else { $env:DJANGO_SECRET_KEY = $savedSecret }
    Pop-Location
    $ErrorActionPreference = $prevEap
  }
  Assert-NativeSuccess -CommandName 'docker compose config' -ExitCode $code

  $config = ($jsonText | Out-String) | ConvertFrom-Json
  if ($null -eq $config.volumes) {
    throw 'Compose configuration contains no volumes section.'
  }
  $entry = $config.volumes.PSObject.Properties |
    Where-Object { $_.Name -eq $LogicalName } |
    Select-Object -First 1
  if ($null -eq $entry) {
    $available = @($config.volumes.PSObject.Properties.Name) -join ', '
    throw "Logical volume '$LogicalName' not found in compose config. Available: $available"
  }

  $fullName = [string]$entry.Value.name
  if ([string]::IsNullOrWhiteSpace($fullName)) {
    $project = [string]$config.name
    if ([string]::IsNullOrWhiteSpace($project)) {
      throw "Unable to resolve full Docker volume name for '$LogicalName'."
    }
    $fullName = '{0}_{1}' -f $project, $LogicalName
  }
  if ([string]::IsNullOrWhiteSpace($fullName)) {
    throw 'Resolved Docker volume name is empty.'
  }

  $backend = $config.services.$BackendServiceName
  if ($null -eq $backend) {
    throw "Backend service '$BackendServiceName' not found in compose config."
  }
  $mountOk = $false
  foreach ($mount in @($backend.volumes)) {
    $source = $null
    $target = $null
    if ($mount -is [string]) {
      $parts = $mount -split ':', 3
      $source = $parts[0]
      $target = $parts[1]
    }
    else {
      $source = [string]$mount.source
      $target = [string]$mount.target
    }
    if (($source -eq $LogicalName) -and ($target -eq '/app/storage/chroma')) {
      $mountOk = $true
      break
    }
  }
  if (-not $mountOk) {
    throw "Compose backend service does not mount '$LogicalName' at /app/storage/chroma."
  }

  return [PSCustomObject]@{
    ProjectName = [string]$config.name
    LogicalName = $LogicalName
    FullName    = $fullName
  }
}

function Test-VolumePopulated {
  param([Parameter(Mandatory)][string]$VolumeName)
  if ([string]::IsNullOrWhiteSpace($VolumeName)) {
    throw 'Test-VolumePopulated requires a non-empty VolumeName.'
  }

  # Single-quoted here-string: PowerShell must NOT expand $(...).
  $probeBash = @'
set -eu
if [ ! -d /dest ]; then
  echo DEST_MISSING
  exit 10
fi
count=$(find /dest -mindepth 1 -maxdepth 1 | wc -l | tr -d " ")
if [ "$count" = "0" ]; then
  echo EMPTY
  exit 0
fi
echo POPULATED
echo "entries=$count"
if [ -f /dest/chroma.sqlite3 ]; then
  echo HAS_SQLITE=1
  ls -la /dest/chroma.sqlite3
else
  echo HAS_SQLITE=0
fi
find /dest -maxdepth 2 -type f | head -n 20
'@
  $scriptPath = New-TempBashScript -Content $probeBash
  try {
    $volSpec = ('{0}:/dest:ro' -f $VolumeName)
    $scriptSpec = ('{0}:/probe.sh:ro' -f $scriptPath)
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $output = & docker run --rm `
      --volume $volSpec `
      --volume $scriptSpec `
      alpine:3.20 `
      sh /probe.sh 2>&1
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
  }
  finally {
    Remove-Item -LiteralPath $scriptPath -Force -ErrorAction SilentlyContinue
  }

  if ($code -eq 10) {
    return [PSCustomObject]@{ Populated = $false; Detail = (($output | Out-String).Trim()) }
  }
  Assert-NativeSuccess -CommandName 'docker run volume probe' -ExitCode $code
  $text = ($output | Out-String)
  return [PSCustomObject]@{
    Populated = [bool]($text -match 'POPULATED')
    Detail    = $text.Trim()
  }
}

function Test-HostWriters {
  param(
    [Parameter(Mandatory)][string]$SourcePath,
    [Parameter(Mandatory)][string]$BackendServiceName,
    [Parameter(Mandatory)][string]$ComposePath
  )
  $notes = New-Object System.Collections.Generic.List[string]
  $blocking = New-Object System.Collections.Generic.List[string]

  $savedDbPassword = $env:DATABASE_PASSWORD
  $savedSecret = $env:DJANGO_SECRET_KEY
  if ([string]::IsNullOrWhiteSpace($env:DATABASE_PASSWORD)) {
    $env:DATABASE_PASSWORD = 'compose-config-placeholder-not-for-runtime'
  }
  if ([string]::IsNullOrWhiteSpace($env:DJANGO_SECRET_KEY)) {
    $env:DJANGO_SECRET_KEY = 'compose-config-placeholder-not-for-runtime-32b'
  }
  $prevEap = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  Push-Location -LiteralPath (Split-Path -Parent $ComposePath)
  try {
    $psJson = & docker compose -f $ComposePath ps --format json 2>&1
    $psCode = $LASTEXITCODE
  }
  finally {
    Pop-Location
    $ErrorActionPreference = $prevEap
    if ($null -eq $savedDbPassword) { Remove-Item Env:DATABASE_PASSWORD -ErrorAction SilentlyContinue }
    else { $env:DATABASE_PASSWORD = $savedDbPassword }
    if ($null -eq $savedSecret) { Remove-Item Env:DJANGO_SECRET_KEY -ErrorAction SilentlyContinue }
    else { $env:DJANGO_SECRET_KEY = $savedSecret }
  }

  if ($psCode -eq 0) {
    $rows = @()
    $psText = ($psJson | Out-String).Trim()
    if (-not [string]::IsNullOrWhiteSpace($psText)) {
      try {
        $parsed = $psText | ConvertFrom-Json
        if ($parsed -is [System.Array]) { $rows = @($parsed) } else { $rows = @($parsed) }
      }
      catch {
        foreach ($line in ($psText -split "`n")) {
          if ([string]::IsNullOrWhiteSpace($line)) { continue }
          try { $rows += ($line | ConvertFrom-Json) } catch { }
        }
      }
    }
    else {
      $notes.Add('No Compose services currently listed (docker compose ps empty).')
    }
    foreach ($row in $rows) {
      $svc = $row.Service
      if (-not $svc) { $svc = $row.Name }
      $state = '{0} {1}' -f $row.State, $row.Status
      if (($svc -eq $BackendServiceName) -and ($state -match 'running|Up')) {
        $blocking.Add("Compose service '$BackendServiceName' appears running ($state). Stop it before migration.")
      }
    }
  }
  else {
    $notes.Add("Could not enumerate compose services (exit $psCode); ensure no backend container is running before Execute.")
  }

  $lockPath = Join-Path $SourcePath '.ingest.lock'
  if (Test-Path -LiteralPath $lockPath) {
    $lockContent = (Get-Content -LiteralPath $lockPath -Raw -ErrorAction SilentlyContinue)
    if ($lockContent -and ($lockContent.Trim() -notin @('', '0'))) {
      $blocking.Add("Active-looking ingest lock present at $lockPath (content='$($lockContent.Trim())').")
    }
    else {
      $notes.Add("Found $lockPath (content empty/0). Not treated as an active writer by itself.")
    }
  }

  $sqlite = Join-Path $SourcePath 'chroma.sqlite3'
  if (Test-Path -LiteralPath $sqlite) {
    try {
      $stream = [System.IO.File]::Open(
        $sqlite,
        [System.IO.FileMode]::Open,
        [System.IO.FileAccess]::ReadWrite,
        [System.IO.FileShare]::None
      )
      $stream.Dispose()
      $notes.Add('Exclusive open of chroma.sqlite3 succeeded (no conflicting lock detected at check time).')
    }
    catch {
      $blocking.Add("Unable to open chroma.sqlite3 exclusively. Another process may be using the database: $($_.Exception.Message)")
    }
  }
  else {
    $blocking.Add("Expected database file missing: $sqlite")
  }

  $notes.Add('LIMITATION: This script cannot reliably prove that every host Python/Chroma process is stopped. Stop local CLI ingest/search/pipeline processes before Execute.')

  return [PSCustomObject]@{
    Blocking = @($blocking)
    Notes    = @($notes)
  }
}

function Assert-NonEmpty([string]$Name, [string]$Value) {
  if ([string]::IsNullOrWhiteSpace($Value)) {
    throw "Required value '$Name' is empty."
  }
}

# ---------------------------------------------------------------------------
# Mode selection
# ---------------------------------------------------------------------------
if (-not $Preflight -and -not $Execute) {
  $Preflight = $true
}
if ($Preflight -and $Execute) {
  throw 'Use either -Preflight or -Execute, not both.'
}
$mode = if ($Execute) { 'EXECUTE' } else { 'PREFLIGHT' }

Write-Host "BaTax Chroma volume helper - mode: $mode"
Write-Host 'This script never re-embeds documents and never deletes the host database.'

# ---------------------------------------------------------------------------
# Resolve absolute paths (supports spaces)
# ---------------------------------------------------------------------------
Write-Step 'Resolve absolute paths'
if ([string]::IsNullOrWhiteSpace($PSScriptRoot)) {
  throw 'PSScriptRoot is empty. Run this file with: powershell -File .\scripts\init_chroma_volume.ps1'
}
$script:RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path

$script:SourcePath = if ([System.IO.Path]::IsPathRooted($Source)) { $Source } else { Join-Path $script:RepoRoot $Source }
$script:BackupRootPath = if ([System.IO.Path]::IsPathRooted($BackupRoot)) { $BackupRoot } else { Join-Path $script:RepoRoot $BackupRoot }
$script:ComposePath = if ([System.IO.Path]::IsPathRooted($ComposeFile)) { $ComposeFile } else { Join-Path $script:RepoRoot $ComposeFile }

$script:SourcePath = [System.IO.Path]::GetFullPath($script:SourcePath)
$script:BackupRootPath = [System.IO.Path]::GetFullPath($script:BackupRootPath)
$script:ComposePath = [System.IO.Path]::GetFullPath($script:ComposePath)

if (-not (Test-Path -LiteralPath $script:SourcePath -PathType Container)) {
  throw "Source Chroma directory missing: $($script:SourcePath)"
}
if (-not (Test-Path -LiteralPath $script:ComposePath -PathType Leaf)) {
  throw "Compose file missing: $($script:ComposePath)"
}
Write-Ok "Source=$($script:SourcePath)"
Write-Ok "BackupRoot=$($script:BackupRootPath)"
Write-Ok "ComposeFile=$($script:ComposePath)"

# ---------------------------------------------------------------------------
# Docker + Compose volume identity
# ---------------------------------------------------------------------------
Write-Step 'Verify Docker and Compose volume identity'
Invoke-Docker -ArgumentList @('version') | Out-Null
$volumeInfo = Get-ComposeVolumeFullName `
  -ComposePath $script:ComposePath `
  -LogicalName $ExpectedVolumeLogicalName `
  -BackendServiceName $BackendService
$script:ComposeProjectName = [string]$volumeInfo.ProjectName
$script:VolumeLogicalName = [string]$volumeInfo.LogicalName
$script:VolumeFullName = [string]$volumeInfo.FullName
Assert-NonEmpty -Name 'VolumeFullName' -Value $script:VolumeFullName
Write-Ok ("Compose project={0}; logical volume={1}; full volume name={2}" -f `
  $script:ComposeProjectName, $script:VolumeLogicalName, $script:VolumeFullName)

# ---------------------------------------------------------------------------
# Host integrity
# ---------------------------------------------------------------------------
Write-Step 'Verify host Chroma integrity markers'
if (-not $SkipHostIntegrityCheck) {
  Push-Location -LiteralPath $script:RepoRoot
  try {
    $python = Join-Path $script:RepoRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
      throw "Expected virtualenv Python missing: $python"
    }
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $report = & $python -m scripts.check_vector_store --require-complete 2>&1
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    Assert-NativeSuccess -CommandName 'check_vector_store' -ExitCode $code
    $reportText = ($report | Out-String)
    $start = $reportText.IndexOf('{')
    $end = $reportText.LastIndexOf('}')
    if ($start -lt 0 -or $end -lt $start) {
      throw 'check_vector_store did not return JSON.'
    }
    $json = $reportText.Substring($start, $end - $start + 1) | ConvertFrom-Json
    $stored = [int]$json.integrity.stored
    $status = [string]$json.integrity.status
    $dims = [int]$json.manifest.dimensions
    $metric = [string]$json.manifest.distance_metric
    $model = [string]$json.manifest.embedding_model
    $dataset = [string]$json.manifest.dataset_sha256
    $queryHash = [string]$json.manifest.query_instruction_hash
    if ($stored -ne $ExpectedRecordCount) {
      throw "Host stored=$stored does not equal expected $ExpectedRecordCount"
    }
    if ($status -ne 'COMPLETED') {
      throw "Host integrity status is '$status' (expected COMPLETED)"
    }
    if (($dims -ne 4096) -or ($metric -ne 'cosine')) {
      throw "Unexpected vector config dims=$dims metric=$metric"
    }
    Write-Ok "Host integrity COMPLETED; stored=$stored; dims=$dims; metric=$metric; model=$model"
    Write-Ok "dataset_sha256=$dataset"
    Write-Ok "query_instruction_hash=$queryHash"
    Write-WarnMsg 'Opening Chroma for integrity checks may rewrite local maintenance bytes in chroma.sqlite3 without changing record counts or dataset/query fingerprints. Inventory hashes are captured after this check.'
  }
  finally {
    Pop-Location
  }
}
else {
  Write-WarnMsg 'Skipped host check_vector_store (-SkipHostIntegrityCheck).'
}

# ---------------------------------------------------------------------------
# Writer checks
# ---------------------------------------------------------------------------
Write-Step 'Check for active writers (best effort)'
$writerCheck = Test-HostWriters `
  -SourcePath $script:SourcePath `
  -BackendServiceName $BackendService `
  -ComposePath $script:ComposePath
foreach ($note in $writerCheck.Notes) {
  if ($note -match '^LIMITATION:') { Write-WarnMsg $note }
  else { Write-Host "NOTE: $note" }
}
if ($writerCheck.Blocking.Count -gt 0) {
  foreach ($item in $writerCheck.Blocking) {
    Write-Host "BLOCK: $item" -ForegroundColor Red
  }
  if ($Execute) {
    throw 'Active writer / lock checks failed. Resolve blockers before -Execute.'
  }
  Write-WarnMsg 'Preflight continues, but Execute would be blocked until these are resolved.'
}
else {
  Write-Ok 'No blocking writer signals detected at check time.'
}

# ---------------------------------------------------------------------------
# Source inventory
# ---------------------------------------------------------------------------
Write-Step 'Build source file inventory with SHA-256'
$script:SourceInventory = Get-FileInventory -RootPath $script:SourcePath
if ($script:SourceInventory.Count -lt 1) {
  throw "Source directory has no files: $($script:SourcePath)"
}
$sourceManifestPath = Join-Path $env:TEMP ('batax_chroma_source_manifest_{0}.json' -f ([guid]::NewGuid().ToString('N')))
@($script:SourceInventory) | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $sourceManifestPath -Encoding UTF8
Write-Ok ("Source files={0}; inventory={1}" -f $script:SourceInventory.Count, $sourceManifestPath)
$sqliteRow = @($script:SourceInventory | Where-Object { $_.RelativePath -eq 'chroma.sqlite3' }) | Select-Object -First 1
if ($null -eq $sqliteRow) {
  throw 'Source is missing chroma.sqlite3'
}
$script:SqliteSha256 = [string]$sqliteRow.Sha256
$script:SqliteSize = [int64]$sqliteRow.Length
if ($script:SqliteSha256 -notmatch '^[0-9a-f]{64}$') {
  throw "Unexpected chroma.sqlite3 sha256 value: $($script:SqliteSha256)"
}
if ($script:SqliteSize -lt 1000) {
  throw "Unexpected chroma.sqlite3 size: $($script:SqliteSize)"
}
Write-Ok ("chroma.sqlite3 sha256={0} size={1}" -f $script:SqliteSha256, $script:SqliteSize)

# ---------------------------------------------------------------------------
# Destination volume state
# ---------------------------------------------------------------------------
Write-Step 'Inspect destination Docker volume state'
Assert-NonEmpty -Name 'VolumeFullName' -Value $script:VolumeFullName
$prevEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
& docker volume inspect $script:VolumeFullName 1>$null 2>$null
$inspectCode = $LASTEXITCODE
$ErrorActionPreference = $prevEap
if ($inspectCode -eq 0) {
  $script:VolumeExists = $true
  Write-Ok "Volume exists: $($script:VolumeFullName)"
  $probe = Test-VolumePopulated -VolumeName $script:VolumeFullName
  if ($probe.Populated) {
    Write-Host $probe.Detail
    throw @"
Destination volume '$($script:VolumeFullName)' is already populated.
Refusing to overwrite. This script never deletes Docker volumes.
"@
  }
  Write-Ok 'Existing volume is empty and may be used.'
}
elseif ($inspectCode -eq 1) {
  $script:VolumeExists = $false
  Write-Ok "Volume does not exist yet: $($script:VolumeFullName)"
}
else {
  throw "docker volume inspect failed with unexpected exit code $inspectCode"
}

# ---------------------------------------------------------------------------
# Preflight stop
# ---------------------------------------------------------------------------
if ($Preflight) {
  Write-Step 'PREFLIGHT SUMMARY (no copy performed)'
  Write-Host @"
Mode: PREFLIGHT
Source: $($script:SourcePath)
Resolved volume: $($script:VolumeFullName)
Volume exists: $($script:VolumeExists)
Backup root (for Execute): $($script:BackupRootPath)
Runtime ownership target: uid=$RuntimeUid gid=$RuntimeGid (backend USER batax)
Host DB preserved: yes
Re-embed: never
Collection recreate: never

Post-migration verification (AFTER -Execute and compose up):
  docker compose up -d backend
  docker compose exec backend python -m scripts.check_vector_store --require-complete

Execute command:
  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\init_chroma_volume.ps1 -Execute
"@
  Write-Ok 'Preflight completed. No volumes were modified.'
  exit 0
}

# ---------------------------------------------------------------------------
# EXECUTE
# ---------------------------------------------------------------------------
Write-Step 'CREATE TIMESTAMPED BACKUP (host preserved)'
Assert-NonEmpty -Name 'VolumeFullName' -Value $script:VolumeFullName
Assert-NonEmpty -Name 'SourcePath' -Value $script:SourcePath
Assert-NonEmpty -Name 'SqliteSha256' -Value $script:SqliteSha256

$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$backupPath = Join-Path $script:BackupRootPath ('chroma_backup_{0}' -f $stamp)
if (Test-Path -LiteralPath $backupPath) {
  throw "Backup path already exists (refusing overwrite): $backupPath"
}
New-Item -ItemType Directory -Force -Path $backupPath | Out-Null

$robolog = Join-Path $env:TEMP ('batax_robocopy_{0}.log' -f $stamp)
$prevEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
& robocopy $script:SourcePath $backupPath /E /COPY:DAT /R:2 /W:2 /NFL /NDL /NP /TEE /LOG:$robolog
$roboCode = $LASTEXITCODE
$ErrorActionPreference = $prevEap
# Robocopy: 0-7 nonfatal success; >=8 failure
Assert-NativeSuccess -CommandName 'robocopy' -ExitCode $roboCode -AllowedExitCodes @(0, 1, 2, 3, 4, 5, 6, 7)
Write-Ok "Robocopy exit=$roboCode; backup=$backupPath; log=$robolog"

Write-Step 'Verify backup inventory matches source SHA-256'
$backupInventory = Get-FileInventory -RootPath $backupPath
Compare-Inventories -Left $script:SourceInventory -Right $backupInventory -LeftLabel 'source' -RightLabel 'backup'
Write-Ok ("Backup verified: {0} files; hashes match source." -f $backupInventory.Count)

Write-Step 'Create empty destination volume if needed'
if (-not $script:VolumeExists) {
  Invoke-Docker -ArgumentList @('volume', 'create', $script:VolumeFullName) | Out-Null
  Write-Ok "Created volume $($script:VolumeFullName)"
}
else {
  $probe = Test-VolumePopulated -VolumeName $script:VolumeFullName
  if ($probe.Populated) {
    throw 'Destination became populated before copy; aborting without overwriting.'
  }
}

Write-Step 'Copy source into volume via temporary alpine container'
# Bash script is single-quoted content written to a file (no PowerShell $(...) evaluation).
$copyBash = @'
set -eu
RUNTIME_UID="${RUNTIME_UID:-10001}"
RUNTIME_GID="${RUNTIME_GID:-10001}"

dest_pre=$(find /dest -mindepth 1 -maxdepth 1 | wc -l | tr -d " ")
echo "dest_pre=$dest_pre"
if [ "$dest_pre" != "0" ]; then
  echo "REFUSING_NONEMPTY_DEST"
  exit 20
fi

mkdir -p /dest
rm -rf /work/stage
mkdir -p /work/stage
cp -a /src/. /work/stage/

staged=$(find /work/stage -type f | wc -l | tr -d " ")
echo "staged_files=$staged"
if [ "$staged" -lt 1 ]; then
  echo "EMPTY_STAGE"
  exit 21
fi

cp -a /work/stage/. /dest/
chown -R "$RUNTIME_UID:$RUNTIME_GID" /dest

dest_files=$(find /dest -type f | wc -l | tr -d " ")
echo "dest_files=$dest_files"
if [ ! -f /dest/chroma.sqlite3 ]; then
  echo "MISSING_SQLITE"
  exit 22
fi
dest_sqlite_sha=$(sha256sum /dest/chroma.sqlite3 | awk '{print $1}')
echo "dest_sqlite_sha=$dest_sqlite_sha"
echo COPY_COMPLETE
'@

$copyScriptPath = New-TempBashScript -Content $copyBash
try {
  Assert-NonEmpty -Name 'VolumeFullName' -Value $script:VolumeFullName
  Assert-NonEmpty -Name 'SourcePath' -Value $script:SourcePath

  $destSpec = '{0}:/dest' -f $script:VolumeFullName
  $srcSpec = '{0}:/src:ro' -f $script:SourcePath
  $scriptSpec = '{0}:/migrate.sh:ro' -f $copyScriptPath

  # Guard against empty mount sections like ":/dest"
  if ($destSpec -match '^:') { throw "Invalid destination mount spec: $destSpec" }
  if ($srcSpec -match '^:') { throw "Invalid source mount spec: $srcSpec" }

  $prevEap = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  $copyOutput = & docker run --rm `
    --volume $destSpec `
    --volume $srcSpec `
    --volume $scriptSpec `
    --workdir /work `
    -e ("RUNTIME_UID={0}" -f $RuntimeUid) `
    -e ("RUNTIME_GID={0}" -f $RuntimeGid) `
    alpine:3.20 `
    sh /migrate.sh 2>&1
  $copyCode = $LASTEXITCODE
  $ErrorActionPreference = $prevEap
}
finally {
  Remove-Item -LiteralPath $copyScriptPath -Force -ErrorAction SilentlyContinue
}

Write-Host ($copyOutput | Out-String)
if ($copyCode -ne 0) {
  throw "Volume copy failed with exit code $copyCode. Treat destination as incomplete; do not start backend against it until inspected."
}
$copyText = ($copyOutput | Out-String)
if ($copyText -notmatch 'COPY_COMPLETE') {
  throw 'Copy container finished without COPY_COMPLETE marker. Treating as failed/partial.'
}

$destShaLine = @($copyOutput | Where-Object { $_ -match '^dest_sqlite_sha=' } | Select-Object -Last 1)
if (-not $destShaLine -or [string]::IsNullOrWhiteSpace([string]$destShaLine[0])) {
  throw 'Missing destination sqlite sha from copy output.'
}
$destSha = ([string]$destShaLine[0] -split '=', 2)[1].Trim()
if ($destSha -ne $script:SqliteSha256) {
  throw "Destination chroma.sqlite3 sha256 mismatch. source=$($script:SqliteSha256) dest=$destSha"
}

$destFilesLine = @($copyOutput | Where-Object { $_ -match '^dest_files=' } | Select-Object -Last 1)
if (-not $destFilesLine) {
  throw 'Missing destination file count from copy output.'
}
$destFiles = [int](([string]$destFilesLine[0] -split '=', 2)[1])
if ($destFiles -ne $script:SourceInventory.Count) {
  throw "Destination file count $destFiles does not match source $($script:SourceInventory.Count)."
}
Write-Ok 'Copy verified: file count and chroma.sqlite3 SHA-256 match source.'

Write-Step 'COPY PHASE FINISHED - containerized collection NOT yet verified'
Write-Host @"
Host database preserved at: $($script:SourcePath)
Timestamped backup verified at: $backupPath
Docker volume updated: $($script:VolumeFullName)
Ownership applied for runtime user uid=$RuntimeUid gid=$RuntimeGid

IMPORTANT: Do NOT claim migration success until verification passes:

  cd "$($script:RepoRoot)"
  docker compose up -d backend
  docker compose exec backend python -m scripts.check_vector_store --require-complete

Expect stored=$ExpectedRecordCount, missing=0, status=COMPLETED, dims=4096, cosine,
unchanged dataset/query fingerprints, unchanged collection/model.
"@
exit 0
