# Gets a newer version and installs it. Your settings stay.
# Update.bat runs it without options. The helper program runs it with -Auto, for the automatic updates:
#   -Auto check     looks on GitHub, downloads a newer version and checks it
#   -Auto install   installs what was downloaded. With -Ask, Windows may ask for permission
param(
    [switch]$Yes,
    [ValidateSet('check', 'install')][string]$Auto,
    [switch]$Ask,
    [string]$Source          # only for tests: a web folder with version.txt and main.zip
)
. (Join-Path $PSScriptRoot 'common.ps1')
. (Join-Path $PSScriptRoot 'package.ps1')
$Folder   = Split-Path $PSScriptRoot
$ReadyDir = Join-Path $UpdateDir 'ready'
$LogFile  = Join-Path $UpdateDir 'update.log'

function Get-DownloadsFolder {
    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders'
    $path = Get-RegValue $key '{374DE290-123F-4565-9164-39C4925E467B}'
    if ($path) { return [Environment]::ExpandEnvironmentVariables($path) }
    return Join-Path $env:USERPROFILE 'Downloads'
}

function Get-ZipVersion([string]$Path) {
    # The version inside the zip, or nothing if it is not a NebulaMapper taskbar zip
    $zip = $null
    try {
        $zip = [IO.Compression.ZipFile]::OpenRead($Path)
        # The zip from GitHub has another folder name inside than ours, so any name is fine
        $entry = $zip.Entries | Where-Object { $_.FullName -match '^[^/\\]+/files/version\.txt$' } | Select-Object -First 1
        if (-not $entry -or -not $zip.GetEntry($entry.FullName.Replace('version.txt', 'LibraryPatch.cs'))) { return $null }
        $reader = New-Object IO.StreamReader($entry.Open())
        try { return [version]$reader.ReadToEnd().Trim() } finally { $reader.Dispose() }
    }
    catch { return $null }   # unfinished download, or not a zip
    finally { if ($zip) { $zip.Dispose() } }
}

function Get-File([string]$Url, [string]$To) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -Uri $Url -OutFile $To -UseBasicParsing -TimeoutSec 300
}

function Get-OnlineVersion {
    $url = if ($Source) { "$Source/version.txt" } else { "https://raw.githubusercontent.com/$(Get-Repo)/main/files/version.txt" }
    $file = Join-Path $UpdateDir 'online.txt'
    Get-File $url $file
    $text = ([IO.File]::ReadAllText($file)).Trim()
    Remove-Item -LiteralPath $file -Force
    if ($text -notmatch '^\d{1,4}(\.\d{1,4}){1,3}$') { throw 'The version number on GitHub is not readable.' }
    return [version]$text
}

function Expand-Package([string]$Zip, [bool]$Online) {
    # Unpacks it, checks every file and returns the folder. Throws if it is not complete.
    $temp = Join-Path $UpdateDir 'unpacked'
    if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Recurse -Force }
    [IO.Compression.ZipFile]::ExtractToDirectory($Zip, $temp)
    $root = @(Get-ChildItem -LiteralPath $temp -Directory -Force | Where-Object { Get-FolderVersion $_.FullName }) | Select-Object -First 1
    if (-not $root) { throw 'The download has no taskbar in it.' }
    $check = Test-Package $root.FullName
    if ($check.Missing) { throw "The new version is not complete yet. Missing: $(($check.Missing | Select-Object -First 3) -join ', ')" }
    $note = Join-Path $UpdateDir 'waiting.txt'
    if ($Online -and $check.Changed) {
        # Files that differ from the list were edited by hand on GitHub, or an upload is still going on.
        # So wait until nothing has changed for an hour.
        $now = $check.Changed -join '|'
        $old = if (Test-Path -LiteralPath $note) { [IO.File]::ReadAllText($note) } else { '' }
        if ($old -ne $now) {
            [IO.File]::WriteAllText($note, $now)
            throw 'The new version is still being changed on GitHub. It is used when nothing has changed for an hour.'
        }
        if (((Get-Date) - (Get-Item -LiteralPath $note).LastWriteTime).TotalMinutes -lt 60) { throw 'The new version is still being changed on GitHub. It is used when nothing has changed for an hour.' }
    }
    else { Remove-Item -LiteralPath $note -Force -ErrorAction SilentlyContinue }
    return $root.FullName
}

