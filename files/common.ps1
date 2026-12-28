# Shared by install.ps1 and uninstall.ps1. Works in the Windows PowerShell 5.1 that ships with Windows 11.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$HomeDir   = Join-Path $env:LOCALAPPDATA 'VioletTaskbar'
$BackupDir = Join-Path $HomeDir 'backup'
$StateFile = Join-Path $HomeDir 'install.json'
$PreviousDir = Join-Path $HomeDir 'previous'
$HiderExe  = Join-Path $HomeDir 'TaskbarHider.exe'
$AppDir    = Join-Path $HomeDir 'app'       # a copy of the installed version, for updates and uninstalling
$UpdateDir = Join-Path $HomeDir 'update'    # downloads, and what the last update did
$RemoveKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\NebulaMapperTaskbar'
$ConfigDir = if ($env:YASB_CONFIG_HOME) { $env:YASB_CONFIG_HOME } else { Join-Path $env:USERPROFILE '.config\yasb' }
$RunKey    = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$FontsKey  = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts'
$FontsDir  = Join-Path $env:LOCALAPPDATA 'Microsoft\Windows\Fonts'
$DesktopKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops'
$Fonts = @{
    'NebulaUI-Regular.ttf'      = 'Nebula UI (TrueType)'
    'NebulaUI-Bold.ttf'         = 'Nebula UI Bold (TrueType)'
    'NebulaDisplay-Regular.ttf' = 'Nebula Display (TrueType)'
}
# From earlier versions of this taskbar. The folder and registry names above and below still say
# "VioletTaskbar" on purpose, so that upgrading keeps the backup of your original setup.
$OldFonts = @{
    'NebulaText-Regular.ttf'     = 'Nebula Text (TrueType)'
    'NebulaText-Bold.ttf'        = 'Nebula Text Bold (TrueType)'
    'NebulaIcons-Regular.ttf'    = 'Nebula Icons (TrueType)'
    'VioletBar-Regular.ttf'      = 'Violet Bar (TrueType)'
    'VioletBar-Bold.ttf'         = 'Violet Bar Bold (TrueType)'
    'VioletBarIcons-Regular.ttf' = 'Violet Bar Icons (TrueType)'
}
$ArtDir = Join-Path $ConfigDir 'nebula'

function Say([string]$Text)  { Write-Host "  $Text" }
function Step([string]$Text) { Write-Host ''; Write-Host $Text -ForegroundColor Magenta }
function Note([string]$Text) { Write-Host "  ! $Text" -ForegroundColor Yellow }

function Get-WindowsBuild {
    # Windows 10 and 11 both tell old programs they are 6.2, so ask ntdll for the real build number.
    Initialize-Native
    return [VioletTaskbar.Native]::WindowsBuild()
}

function Test-Windows11 { return (Get-WindowsBuild) -ge 22000 }

function Get-RegValue([string]$Key, [string]$Name) {
    $item = Get-ItemProperty -Path $Key -Name $Name -ErrorAction SilentlyContinue
    if ($item) { return $item.$Name }
    return $null
}

function Get-Yasb {
    # Returns Version, ProductCode and Exe of the installed YASB, or nothing.
    $keys = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
            'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
            'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
    $entry = Get-ItemProperty $keys -ErrorAction SilentlyContinue |
        Where-Object { $_.PSObject.Properties['DisplayName'] -and $_.DisplayName -match '^YASB( Reborn)?$' } |
        Select-Object -First 1
    if (-not $entry) { return $null }

    $folders = @()
    if ($entry.PSObject.Properties['InstallLocation'] -and $entry.InstallLocation) { $folders += $entry.InstallLocation }
    $folders += (Join-Path $env:ProgramFiles 'YASB'), (Join-Path $env:LOCALAPPDATA 'YASB'), (Join-Path $env:LOCALAPPDATA 'Programs\YASB')
    $path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
    $folders += $path -split ';' | Where-Object { $_ -match 'yasb' }
    $exe = $folders | ForEach-Object { Join-Path $_.Trim('"') 'yasb.exe' } | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1

    try { $version = [version]($entry.DisplayVersion -replace '[^\d.].*$', '') } catch { $version = [version]'0.0' }
    return [pscustomobject]@{ Version = $version; ProductCode = $entry.PSChildName; Exe = $exe }
}

# The versions our own parts of the bar were checked with. They replace files inside of YASB, so a guess is not good enough.
$KnownYasb = '2.0.9', '2.1.0'
function Test-KnownYasb($Yasb) { return [bool]$Yasb -and $Yasb.Version.Build -ge 0 -and $Yasb.Version.ToString(3) -in $KnownYasb }

function Stop-Yasb($Yasb) {
    if (-not (Get-Process -Name yasb -ErrorAction SilentlyContinue)) { return }
    if ($Yasb -and $Yasb.Exe) {
        $cli = Join-Path (Split-Path $Yasb.Exe) 'yasbc.exe'
        if (Test-Path -LiteralPath $cli) { Start-Process -FilePath $cli -ArgumentList 'stop', '--silent' -WindowStyle Hidden }
    }
    for ($i = 0; $i -lt 20 -and (Get-Process -Name yasb -ErrorAction SilentlyContinue); $i++) { Start-Sleep -Milliseconds 250 }
    Get-Process -Name yasb -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
}

