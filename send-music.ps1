<#
.SYNOPSIS
  Copies MP3 files from a local folder to an Android phone connected by USB (MTP),
  using only built-in Windows components. No ADB, no developer mode, no installs.

.PARAMETER Source
  Folder on the PC containing the MP3 files.
  Default: the youtube_downloader_output folder inside your Downloads folder
  (where youtube_downloader.py moves the songs). You are not prompted for it;
  pass -Source to use a different folder.

.PARAMETER DestFolder
  Folder on the phone to copy into, relative to the storage root. Created if missing.
  Default: Music   (use "Music\Album" for a nested folder)

.PARAMETER DetectTimeoutSeconds
  After this many seconds without a new device, print a reminder. The script keeps
  waiting for the phone after that (there is no time limit). Default: 120

.PARAMETER CopyTimeoutSeconds
  How long to wait for each file to finish copying. Default: 180

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\send-music.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\send-music.ps1 -Source "C:\Users\me\Music\Mixes" -DestFolder "Music\Mixes"
#>
param(
    [string]$Source = "",
    [string]$DestFolder = "Music",
    [int]$DetectTimeoutSeconds = 120,
    [int]$CopyTimeoutSeconds = 180
)

$ErrorActionPreference = "Stop"

# ---------- Choose source folder ----------
$OutputFolderName = "youtube_downloader_output"
$shell = New-Object -ComObject Shell.Application

$downloadsPath = $null
try { $downloadsPath = $shell.NameSpace('shell:Downloads').Self.Path } catch { }
if (-not $downloadsPath) { $downloadsPath = Join-Path $env:USERPROFILE 'Downloads' }
$defaultPath = Join-Path $downloadsPath $OutputFolderName

# No prompt: pass -Source to send a different folder, otherwise the default above is used.
if ([string]::IsNullOrWhiteSpace($Source)) {
    $Source = $defaultPath
} else {
    $Source = $Source.Trim().Trim('"')
}
Write-Host ""
Write-Host "Music folder to send: $Source" -ForegroundColor Cyan

# ---------- Validate source ----------
if (-not (Test-Path $Source -PathType Container)) {
    throw "Source folder '$Source' not found. (If you meant the default, run youtube_downloader.py first, or pass -Source with another folder.)"
}
$files = @(Get-ChildItem $Source -Filter *.mp3 -File)
if ($files.Count -eq 0) {
    throw "No .mp3 files found in '$Source'."
}
Write-Host "Found $($files.Count) MP3 file(s) in '$Source'."

# ---------- Detect the phone ----------
$thisPC = $shell.NameSpace(17)   # "This PC"

# Snapshot BEFORE the phone is plugged in
$before = @($thisPC.Items() | ForEach-Object { $_.Path })

Write-Host ""
Write-Host "Make sure the phone is UNPLUGGED. Then plug it in now," -ForegroundColor Yellow
Write-Host "unlock it, and set USB mode to 'File transfer'..." -ForegroundColor Yellow

# Wait as long as it takes: the user may have walked away while the songs downloaded.
$phone = $null
for ($t = 0; -not $phone; $t++) {
    Start-Sleep -Seconds 1
    $phone = $thisPC.Items() | Where-Object {
        $before -notcontains $_.Path -and $_.Path -notmatch '^[A-Za-z]:\\'
    } | Select-Object -First 1
    if (-not $phone -and $t + 1 -eq $DetectTimeoutSeconds) {
        Write-Host ""
        Write-Host "No new device detected after $DetectTimeoutSeconds seconds. Still waiting..." -ForegroundColor Yellow
        Write-Host "Plug in the phone, unlock it and set USB mode to 'File transfer'." -ForegroundColor Yellow
        Write-Host "(If it was already plugged in, unplug it and plug it in again.)" -ForegroundColor Yellow
    }
}
Write-Host "Detected device: $($phone.Name)" -ForegroundColor Green

# ---------- Wait for storage to become available (phone must be unlocked) ----------
$storages = @()
for ($t = 0; $t -lt 60; $t++) {
    $storages = @($phone.GetFolder.Items())
    if ($storages.Count -gt 0) { break }
    if ($t -eq 5) { Write-Host "Waiting for storage... is the phone unlocked and in File transfer mode?" }
    Start-Sleep -Seconds 1
}
if ($storages.Count -eq 0) {
    throw "Phone storage not accessible. Unlock the phone and choose 'File transfer' in the USB notification."
}

# ---------- Pick the storage volume ----------
if ($storages.Count -eq 1) {
    $storage = $storages[0]
} else {
    Write-Host ""
    Write-Host "Multiple storage volumes found:"
    for ($i = 0; $i -lt $storages.Count; $i++) {
        Write-Host "  [$i] $($storages[$i].Name)"
    }
    $choice = Read-Host "Enter the number to use"
    if ($choice -notmatch '^\d+$' -or [int]$choice -ge $storages.Count) {
        throw "Invalid selection."
    }
    $storage = $storages[[int]$choice]
}
Write-Host "Using storage: $($storage.Name)"

# ---------- Walk to (or create) the destination folder ----------
$dest = $storage.GetFolder
foreach ($part in ($DestFolder -split '[\\/]' | Where-Object { $_ })) {
    $item = $dest.Items() | Where-Object { $_.Name -eq $part } | Select-Object -First 1
    if (-not $item) {
        Write-Host "Creating folder '$part' on phone..."
        $dest.NewFolder($part)
        for ($t = 0; $t -lt 10 -and -not $item; $t++) {
            Start-Sleep -Milliseconds 500
            $item = $dest.Items() | Where-Object { $_.Name -eq $part } | Select-Object -First 1
        }
        if (-not $item) { throw "Could not create folder '$part' on the phone." }
    }
    $dest = $item.GetFolder
}

# ---------- Names already on the phone ----------
$existing = @{}
foreach ($i in $dest.Items()) {
    $existing[$i.Name] = $true
    $existing[[IO.Path]::GetFileNameWithoutExtension($i.Name)] = $true
}

# ---------- Copy ----------
$copied  = 0
$skipped = 0
$failed  = @()

foreach ($f in $files) {
    if ($existing.ContainsKey($f.Name) -or $existing.ContainsKey($f.BaseName)) {
        Write-Host "Skip   $($f.Name)  (already on phone)"
        $skipped++
        continue
    }

    Write-Host "Copy   $($f.Name)"
    # 0x10 = respond "yes to all", 0x04 = no progress UI (Windows may ignore these on MTP)
    $dest.CopyHere($f.FullName, 0x14)

    # Wait until the file shows up on the phone with the expected size
    $ok = $false
    for ($t = 0; $t -lt $CopyTimeoutSeconds; $t++) {
        Start-Sleep -Seconds 1
        $item = $dest.ParseName($f.Name)
        if ($item) {
            $size = [int64]$item.Size
            if ($size -eq $f.Length -or $size -eq 0) {
                # size 0 means the device didn't report a size; accept presence
                $ok = $true
                break
            }
        }
    }

    if ($ok) {
        $copied++
    } else {
        Write-Warning "Could not confirm '$($f.Name)' arrived intact."
        $failed += $f.Name
    }
}

# ---------- Summary ----------
Write-Host ""
Write-Host "Done. Copied: $copied   Skipped: $skipped   Unconfirmed: $($failed.Count)" -ForegroundColor Cyan
if ($failed.Count -gt 0) {
    Write-Host "Check these files on the phone:"
    $failed | ForEach-Object { Write-Host "  - $_" }
    exit 1
}