function Get-OnlinePackage {
    # Downloads the newest version and returns its folder
    $url = if ($Source) { "$Source/main.zip" } else { "https://github.com/$(Get-Repo)/archive/refs/heads/main.zip" }
    $zip = Join-Path $UpdateDir 'download.zip'
    try { Get-File $url $zip; return Expand-Package $zip $true }
    finally { Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue }
}

function Write-UpdateState([string]$State, $Version, [string]$Text) {
    # Read by the helper program and by the settings app
    $lines = "state=$State", "version=$Version", "checked=$((Get-Date).ToString('yyyy-MM-dd HH:mm', [Globalization.CultureInfo]::InvariantCulture))", "text=$($Text -replace '\s+', ' ')"
    [IO.File]::WriteAllText((Join-Path $UpdateDir 'state.txt'), (($lines -join "`r`n") + "`r`n"))
    [IO.File]::AppendAllText($LogFile, "$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) $State $Version $Text`r`n")
}

function Test-PartsGone {
    # YASB has an updater of its own, and that puts its own files back. Then our apps are gone until we are installed
    # again. Tried only once for each state of its files, so that a PC where it can't work isn't bothered every day.
    $yasb = Get-Yasb
    $library = Get-YasbLibrary $yasb
    if (-not $library -or -not (Test-KnownYasb $yasb)) { return $false }
    Initialize-LibraryPatch
    if ([NebulaTaskbar.LibraryPatch]::IsPatched($library)) { return $false }
    $file = Get-Item -LiteralPath $library
    $now = "$($yasb.Version) $($file.Length) $($file.LastWriteTimeUtc.Ticks) $(Get-MyVersion)"
    $note = Join-Path $UpdateDir 'parts.txt'
    if ((Test-Path -LiteralPath $note) -and [IO.File]::ReadAllText($note) -eq $now) { return $false }
    $script:PartsNow = $now
    return $true
}

function Get-MyVersion {
    # What is installed. This folder can be older, when automatic updates came after it.
    $a = Get-FolderVersion $Folder
    $b = Get-FolderVersion $AppDir
    if ($b -and $b -gt $a) { return $b }
    return $a
}

function Invoke-Installer([string]$From) {
    # The installer of that version, in a process of its own. Returns its exit code.
    # Its output goes to a file and not through a pipe, because the bar it starts would keep a pipe open.
    $list = "-NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $From 'files/install.ps1')`" -Auto"
    if ($Ask) { $list += ' -Ask' }
    $said = Join-Path $UpdateDir 'install.log'
    $p = Start-Process -FilePath (Get-Process -Id $PID).Path -ArgumentList $list -NoNewWindow -PassThru -RedirectStandardOutput $said
    $null = $p.Handle   # without this, Windows PowerShell forgets the exit code
    $code = if ($p.WaitForExit(900000)) { $p.ExitCode } else { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; 99 }
    try { [IO.File]::AppendAllText($LogFile, [IO.File]::ReadAllText($said)) } catch { }   # still in use, then it stays in install.log
    return $code
}

function Get-Tries($Version) {
    # How often installing this version went wrong
    $file = Join-Path $UpdateDir 'tries.txt'
    if ((Test-Path -LiteralPath $file) -and ([IO.File]::ReadAllText($file)) -match "^$([regex]::Escape("$Version")) (\d+)") { return [int]$Matches[1] }
    return 0
}