# ---- The NebulaMapper apps: settings, files, notepad, calculator, task manager, theme maker, Alt+Tab menu ----

$AppsLinks = Join-Path ([Environment]::GetFolderPath('Programs')) 'NebulaMapper'
$AppsPath  = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\App Paths\nebula.exe'
$AppsClass = 'HKCU:\Software\Classes\nebula'
$AppsList  = [ordered]@{
    'Nebula Settings' = 'settings'; 'Nebula Files' = 'files'; 'Nebula Notepad' = 'notepad'
    'Nebula Calculator' = 'calculator'; 'Nebula Task Manager' = 'tasks'; 'Nebula Theme Maker' = 'theme'
    'Nebula Pictures' = 'pictures'; 'Nebula Clock' = 'clock'; 'Nebula Phone' = 'phone'
    'Nebula Apps' = 'apps'; 'Nebula Calendar' = 'calendar'; 'Nebula Notes' = 'notes'; 'Nebula Paint' = 'paint'
    'Nebula Music' = 'music'; 'Nebula Voice Recorder' = 'recorder'; 'Nebula Terminal' = 'terminal'
    'Nebula Space' = 'space'; 'Nebula Fonts' = 'fonts'; 'Nebula Screenshots' = 'gallery'; 'Nebula Speed Test' = 'speed'
    'Nebula Colors' = 'colors'; 'Nebula Games' = 'games'; 'Nebula Habits' = 'habits'; 'Nebula Duplicate Files' = 'twins'
    'Nebula Money' = 'money'; 'Nebula Work' = 'work'; 'Nebula Prices' = 'prices'; 'Nebula Compare' = 'compare'
    'Nebula Plans' = 'plans'; 'Nebula Backup' = 'backup'
    'Nebula Birthdays' = 'birthdays'; 'Nebula Contacts' = 'contacts'; 'Nebula Links' = 'links'; 'Nebula Stash' = 'stash'; 'Nebula Quick Texts' = 'quick'
    'Nebula Connection' = 'connection'; 'Nebula Beats' = 'beats'
    'Nebula PDF' = 'pdf'; 'Nebula Tidy' = 'tidy'; 'Nebula Ideas' = 'ideas'; 'Nebula Recipes' = 'recipes'
    'Nebula Diary' = 'diary'; 'Nebula Calm Sounds' = 'sounds'
    'Nebula Wallpaper Maker' = 'walls'; 'Nebula Change Pictures' = 'convert'
    'Nebula Learn' = 'learn'; 'Nebula Passwords' = 'passwords'; 'Nebula Pick One' = 'pick'
    'Nebula Checksums' = 'checksums'; 'Nebula Split Files' = 'split'; 'Nebula Units' = 'units'; 'Nebula Rename Files' = 'rename'
    'Nebula Focus Timer' = 'focus'; 'Nebula Shred Files' = 'shred'; 'Nebula Speed Reader' = 'reader'
    'Nebula Regex Lab' = 'regex'; 'Nebula Data Lab' = 'data'
    'Nebula Markdown Lab' = 'markdown'; 'Nebula Typing Test' = 'typing'
    'Nebula Cron Lab' = 'cron'; 'Nebula Subnet Lab' = 'subnet'
    'Nebula Readability Lab' = 'readability'; 'Nebula Contrast Lab' = 'contrast'
    'Nebula Morse Lab' = 'morse'; 'Nebula Cipher Lab' = 'cipher'; 'Nebula Pods' = 'pods'
    'Nebula Number Lab' = 'number'; 'Nebula Palette Lab' = 'palette'
'Nebula Date Lab' = 'datelab'; 'Nebula Gradient Lab' = 'gradient'; 'Nebula Lorem Lab' = 'lorem'; 'Nebula Chance Lab' = 'chance'; 'Nebula Sample Lab' = 'samplelab'; 'Nebula Vision Lab' = 'visionlab'; 'Nebula Table Lab' = 'tablelab'; 'Nebula Chart Lab' = 'chartlab'
    'Nebula To-do' = 'todo'; 'Nebula Weather' = 'weather'; 'Nebula News' = 'news'
}

function Get-AppsExe($Yasb) {
    # The apps run on YASB's own engine, so their program is a copy of yasb.exe under another name
    if (-not $Yasb -or -not $Yasb.Exe) { return $null }
    return Join-Path (Split-Path $Yasb.Exe) 'nebula.exe'
}

function Test-Apps($Yasb) {
    $exe = Get-AppsExe $Yasb
    return $exe -and (Test-Path -LiteralPath $exe) -and (Get-Item -LiteralPath $exe).Length -eq (Get-Item -LiteralPath $Yasb.Exe).Length
}

