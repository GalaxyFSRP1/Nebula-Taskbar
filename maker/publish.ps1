# For the owner of the project: puts this folder on GitHub as one change, so that everybody gets it as an update.
# Others don't need this. GitHub refuses it without the owner's sign-in.
param(
    [string]$Version,      # the new version number, instead of being asked
    [string]$What,         # what changed, instead of being asked
    [string]$Remote        # only for tests: another address to publish to
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Folder = Split-Path $PSScriptRoot
. (Join-Path $Folder 'files/package.ps1')

function Say([string]$Text) { Write-Host "  $Text" }

function Find-Git {
    $found = Get-Command git -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($found) { return $found.Source }
    foreach ($p in $env:ProgramFiles, "$env:LOCALAPPDATA\Programs") {
        if ($p -and (Test-Path -LiteralPath "$p\Git\cmd\git.exe")) { return "$p\Git\cmd\git.exe" }
    }
    return $null
}

function Invoke-Git {
    # Runs git in the working copy. Its messages go to $script:GitSaid; throws when it fails, unless -May is given.
    param([string[]]$Do, [switch]$May)
    $ErrorActionPreference = 'Continue'
    $script:GitSaid = @(& $Git -C $Copy -c core.autocrlf=false -c core.safecrlf=false -c core.longpaths=true @Do 2>&1 | ForEach-Object { "$_" })
    if ($LASTEXITCODE -ne 0 -and -not $May) { throw "Git: $(($script:GitSaid | Select-Object -Last 3) -join ' ')" }
    return $LASTEXITCODE -eq 0
}

function Get-Files([string]$Root) {
    # Only what belongs to the project, so that other files you keep in this folder never become public
    $base = (Get-Item -LiteralPath $Root -Force).FullName.TrimEnd('\', '/')
    return @(Get-ChildItem -LiteralPath $base -Recurse -File -Force | ForEach-Object { $_.FullName.Substring($base.Length + 1).Replace('\', '/') } | Where-Object {
        $_ -match '^(files|maker)/' -or $_ -match '^[^/]+\.bat$' -or $_ -match '^preview-\w+\.jpg$' -or $_ -in 'README.md', 'README.txt', 'CHANGELOG.txt', 'LICENSE', '.gitattributes'
    })
}

try {
    Write-Host ''
    Write-Host "Publishing to github.com/$(Get-Repo)" -ForegroundColor Magenta
    Write-Host ''
    $mine = Get-FolderVersion $Folder
    if (-not $mine) { throw 'files\version.txt has no version number.' }

    $Git = Find-Git
    if (-not $Git) {
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw 'Git is missing. Get it from https://git-scm.com/download/win, then run this again.' }
        $answer = Read-Host '  This needs Git, a free program that uploads to GitHub. Press Enter to install it, or type N'
        if ($answer -match '^\s*n') { throw 'Nothing was published.' }
        & winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements | Out-Host
        $Git = Find-Git
        if (-not $Git) { throw 'Git was not installed. Get it from https://git-scm.com/download/win, then run this again.' }
    }

    # A fresh copy of what is on GitHub now
    $Copy = Join-Path ([IO.Path]::GetTempPath()) ('nebula-publish-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $Copy | Out-Null
    if (-not $Remote) { $Remote = "https://github.com/$(Get-Repo).git" }
    Say 'Looking at what is on GitHub now...'
    [void](Invoke-Git 'init', '-q')
    [void](Invoke-Git 'remote', 'add', 'origin', $Remote)
    [void](Invoke-Git 'fetch', '-q', '--depth', '1', 'origin', 'main')
    [void](Invoke-Git 'checkout', '-q', '-B', 'main', 'origin/main')
    $online = Get-FolderVersion $Copy
    $last = Read-Manifest $Copy      # how the files were when they were published last time

    # Files that somebody changed on the GitHub page since then, and that you did not change here, stay as they are there
    $kept = @()
    foreach ($f in @($last.Keys)) {
        $there = Join-Path $Copy $f; $here = Join-Path $Folder $f
        if ((Test-Path -LiteralPath $there) -and (Test-Path -LiteralPath $here) -and $f -notin 'files/version.txt', 'CHANGELOG.txt') {
            if ((Get-Sha256 $there) -ne $last[$f] -and (Get-Sha256 $here) -eq $last[$f]) { $kept += $f }
        }
    }
    # The page of the project is yours to edit on GitHub
    $page = Join-Path $Copy 'README.md'
    if ($online -and (Test-Path -LiteralPath $page)) { $kept += 'README.md' }
    foreach ($f in $kept) { if ($f -ne 'README.md') { Say "$f was changed on GitHub, so that one stays." } }

    $new = Get-Files $Folder | Where-Object { $_ -notin $kept -and $_ -ne 'files/manifest.txt' }
    # Files that belonged to the last version and are not in this one
    foreach ($f in @($last.Keys)) { if (-not (Test-Path -LiteralPath (Join-Path $Folder $f))) { Remove-Item -LiteralPath (Join-Path $Copy $f) -Force -ErrorAction SilentlyContinue } }
    foreach ($f in $new) {
        $to = Join-Path $Copy $f
        New-Item -ItemType Directory -Force -Path (Split-Path $to) | Out-Null
        Copy-Item -LiteralPath (Join-Path $Folder $f) -Destination $to -Force
    }
    [void](Invoke-Git 'add', '-A')
    [void](Invoke-Git 'status', '--porcelain')
    if (-not $GitSaid) { Say "GitHub already has exactly this (version $online)."; exit 0 }

    # People only get an update when the version number goes up
    if ($online -and $mine -le $online) {
        $next = [version]"$($online.Major).$($online.Minor + 1)"
        Say "GitHub has version $online. A new number is what tells everyone's PC to update."
        if (-not $Version) { $Version = Read-Host "  New version number (Enter for $next)" }
        if (-not $Version) { $Version = "$next" }
        if ($Version -notmatch '^\d{1,4}(\.\d{1,4}){1,3}$' -or [version]$Version -le $online) { throw "The number has to be higher than $online, like $next." }
        if (-not $What) { $What = Read-Host '  What changed, in one line' }
        if (-not $What) { $What = 'Small fixes.' }
        $log = Join-Path $Copy 'CHANGELOG.txt'
        $text = [IO.File]::ReadAllText($log)
        $at = [regex]::Match($text, '(?m)^\d+\.\d+').Index
        $text = $text.Insert($at, "$Version`r`n- $($What.Trim())`r`n`r`n")
        [IO.File]::WriteAllText($log, $text)
        [IO.File]::WriteAllText((Join-Path $Copy 'files/version.txt'), "$Version`r`n")
        $mine = [version]$Version
    }
    Write-Manifest $Copy
    $check = Test-Package $Copy
    if ($check.Missing) { throw "This version would not work for others: $($check.Missing -join ', ')" }

    [void](Invoke-Git 'add', '-A')
    $owner = (Get-Repo).Split('/')[0]
    # GitHub's own no-reply address, so that your e-mail address does not become public
    [void](Invoke-Git '-c', "user.name=$owner", '-c', "user.email=$owner@users.noreply.github.com", 'commit', '-q', '-m', "Version $mine")
    Say 'Uploading. The first time, a window asks you to sign in to GitHub.'
    if (-not (Invoke-Git 'push', 'origin', 'main' -May)) { throw "GitHub did not take it. $(($GitSaid | Select-Object -Last 3) -join ' ')" }

    # Your folder gets the same number, list and changes
    foreach ($f in @('files/version.txt', 'files/manifest.txt', 'CHANGELOG.txt') + @($kept | Where-Object { $_ -ne 'README.md' })) { Copy-Item -LiteralPath (Join-Path $Copy $f) -Destination (Join-Path $Folder $f) -Force }
    Write-Host ''
    Write-Host "Done. Version $mine is online." -ForegroundColor Green
    Say 'PCs that have the taskbar look for updates every 3 hours and after signing in.'
    exit 0
}
catch {
    Write-Host ''
    Write-Host "Stopped: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
finally { if ($Copy -and (Test-Path -LiteralPath $Copy)) { Remove-Item -LiteralPath $Copy -Recurse -Force -ErrorAction SilentlyContinue } }