New-Item -ItemType Directory -Force -Path $UpdateDir | Out-Null
# Never two updates at the same time
$lock = $null
try { $lock = [IO.File]::Open((Join-Path $UpdateDir 'lock'), 'OpenOrCreate', 'ReadWrite', 'None') }
catch { if ($Auto) { exit 0 }; Note 'An update is running already. Wait a minute, then try again.'; exit 1 }
if ((Test-Path -LiteralPath $LogFile) -and (Get-Item -LiteralPath $LogFile).Length -gt 200KB) { Remove-Item -LiteralPath $LogFile -Force }
Add-Type -AssemblyName System.IO.Compression.FileSystem

# ---- Automatic: no questions, everything goes to update.log ----

if ($Auto) {
    if (-not (Test-Path -LiteralPath $StateFile)) { exit 0 }   # uninstalled in the meantime
    $mine = Get-MyVersion
    $version = $null
    try {
        if ($Auto -eq 'check') {
            $version = Get-OnlineVersion
            if ($version -le $mine -and (Test-PartsGone)) {
                Write-UpdateState 'ready' $mine 'YASB was updated, so our parts are put back.'
                exit 0
            }
            if ($version -le $mine) {
                Remove-Item -LiteralPath $ReadyDir -Recurse -Force -ErrorAction SilentlyContinue
                Write-UpdateState 'current' $mine ''
                exit 0
            }
            if ((Get-FolderVersion $ReadyDir) -ne $version -or (Test-Package $ReadyDir).Missing) {
                $from = Get-OnlinePackage
                $version = Get-FolderVersion $from
                if ($version -le $mine) { Write-UpdateState 'current' $mine ''; exit 0 }
                if (Test-Path -LiteralPath $ReadyDir) { Remove-Item -LiteralPath $ReadyDir -Recurse -Force }
                Move-Item -LiteralPath $from -Destination $ReadyDir
                Remove-Item -LiteralPath (Join-Path $UpdateDir 'unpacked') -Recurse -Force -ErrorAction SilentlyContinue
            }
            if ((Get-Tries $version) -ge 2) { Write-UpdateState 'stopped' $version 'Installing it did not work twice, so it is not tried again by itself. Run Update.bat, or wait for the next version.' }
            elseif ((Get-Tries $version) -eq 1 -and ((Get-Date) - (Get-Item -LiteralPath (Join-Path $UpdateDir 'tries.txt')).LastWriteTime).TotalHours -lt 12) {
                Write-UpdateState 'waiting' $version 'Installing it did not work the first time. It is tried once more later today.'
            }
            else { Write-UpdateState 'ready' $version '' }
            exit 0
        }

        $version = Get-FolderVersion $ReadyDir
        if ((-not $version -or $version -le $mine) -and (Test-PartsGone)) {
            [IO.File]::WriteAllText((Join-Path $UpdateDir 'parts.txt'), $PartsNow)
            $code = Invoke-Installer $AppDir
            if ($code -eq 5) {
                Remove-Item -LiteralPath (Join-Path $UpdateDir 'parts.txt') -Force
                Write-UpdateState 'ask' $mine 'YASB was updated. Windows has to ask for your permission to put our parts back.'
                exit 0
            }
            if ($code -ne 0) { throw "YASB was updated, and our parts could not be put back (code $code). Run Update.bat." }
            Write-UpdateState 'installed' $mine ''
            exit 0
        }
        if (-not $version -or $version -le $mine) { Write-UpdateState 'current' $mine ''; exit 0 }
        if ((Test-Package $ReadyDir).Missing) { Remove-Item -LiteralPath $ReadyDir -Recurse -Force; throw 'The downloaded files are damaged. They will be downloaded again.' }
        $tries = (Get-Tries $version) + 1
        # Written down first, so that a crash or power cut counts too
        [IO.File]::WriteAllText((Join-Path $UpdateDir 'tries.txt'), "$version $tries")
        $code = Invoke-Installer $ReadyDir
        if ($code -eq 5) {
            Remove-Item -LiteralPath (Join-Path $UpdateDir 'tries.txt') -Force
            Write-UpdateState 'ask' $version 'Windows has to ask for your permission for this one.'
            exit 0
        }
        if ($code -ne 0) {
            [IO.File]::AppendAllText($LogFile, "$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) code $code, going back to $mine`r`n")
            $back = Invoke-Installer $AppDir
            throw $(if ($back -eq 0) { "Version $version did not work, so you still have $mine." } else { "Version $version did not work (code $code), and neither did going back to $mine (code $back). Run Update.bat." })
        }
        Remove-Item -LiteralPath (Join-Path $UpdateDir 'tries.txt') -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $ReadyDir -Recurse -Force -ErrorAction SilentlyContinue
        Write-UpdateState 'installed' $version ''
        exit 0
    }
    catch {
        $state = if ($Auto -eq 'install' -and (Get-Tries $version) -ge 2) { 'stopped' } else { 'failed' }
        Write-UpdateState $state $version $_.Exception.Message
        exit 1
    }
}

