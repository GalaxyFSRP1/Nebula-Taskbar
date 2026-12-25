# Installs the taskbar, or updates it when it is already there.
param(
    [switch]$NoDesktops,
    [ValidateSet('auto', 'full', 'large', 'medium', 'small')][string]$Size,
    [ValidateSet('search', 'start')][string]$WindowsKey,   # what a tap on the Windows key opens
    [ValidateSet('nebula', 'original')][string]$Icons,     # app icons on the bar: theme colors, or their own
    [ValidateSet('theme', 'keep')][string]$Colors,         # Windows' dark mode, accent and title bar colors
    [ValidateSet('on', 'off')][string]$AppThemes,          # themes for Terminal, VS Code, OBS and Discord
    [switch]$Reset,                                        # start again with fresh settings
    [switch]$Auto,                                         # an automatic update: only over an installed version. Code 5 means that Windows has to ask
    [switch]$Ask                                           # with -Auto: Windows may ask for permission
)
. (Join-Path $PSScriptRoot 'common.ps1')

if (-not $Auto -and (Test-Path -LiteralPath $StateFile) -and (Test-KeptIsNewer)) {
    Say "Automatic updates have installed version $(Get-KeptVersion) since you got this folder, so that one is used."
    & (Join-Path $AppDir 'files\install.ps1') @PSBoundParameters
    exit $LASTEXITCODE
}

$YasbVersion = [version]'2.0.9'      # the oldest one this works with. A new PC gets the one below
$Msi = @{
    AMD64 = @{ File = 'yasb-2.1.0-x64.msi';     Hash = '4A0B8550A1E2C431D5FCDB6328DFB816EA75BBAF7C925415E1842ED9C998DDF2' }
    ARM64 = @{ File = 'yasb-2.1.0-aarch64.msi'; Hash = '0EF65B0710D7B72AAB3AD099D6FC60670AA1F02C542405CFCBE07447C8D377CD' }
}