function Stop-Apps($Yasb) {
    # Asks them to close first, so that the notepad can keep what you did not save
    if (-not (Get-Process -Name nebula -ErrorAction SilentlyContinue)) { return }
    $exe = Get-AppsExe $Yasb
    if ($exe -and (Test-Path -LiteralPath $exe)) { Start-Process -FilePath $exe -ArgumentList '--quit' }
    for ($i = 0; $i -lt 24 -and (Get-Process -Name nebula -ErrorAction SilentlyContinue); $i++) { Start-Sleep -Milliseconds 250 }
    Get-Process -Name nebula -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
}

function Register-Apps([string]$Exe) {
    # Start menu entries, and links like nebula:files for the bar and for your own shortcuts
    New-Item -Path $AppsPath -Value $Exe -Force | Out-Null
    New-Item -Path "$AppsClass\shell\open\command" -Value "`"$Exe`" `"%1`"" -Force | Out-Null
    Set-Item -Path $AppsClass -Value 'URL:NebulaMapper'
    New-ItemProperty -Path $AppsClass -Name 'URL Protocol' -Value '' -PropertyType String -Force | Out-Null
    New-Item -ItemType Directory -Force -Path $AppsLinks | Out-Null
    $shell = New-Object -ComObject WScript.Shell
    foreach ($name in $AppsList.Keys) {
        $link = $shell.CreateShortcut((Join-Path $AppsLinks "$name.lnk"))
        $link.TargetPath = $Exe
        $link.Arguments = $AppsList[$name]
        $link.WorkingDirectory = $env:USERPROFILE
        $link.IconLocation = (Join-Path $ArtDir "app-$($AppsList[$name]).ico") + ',0'
        $link.Save()
    }
}

function Unregister-Apps {
    foreach ($k in $AppsPath, $AppsClass) { if (Test-Path -Path $k) { Remove-Item -Path $k -Recurse -Force } }
    if (Test-Path -LiteralPath $AppsLinks) { Remove-Item -LiteralPath $AppsLinks -Recurse -Force }
}

