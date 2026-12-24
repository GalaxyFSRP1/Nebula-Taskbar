param([switch]$Pause)   # wait for Enter at the end, when Windows Settings started this
. (Join-Path $PSScriptRoot 'common.ps1')
if (Test-KeptIsNewer) {
    # Automatic updates came after this folder, and that version knows what to undo
    & (Join-Path $AppDir 'files\uninstall.ps1') @PSBoundParameters
    exit $LASTEXITCODE
}

# One failed step must not stop the rest, so each one runs on its own.
$script:Problems = 0
function Try-Step([string]$Name, [scriptblock]$Do) {
    try { & $Do; Say $Name }
    catch { $script:Problems++; Note "$Name - did not work: $($_.Exception.Message)" }
}

Write-Host ''
Write-Host 'Removing NebulaMapper Taskbar' -ForegroundColor Magenta
Write-Host ''

$state = $null
if (Test-Path -LiteralPath $StateFile) { $state = Get-Content -LiteralPath $StateFile -Raw | ConvertFrom-Json }
else { Note 'No install record was found, so YASB and your desktops are left as they are.' }
$yasb = Get-Yasb

Try-Step 'Windows taskbar is back' { Stop-Hider }
Try-Step 'Bar closed' { Stop-Yasb $yasb }
Try-Step 'Apps closed, and gone from the Start menu' { Stop-Apps $yasb; Unregister-Apps }
Try-Step 'Startup entries removed' {
    if (Test-Path -Path $RemoveKey) { Remove-Item -Path $RemoveKey -Recurse -Force }
    Remove-ItemProperty -Path $RunKey -Name 'VioletTaskbar' -ErrorAction SilentlyContinue
    if ($state) {
        if ($state.OldAutostart) { New-ItemProperty -Path $RunKey -Name 'YASB' -Value $state.OldAutostart -PropertyType String -Force | Out-Null }
        else { Remove-ItemProperty -Path $RunKey -Name 'YASB' -ErrorAction SilentlyContinue }
    }
}
if ($state) {
    Try-Step 'Previous YASB settings restored' {
        foreach ($f in 'config.yaml', 'styles.css') {
            $old = Join-Path $BackupDir $f
            $now = Join-Path $ConfigDir $f
            if (Test-Path -LiteralPath $old) { Copy-Item -LiteralPath $old -Destination $now -Force }
            elseif (Test-Path -LiteralPath $now) { Remove-Item -LiteralPath $now -Force }
        }
        $mine = Join-Path $ConfigDir 'my-style.css'
        if (Test-Path -LiteralPath $mine) {
            # Only thrown away if you never changed it
            $same = (Get-FileHash -LiteralPath $mine).Hash -eq (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot 'my-style.css')).Hash
            if ($same) { Remove-Item -LiteralPath $mine -Force } else { Say "Your own $mine was left in place." }
        }
        $keys = Join-Path $ConfigDir 'shortcuts.txt'
        if (Test-Path -LiteralPath $keys) {
            $same = (Get-FileHash -LiteralPath $keys).Hash -eq (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot 'shortcuts.txt')).Hash
            if ($same) { Remove-Item -LiteralPath $keys -Force } else { Say "Your own $keys was left in place." }
        }
        $tasks = Join-Path $ConfigDir 'todo.json'
        if (Test-Path -LiteralPath $tasks) { Say "Your to-do list was left in place: $tasks" }
        $notes = Join-Path $ConfigDir 'notes.json'
        if (Test-Path -LiteralPath $notes) { Say "Your notes were left in place: $notes" }
        # Notes in the notepad that were never saved as a file
        $open = Join-Path $ConfigDir 'notepad.json'
        if ((Test-Path -LiteralPath $open) -and [IO.File]::ReadAllText($open) -match '"text"\s*:\s*"[^"]') { Say "Unsaved notes from the notepad were left in place: $open" }
        else { Remove-Item -LiteralPath $open -Force -ErrorAction SilentlyContinue }
        Remove-Item -Path (Join-Path $ConfigDir 'nebula-apps.log*') -Force -ErrorAction SilentlyContinue
        # The list in the app drawer, if this bar made it
        $drawer = Join-Path $ConfigDir 'launchpad'
        $own = Join-Path $drawer 'apps.original.json'
        if (Test-Path -LiteralPath $own) {
            Move-Item -LiteralPath $own -Destination (Join-Path $drawer 'apps.json') -Force
            foreach ($n in 'known.json', 'nebula-icons') { Remove-Item -LiteralPath (Join-Path $drawer $n) -Recurse -Force -ErrorAction SilentlyContinue }
        }
        elseif (Test-Path -LiteralPath (Join-Path $drawer 'known.json')) { Remove-Item -LiteralPath $drawer -Recurse -Force }
        if (Test-Path -LiteralPath $ArtDir) { Remove-Item -LiteralPath $ArtDir -Recurse -Force }
    }
}
if ($state -and $state.PSObject.Properties['AppThemes']) {
    Try-Step 'Themes inside your apps removed' { Remove-AppThemes $state.ThemesBefore }
}
Try-Step 'Fonts removed' {
    Initialize-Native
    foreach ($f in @($Fonts.Keys)) { Remove-Font $f $Fonts[$f] }
    foreach ($f in @($OldFonts.Keys)) { Remove-Font $f $OldFonts[$f] }
    [VioletTaskbar.Native]::FontsChanged()
}
if ($state -and $state.PSObject.Properties['ColorsBefore'] -and $state.ColorsBefore) {
    Try-Step 'Windows colors are back' { Restore-AppColors $state.ColorsBefore ([bool](Get-RegValue 'HKCU:\Software\VioletTaskbar' 'ThemeColors')) }
}
if ($state -and [int]$state.DesktopsAdded -gt 0) {
    Try-Step 'Added desktops removed (any open windows moved over)' {
        $count = Get-DesktopCount
        $extra = [Math]::Min([int]$state.DesktopsAdded, $count - [int]$state.DesktopsBefore)
        if ($extra -gt 0) {
            for ($i = Get-DesktopIndex; $i -lt $count; $i++) { [void][VioletTaskbar.Native]::WinCtrl(0x27); Start-Sleep -Milliseconds 250 }   # go to the last one
            for (; $extra -gt 0; $extra--) {
                [void][VioletTaskbar.Native]::WinCtrl(0x73)   # Win+Ctrl+F4: close this desktop
                if (-not (Wait-DesktopCount $count)) { throw 'close the extra ones in Task View (Win+Tab).' }
                $count = Get-DesktopCount
            }
        }
    }
}
if (Get-Command winget -ErrorAction SilentlyContinue) {
    try { & winget pin remove --id AmN.yasb --exact --accept-source-agreements --disable-interactivity 2>&1 | Out-Null } catch { }
}
$library = Get-YasbLibrary $yasb
$original = $library -and (Test-Path -LiteralPath "$library.original")
if ($state -and $state.InstalledYasb -and $yasb) {
    Try-Step 'YASB uninstalled' {
        Write-Host '  Windows will ask for permission to uninstall YASB: click Yes.'
        if ($original) { $code = Invoke-LibraryPatch 'restore' $library $yasb.ProductCode }
        else { $code = (Start-Process msiexec.exe -ArgumentList '/x', $yasb.ProductCode, '/passive', '/norestart' -Verb RunAs -PassThru -Wait).ExitCode }
        if ($null -ne $code -and $code -notin 0, 1605, 3010) { throw "code $code. You can remove YASB in Settings > Apps." }
    }
}
else {
    if ($original) {
        Try-Step 'YASB has its original file back' {
            Write-Host '  Windows will ask for permission to change YASB: click Yes.'
            $code = Invoke-LibraryPatch 'restore' $library
            if (Test-Path -LiteralPath "$library.original") { throw "code $code. Run this again to retry." }
        }
    }
    if ($state -and $state.OldAutostart -and $yasb -and $yasb.Exe) { Start-AsUser $yasb.Exe }
}

# Installed with the .msi: Windows Installer has to forget it too
$product = Get-RegValue 'HKCU:\Software\NebulaMapper Setup' 'Product'
if ($product -match '^\{[0-9A-Fa-f-]{36}\}$') {
    Try-Step 'Installer files removed' {
        $code = (Start-Process msiexec.exe -ArgumentList '/x', $product, '/qn', '/norestart', 'SCRIPTED=1' -PassThru -Wait).ExitCode
        if ($null -ne $code -and $code -notin 0, 1605, 1614, 3010) { throw "code $code." }
    }
}

Write-Host ''
if ($script:Problems -eq 0) {
    Remove-Item -LiteralPath $HomeDir -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item -Path 'HKCU:\Software\VioletTaskbar' -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host 'Done. Everything is back to how it was.' -ForegroundColor Green
    if ($Pause) { [void](Read-Host 'Press Enter to close this') }
    exit 0
}
Write-Host 'Finished, but see the yellow lines above. You can run this again.' -ForegroundColor Yellow
if ($Pause) { [void](Read-Host 'Press Enter to close this') }
exit 1
