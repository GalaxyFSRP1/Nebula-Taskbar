# Runs with admin rights, started by install.ps1 or uninstall.ps1. Changes one file, YASB's library.zip,
# for the app drawer, the app icons in the theme colors and the NebulaMapper apps. The original stays next to it
# and can be put back. The apps start with nebula.exe, which is a copy of yasb.exe.
param(
    [Parameter(Mandatory)][ValidateSet('apply', 'restore')][string]$Action,
    [Parameter(Mandatory)][string]$Library,
    [string]$Owner,               # the account that may change these files from now on, so that updates need no permission
    [string]$ProductCode          # with restore: also uninstall YASB, so that Windows asks for permission only once
)
$ErrorActionPreference = 'Stop'
$original = "$Library.original"
$temp = Join-Path ([IO.Path]::GetTempPath()) ('nebula-library-' + [guid]::NewGuid().ToString('N') + '.zip')
$folder = Split-Path (Split-Path $Library)
$apps = Join-Path $folder 'nebula.exe'
try {
    Add-Type -IgnoreWarnings -Path (Join-Path $PSScriptRoot 'LibraryPatch.cs')
    if ((Split-Path $Library -Leaf) -ne 'library.zip' -or -not (Test-Path -LiteralPath $Library)) { throw 'library.zip was not found.' }
    Get-Process -Name nebula -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    if ($Action -eq 'restore') { Remove-Item -LiteralPath $apps -Force -ErrorAction SilentlyContinue }
    if ($Action -eq 'apply') {
        # A library without our part is a fresh one, so any older copy next to it is out of date
        if (-not [NebulaTaskbar.LibraryPatch]::IsPatched($Library)) { Copy-Item -LiteralPath $Library -Destination $original -Force }
        elseif (-not (Test-Path -LiteralPath $original)) { throw 'the original library.zip is missing.' }
        $old = Get-Item -LiteralPath $original
        [NebulaTaskbar.LibraryPatch]::Apply($original, (Join-Path $PSScriptRoot 'patch'), $temp)
        Copy-Item -LiteralPath $temp -Destination $Library -Force
        Remove-Item -LiteralPath $temp -Force
        # Same dates as before, so that a later YASB installer still recognises the file as its own
        $new = Get-Item -LiteralPath $Library
        $new.LastWriteTimeUtc = $old.LastWriteTimeUtc
        $new.CreationTimeUtc = $old.LastWriteTimeUtc
        Copy-Item -LiteralPath (Join-Path $folder 'yasb.exe') -Destination $apps -Force
        if ($Owner) {
            # Without this, Windows asks for permission at every update. The rest of the YASB folder stays protected.
            try {
                $rule = New-Object Security.AccessControl.FileSystemAccessRule((New-Object Security.Principal.SecurityIdentifier($Owner)), 'Modify', 'Allow')
                foreach ($file in $Library, $original, $apps) {
                    $rights = [IO.File]::GetAccessControl($file)
                    $rights.AddAccessRule($rule)
                    [IO.File]::SetAccessControl($file, $rights)
                }
            }
            catch { }   # then updates ask
        }
    }
    elseif (Test-Path -LiteralPath $original) {
        if ([NebulaTaskbar.LibraryPatch]::IsPatched($Library)) { Copy-Item -LiteralPath $original -Destination $Library -Force }
        Remove-Item -LiteralPath $original -Force
    }
}
catch {
    Remove-Item -LiteralPath $temp -Force -ErrorAction SilentlyContinue
    if ($Action -eq 'apply') {
        # A copy that stopped halfway must not leave YASB broken
        try { if ((Test-Path -LiteralPath $original) -and -not [NebulaTaskbar.LibraryPatch]::IsPatched($Library)) { Copy-Item -LiteralPath $original -Destination $Library -Force } }
        catch { Copy-Item -LiteralPath $original -Destination $Library -Force }
        exit 1
    }
    if (-not $ProductCode) { exit 1 }
}
if ($ProductCode) {
    $p = Start-Process msiexec.exe -ArgumentList '/x', $ProductCode, '/passive', '/norestart' -PassThru -Wait
    if ($null -ne $p.ExitCode) { exit $p.ExitCode }
}
exit 0