# ---- Update.bat ----

try {
    Write-Host ''
    Write-Host 'Updating NebulaMapper Taskbar' -ForegroundColor Magenta
    Write-Host ''
    $mine = Get-FolderVersion $Folder

    # A zip you downloaded yourself
    $best = $null
    $places = @((Split-Path $Folder), $Folder, (Get-DownloadsFolder)) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -Unique
    foreach ($place in $places) {
        foreach ($file in @(Get-ChildItem -LiteralPath $place -Filter 'nebula-taskbar*.zip' -File -ErrorAction SilentlyContinue)) {
            $v = Get-ZipVersion $file.FullName
            if ($v -and $v -gt $mine -and (-not $best -or $v -gt $best.Version)) { $best = @{ Version = $v; Path = $file.FullName; Name = $file.FullName } }
        }
    }
    # Or the newest one on GitHub
    $online = $true
    try {
        $v = Get-OnlineVersion
        if ($v -gt $mine -and (-not $best -or $v -gt $best.Version)) { $best = @{ Version = $v; Path = ''; Name = "github.com/$(Get-Repo)" } }
    }
    catch { $online = $false; Note "GitHub could not be checked: $($_.Exception.Message)" }

    if ($best) {
        Say "Found version $($best.Version): $($best.Name)"
        $answer = if ($Yes) { '' } else { Read-Host '  Press Enter to use it, or type N to skip it' }
        if ($answer -notmatch '^\s*n') {
            if (-not $best.Path) { Say 'Downloading it...' }
            $from = if ($best.Path) { Expand-Package $best.Path $false } else { Get-OnlinePackage }
            $old = Read-Manifest $Folder
            Get-ChildItem -LiteralPath $from -Force | Copy-Item -Destination $Folder -Recurse -Force
            # Files of the old version that the new one does not have
            $new = Read-Manifest $Folder
            foreach ($f in @($old.Keys)) { if (-not $new.ContainsKey($f)) { Remove-Item -LiteralPath (Join-Path $Folder $f) -Force -ErrorAction SilentlyContinue } }
            Remove-Item -LiteralPath (Join-Path $UpdateDir 'unpacked') -Recurse -Force -ErrorAction SilentlyContinue
            Say 'Unpacked, and all files are fine.'
        }
    }
    else {
        Say $(if ($online) { "You have the newest version ($(Get-MyVersion))." } else { "No newer zip found, so version $(Get-MyVersion) is used." })
        Say 'It is set up again now, which also repairs it.'
    }
}
catch {
    Write-Host ''
    Write-Host "Stopped: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

& (Join-Path $PSScriptRoot 'install.ps1')
$code = $LASTEXITCODE
if ($code -eq 0) {
    foreach ($f in 'ready', 'tries.txt') { Remove-Item -LiteralPath (Join-Path $UpdateDir $f) -Recurse -Force -ErrorAction SilentlyContinue }
    try { Write-UpdateState 'current' (Get-MyVersion) '' } catch { }
}
exit $code