function Install-Yasb {
    $arch = [Environment]::GetEnvironmentVariable('PROCESSOR_ARCHITECTURE', 'Machine')
    if (-not $Msi.ContainsKey($arch)) { throw "YASB has no version for this processor ($arch)." }
    $file = Join-Path $env:TEMP $Msi[$arch].File
    Say 'Downloading YASB 2.1.0 from GitHub (about 35 MB)...'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -Uri "https://github.com/amnweb/yasb/releases/download/v2.1.0/$($Msi[$arch].File)" -OutFile $file -UseBasicParsing
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $Msi[$arch].Hash) {
        Remove-Item -LiteralPath $file -Force
        throw 'The YASB download is damaged or was changed, so it was not installed. Please try again.'
    }
    Say 'Installing it. Windows will ask for permission: click Yes.'
    try { $p = Start-Process msiexec.exe -ArgumentList '/i', "`"$file`"", '/passive', '/norestart' -Verb RunAs -PassThru -Wait }
    catch { throw 'YASB was not installed because permission was not given.' }
    if ($null -ne $p.ExitCode -and $p.ExitCode -notin 0, 3010) { throw "The YASB installer stopped with code $($p.ExitCode)." }
    Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue
}

function Wait-Bar {
    for ($i = 0; $i -lt 80; $i++) {
        Start-Sleep -Milliseconds 500
        if ([VioletTaskbar.Native]::BarVisible()) { return $true }
    }
    return $false
}

function Get-BarSize {
    # Narrow screens get fewer widgets, so that the islands never run into each other.
    try {
        $w = Get-CimInstance Win32_VideoController | ForEach-Object { $_.CurrentHorizontalResolution } | Where-Object { $_ } | Sort-Object | Select-Object -First 1
        if (-not $w) { return 'full' }
        $dpi = Get-RegValue 'HKCU:\Control Panel\Desktop\WindowMetrics' 'AppliedDPI'
        if ($dpi) { $w = $w * 96 / $dpi }
        if ($w -ge 2240) { return 'full' }
        if ($w -ge 1840) { return 'large' }
        if ($w -ge 1535) { return 'medium' }
        return 'small'
    }
    catch { return 'full' }
}

function Set-BarSize([string]$File, [string]$To) {
    if ($To -eq 'full') { return }
    $text = [IO.File]::ReadAllText($File)
    $stats = @{ large = '"weather", "cpu", "gpu", "memory"'; medium = '"cpu", "gpu", "memory"'; small = '"cpu", "memory"' }[$To]
    $tools = @{ large = '"updates", "todo", "notes", "focus", "snip"'; medium = '"updates", "snip"'; small = '"updates"' }[$To]
    $text = $text.Replace('widgets: ["weather", "cpu", "gpu", "memory", "drives", "traffic"]', "widgets: [$stats]")
    $text = $text.Replace('widgets: ["updates", "todo", "notes", "focus", "snip", "wallpapers", "bin"]', "widgets: [$tools]")
    $text = $text.Replace('widgets: ["visualizer", "media"]', 'widgets: ["media"]')
    $text = $text.Replace("<font color='#93a4c8'>%a %b %d</font>&nbsp;&nbsp;&nbsp;", '')
    if ($To -eq 'small') {
        $text = $text.Replace('right: ["media_island", "tools_island", "tray_island"]', 'right: ["tray_island"]')
        $text = $text.Replace('"search", "windows", "status"]', '"search", "status"]').Replace('"systray", "microphone", ', '"systray", ')
    }
    [IO.File]::WriteAllText($File, $text)
}

function Remove-Drawer([string]$File) {
    # The app drawer, the status panel and our own apps need the changed YASB file
    $text = [IO.File]::ReadAllText($File).Replace('widgets: ["home", "drawer", ', 'widgets: ["home", ')
    $text = $text.Replace('"windows", "status"]', '"windows"]').Replace('"search", "status"]', '"search"]')
    $text = [regex]::Replace($text, '(?m)^\s+- \{[^\r\n]*uri: "nebula:[^\r\n]*\r?\n', '').Replace('system_menu: false', 'system_menu: true')
    $text = $text.Replace('explorer.exe nebula:shot%20text', 'explorer.exe ms-screenclip:').Replace('explorer.exe nebula:shot', 'explorer.exe ms-screenclip:').Replace('explorer.exe nebula:gallery', 'explorer.exe shell:My Pictures').Replace('nebula:shot', 'ms-screenclip:')
    [IO.File]::WriteAllText($File, $text.Replace('explorer.exe nebula:tasks', 'taskmgr.exe').Replace('nebula:calculator', 'calc.exe'))
}

function Set-PicturesFolder([string]$File) {
    # The wallpaper gallery needs the real path of the Pictures folder, which OneDrive may have moved
    $folder = [Environment]::GetFolderPath('MyPictures')
    if (-not $folder) { return }
    $text = [IO.File]::ReadAllText($File)
    [IO.File]::WriteAllText($File, $text.Replace('%USERPROFILE%\\Pictures', $folder.Replace('\', '\\')))
}

function Add-ToStarMenu([string]$File) {
    # The star menu is yours, so an app that is new in this version is added to it only once
    $text = [IO.File]::ReadAllText($File)
    foreach ($name in 'pictures', 'shot', 'clock', 'phone', 'calendar', 'notes', 'music', 'paint', 'gallery', 'games', 'habits', 'todo', 'diary', 'plans', 'backup', 'birthdays', 'contacts', 'links', 'stash', 'quick', 'connection', 'beats', 'pdf', 'tidy', 'ideas', 'recipes', 'learn', 'walls', 'money', 'work', 'weather', 'news', 'apps') {
        if ($text.Contains('uri: "nebula:' + $name + '"')) { continue }
        $last = [regex]::Matches($text, '(?m)^(\s+- \{ title: [^\r\n]*uri: "nebula:(?:pictures|calculator|notepad|tasks|files|settings)" \})(\r?\n)') | Select-Object -Last 1
        if (-not $last) { return }
        $title = @{ pictures = 'Picture viewer'; shot = 'Screenshot'; clock = 'Clock'; phone = 'Phone'; calendar = 'Calendar'; notes = 'Notes'; music = 'Music and films'; paint = 'Paint'; gallery = 'All screenshots'; games = 'Games'; habits = 'Habits'; todo = 'To-do'; diary = 'Diary'; plans = 'Plans'; backup = 'Backup'; birthdays = 'Birthdays'; contacts = 'Contacts'; links = 'Links'; stash = 'Stash'; quick = 'Quick texts'; connection = 'Connection'; beats = 'Beats'; pdf = 'PDF'; tidy = 'Tidy'; ideas = 'Ideas'; recipes = 'Recipes'; learn = 'Learn'; walls = 'Wallpaper maker'; money = 'Money'; work = 'Work'; weather = 'Weather'; news = 'News'; apps = 'All our apps' }[$name]
        $line = [regex]::Match($last.Value, '^\s+').Value + '- { title: "' + $title + '", uri: "nebula:' + $name + '" }' + $last.Groups[2].Value
        $text = $text.Insert($last.Index + $last.Length, $line)
    }
    # Names from before version 9.5 had no sign in front. A name you changed yourself stays.
    foreach ($m in [regex]::Matches([IO.File]::ReadAllText((Join-Path $PSScriptRoot 'config.yaml')), '- \{ title: "(\\u\w{4}   )([^"\r\n]+)", uri: "([^"\r\n]+)" \}')) {
        $old = '- \{ title: "' + [regex]::Escape($m.Groups[2].Value) + '", uri: "' + [regex]::Escape($m.Groups[3].Value) + '" \}'
        $text = [regex]::Replace($text, $old, $m.Value.Replace('$', '$$'), 'IgnoreCase')
    }
    [IO.File]::WriteAllText($File, $text)
}

function Copy-Choices([string]$FromDir, [string]$ToDir, [bool]$NewLook) {
    # Carries over the settings people usually change. Group 2 of each pattern is the value that is kept.
    # $NewLook: coming from before version 9, which is clearer and has more in the star menu
    $style = if ($NewLook) { @() } else { @('(--opacity: )([\d.]+)(?=;)') }
    $config = @(
        '(?m)^(\s+units: )("\w+")(?=\s*# or "metric")',
        '(?m)^(\s+gpu_index: )(\d+)',
        '(?m)^(\s+hide_icons: )(\[[^\]\r\n]*\])',
        '(?m)^(\s+use_hook: )(\w+)',
        '(?m)^(\s+web_search: [^\r\n]*engine: )("\w+")',
        '(?m)^(\s+- keys: )("[^"\r\n]*")(?=[^\r\n]*\r?\n\s+action: "toggle_quick_launch")',
        '(?m)^(\s+image_path: )("[^"\r\n]*")',
        '(?m)^(\s+menu_list:[^\r\n]*\r?\n)((?:\s+- \{[^\r\n]*\r?\n)+)'
    )
    foreach ($job in @(@{ File = 'config.yaml'; Patterns = $config }, @{ File = 'styles.css'; Patterns = $style })) {
        $old = Join-Path $FromDir $job.File
        $new = Join-Path $ToDir $job.File
        if (-not (Test-Path -LiteralPath $old)) { continue }
        $oldText = [IO.File]::ReadAllText($old)
        $newText = [IO.File]::ReadAllText($new)
        foreach ($p in $job.Patterns) {
            $a = [regex]::Match($oldText, $p)
            $b = [regex]::Match($newText, $p)
            if ($a.Success -and $b.Success) {
                $g = $b.Groups[2]
                $value = $a.Groups[2].Value
                if ($NewLook -and $p -match 'menu_list') {
                    # Your own entries go below the new ones
                    $own = @($value -split '(?<=\n)' | Where-Object { $_ -and $_ -notmatch '"shell:(Downloads|Personal|My Pictures)"' })
                    $value = $g.Value + ($own -join '')
                }
                $newText = $newText.Substring(0, $g.Index) + $value + $newText.Substring($g.Index + $g.Length)
            }
        }
        # 12 or 24-hour clock
        if ($oldText -match '(?m)^\s+label: "\{[^"\r\n]*%H:%M[^"\r\n]*\}"\s*# 24-hour') {
            $newText = [regex]::Replace($newText, '(?m)^(\s+label: "\{[^"\r\n]*)%I:%M %p(?=\}"\s*# 24-hour)', '$1%H:%M')
        }
        [IO.File]::WriteAllText($new, $newText)
    }
}

try {
    Write-Host ''
    Write-Host 'NebulaMapper Taskbar' -ForegroundColor Magenta
    $build = Get-WindowsBuild
    if ($build -lt 19041) { throw "This needs Windows 10 version 2004 (build 19041) or newer, or Windows 11. This PC has build $build." }
    $Win10 = $build -lt 22000
    if ($Win10) { Say "Windows 10 (build $build) is supported too." }

    $yasb = Get-Yasb
    if ($yasb -and $yasb.Version.Major -ge 3) {
        throw "YASB $($yasb.Version) is installed. This bar needs YASB 2, and version 3 cannot read its settings. Uninstall YASB 3 first, then run this again."
    }

    if ($Auto) {
        if (-not (Test-Path -LiteralPath $StateFile)) { throw 'It is not installed any more.' }
        if (-not $Ask) {
            # Look first, so that nothing is changed when Windows would have to ask
            $library = Get-YasbLibrary $yasb
            if (-not $yasb -or -not $yasb.Exe -or $yasb.Version -lt $YasbVersion) { exit 5 }
            if ($library -and (Test-KnownYasb $yasb)) {
                Initialize-LibraryPatch
                $same = (Test-Apps $yasb) -and [NebulaTaskbar.LibraryPatch]::IsCurrent($library, (Join-Path $PSScriptRoot 'patch'))
                if (-not $same -and -not (Test-MayPatch $library)) { exit 5 }
            }
        }
    }

    Step '1/7  Backing up your current setup'
    New-Item -ItemType Directory -Force -Path $HomeDir, $BackupDir, $ConfigDir, $FontsDir | Out-Null
    $fresh = -not (Test-Path -LiteralPath $StateFile)
    if (-not $fresh) {
        Say 'This is an update. The backup of your original setup stays as it is.'
        $state = Get-Content -LiteralPath $StateFile -Raw | ConvertFrom-Json
    }
    else {
        foreach ($f in 'config.yaml', 'styles.css') {
            $old = Join-Path $ConfigDir $f
            if (Test-Path -LiteralPath $old) { Copy-Item -LiteralPath $old -Destination $BackupDir -Force }
        }
        $state = [pscustomobject]@{
            InstalledYasb = -not $yasb
            OldAutostart  = Get-RegValue $RunKey 'YASB'
            DesktopsBefore = Get-DesktopCount
            DesktopsAdded  = 0
        }
        $state | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $StateFile -Encoding UTF8
        Say "Saved in $BackupDir"
    }

    Step '2/7  YASB (the program that draws the bar)'
    if ($yasb -and $yasb.Exe -and $yasb.Version -ge $YasbVersion) { Say "Already installed ($($yasb.Version))." }
    else {
        Stop-Yasb $yasb
        try { Install-Yasb }
        catch {
            # Nothing has been changed yet, so leave no traces
            if ($fresh) { Remove-Item -LiteralPath $HomeDir -Recurse -Force -ErrorAction SilentlyContinue }
            throw
        }
        $yasb = Get-Yasb
        if (-not $yasb -or -not $yasb.Exe) { throw 'YASB was installed but could not be found.' }
    }
    Stop-Hider
    Stop-Yasb $yasb
    Stop-Apps $yasb

    Step '3/7  Fonts and theme'
    Initialize-Native
    if (-not (Test-Path $FontsKey)) { New-Item -Path $FontsKey -Force | Out-Null }
    foreach ($f in @($Fonts.Keys)) { Add-Font (Join-Path $PSScriptRoot "fonts\$f") $Fonts[$f] }
    foreach ($f in @($OldFonts.Keys)) { Remove-Font $f $OldFonts[$f] }
    [VioletTaskbar.Native]::FontsChanged()
    New-Item -ItemType Directory -Force -Path $ArtDir | Out-Null
    # Your own icon colors stay
    $iconFile = Join-Path $ArtDir 'icons.json'
    if ($Reset -or -not (Test-Path -LiteralPath $iconFile)) { Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'icons.json') -Destination $iconFile -Force }
    if ($Icons) {
        $text = [IO.File]::ReadAllText($iconFile)
        [IO.File]::WriteAllText($iconFile, [regex]::Replace($text, '("style"\s*:\s*)"\w*"', ('$1"' + $Icons + '"')))
    }
    Copy-Item -Path (Join-Path $PSScriptRoot 'nebula\*') -Destination $ArtDir -Force
    # What the theme maker starts from, and the fonts for the apps
    $base = Join-Path $ArtDir 'base'
    New-Item -ItemType Directory -Force -Path $base, (Join-Path $ArtDir 'fonts') | Out-Null
    Copy-Item -Path (Join-Path $PSScriptRoot 'nebula\*.png') -Destination $base -Force
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'styles.css') -Destination $base -Force
    Copy-Item -Path (Join-Path $PSScriptRoot 'fonts\*.ttf') -Destination (Join-Path $ArtDir 'fonts') -Force
    if ($Reset) { foreach ($f in 'theme.json', 'choices.json', 'windows.json', 'day.json', 'game.json', 'widgets.json', 'routines.json', 'reminders.json', 'wheel.json', 'time.json', 'clips.json', 'clips') { Remove-Item -LiteralPath (Join-Path $ArtDir $f) -Recurse -Force -ErrorAction SilentlyContinue } }
    if (-not $fresh) {
        New-Item -ItemType Directory -Force -Path $PreviousDir | Out-Null
        foreach ($f in 'config.yaml', 'styles.css') {
            $now = Join-Path $ConfigDir $f
            if (Test-Path -LiteralPath $now) { Copy-Item -LiteralPath $now -Destination $PreviousDir -Force }
        }
    }
    foreach ($f in 'config.yaml', 'styles.css') { Copy-Item -LiteralPath (Join-Path $PSScriptRoot $f) -Destination $ConfigDir -Force }
    $mine = Join-Path $ConfigDir 'my-style.css'
    if (-not (Test-Path -LiteralPath $mine)) { Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'my-style.css') -Destination $mine }
    $newApp = -not $state.PSObject.Properties['Shortcuts'] -or $state.Shortcuts -ne '11.7'
    $keys = Join-Path $ConfigDir 'shortcuts.txt'
    $ours = Join-Path $PSScriptRoot 'shortcuts.txt'
    if ($Reset -or -not (Test-Path -LiteralPath $keys)) { Copy-Item -LiteralPath $ours -Destination $keys -Force }
    elseif ($newApp) {
        # Only once per version, so a shortcut you take out stays out
        $added = Add-NewShortcuts $keys $ours (Join-Path $AppDir 'files\shortcuts.txt')
        if ($added) { Say "Added $added new $(if ($added -eq 1) { 'shortcut' } else { 'shortcuts' }) to your shortcuts.txt." }
    }
    $state | Add-Member -NotePropertyName Shortcuts -NotePropertyValue '11.7' -Force
    Copy-Item -LiteralPath (Join-Path (Split-Path $PSScriptRoot) 'CHANGELOG.txt') -Destination $ArtDir -Force
    # Version 7 colored the whole screen. That is gone, and so is its setting.
    Remove-ItemProperty -Path 'HKCU:\Software\VioletTaskbar' -Name 'Tint' -ErrorAction SilentlyContinue
    Set-PicturesFolder (Join-Path $ConfigDir 'config.yaml')
    if (-not $fresh -and -not $Reset) {
        $newLook = -not $state.PSObject.Properties['Look']
        Copy-Choices $PreviousDir $ConfigDir $newLook
        if ($newApp) { Add-ToStarMenu (Join-Path $ConfigDir 'config.yaml') }
        Say 'Kept your own settings, like units and clock style.'
        if ($newLook) { Say 'The bar is 75% see-through now. Change it in the theme maker, or with the heart on the bar.' }
        Say "Your old settings files are in $PreviousDir"
    }
    $state | Add-Member -NotePropertyName Look -NotePropertyValue '9' -Force
    if ($Win10) {
        # The tray hook is a Windows 11 feature. The standard way works on Windows 10.
        $cfg = Join-Path $ConfigDir 'config.yaml'
        $cfgText = [regex]::Replace([IO.File]::ReadAllText($cfg), '(?m)^(\s+use_hook: )\w+', '${1}false')
        [IO.File]::WriteAllText($cfg, $cfgText)
    }
    # A size you picked yourself is remembered for the next update
    if (-not $Size) { $Size = if ($state.PSObject.Properties['Size'] -and $state.Size) { $state.Size } else { 'auto' } }
    $state | Add-Member -NotePropertyName Size -NotePropertyValue $Size -Force
    $state | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $StateFile -Encoding UTF8
    if ($Size -eq 'auto') { $Size = Get-BarSize }
    Set-BarSize (Join-Path $ConfigDir 'config.yaml') $Size
    if ($Size -ne 'full') { Say "The bar shows fewer widgets, so that it fits your screen ($Size)." }
    Say 'Done.'

    Step '4/7  Settings, files and the other apps, app drawer, status panel, and icons in the theme colors'
    $library = Get-YasbLibrary $yasb
    $wantIcons = [IO.File]::ReadAllText($iconFile) -notmatch '"style"\s*:\s*"original"'
    $patched = $false
    if (-not $library -or -not (Test-KnownYasb $yasb)) { Note "No own apps, app drawer, status panel or colored icons, because they only work with YASB $($KnownYasb -join ' and ')." }
    else {
        try {
            Initialize-LibraryPatch
            if ((Test-Apps $yasb) -and [NebulaTaskbar.LibraryPatch]::IsCurrent($library, (Join-Path $PSScriptRoot 'patch'))) { $patched = $true }
            else {
                Say $(if (Test-MayPatch $library) { 'This changes one file of YASB and adds one.' } else { 'This changes one file of YASB and adds one. Windows will ask for permission: click Yes.' })
                $code = Invoke-LibraryPatch 'apply' $library
                $patched = (Test-Apps $yasb) -and [NebulaTaskbar.LibraryPatch]::IsCurrent($library, (Join-Path $PSScriptRoot 'patch'))
                if (-not $patched) { Note "That did not work (code $code), so there are no own apps, app drawer or status panel, and app icons keep their own colors." }
            }
            if (-not $patched -and $Auto) { throw 'YASB could not be changed.' }
            if ($patched) { Say $(if ($wantIcons) { 'App icons are blue, violet and crimson.' } else { 'App icons keep their own colors.' }) }
        }
        catch {
            if ($Auto) { throw }
            Note 'No own apps, app drawer, status panel or colored icons, because permission was not given. Run this again to change your mind.'
        }
    }
    if ($patched) {
        try {
            $exe = Get-AppsExe $yasb
            Register-Apps $exe
            # Makes the popups see-through too, and puts your own theme back
            $what = '--apply'
            $original = Join-Path $AppDir 'files\config.yaml'
            if (-not $fresh -and -not $Reset -and (Test-Path -LiteralPath $original)) {
                # Carries over what you changed: it needs your old files, and the ones they were made from
                $number = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'version.txt') -TotalCount 1).Trim()
                $what = "--apply `"$PreviousDir`" `"$original`" $number"
            }
            $p = Start-Process -FilePath $exe -ArgumentList $what -PassThru
            if (-not $p.WaitForExit(60000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; throw 'the theme took too long.' }
            Say 'Your own settings, files, notepad, calculator, task manager, pictures and theme maker are in the star menu.'
        }
        catch { Note "The apps: $($_.Exception.Message)" }
    }
    else {
        Remove-Drawer (Join-Path $ConfigDir 'config.yaml')
        Unregister-Apps
    }
    if (-not $Colors) { $Colors = if ($state.PSObject.Properties['Colors'] -and $state.Colors) { $state.Colors } else { 'theme' } }
    $done = $state.PSObject.Properties['ColorsBefore'] -and $state.ColorsBefore
    if ($Colors -eq 'theme') {
        if (-not $done) {
            $state | Add-Member -NotePropertyName ColorsBefore -NotePropertyValue @(Get-AppColors) -Force
            $state | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $StateFile -Encoding UTF8
            Set-AppColors
        }
        Say 'Windows apps use dark mode with violet highlights and title bars.'
    }
    elseif ($done) {
        Restore-AppColors $state.ColorsBefore ([bool](Get-RegValue 'HKCU:\Software\VioletTaskbar' 'ThemeColors'))
        Remove-ItemProperty -Path 'HKCU:\Software\VioletTaskbar' -Name 'ThemeColors' -ErrorAction SilentlyContinue
        $state.ColorsBefore = $null
        Say 'Windows has its old colors back.'
    }
    $state | Add-Member -NotePropertyName Colors -NotePropertyValue $Colors -Force
    if (-not $AppThemes) { $AppThemes = if ($state.PSObject.Properties['AppThemes'] -and $state.AppThemes) { $state.AppThemes } else { 'on' } }
    $before = if ($state.PSObject.Properties['ThemesBefore']) { $state.ThemesBefore } else { $null }
    if ($AppThemes -eq 'on') { $before = Set-AppThemes $before }
    else {
        try { Remove-AppThemes $before; $before = $null; Say 'Terminal, VS Code, OBS and Discord have no theme from here.' }
        catch { Note "App themes: $($_.Exception.Message)" }
    }
    $state | Add-Member -NotePropertyName AppThemes -NotePropertyValue $AppThemes -Force
    $state | Add-Member -NotePropertyName ThemesBefore -NotePropertyValue $before -Force
    $state | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $StateFile -Encoding UTF8

    Step '5/7  Desktops 1 to 5'
    if ($NoDesktops -or -not $fresh) { Say 'Left as they are.' }
    else {
        $count = Get-DesktopCount
        $start = Get-DesktopIndex
        $added = 0
        while ($count -lt 5) {
            [void][VioletTaskbar.Native]::WinCtrl(0x44)   # Win+Ctrl+D: new desktop
            if (-not (Wait-DesktopCount $count)) { break }
            $count = Get-DesktopCount
            $added++
        }
        if ($added) {
            $state.DesktopsAdded = [int]$state.DesktopsAdded + $added
            $state | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $StateFile -Encoding UTF8
            for ($i = $count; $i -gt $start; $i--) { [void][VioletTaskbar.Native]::WinCtrl(0x25); Start-Sleep -Milliseconds 200 }   # back to where you were
        }
        Say "You have $count desktops."
        if ($count -lt 5) { Note 'Windows did not create all five. Press Win+Ctrl+D to add the rest.' }
    }

    Step '6/7  The helper (hides the Windows taskbar, Windows key search, Alt+Tab, shortcuts, window tools)'
    $hiderOk = $false
    try {
        if (Test-Path -LiteralPath $HiderExe) { Remove-Item -LiteralPath $HiderExe -Force }
        Add-Type -IgnoreWarnings -Path (Join-Path $PSScriptRoot 'TaskbarHider.cs') -ReferencedAssemblies System.Windows.Forms, System.Drawing -OutputAssembly $HiderExe -OutputType WindowsApplication
        $hiderOk = Test-Path -LiteralPath $HiderExe
    }
    catch { Say $_.Exception.Message }
    if ($WindowsKey) {
        if (-not (Test-Path 'HKCU:\Software\VioletTaskbar')) { New-Item -Path 'HKCU:\Software\VioletTaskbar' -Force | Out-Null }
        New-ItemProperty -Path 'HKCU:\Software\VioletTaskbar' -Name 'WindowsKey' -Value $WindowsKey -PropertyType String -Force | Out-Null
    }
    if ($hiderOk) { Say 'Ready.' }
    else { Note 'Windows security blocked the helper. The bar still works, but search only opens with Alt+Space, and the shortcuts in shortcuts.txt are off. Turn on "Automatically hide the taskbar" in Settings > Personalization > Taskbar.' }

    Step '7/7  Starting it, now and every time you sign in'
    if (-not (Test-Path $RunKey)) { New-Item -Path $RunKey -Force | Out-Null }
    New-ItemProperty -Path $RunKey -Name 'YASB' -Value "`"$($yasb.Exe)`"" -PropertyType String -Force | Out-Null
    if ($hiderOk) { New-ItemProperty -Path $RunKey -Name 'VioletTaskbar' -Value "`"$HiderExe`"" -PropertyType String -Force | Out-Null }
    foreach ($n in $(if ($fresh) { 'YASB', 'VioletTaskbar' })) {
        # Clears an old "disabled" mark. An update leaves it alone: you may have switched this off yourself.
        Remove-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run' -Name $n -ErrorAction SilentlyContinue
    }
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        # Stops "winget upgrade --all" from moving you to YASB 3, which cannot read this theme
        try { & winget pin add --id AmN.yasb --exact --version '2.*' --accept-source-agreements --disable-interactivity 2>&1 | Out-Null } catch { }
    }
    # The helper goes first, so that open folders are labelled before the bar looks at them
    if ($hiderOk) { Start-AsUser $HiderExe; Start-Sleep -Milliseconds 700 }
    Start-AsUser $yasb.Exe
    Say 'Waiting for the bar to appear...'
    $running = Wait-Bar
    if (-not $running -and $patched -and -not $Auto) {
        Note 'It did not start with the changed file, so YASB gets its original file back. Windows will ask for permission: click Yes.'
        Stop-Yasb $yasb
        Stop-Apps $yasb
        try { [void](Invoke-LibraryPatch 'restore' $library) } catch { }
        Unregister-Apps
        $patched = $false
        Remove-Drawer (Join-Path $ConfigDir 'config.yaml')
        Start-AsUser $yasb.Exe
        $running = Wait-Bar
    }
    if (-not $running) { throw "The bar did not appear, so the Windows taskbar was left on. Details may be in $ConfigDir\yasb.log" }

    Write-Host ''
    $version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'version.txt') -TotalCount 1).Trim()
    $state | Add-Member -NotePropertyName Version -NotePropertyValue $version -Force
    $state | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $StateFile -Encoding UTF8
    try { Save-OwnCopy; Register-Uninstall $version }
    catch { Note "Automatic updates won't work: $($_.Exception.Message)" }
    if ($fresh) { Write-Host 'Done. Your new taskbar is at the bottom of the screen.' -ForegroundColor Green }
    else { Write-Host "Done. You now have version $version." -ForegroundColor Green }
    if ($hiderOk) { Say $(if ((Get-RegValue 'HKCU:\Software\VioletTaskbar' 'WindowsKey') -eq 'start') { 'Press Alt+Space to search.' } else { 'Tap the Windows key to search.' }) }
    if ($patched) { Say 'Alt+Tab has its own menu now. Win+E can open the new Files: turn that on in Settings > Extras.' }
    if ($patched) { Say 'Ctrl+Alt+S shows the status of your PC, Ctrl+Alt+/ all the shortcuts.' }
    if (-not $fresh) { Say 'What is new: click the heart on the bar, then What''s new. It is also in CHANGELOG.txt.' }
    if ((Get-RegValue 'HKCU:\Software\VioletTaskbar' 'AutoUpdate') -ne 0) { Say 'It updates itself. You can turn that off in Settings > Updates and care.' }
    Say 'To undo everything: Windows Settings > Apps > NebulaMapper Taskbar.'
    exit 0
}
catch {
    Write-Host ''
    Write-Host "Stopped: $($_.Exception.Message)" -ForegroundColor Red
    if (Test-Path -LiteralPath $StateFile) {
        # So that a first install that stopped halfway can be undone too, without the folder it came from
        try { if (-not (Get-KeptVersion)) { Save-OwnCopy; Register-Uninstall (Get-KeptVersion) } } catch { }
        if (-not $Auto) { Say 'To undo the steps that did finish: Windows Settings > Apps > NebulaMapper Taskbar.' }
    }
    else { Say 'Your taskbar was not changed.' }
    exit 1
}