function Stop-Hider {
    # Gives the Windows taskbar back and ends the helper.
    if (-not (Test-Path -LiteralPath $HiderExe)) { return }
    $p = Start-Process -FilePath $HiderExe -ArgumentList '--restore' -PassThru
    if (-not $p.WaitForExit(10000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue }
    Get-Process -Name TaskbarHider -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
}

function Start-AsUser([string]$Exe) {
    # If this window has admin rights, start through Explorer so the bar does not inherit them.
    $me = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if ($me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Start-Process explorer.exe -ArgumentList "`"$Exe`"" }
    else { Start-Process -FilePath $Exe }
}

function Initialize-Native {
    if ('VioletTaskbar.Native' -as [type]) { return }
    Add-Type -IgnoreWarnings -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
namespace VioletTaskbar {
    public static class Native {
        [StructLayout(LayoutKind.Sequential)] struct KEYBDINPUT { public ushort vk, scan; public uint flags, time; public IntPtr extra; }
        [StructLayout(LayoutKind.Sequential)] struct MOUSEINPUT { public int dx, dy; public uint data, flags, time; public IntPtr extra; }
        [StructLayout(LayoutKind.Explicit)] struct UNION { [FieldOffset(0)] public MOUSEINPUT mi; [FieldOffset(0)] public KEYBDINPUT ki; }
        [StructLayout(LayoutKind.Sequential)] struct INPUT { public uint type; public UNION u; }
        [DllImport("user32.dll", SetLastError = true)] static extern uint SendInput(uint n, INPUT[] inputs, int size);
        [DllImport("gdi32.dll", CharSet = CharSet.Unicode)] public static extern int AddFontResourceEx(string file, uint flags, IntPtr reserved);
        [DllImport("gdi32.dll", CharSet = CharSet.Unicode)] public static extern bool RemoveFontResourceEx(string file, uint flags, IntPtr reserved);
        [DllImport("user32.dll")] static extern IntPtr SendMessageTimeout(IntPtr h, uint msg, IntPtr w, IntPtr l, uint flags, uint timeout, out IntPtr result);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindow(string cls, string title);
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
        public static bool BarVisible() { IntPtr h = FindWindow(null, "YasbBar"); return h != IntPtr.Zero && IsWindowVisible(h); }

        static INPUT Key(ushort vk, bool up) {
            INPUT i = new INPUT(); i.type = 1; i.u.ki.vk = vk;
            i.u.ki.flags = (up ? 2u : 0u) | ((vk == 0x5B || vk == 0x25 || vk == 0x27) ? 1u : 0u);
            return i;
        }
        // Win+Ctrl+<key>, sent in one go so no other key can slip in between.
        public static bool WinCtrl(ushort vk) {
            INPUT[] k = { Key(0x5B, false), Key(0x11, false), Key(vk, false), Key(vk, true), Key(0x11, true), Key(0x5B, true) };
            return SendInput((uint)k.Length, k, Marshal.SizeOf(typeof(INPUT))) == k.Length;
        }
        [DllImport("user32.dll", CharSet = CharSet.Unicode, EntryPoint = "SendMessageTimeoutW")] static extern IntPtr SendSetting(IntPtr h, uint msg, IntPtr w, string l, uint flags, uint timeout, out IntPtr result);
        public static void ColorsChanged() { IntPtr r; SendSetting((IntPtr)0xffff, 0x001A, IntPtr.Zero, "ImmersiveColorSet", 2, 1000, out r); }
        public static void FontsChanged() { IntPtr r; SendMessageTimeout((IntPtr)0xffff, 0x001D, IntPtr.Zero, IntPtr.Zero, 2, 1000, out r); }

        [StructLayout(LayoutKind.Sequential)]
        struct OSVERSIONINFOEX {
            public int dwOSVersionInfoSize, dwMajorVersion, dwMinorVersion, dwBuildNumber, dwPlatformId;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string szCSDVersion;
            public ushort wServicePackMajor, wServicePackMinor, wSuiteMask;
            public byte wProductType, wReserved;
        }
        [DllImport("ntdll.dll")] static extern int RtlGetVersion(ref OSVERSIONINFOEX info);
        public static int WindowsBuild() {
            OSVERSIONINFOEX v = new OSVERSIONINFOEX();
            v.dwOSVersionInfoSize = Marshal.SizeOf(typeof(OSVERSIONINFOEX));
            return RtlGetVersion(ref v) == 0 ? v.dwBuildNumber : 0;
        }
    }
}
'@
}

function Get-DesktopCount {
    $ids = Get-RegValue $DesktopKey 'VirtualDesktopIDs'
    if ($ids) { return [int]($ids.Length / 16) }
    return 1
}

function Get-DesktopIndex {
    # Position of the current desktop, starting at 1.
    $ids = Get-RegValue $DesktopKey 'VirtualDesktopIDs'
    $now = Get-RegValue $DesktopKey 'CurrentVirtualDesktop'
    if ($ids -and $now) {
        $want = [BitConverter]::ToString($now)
        for ($i = 0; $i -lt $ids.Length / 16; $i++) {
            if ([BitConverter]::ToString($ids, $i * 16, 16) -eq $want) { return $i + 1 }
        }
    }
    return 1
}

function Wait-DesktopCount([int]$NotEqualTo) {
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 150
        if ((Get-DesktopCount) -ne $NotEqualTo) { return $true }
    }
    return $false
}

function Add-Font([string]$Source, [string]$Name) {
    # Installs a font for this user. If an older copy is still in use, the new one goes in under another file name.
    $file = Split-Path $Source -Leaf
    $hash = (Get-FileHash -LiteralPath $Source -Algorithm SHA256).Hash
    $to = Get-RegValue $FontsKey $Name
    if (-not $to -or -not (Test-Path -LiteralPath $to) -or (Get-FileHash -LiteralPath $to -Algorithm SHA256).Hash -ne $hash) {
        Remove-Font $file $Name
        $to = Join-Path $FontsDir $file
        try { Copy-Item -LiteralPath $Source -Destination $to -Force }
        catch {
            $to = Join-Path $FontsDir ('{0}_{1}.ttf' -f [IO.Path]::GetFileNameWithoutExtension($file), $hash.Substring(0, 8))
            Copy-Item -LiteralPath $Source -Destination $to -Force
        }
    }
    New-ItemProperty -Path $FontsKey -Name $Name -Value $to -PropertyType String -Force | Out-Null
    [void][VioletTaskbar.Native]::AddFontResourceEx($to, 0, [IntPtr]::Zero)
}

function Remove-Font([string]$File, [string]$Name) {
    $base = [IO.Path]::GetFileNameWithoutExtension($File)
    foreach ($f in @(Get-ChildItem -Path $FontsDir -Filter "$base*.ttf" -ErrorAction SilentlyContinue)) {
        for ($i = 0; $i -lt 10 -and [VioletTaskbar.Native]::RemoveFontResourceEx($f.FullName, 0, [IntPtr]::Zero); $i++) { }
        Remove-Item -LiteralPath $f.FullName -Force -ErrorAction SilentlyContinue
    }
    Remove-ItemProperty -Path $FontsKey -Name $Name -ErrorAction SilentlyContinue
}

# ---- App icons in the theme colors. This changes one file of YASB, see patch-yasb.ps1 ----

function Get-YasbLibrary($Yasb) {
    if (-not $Yasb -or -not $Yasb.Exe) { return $null }
    $file = Join-Path (Split-Path $Yasb.Exe) 'lib\library.zip'
    if (Test-Path -LiteralPath $file) { return $file }
    return $null
}

function Initialize-LibraryPatch {
    if (-not ('NebulaTaskbar.LibraryPatch' -as [type])) { Add-Type -IgnoreWarnings -Path (Join-Path $PSScriptRoot 'LibraryPatch.cs') }
}

function Get-MySid { return [Security.Principal.WindowsIdentity]::GetCurrent().User }

function Test-MayPatch([string]$Library) {
    # The first install gives your account the right to change these three files, so that updates can run by themselves
    $sid = Get-MySid
    foreach ($file in $Library, "$Library.original", (Join-Path (Split-Path (Split-Path $Library)) 'nebula.exe')) {
        try {
            $rules = [IO.File]::GetAccessControl($file).GetAccessRules($true, $false, [Security.Principal.SecurityIdentifier])
            if (-not @($rules | Where-Object { $_.IdentityReference -eq $sid -and $_.AccessControlType -eq 'Allow' -and ($_.FileSystemRights -band 'Modify') -eq 'Modify' })) { return $false }
        }
        catch { return $false }
    }
    return $true
}

function Invoke-LibraryPatch([string]$Action, [string]$Library, [string]$ProductCode) {
    # Asks for admin rights when they are needed, and returns the exit code. Fails if permission is not given.
    $list = '-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', "`"$(Join-Path $PSScriptRoot 'patch-yasb.ps1')`"", '-Action', $Action, '-Library', "`"$Library`""
    if ($ProductCode) { $list += '-ProductCode', $ProductCode }
    if ($Action -eq 'apply' -and (Test-MayPatch $Library)) { $p = Start-Process powershell.exe -ArgumentList $list -WindowStyle Hidden -PassThru -Wait }
    else { $p = Start-Process powershell.exe -ArgumentList ($list + @('-Owner', (Get-MySid).Value)) -Verb RunAs -PassThru -Wait }
    return $p.ExitCode
}

# ---- The kept copy of the installed version ----

function Get-KeptVersion {
    $file = Join-Path $AppDir 'files\version.txt'
    if (-not (Test-Path -LiteralPath $file)) { return $null }
    try { return [version]([IO.File]::ReadAllText($file)).Trim() } catch { return $null }
}

function Test-KeptIsNewer {
    # True in a folder that is older than what the automatic updates have installed since
    $kept = Get-KeptVersion
    return $kept -and $kept -gt [version]([IO.File]::ReadAllText((Join-Path $PSScriptRoot 'version.txt'))).Trim()
}

function Save-OwnCopy {
    # Automatic updates and uninstalling work from this copy, so the folder you extracted can go
    $from = Split-Path $PSScriptRoot
    if ($from.TrimEnd('\') -eq $AppDir) { return }
    $new = "$AppDir.new"; $old = "$AppDir.old"
    foreach ($d in $new, $old) { if (Test-Path -LiteralPath $d) { Remove-Item -LiteralPath $d -Recurse -Force } }
    New-Item -ItemType Directory -Force -Path $new | Out-Null
    Get-ChildItem -LiteralPath $from -File | Where-Object { $_.Extension -in '.bat', '.txt' } | Copy-Item -Destination $new -Force
    Copy-Item -LiteralPath $PSScriptRoot -Destination (Join-Path $new 'files') -Recurse -Force
    if (Test-Path -LiteralPath $AppDir) { Move-Item -LiteralPath $AppDir -Destination $old }
    try { Move-Item -LiteralPath $new -Destination $AppDir }
    catch { if (Test-Path -LiteralPath $old) { Move-Item -LiteralPath $old -Destination $AppDir }; throw }
    Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue
}

function Register-Uninstall([string]$Version) {
    # Shows it in Settings > Apps, where it can be uninstalled too
    New-Item -Path $RemoveKey -Force | Out-Null
    $values = [ordered]@{
        DisplayName = 'NebulaMapper Taskbar'; DisplayVersion = $Version; Publisher = 'NebulaMapper'
        DisplayIcon = (Join-Path $ArtDir 'app-theme.ico'); InstallLocation = $AppDir
        UninstallString = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $AppDir 'files\uninstall.ps1')`" -Pause"
    }
    foreach ($n in $values.Keys) { New-ItemProperty -Path $RemoveKey -Name $n -Value $values[$n] -PropertyType String -Force | Out-Null }
    foreach ($n in 'NoModify', 'NoRepair') { New-ItemProperty -Path $RemoveKey -Name $n -Value 1 -PropertyType DWord -Force | Out-Null }
}

# ---- Windows' own colors: dark mode, violet accent, dark violet title bars ----

$AppColors = @(
    @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'; Name = 'AppsUseLightTheme';    Type = 'DWord';  Value = 0 }
    @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'; Name = 'SystemUsesLightTheme'; Type = 'DWord';  Value = 0 }
    @{ Path = 'HKCU:\Control Panel\Desktop';                Name = 'AutoColorization';     Type = 'DWord';  Value = 0 }
    @{ Path = 'HKCU:\Software\Microsoft\Windows\DWM';      Name = 'ColorPrevalence';      Type = 'DWord';  Value = 1 }
    @{ Path = 'HKCU:\Software\Microsoft\Windows\DWM';      Name = 'AccentColor';          Type = 'DWord';  Value = 0xFF50182A }   # active title bar #2A1850, written as ABGR
    @{ Path = 'HKCU:\Software\Microsoft\Windows\DWM';      Name = 'AccentColorInactive';  Type = 'DWord';  Value = 0xFF240F0B }   # other title bars #0B0F24
    @{ Path = 'HKCU:\Software\Microsoft\Windows\DWM';      Name = 'ColorizationColor';      Type = 'DWord'; Value = 0xC47C5CF0 }
    @{ Path = 'HKCU:\Software\Microsoft\Windows\DWM';      Name = 'ColorizationAfterglow';  Type = 'DWord'; Value = 0xC47C5CF0 }
    @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent'; Name = 'AccentColorMenu'; Type = 'DWord'; Value = 0xFFF05C7C }   # accent #7C5CF0
    @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent'; Name = 'StartColorMenu';  Type = 'DWord'; Value = 0xFFC2433E }
    # Three lighter shades, the accent, three darker shades, and one spare
    @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent'; Name = 'AccentPalette';   Type = 'Binary'
       Value = [byte[]](0xD6,0xCB,0xFF,0, 0xB8,0xA6,0xFF,0, 0x9A,0x82,0xFA,0, 0x7C,0x5C,0xF0,0, 0x5E,0x43,0xC2,0, 0x43,0x2F,0x90,0, 0x2A,0x1C,0x5E,0, 0xFF,0x2A,0x55,0) }
)

function Format-RegValue($Value) {
    # One spelling for numbers and byte lists, so that values from the registry and from the record can be compared
    if ($null -eq $Value) { return '' }
    if ($Value -is [array]) { return ($Value | ForEach-Object { [int]$_ }) -join ',' }
    if ($Value -is [string]) { return $Value }
    return [string]([int64]$Value -band 0xFFFFFFFFL)
}

function Set-RegColor($Item, $Value) {
    if (-not (Test-Path $Item.Path)) { New-Item -Path $Item.Path -Force | Out-Null }
    if ($Item.Type -eq 'Binary') { $Value = [byte[]]@($Value) }
    else { $Value = [BitConverter]::ToInt32([BitConverter]::GetBytes([int64]$Value), 0) }
    New-ItemProperty -Path $Item.Path -Name $Item.Name -Value $Value -PropertyType $Item.Type -Force | Out-Null
}

function Get-AppColors {
    # The values in use now, for the record
    foreach ($c in $AppColors) { [pscustomobject]@{ Name = $c.Name; Value = Format-RegValue (Get-RegValue $c.Path $c.Name) } }
}

function Set-AppColors {
    foreach ($c in $AppColors) { Set-RegColor $c $c.Value }
    [VioletTaskbar.Native]::ColorsChanged()
}

function Restore-AppColors($Before, [bool]$All) {
    foreach ($c in $AppColors) {
        $old = $Before | Where-Object { $_.Name -eq $c.Name } | Select-Object -First 1
        if (-not $old) { continue }
        # A color you picked yourself in the meantime stays, unless it came from the theme maker
        if (-not $All -and (Format-RegValue (Get-RegValue $c.Path $c.Name)) -ne (Format-RegValue $c.Value)) { continue }
        if ($old.Value -eq '') { Remove-ItemProperty -Path $c.Path -Name $c.Name -ErrorAction SilentlyContinue }
        elseif ($c.Type -eq 'Binary') { Set-RegColor $c ($old.Value -split ',' | ForEach-Object { [byte]$_ }) }
        else { Set-RegColor $c ([int64]$old.Value) }
    }
    [VioletTaskbar.Native]::ColorsChanged()
}

# ---- Themes for the inside of apps that can load one ----

$TerminalTheme = Join-Path $env:LOCALAPPDATA 'Microsoft\Windows Terminal\Fragments\NebulaMapper\nebula.json'
$CodeSettings  = Join-Path $env:APPDATA 'Code\User\settings.json'
$ObsDir        = Join-Path $env:APPDATA 'obs-studio'
$ObsTheme      = 'com.nebulamapper.Nebula'
$DiscordMods   = (Join-Path $env:APPDATA 'Vencord'), (Join-Path $env:APPDATA 'vesktop')
$DiscordFile   = 'NebulaMapper.theme.css'

function Edit-File([string]$File, [scriptblock]$Change) {
    # Keeps the file's own way of marking UTF-8. The change gets the text and returns the new text.
    $bytes = [IO.File]::ReadAllBytes($File)
    $mark = $bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF
    $old = [IO.File]::ReadAllText($File)
    $new = & $Change $old
    if ($new -cne $old) { [IO.File]::WriteAllText($File, $new, (New-Object Text.UTF8Encoding $mark)) }
}

function Find-Code {
    $places = (Join-Path $env:LOCALAPPDATA 'Programs\Microsoft VS Code\bin\code.cmd'), (Join-Path $env:ProgramFiles 'Microsoft VS Code\bin\code.cmd')
    return $places | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}

function Invoke-Code([string]$Code, [string[]]$Arguments) {
    $p = Start-Process -FilePath $Code -ArgumentList $Arguments -WindowStyle Hidden -PassThru
    if (-not $p.WaitForExit(90000)) { throw 'VS Code did not answer.' }
}

$CodeThemeLine = '"workbench\.colorTheme"\s*:\s*"((?:[^"\\]|\\.)*)"'

function Get-CodeTheme {
    if (-not (Test-Path -LiteralPath $CodeSettings)) { return '' }
    $m = [regex]::Match([IO.File]::ReadAllText($CodeSettings), $CodeThemeLine)
    if ($m.Success) { return $m.Groups[1].Value }
    return ''
}

function Set-CodeTheme([string]$Name) {
    if (-not (Test-Path -LiteralPath $CodeSettings)) {
        if (-not $Name) { return }
        New-Item -ItemType Directory -Force -Path (Split-Path $CodeSettings) | Out-Null
        [IO.File]::WriteAllText($CodeSettings, "{`r`n    `"workbench.colorTheme`": `"$Name`"`r`n}`r`n")
        return
    }
    Edit-File $CodeSettings {
        param($text)
        $m = [regex]::Match($text, $CodeThemeLine)
        if ($m.Success -and $Name) { return $text.Substring(0, $m.Groups[1].Index) + $Name + $text.Substring($m.Groups[1].Index + $m.Groups[1].Length) }
        if ($m.Success) { return [regex]::Replace($text, '[ \t]*' + $CodeThemeLine + '[ \t]*,?[ \t]*(\r?\n)?', '') }
        if (-not $Name) { return $text }
        $at = $text.IndexOf('{')
        if ($at -lt 0) { return "{`r`n    `"workbench.colorTheme`": `"$Name`"`r`n}`r`n" }
        $comma = if ($text.Substring($at) -match '"') { ',' } else { '' }
        return $text.Substring(0, $at + 1) + "`r`n    `"workbench.colorTheme`": `"$Name`"$comma" + $text.Substring($at + 1)
    }
}

function Find-ObsSettings {
    # OBS 31 and newer keep the chosen theme in user.ini, older ones in global.ini
    return 'user.ini', 'global.ini' | ForEach-Object { Join-Path $ObsDir $_ } | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}

$ObsThemeLine = '(?ms)(^\[Appearance\][^\[]*?^Theme=)([^\r\n]*)'

function Get-ObsTheme([string]$File) {
    $m = [regex]::Match([IO.File]::ReadAllText($File), $ObsThemeLine)
    if ($m.Success) { return $m.Groups[2].Value }
    return ''
}

function Set-ObsTheme([string]$File, [string]$Name) {
    Edit-File $File {
        param($text)
        $m = [regex]::Match($text, $ObsThemeLine)
        if ($m.Success) { return $text.Substring(0, $m.Groups[2].Index) + $Name + $text.Substring($m.Groups[2].Index + $m.Groups[2].Length) }
        $m = [regex]::Match($text, '(?m)^\[Appearance\][^\r\n]*\r?\n')
        if ($m.Success) { return $text.Insert($m.Index + $m.Length, "Theme=$Name`r`n") }
        return $text.TrimEnd() + "`r`n`r`n[Appearance]`r`nTheme=$Name`r`n"
    }
}

function Set-DiscordTheme([string]$Mod, [bool]$On) {
    # Returns $true if the theme is on or off as asked
    $settings = Join-Path $Mod 'settings\settings.json'
    if (-not (Test-Path -LiteralPath $settings)) { return $false }
    if (Get-Process -Name Discord, DiscordPTB, DiscordCanary, vesktop -ErrorAction SilentlyContinue) { return $false }   # it would write its own settings back
    Edit-File $settings {
        param($text)
        $has = $text.Contains("`"$DiscordFile`"")
        if ($On -and -not $has) { return [regex]::Replace($text, '("enabledThemes"\s*:\s*\[)(\s*)(\]?)', { param($m) $m.Groups[1].Value + "`"$DiscordFile`"" + $(if ($m.Groups[3].Value) { ']' } else { ', ' }) }) }
        if (-not $On -and $has) { return [regex]::Replace($text, '"' + [regex]::Escape($DiscordFile) + '"\s*,?\s*', '') -replace ',(\s*\])', '$1' }
        return $text
    }
    return [IO.File]::ReadAllText($settings).Contains("`"$DiscordFile`"") -eq $On
}

function Add-NewShortcuts([string]$Mine, [string]$Ours, [string]$Before) {
    # Adds the shortcuts that are new in this version to your own list. Leaves out keys you use already.
    $line = '^\s*([^#=\s][^=]*?)\s*=\s*(.+?)(?:\s{2,}#.*)?\s*$'
    $keep = @([IO.File]::ReadAllLines($Mine) | Where-Object { $_ -notmatch '@tint\b' })   # the screen coloring no longer exists
    # Ctrl+Alt+comma opened Windows' settings before there were our own
    $keep = @($keep | ForEach-Object { if ($_ -match '^ctrl\+alt\+comma = ms-settings:\s+# Windows settings$') { 'ctrl+alt+comma = nebula:settings   # Settings' } else { $_ } })
    $keys = @{}; $does = @{}
    foreach ($l in $keep) { if ($l -match $line) { $keys[($Matches[1] -replace '\s').ToLower()] = 1; $does[$Matches[2].ToLower()] = 1 } }
    $new = @([IO.File]::ReadAllLines($Ours) | Where-Object { $_ -match $line -and -not $keys[($Matches[1] -replace '\s').ToLower()] -and -not $does[$Matches[2].ToLower()] })
    # What came with the version before is not new. When it is not in your list, you took it out.
    if ($Before -and (Test-Path -LiteralPath $Before)) { $known = [IO.File]::ReadAllLines($Before); $new = @($new | Where-Object { $known -notcontains $_ }) }
    if ($new) { $keep += @('', '# New in this version') + $new }
    [IO.File]::WriteAllLines($Mine, [string[]]$keep, (New-Object Text.UTF8Encoding $false))
    return $new.Count
}

function Set-AppThemes($Before) {
    # Puts the themes in and returns what was there before, for Remove-AppThemes. $Before is the record of the last time.
    $from = Join-Path $PSScriptRoot 'apps'
    $record = @{}
    if ($Before) { foreach ($p in $Before.PSObject.Properties) { $record[$p.Name] = $p.Value } }

    try {
        New-Item -ItemType Directory -Force -Path (Split-Path $TerminalTheme) | Out-Null
        Copy-Item -LiteralPath (Join-Path $from 'windows-terminal.json') -Destination $TerminalTheme -Force
        Say 'Terminal: done. A color scheme you picked yourself stays.'
    }
    catch { Note "Terminal: $($_.Exception.Message)" }

    $code = Find-Code
    if ($code) {
        try {
            Invoke-Code $code '--install-extension', "`"$(Join-Path $from 'nebulamapper-theme.vsix')`"", '--force'
            # Only the first time, so a theme you picked later is left alone
            if (-not $record.ContainsKey('Code')) { $record['Code'] = Get-CodeTheme; Set-CodeTheme 'NebulaMapper' }
            Say 'VS Code: done.'
        }
        catch { Note "VS Code: $($_.Exception.Message)" }
    }

    if (Test-Path -LiteralPath $ObsDir) {
        try {
            $themes = Join-Path $ObsDir 'themes'
            New-Item -ItemType Directory -Force -Path $themes | Out-Null
            Copy-Item -LiteralPath (Join-Path $from 'NebulaMapper.ovt') -Destination $themes -Force
            $ini = Find-ObsSettings
            if ($record.ContainsKey('Obs')) { Say 'OBS: done.' }
            elseif (-not $ini -or (Get-Process -Name obs64 -ErrorAction SilentlyContinue)) { Note 'OBS is open. Pick NebulaMapper in its Settings > Appearance > Style, or close it and run Update.bat.' }
            else { $record['Obs'] = Get-ObsTheme $ini; Set-ObsTheme $ini $ObsTheme; Say 'OBS: done.' }
        }
        catch { Note "OBS: $($_.Exception.Message)" }
    }

    foreach ($mod in $DiscordMods | Where-Object { Test-Path -LiteralPath $_ }) {
        try {
            New-Item -ItemType Directory -Force -Path (Join-Path $mod 'themes') | Out-Null
            Copy-Item -LiteralPath (Join-Path $from $DiscordFile) -Destination (Join-Path $mod 'themes') -Force
            $name = Split-Path $mod -Leaf
            if ($record.ContainsKey($name)) { Say 'Discord: done.' }
            elseif (Set-DiscordTheme $mod $true) { $record[$name] = 'on'; Say 'Discord: done.' }
            else { Note 'Discord: turn NebulaMapper on in its Settings > Vencord > Themes.' }
        }
        catch { Note "Discord: $($_.Exception.Message)" }
    }

    $browser = Join-Path $ArtDir 'browser-theme'
    New-Item -ItemType Directory -Force -Path $browser | Out-Null
    Copy-Item -Path (Join-Path $from 'browser-theme\*') -Destination $browser -Force
    return [pscustomobject]$record
}

function Remove-AppThemes($Before) {
    $had = { param($n) $Before -and $Before.PSObject.Properties[$n] }
    if (Test-Path -LiteralPath $TerminalTheme) { Remove-Item -LiteralPath (Split-Path $TerminalTheme) -Recurse -Force }
    if (& $had 'Code') {
        if ((Get-CodeTheme) -eq 'NebulaMapper') { Set-CodeTheme $Before.Code }
        $code = Find-Code
        if ($code) { Invoke-Code $code '--uninstall-extension', 'nebulamapper.nebulamapper-theme' }
    }
    $ini = Find-ObsSettings
    if ($ini -and (Get-ObsTheme $ini) -eq $ObsTheme) {
        if (Get-Process -Name obs64 -ErrorAction SilentlyContinue) { throw 'close OBS first, then run this again.' }
        $old = if (& $had 'Obs') { $Before.Obs } else { '' }
        if (-not $old) { $old = 'com.obsproject.Yami.Original' }
        Set-ObsTheme $ini $old
    }
    Remove-Item -LiteralPath (Join-Path $ObsDir 'themes\NebulaMapper.ovt') -Force -ErrorAction SilentlyContinue
    foreach ($mod in $DiscordMods | Where-Object { Test-Path -LiteralPath $_ }) {
        [void](Set-DiscordTheme $mod $false)
        Remove-Item -LiteralPath (Join-Path $mod "themes\$DiscordFile") -Force -ErrorAction SilentlyContinue
    }
    Remove-Item -LiteralPath (Join-Path $ArtDir 'browser-theme') -Recurse -Force -ErrorAction SilentlyContinue
}
