# Shared by update.ps1 and maker\publish.ps1: where the taskbar lives on GitHub, and what belongs to one version of it.
$RepoFile = Join-Path $PSScriptRoot 'repo.txt'

function Get-Repo {
    # Like GalaxyFSRP1/Nebula-Taskbar
    $name = ([IO.File]::ReadAllText($RepoFile)).Trim()
    if ($name -notmatch '^[\w.-]+/[\w.-]+$') { throw 'files\repo.txt must hold a name like Owner/Project.' }
    return $name
}

function Get-FolderVersion([string]$Folder) {
    # The version of an unpacked taskbar folder, or nothing if it is not one
    $file = Join-Path $Folder 'files/version.txt'
    if (-not (Test-Path -LiteralPath $file)) { return $null }
    $text = ([IO.File]::ReadAllText($file)).Trim()
    if ($text -notmatch '^\d{1,4}(\.\d{1,4}){1,3}$') { return $null }
    return [version]$text
}

function Get-PackageFiles([string]$Folder) {
    # Everything the taskbar needs. The page on GitHub (README.md, pictures) can change without a new version.
    $root = (Get-Item -LiteralPath $Folder -Force).FullName.TrimEnd('\', '/')
    $found = @(Get-ChildItem -LiteralPath (Join-Path $root 'files') -Recurse -File -Force) + @(Get-ChildItem -LiteralPath $root -File -Force | Where-Object { $_.Extension -in '.bat', '.txt' })
    return @($found | ForEach-Object { $_.FullName.Substring($root.Length + 1).Replace('\', '/') } | Where-Object { $_ -ne 'files/manifest.txt' } | Sort-Object)
}

function Get-Sha256([string]$Path) { return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash }

function Write-Manifest([string]$Folder) {
    # A list of all files with their fingerprints. The updater uses it to see that nothing is missing or damaged.
    $lines = foreach ($f in Get-PackageFiles $Folder) { "$(Get-Sha256 (Join-Path $Folder $f))  $f" }
    [IO.File]::WriteAllText((Join-Path $Folder 'files/manifest.txt'), (($lines -join "`r`n") + "`r`n"))
}

function Read-Manifest([string]$Folder) {
    $list = @{}
    $file = Join-Path $Folder 'files/manifest.txt'
    if (Test-Path -LiteralPath $file) {
        foreach ($l in [IO.File]::ReadAllLines($file)) { if ($l -match '^([0-9A-F]{64})  (\S.*)$') { $list[$Matches[2]] = $Matches[1] } }
    }
    return $list
}

function Test-Package([string]$Folder) {
    # Missing: files that are not there, or scripts that cannot run. Changed: files that differ from the list.
    $missing = @(); $changed = @()
    $list = Read-Manifest $Folder
    if (-not $list.Count) { $missing += 'files/manifest.txt' }
    foreach ($f in @($list.Keys | Sort-Object)) {
        $path = Join-Path $Folder $f
        if (-not (Test-Path -LiteralPath $path)) { $missing += $f; continue }
        $now = Get-Sha256 $path
        if ($now -ne $list[$f]) { $changed += "$f $now" }
        if ($f -like '*.ps1') {
            $errors = $null; $tokens = $null
            [void][Management.Automation.Language.Parser]::ParseFile((Get-Item -LiteralPath $path).FullName, [ref]$tokens, [ref]$errors)
            if ($errors) { $missing += "$f (has an error in line $($errors[0].Extent.StartLineNumber))" }
        }
    }
    return [pscustomobject]@{ Missing = @($missing); Changed = @($changed) }
}
