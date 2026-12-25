// The small helper behind the NebulaMapper taskbar. This is what it does:
//   1. Hides the Windows taskbar while the YASB bar is on screen, and gives it back as soon as it is not.
//   2. Makes a tap on the Windows key open the bar's search. Win+E, Win+D and the rest are left alone.
//      It also sends Alt+Tab to the bar's own menu. It only looks at those keys. Nothing is stored or sent anywhere.
//   3. Gives every File Explorer window the same app name tag, so that the bar groups them under one icon.
//   4. Glowing window borders and keeping the PC awake. (The glow needs Windows 11; on Windows 10 it is skipped.)
//   5. The shortcuts in shortcuts.txt, with tools for windows, colors and the clipboard. A tool only runs when
//      you press its keys. It never changes the colors of the screen.
//   6. Keeps the NebulaMapper apps (nebula.exe: settings, files, the Alt+Tab menu) ready while the bar is there.
// Run without arguments to start, with --restore to stop the running copy and bring the taskbar back.
// Written for the C# compiler that ships with Windows (C# 5).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

namespace VioletTaskbar
{
    static class TaskbarHider
    {
        const string RegKey = @"Software\VioletTaskbar";
        const string RegValue = "OriginalTaskbarState";
        const string MutexName = "VioletTaskbar.Hider";
        const string StopName = "VioletTaskbar.Hider.Stop";

        const int SW_HIDE = 0, SW_MAXIMIZE = 3, SW_SHOWNOACTIVATE = 4, SW_SHOW = 5, SW_MINIMIZE = 6, SW_RESTORE = 9;
        const int ABM_GETSTATE = 4, ABM_SETSTATE = 10, ABS_AUTOHIDE = 1;
        const uint EVENT_OBJECT_CREATE = 0x8000, EVENT_OBJECT_SHOW = 0x8002, WINEVENT_OUTOFCONTEXT = 0, WINEVENT_SKIPOWNPROCESS = 2;
        const uint PROCESS_QUERY_LIMITED_INFORMATION = 0x1000;

        delegate bool EnumProc(IntPtr hwnd, IntPtr lParam);
        delegate void WinEventProc(IntPtr hook, uint ev, IntPtr hwnd, int idObject, int idChild, uint thread, uint time);

        [StructLayout(LayoutKind.Sequential)]
        struct RECT { public int Left, Top, Right, Bottom; }

        [StructLayout(LayoutKind.Sequential)]
        struct APPBARDATA
        {
            public int cbSize;
            public IntPtr hWnd;
            public uint uCallbackMessage;
            public uint uEdge;
            public RECT rc;
            public IntPtr lParam;
        }

        [DllImport("shell32.dll")] static extern UIntPtr SHAppBarMessage(int msg, ref APPBARDATA data);
        [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr hwnd, StringBuilder text, int max);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string cls, string title);
        [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd, int cmd);
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
        [DllImport("user32.dll")] static extern IntPtr SetWinEventHook(uint min, uint max, IntPtr mod, WinEventProc cb, uint pid, uint tid, uint flags);
        [DllImport("user32.dll")] static extern bool UnhookWinEvent(IntPtr hook);
        [DllImport("user32.dll")] static extern bool IsWindow(IntPtr hwnd);
        [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint access, bool inherit, uint pid);
        [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern bool QueryFullProcessImageName(IntPtr h, int flags, StringBuilder text, ref int size);

        static WinEventProc hookProc;   // kept in a field so it is not garbage collected
        static IntPtr hook = IntPtr.Zero;
        static uint hookedPid;
        static bool hiding;
        static int missedTicks;
        static volatile bool barUp;

        [STAThread]
        static int Main(string[] args)
        {
            SetProcessDPIAware();
            bool stopOnly = args.Length > 0 && args[0] == "--restore";
            using (EventWaitHandle stop = new EventWaitHandle(false, EventResetMode.ManualReset, StopName))
            using (Mutex single = new Mutex(false, MutexName))
            {
                if (stopOnly)
                {
                    stop.Set();
                    bool stopped = Acquire(single, 5000);
                    Restore();
                    stop.Reset();
                    if (stopped) single.ReleaseMutex();
                    return stopped ? 0 : 1;
                }

                if (!Acquire(single, 0)) return 0;   // already running
                try
                {
                    stop.Reset();
                    hookProc = OnWindowShown;
                    createProc = OnWindowCreated;
                    createHook = SetWinEventHook(EVENT_OBJECT_CREATE, EVENT_OBJECT_CREATE, IntPtr.Zero, createProc, 0, 0, WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS);
                    TagExplorerWindows();
                    StartExtras();
                    // Windows drops slow keyboard hooks, so this one gets a thread of its own.
                    Thread keys = new Thread(WatchKeys);
                    keys.IsBackground = true;
                    keys.Priority = ThreadPriority.AboveNormal;
                    keys.Start();
                    using (System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer())
                    {
                        int turn = 0;
                        timer.Interval = 500;
                        timer.Tick += delegate
                        {
                            if (stop.WaitOne(0)) { Application.ExitThread(); return; }
                            Tick();
                            // New folder windows are reported when they open. This only catches one that was missed.
                            if (turn++ % 6 == 0) TagExplorerWindows();
                            ExtrasTick();
                            // Behind a game or a video there is little to do
                            int wait = turn % 4 == 0 && FullScreen() && ReadSetting("Rest", 1) != 0 ? 2000 : turn % 4 == 0 ? 500 : timer.Interval;
                            if (wait != timer.Interval) timer.Interval = wait;
                        };
                        timer.Start();
                        Application.Run();
                    }
                }
                finally
                {
                    if (hook != IntPtr.Zero) UnhookWinEvent(hook);
                    if (createHook != IntPtr.Zero) UnhookWinEvent(createHook);
                    foreach (IntPtr h in tagged) SetAppId(h, null);
                    StopExtras();
                    Restore();
                    single.ReleaseMutex();
                }
            }
            return 0;
        }

        static bool Acquire(Mutex m, int ms)
        {
            try { return m.WaitOne(ms); }
            catch (AbandonedMutexException) { return true; }
        }

        static void Tick()
        {
            barUp = BarExists();
            if (barUp)
            {
                missedTicks = 0;
                Hide();
            }
            else
            {
                // Wait 4 seconds before giving up, so a bar reload does not flash the old taskbar.
                missedTicks++;
                if (missedTicks == 8) Restore();
            }
        }

        static void Hide()
        {
            List<IntPtr> bars = NativeTaskbars();
            if (bars.Count == 0) return;   // Explorer is restarting

            if (!hiding)
            {
                // Remember the user's own auto-hide setting once, before it is changed.
                if (ReadSaved() < 0) WriteSaved(GetState(bars[0]));
                hiding = true;
            }
            // Auto-hide hands the taskbar's strip of the screen back to maximized windows.
            if ((GetState(bars[0]) & ABS_AUTOHIDE) == 0) SetState(bars[0], GetState(bars[0]) | ABS_AUTOHIDE);
            foreach (IntPtr h in bars) if (IsWindowVisible(h)) ShowWindow(h, SW_HIDE);

            uint pid;
            GetWindowThreadProcessId(bars[0], out pid);
            if (pid != hookedPid)
            {
                if (hook != IntPtr.Zero) UnhookWinEvent(hook);
                hook = SetWinEventHook(EVENT_OBJECT_SHOW, EVENT_OBJECT_SHOW, IntPtr.Zero, hookProc, pid, 0, WINEVENT_OUTOFCONTEXT);
                hookedPid = pid;
            }
        }

        // Explorer shows its taskbar again now and then (Start menu, app alerts). Hide it straight away.
        static void OnWindowShown(IntPtr h, uint ev, IntPtr hwnd, int idObject, int idChild, uint thread, uint time)
        {
            if (hiding && idObject == 0 && hwnd != IntPtr.Zero && IsNativeTaskbar(hwnd)) ShowWindow(hwnd, SW_HIDE);
        }

        static void Restore()
        {
            hiding = false;
            int saved = ReadSaved();
            List<IntPtr> bars = NativeTaskbars();
            if (saved >= 0 && bars.Count > 0)
            {
                SetState(bars[0], saved);
                DeleteSaved();
            }
            foreach (IntPtr b in bars) if (!IsWindowVisible(b)) ShowWindow(b, SW_SHOWNOACTIVATE);
        }

        static bool BarExists()
        {
            IntPtr h = IntPtr.Zero;
            while ((h = FindWindowEx(IntPtr.Zero, h, null, "YasbBar")) != IntPtr.Zero)
                if (ProcessName(h) == "yasb.exe") return true;
            return false;
        }

        static List<IntPtr> NativeTaskbars()
        {
            List<IntPtr> found = new List<IntPtr>();
            EnumWindows(delegate(IntPtr h, IntPtr l)
            {
                if (IsNativeTaskbar(h))
                {
                    if (ClassOf(h) == "Shell_TrayWnd") found.Insert(0, h); else found.Add(h);
                }
                return true;
            }, IntPtr.Zero);
            return found;
        }

        // YASB can create its own window called Shell_TrayWnd, so the owner has to be Explorer.
        static bool IsNativeTaskbar(IntPtr h)
        {
            string c = ClassOf(h);
            return (c == "Shell_TrayWnd" || c == "Shell_SecondaryTrayWnd") && ProcessName(h) == "explorer.exe";
        }

        static string ClassOf(IntPtr h)
        {
            StringBuilder sb = new StringBuilder(64);
            GetClassName(h, sb, sb.Capacity);
            return sb.ToString();
        }

        static string ProcessName(IntPtr h)
        {
            uint pid;
            GetWindowThreadProcessId(h, out pid);
            IntPtr p = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid);
            if (p == IntPtr.Zero) return "";
            try
            {
                StringBuilder sb = new StringBuilder(1024);
                int n = sb.Capacity;
                if (!QueryFullProcessImageName(p, 0, sb, ref n)) return "";
                string path = sb.ToString();
                return path.Substring(path.LastIndexOf('\\') + 1).ToLowerInvariant();
            }
            finally { CloseHandle(p); }
        }

        static int GetState(IntPtr bar)
        {
            APPBARDATA d = NewData(bar);
            return (int)SHAppBarMessage(ABM_GETSTATE, ref d).ToUInt32();
        }

        static void SetState(IntPtr bar, int state)
        {
            APPBARDATA d = NewData(bar);
            d.lParam = new IntPtr(state);
            SHAppBarMessage(ABM_SETSTATE, ref d);
        }

        static APPBARDATA NewData(IntPtr bar)
        {
            APPBARDATA d = new APPBARDATA();
            d.cbSize = Marshal.SizeOf(typeof(APPBARDATA));
            d.hWnd = bar;
            return d;
        }

        // ---------------------------------------------------------------- Windows key opens the search

        const int WH_KEYBOARD_LL = 13, WM_KEYDOWN = 0x100, WM_SYSKEYDOWN = 0x104;
        const ushort VK_LWIN = 0x5B, VK_RWIN = 0x5C, VK_NONE = 0xE8, VK_F24 = 0x87;
        static readonly IntPtr Marker = new IntPtr(0x4E45424C);   // marks the keys this program sends itself

        delegate IntPtr KeyProc(int code, IntPtr msg, IntPtr data);

        [StructLayout(LayoutKind.Sequential)]
        struct KEYEVENT { public uint vk, scan, flags, time; public IntPtr extra; }
        [StructLayout(LayoutKind.Sequential)]
        struct KEYBDINPUT { public ushort vk, scan; public uint flags, time; public IntPtr extra; }
        [StructLayout(LayoutKind.Sequential)]
        struct MOUSEINPUT { public int dx, dy; public uint data, flags, time; public IntPtr extra; }
        [StructLayout(LayoutKind.Explicit)]
        struct INPUTUNION { [FieldOffset(0)] public MOUSEINPUT mi; [FieldOffset(0)] public KEYBDINPUT ki; }
        [StructLayout(LayoutKind.Sequential)]
        struct INPUT { public uint type; public INPUTUNION u; }

        [DllImport("user32.dll", SetLastError = true)] static extern IntPtr SetWindowsHookEx(int id, KeyProc cb, IntPtr mod, uint thread);
        [DllImport("user32.dll")] static extern bool UnhookWindowsHookEx(IntPtr h);
        [DllImport("user32.dll")] static extern IntPtr CallNextHookEx(IntPtr h, int code, IntPtr msg, IntPtr data);
        [DllImport("user32.dll")] static extern short GetAsyncKeyState(int vk);
        [DllImport("user32.dll", SetLastError = true)] static extern uint SendInput(uint n, INPUT[] inputs, int size);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr GetModuleHandle(string name);

        static KeyProc keyProc;
        static IntPtr keyHook = IntPtr.Zero;
        static bool winAlone;   // Win is down and nothing else has been pressed since

        // Win+Shift+S stays with Windows, unless you chose our own tool in the settings
        static bool SystemShots()
        {
            using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RegKey))
            {
                object v = k == null ? null : k.GetValue("Shots");
                return !(v is string) || (string)v != "ours";
            }
        }

        static bool WindowsKeyOpensSearch()
        {
            using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RegKey))
            {
                object v = k == null ? null : k.GetValue("WindowsKey");
                return !(v is string) || (string)v != "start";
            }
        }

        static void WatchKeys()
        {
            keyProc = OnKey;
            SetKeyHook();
            int ticks = 0;
            using (System.Windows.Forms.Timer renew = new System.Windows.Forms.Timer())
            {
                // Windows can drop a keyboard hook without telling, for example after sleep. Set it again now and then.
                renew.Interval = 1000;
                renew.Tick += delegate
                {
                    bool want = HookWanted();
                    if (++ticks < 60 && want == (keyHook != IntPtr.Zero)) return;
                    if (Down(VK_LWIN) || Down(VK_RWIN) || Down(VK_MENU)) return;
                    ticks = 0;
                    SetKeyHook();
                };
                renew.Start();
                Application.Run();
            }
        }

        static bool HookWanted() { return searchOn || altTabOn || oursOn || printOn || clipsOn || loudOn || lockOn || snipOn || caught.Count > 0; }
        static bool lockOn, snipOn = true;

        static void SetKeyHook()
        {
            if (keyHook != IntPtr.Zero) UnhookWindowsHookEx(keyHook);
            keyHook = IntPtr.Zero;
            winAlone = false;
            menuOpen = false;
            if (HookWanted()) keyHook = SetWindowsHookEx(WH_KEYBOARD_LL, keyProc, GetModuleHandle(null), 0);
        }

        static IntPtr OnKey(int code, IntPtr msg, IntPtr data)
        {
            if (code == 0)
            {
                KEYEVENT k = (KEYEVENT)Marshal.PtrToStructure(data, typeof(KEYEVENT));
                if (k.extra != Marker)
                {
                    bool down = msg.ToInt64() == WM_KEYDOWN || msg.ToInt64() == WM_SYSKEYDOWN;
                    if (k.vk != VK_LWIN && k.vk != VK_RWIN)
                    {
                        if (down) winAlone = false;
                        if (OnAppKey((int)k.vk, (int)k.scan, down) || (down && OnCaught((int)k.vk))) return new IntPtr(1);
                    }
                    else if (down)
                    {
                        // Holding Win repeats this event. Only the first one, when Win was still up, counts.
                        if (!Down((int)k.vk)) winAlone = searchOn && barUp && !Down(0x10) && !Down(0x11) && !Down(0x12) && !Down(VK_LWIN) && !Down(VK_RWIN);
                    }
                    else if (winAlone)
                    {
                        winAlone = false;
                        if (barUp && OpenSearch((ushort)k.vk)) return new IntPtr(1);
                    }
                }
            }
            return CallNextHookEx(keyHook, code, msg, data);
        }

        // ---------------------------------------------------------------- the apps and the Alt+Tab menu

        const int SC_ABOVE_TAB = 0x29, VK_TAB = 9, VK_MENU = 0x12, VK_LMENU = 0xA4, VK_RMENU = 0xA5;

        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindow(string cls, string title);
        [DllImport("user32.dll")] static extern bool IsHungAppWindow(IntPtr h);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern uint RegisterWindowMessage(string name);
        [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
        [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(uint pid);

        static volatile bool searchOn, altTabOn, oursOn, printOn, clipsOn, loudOn, menuOpen;
        static readonly HashSet<int> kept = new HashSet<int>();   // keys we took, so that letting go of them is ours too
        static uint keysMessage;
        static IntPtr hub = IntPtr.Zero;
        static DateTime lastStart = DateTime.MinValue;
        static int starts;

        // The window of nebula.exe, or nothing when it is not there or does not answer. Then Windows' own menu opens.
        static IntPtr Hub()
        {
            if (hub == IntPtr.Zero || !IsWindow(hub)) hub = FindWindow(null, "NebulaAppsHub");
            return hub != IntPtr.Zero && !IsHungAppWindow(hub) ? hub : IntPtr.Zero;
        }

        static bool Send(int what)
        {
            IntPtr h = Hub();
            if (h == IntPtr.Zero) return false;
            uint pid;
            GetWindowThreadProcessId(h, out pid);
            AllowSetForegroundWindow(pid);
            return PostMessage(h, keysMessage, new IntPtr(what), IntPtr.Zero);
        }

        [StructLayout(LayoutKind.Sequential)]
        struct COPYDATA { public UIntPtr Kind; public int Size; public IntPtr Data; }
        [DllImport("user32.dll", EntryPoint = "SendMessageTimeoutW")] static extern IntPtr SendNote(IntPtr h, uint msg, IntPtr w, ref COPYDATA note, uint flags, uint wait, out IntPtr answer);

        // Tells nebula.exe what to open. Much faster than starting another one that only passes it on.
        static bool SendText(string what)
        {
            IntPtr h = Hub();
            if (h == IntPtr.Zero) return false;
            uint pid;
            GetWindowThreadProcessId(h, out pid);
            AllowSetForegroundWindow(pid);
            COPYDATA note = new COPYDATA();
            note.Kind = new UIntPtr(0x4E42);
            note.Size = (what.Length + 1) * 2;
            note.Data = Marshal.StringToHGlobalUni(what);
            try { IntPtr answer; return SendNote(h, 0x4A, IntPtr.Zero, ref note, 2, 2000, out answer) != IntPtr.Zero; }
            finally { Marshal.FreeHGlobal(note.Data); }
        }

        // Keeps Alt or Win from doing something on its own when it is let go (the menu bar, the Start menu)
        static void Unused()
        {
            INPUT[] keys = { Key(VK_NONE, false), Key(VK_NONE, true) };
            SendInput(2, keys, Marshal.SizeOf(typeof(INPUT)));
        }

        // True when the key was meant for us and must not go on to the active window
        static bool OnAppKey(int vk, int scan, bool down)
        {
            if (!down)
            {
                if ((vk == VK_LMENU || vk == VK_RMENU || vk == VK_MENU) && menuOpen) { menuOpen = false; Send(3); }
                return kept.Remove(vk);
            }
            if (vk == VK_TAB && altTabOn && Down(VK_MENU) && !Down(0x11) && !Down(VK_LWIN) && !Down(VK_RWIN))
            {
                if (!Send(Down(0x10) ? 2 : 1)) return false;
                if (!menuOpen) Unused();
                menuOpen = true;
                kept.Add(vk);
                return true;
            }
            // The key above Tab goes to the next window of the same app. It has another letter on every keyboard, so its place counts.
            if (menuOpen && scan == SC_ABOVE_TAB)
            {
                Send(Down(0x10) ? 9 : 8);
                kept.Add(vk);
                return true;
            }
            if (menuOpen && vk >= '1' && vk <= '9')
            {
                Send(20 + vk - '0');
                menuOpen = false;
                kept.Add(vk);
                return true;
            }
            if (menuOpen)
            {
                int what = vk == 0x1B ? 4 : vk == 0x25 ? 2 : vk == 0x27 ? 1 : vk == 0x26 ? 5 : vk == 0x28 ? 6 : vk == 0x2E ? 7 : 0;
                if (what == 0) return false;
                Send(what);
                if (what == 4) menuOpen = false;
                kept.Add(vk);
                return true;
            }
            if (vk == 0x2C && printOn && !Down(VK_MENU) && !Down(0x10) && !Down(VK_LWIN) && !Down(VK_RWIN))   // Print Screen
            {
                if (kept.Contains(vk)) return true;
                if (!Send(Down(0x11) ? 15 : 14)) return false;
                kept.Add(vk);
                return true;
            }
            // Louder, quieter and mute. Held down they come again and again, and all of them count.
            if (loudOn && vk >= 0xAD && vk <= 0xAF && !Down(VK_LWIN) && !Down(VK_RWIN))
            {
                if (!Send(vk == 0xAF ? 17 : vk == 0xAE ? 18 : 19)) return false;
                kept.Add(vk);
                return true;
            }
            // Caps Lock, Num Lock and Win+Shift+S: Windows does them itself, we only hear about them
            if (lockOn && (vk == 0x14 || vk == 0x90)) { Send(vk == 0x14 ? 32 : 33); return false; }
            if (snipOn && vk == 'S' && Down(0x10) && !Down(0x11) && !Down(VK_MENU) && (Down(VK_LWIN) || Down(VK_RWIN))) { Send(31); return false; }
            if (!oursOn && !clipsOn && snipOn) return false;
            bool win = Down(VK_LWIN) || Down(VK_RWIN), others = Down(VK_MENU) || Down(0x10) || Down(0x11);
            int app = 0;
            if (win && !others) app = vk == 'V' && clipsOn ? 16 : !oursOn ? 0 : vk == 'E' ? 11 : vk == 'I' ? 12 : vk == 'R' ? 20 : vk == 0xBE ? 30 : 0;
            else if (win && !snipOn && vk == 'S' && Down(0x10) && !Down(0x11) && !Down(VK_MENU)) app = 31;
            else if (oursOn && !win && vk == 0x1B && Down(0x11) && Down(0x10) && !Down(VK_MENU)) app = 13;
            if (app == 0) return false;
            if (kept.Contains(vk)) return true;   // held down
            if (!Send(app)) return false;
            if (win) Unused();
            kept.Add(vk);
            return true;
        }

        static void UpdateApps()
        {
            searchOn = WindowsKeyOpensSearch();
            altTabOn = ReadSetting("AltTab", 1) != 0;
            oursOn = ReadSetting("OurApps", 1) != 0;
            loudOn = ReadSetting("VolumeKeys", 1) != 0;
            printOn = ReadSetting("PrintKey", 0) != 0;
            clipsOn = ReadSetting("Clips", 0) != 0;
            lockOn = ReadSetting("LockCard", 1) != 0;
            snipOn = SystemShots();
            if (!barUp || FindWindow(null, "NebulaAppsHub") != IntPtr.Zero) return;
            // Not there yet, or it ended. Try again, but not forever.
            if (starts >= 5 || (DateTime.UtcNow - lastStart).TotalSeconds < 20) return;
            string exe = AppsExe();
            if (exe == null) return;
            lastStart = DateTime.UtcNow;
            starts++;
            ProcessStartInfo start = new ProcessStartInfo(exe, "--stay");
            start.UseShellExecute = false;
            using (Process.Start(start)) { }
        }

        static string AppsExe()
        {
            using (RegistryKey k = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\App Paths\nebula.exe"))
            {
                string exe = k == null ? null : k.GetValue(null) as string;
                return exe != null && File.Exists(exe) ? exe : null;
            }
        }

        static bool Down(int vk) { return (GetAsyncKeyState(vk) & 0x8000) != 0; }

        // Lets go of Win in a way that does not open the Start menu (an unused key in between), then presses
        // F24. No normal keyboard has that key. The bar listens for it, see "f24" in config.yaml.
        static bool OpenSearch(ushort win)
        {
            Target bar;
            if (caught.TryGetValue(VK_F24, out bar) && bar.Press())   // somebody else has F24, so the bar is told directly
            {
                INPUT[] up = { Key(VK_NONE, false), Key(VK_NONE, true), Key(win, true) };
                return SendInput((uint)up.Length, up, Marshal.SizeOf(typeof(INPUT))) > 0;
            }
            INPUT[] keys = { Key(VK_NONE, false), Key(VK_NONE, true), Key(win, true), Key(VK_F24, false), Key(VK_F24, true) };
            return SendInput((uint)keys.Length, keys, Marshal.SizeOf(typeof(INPUT))) > 0;
        }

        static INPUT Key(ushort vk, bool up)
        {
            INPUT i = new INPUT();
            i.type = 1;
            i.u.ki.vk = vk;
            i.u.ki.flags = (up ? 2u : 0u) | ((vk == VK_LWIN || vk == VK_RWIN) ? 1u : 0u);
            i.u.ki.extra = Marker;
            return i;
        }

        // ---------------------------------------------------------------- one icon for all File Explorer windows

        // YASB groups File Explorer windows per folder, unless the window carries an app ID. This is the ID
        // that Windows itself uses for File Explorer.
        const string ExplorerId = "Microsoft.Windows.Explorer";

        [StructLayout(LayoutKind.Sequential, Pack = 4)]
        struct PROPERTYKEY { public Guid id; public uint pid; }
        [StructLayout(LayoutKind.Sequential)]
        struct PROPVARIANT { public ushort vt, r1, r2, r3; public IntPtr value, more; }

        [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IPropertyStore
        {
            [PreserveSig] int GetCount(out uint count);
            [PreserveSig] int GetAt(uint index, out PROPERTYKEY key);
            [PreserveSig] int GetValue(ref PROPERTYKEY key, out PROPVARIANT value);
            [PreserveSig] int SetValue(ref PROPERTYKEY key, ref PROPVARIANT value);
            [PreserveSig] int Commit();
        }

        [DllImport("shell32.dll")] static extern int SHGetPropertyStoreForWindow(IntPtr hwnd, ref Guid iid, out IPropertyStore store);
        [DllImport("ole32.dll")] static extern int PropVariantClear(ref PROPVARIANT value);

        static WinEventProc createProc;
        static IntPtr createHook = IntPtr.Zero;
        static readonly HashSet<IntPtr> tagged = new HashSet<IntPtr>();

        static void OnWindowCreated(IntPtr h, uint ev, IntPtr hwnd, int idObject, int idChild, uint thread, uint time)
        {
            if (idObject == 0 && hwnd != IntPtr.Zero && IsFolderWindow(hwnd)) Tag(hwnd);
        }

        static bool IsFolderWindow(IntPtr h)
        {
            string c = ClassOf(h);
            return c == "CabinetWClass" || c == "ExploreWClass";
        }

        static void TagExplorerWindows()
        {
            tagged.RemoveWhere(delegate(IntPtr h) { return !IsWindow(h); });
            EnumWindows(delegate(IntPtr h, IntPtr l)
            {
                if (!tagged.Contains(h) && IsFolderWindow(h)) Tag(h);
                return true;
            }, IntPtr.Zero);
        }

        static void Tag(IntPtr h)
        {
            if (SetAppId(h, ExplorerId)) tagged.Add(h);
        }

        static bool SetAppId(IntPtr hwnd, string id)
        {
            IPropertyStore store = null;
            try
            {
                Guid iid = typeof(IPropertyStore).GUID;
                if (SHGetPropertyStoreForWindow(hwnd, ref iid, out store) != 0 || store == null) return false;
                PROPERTYKEY key = new PROPERTYKEY();
                key.id = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");   // System.AppUserModel.ID
                key.pid = 5;
                PROPVARIANT v = new PROPVARIANT();
                if (id != null) { v.vt = 31; v.value = Marshal.StringToCoTaskMemUni(id); }
                try { return store.SetValue(ref key, ref v) == 0 && store.Commit() == 0; }
                finally { PropVariantClear(ref v); }
            }
            catch (Exception) { return false; }   // the window closed in the meantime
            finally { if (store != null) Marshal.ReleaseComObject(store); }
        }

        // ---------------------------------------------------------------- settings shared with the status panel

        // Glow and Awake: 0 off, 1 on.
        static int ReadSetting(string name, int otherwise)
        {
            using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RegKey))
            {
                object v = k == null ? null : k.GetValue(name);
                return v is int ? (int)v : otherwise;
            }
        }

        static void WriteSetting(string name, int value)
        {
            using (RegistryKey k = Registry.CurrentUser.CreateSubKey(RegKey)) k.SetValue(name, value, RegistryValueKind.DWord);
        }

        static void StartExtras()
        {
            keysMessage = RegisterWindowMessage("NebulaAppsKeys");
            focusProc = OnFocus;
            focusHook = SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND, IntPtr.Zero, focusProc, 0, 0, WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS);
            Application.AddMessageFilter(new HotkeyFilter());
            uiThread = GetCurrentThreadId();
            ExtrasTick();
        }

        static void ExtrasTick()
        {
            Guard(UpdateGlow);
            Guard(UpdateAwake);
            Guard(UpdateApps);
            Guard(LoadShortcuts);
            Guard(UpdateSpotlight);
            Guard(UpdateItself);
        }

        // The extras must never get in the way of the main job, which is giving the taskbar back.
        static void Guard(MethodInvoker job)
        {
            try { job(); } catch (Exception) { }
        }

        static void StopExtras()
        {
            if (focusHook != IntPtr.Zero) UnhookWinEvent(focusHook);
            FreeKeys();
            Guard(delegate { foreach (IntPtr h in new List<IntPtr>(mini.Keys)) FlipMini(h); });
            Guard(delegate { foreach (IntPtr h in new List<IntPtr>(clear.Keys)) SetClear(h, 100); });
            foreach (IntPtr h in onTop) SetWindowPos(h, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_KEEP);
            ClearGlow();
            SetThreadExecutionState(ES_CONTINUOUS);
        }

        [StructLayout(LayoutKind.Sequential)]
        struct MONITORINFO { public int cbSize; public RECT monitor, work; public uint flags; }

        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
        [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
        [DllImport("user32.dll")] static extern bool IsZoomed(IntPtr h);
        [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] static extern IntPtr MonitorFromWindow(IntPtr h, uint flags);
        [DllImport("user32.dll")] static extern bool GetMonitorInfo(IntPtr monitor, ref MONITORINFO info);

        // ---------------------------------------------------------------- glowing borders, windows on top, staying awake

        const uint EVENT_SYSTEM_FOREGROUND = 3, SWP_KEEP = 0x0013;   // no move, no resize, no activate
        const uint ES_CONTINUOUS = 0x80000000, ES_SYSTEM = 1, ES_DISPLAY = 2;
        const int DWMWA_BORDER_COLOR = 34, GWL_STYLE = -16, WS_SIZEBOX = 0x40000;
        const int ActiveColor = 0xFFB42E, OtherColor = 0x6E3246, TopColor = 0x552AFF;   // written as BGR: blue, violet, crimson
        static readonly IntPtr HWND_TOPMOST = new IntPtr(-1), HWND_NOTOPMOST = new IntPtr(-2);

        [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int what, ref int value, int size);
        [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int index);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int w, int height, uint flags);
        [DllImport("kernel32.dll")] static extern uint SetThreadExecutionState(uint state);

        static WinEventProc focusProc;
        static IntPtr focusHook = IntPtr.Zero, lastActive = IntPtr.Zero;
        static readonly HashSet<IntPtr> glowing = new HashSet<IntPtr>(), onTop = new HashSet<IntPtr>();
        static bool glowOn, awakeOn;

        static void OnFocus(IntPtr h, uint ev, IntPtr hwnd, int idObject, int idChild, uint thread, uint time)
        {
            Guard(UpdateGlow);
            Guard(UpdateSpotlight);
        }

        static bool IsAppWindow(IntPtr h)
        {
            if (h == IntPtr.Zero || !IsWindowVisible(h) || (GetWindowLong(h, GWL_STYLE) & WS_SIZEBOX) == 0) return false;
            return ProcessName(h) != "yasb.exe" && !IsNativeTaskbar(h);
        }

        [StructLayout(LayoutKind.Sequential)]
        struct OSVERSIONINFOEX
        {
            public int dwOSVersionInfoSize, dwMajorVersion, dwMinorVersion, dwBuildNumber, dwPlatformId;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string szCSDVersion;
            public ushort wServicePackMajor, wServicePackMinor, wSuiteMask;
            public byte wProductType, wReserved;
        }
        [DllImport("ntdll.dll")] static extern int RtlGetVersion(ref OSVERSIONINFOEX info);
        static int winBuild = -1;

        // Windows 10 and 11 both report 6.2 to programs without a manifest, so ask ntdll for the real number.
        static int WinBuild()
        {
            if (winBuild < 0)
            {
                OSVERSIONINFOEX v = new OSVERSIONINFOEX();
                v.dwOSVersionInfoSize = Marshal.SizeOf(typeof(OSVERSIONINFOEX));
                winBuild = RtlGetVersion(ref v) == 0 ? v.dwBuildNumber : 0;
            }
            return winBuild;
        }

        static bool IsWin11() { return WinBuild() >= 22000; }

        static void SetBorder(IntPtr h, int color)
        {
            if (!IsWin11()) return;   // DwmSetWindowAttribute(DWMWA_BORDER_COLOR) came with Windows 11
            DwmSetWindowAttribute(h, DWMWA_BORDER_COLOR, ref color, 4);
        }

        static void ToggleDesktopIcons()
        {
            IntPtr view = IntPtr.Zero;
            IntPtr progman = FindWindowEx(IntPtr.Zero, IntPtr.Zero, "Progman", null);
            if (progman != IntPtr.Zero) view = FindWindowEx(progman, IntPtr.Zero, "SHELLDLL_DefView", null);
            if (view == IntPtr.Zero)
            {
                EnumWindows(delegate(IntPtr h, IntPtr l)
                {
                    view = FindWindowEx(h, IntPtr.Zero, "SHELLDLL_DefView", null);
                    return view == IntPtr.Zero;
                }, IntPtr.Zero);
            }
            IntPtr list = view == IntPtr.Zero ? IntPtr.Zero : FindWindowEx(view, IntPtr.Zero, "SysListView32", null);
            if (list == IntPtr.Zero) { Tell("The desktop icons are not there to change"); return; }
            bool showing = IsWindowVisible(list);
            ShowWindow(list, showing ? SW_HIDE : SW_SHOW);
            Tell(showing ? "Desktop icons: hidden" : "Desktop icons: shown");
        }

        static void ToggleMaximize()
        {
            IntPtr h;
            if (!Front(out h)) return;
            if (IsZoomed(h)) { ShowWindow(h, SW_RESTORE); Tell("Window restored"); }
            else { ShowWindow(h, SW_MAXIMIZE); Tell("Window maximized"); }
        }

        static void MinimizeFront()
        {
            IntPtr h;
            if (!Front(out h)) return;
            ShowWindow(h, SW_MINIMIZE);
            Tell("Window minimized");
        }

        static void UpdateGlow()
        {
            glowing.RemoveWhere(delegate(IntPtr h) { return !IsWindow(h); });
            onTop.RemoveWhere(delegate(IntPtr h) { return !IsWindow(h); });
            bool want = ReadSetting("Glow", 1) != 0;
            if (!want) { if (glowOn) ClearGlow(); glowOn = false; return; }
            IntPtr active = GetForegroundWindow();
            if (!glowOn)
            {
                glowOn = true;
                lastActive = IntPtr.Zero;
                EnumWindows(delegate(IntPtr h, IntPtr l)
                {
                    if (IsAppWindow(h)) { SetBorder(h, onTop.Contains(h) ? TopColor : OtherColor); glowing.Add(h); }
                    return true;
                }, IntPtr.Zero);
            }
            if (active == lastActive) return;
            if (glowing.Contains(lastActive)) SetBorder(lastActive, onTop.Contains(lastActive) ? TopColor : OtherColor);
            lastActive = active;
            if (IsAppWindow(active)) { SetBorder(active, onTop.Contains(active) ? TopColor : ActiveColor); glowing.Add(active); }
        }

        static void ClearGlow()
        {
            foreach (IntPtr h in glowing) SetBorder(h, -1);   // back to what Windows picks
            glowing.Clear();
            lastActive = IntPtr.Zero;
        }

        static void UpdateAwake()
        {
            bool want = ReadSetting("Awake", 0) != 0;
            if (want == awakeOn) return;
            awakeOn = want;
            SetThreadExecutionState(want ? ES_CONTINUOUS | ES_SYSTEM | ES_DISPLAY : ES_CONTINUOUS);
        }

        static void ToggleOnTop()
        {
            IntPtr h;
            if (!Front(out h)) return;
            bool add = !onTop.Contains(h);
            if (!SetWindowPos(h, add ? HWND_TOPMOST : HWND_NOTOPMOST, 0, 0, 0, 0, SWP_KEEP)) { Tell("This window does not allow it"); return; }
            if (add) onTop.Add(h); else onTop.Remove(h);
            lastActive = IntPtr.Zero;
            UpdateGlow();
            Tell(add ? "This window stays on top" : "Back to normal");
        }

        // ---------------------------------------------------------------- moving windows, see-through windows

        const int DWMWA_FRAME = 9, GWL_EXSTYLE = -20, WS_EX_LAYERED = 0x80000;
        const uint SWP_MOVE = 0x0214;   // same place in the stack, no activate

        [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int what, out RECT r, int size);
        [DllImport("dwmapi.dll", EntryPoint = "DwmGetWindowAttribute")] static extern int DwmGetNumber(IntPtr h, int what, out int value, int size);
        [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr h, int index, int value);
        [DllImport("user32.dll")] static extern bool SetLayeredWindowAttributes(IntPtr h, uint key, byte alpha, uint flags);

        static readonly Dictionary<IntPtr, int> clear = new Dictionary<IntPtr, int>();   // windows made see-through here, in percent

        static bool Front(out IntPtr h)
        {
            h = GetAncestor(GetForegroundWindow(), 2);
            if (IsAnyWindow(h)) return true;
            Tell("Click a window first");
            return false;
        }

        [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h, uint what);

        // Also windows with a fixed size, like a dialog or some games
        static bool IsAnyWindow(IntPtr h)
        {
            if (h == IntPtr.Zero || !IsWindowVisible(h) || IsNativeTaskbar(h) || ProcessName(h) == "yasb.exe") return false;
            string c = ClassOf(h);
            return c != "Progman" && c != "WorkerW" && (GetWindowLong(h, GWL_EXSTYLE) & 0x08000000) == 0;
        }

        static bool FixedSize(IntPtr h) { return (GetWindowLong(h, GWL_STYLE) & WS_SIZEBOX) == 0; }

        // Puts what you see of the window at this place. Windows adds an invisible edge around it, which has to be counted in.
        static bool Place(IntPtr h, Rectangle to)
        {
            if (IsZoomed(h) || IsIconic(h)) ShowWindow(h, SW_RESTORE);
            RECT all, seen;
            if (!GetWindowRect(h, out all)) return false;
            if (DwmGetWindowAttribute(h, DWMWA_FRAME, out seen, 16) != 0 || seen.Right <= seen.Left) seen = all;
            return SetWindowPos(h, IntPtr.Zero, to.Left - (seen.Left - all.Left), to.Top - (seen.Top - all.Top),
                to.Width + (seen.Left - all.Left) + (all.Right - seen.Right), to.Height + (seen.Top - all.Top) + (all.Bottom - seen.Bottom), SWP_MOVE);
        }

        // Part 0, 1 and 2 are the thirds of the screen, -1 is the middle with some room around it
        static void PlaceFront(int part)
        {
            IntPtr h;
            MONITORINFO info = new MONITORINFO();
            info.cbSize = Marshal.SizeOf(typeof(MONITORINFO));
            if (!Front(out h) || !GetMonitorInfo(MonitorFromWindow(h, 2), ref info)) return;
            Rectangle w = Rectangle.FromLTRB(info.work.Left, info.work.Top, info.work.Right, info.work.Bottom);
            Rectangle to;
            if (FixedSize(h))
            {
                // Only the place can change
                RECT r;
                if (!GetWindowRect(h, out r)) return;
                int left = part < 0 ? w.Left + (w.Width - r.Right + r.Left) / 2 : w.Left + w.Width * part / 3;
                if (!SetWindowPos(h, IntPtr.Zero, left, part < 0 ? w.Top + Math.Max(0, (w.Height - r.Bottom + r.Top) / 2) : w.Top, 0, 0, SWP_MOVE | 1)) Tell("This window does not allow it");
                return;
            }
            if (part < 0) to = new Rectangle(w.Left + w.Width * 15 / 100, w.Top + w.Height * 9 / 100, w.Width * 70 / 100, w.Height * 82 / 100);
            else to = Rectangle.FromLTRB(w.Left + w.Width * part / 3, w.Top, w.Left + w.Width * (part + 1) / 3, w.Bottom);
            bool wasFull = IsZoomed(h);
            if (!Place(h, to)) { Tell("This window does not allow it"); return; }
            if (!wasFull) return;
            // The invisible edge only gets its normal size once the window is no longer maximized
            System.Windows.Forms.Timer again = new System.Windows.Forms.Timer();
            again.Interval = 250;
            again.Tick += delegate { again.Dispose(); if (GetForegroundWindow() == h) Place(h, to); };
            again.Start();
        }

        static bool SetClear(IntPtr h, int percent)
        {
            int style = GetWindowLong(h, GWL_EXSTYLE);
            if (percent >= 100)
            {
                SetLayeredWindowAttributes(h, 0, 255, 2);
                SetWindowLong(h, GWL_EXSTYLE, style & ~WS_EX_LAYERED);
                clear.Remove(h);
                return true;
            }
            if (!clear.ContainsKey(h) && (style & WS_EX_LAYERED) != 0) return false;   // it draws itself in a way that does not mix with this
            SetWindowLong(h, GWL_EXSTYLE, style | WS_EX_LAYERED);
            if (!SetLayeredWindowAttributes(h, 0, (byte)(255 * percent / 100), 2)) return false;
            clear[h] = percent;
            return true;
        }

        static void NextClear()
        {
            IntPtr h;
            if (!Front(out h)) return;
            foreach (IntPtr old in new List<IntPtr>(clear.Keys)) if (!IsWindow(old)) clear.Remove(old);
            int now;
            if (!clear.TryGetValue(h, out now)) now = 100;
            int next = now == 100 ? 90 : now == 90 ? 75 : now == 75 ? 55 : 100;
            if (!SetClear(h, next)) Tell("This window does not allow it");
            else Tell(next == 100 ? "See-through: off" : "See-through: " + (100 - next) + "%");
        }

        // ---------------------------------------------------------------- a small window in the corner

        class Before { public RECT Place; public bool Full, Top; }
        static readonly Dictionary<IntPtr, Before> mini = new Dictionary<IntPtr, Before>();

        // Small, in the corner and above everything. Once more puts it back.
        static void FlipMini(IntPtr h)
        {
            foreach (IntPtr old in new List<IntPtr>(mini.Keys)) if (!IsWindow(old)) mini.Remove(old);
            Before was;
            if (mini.TryGetValue(h, out was))
            {
                mini.Remove(h);
                if (!was.Top) { onTop.Remove(h); SetWindowPos(h, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_KEEP); }
                RECT r = was.Place;
                SetWindowPos(h, IntPtr.Zero, r.Left, r.Top, r.Right - r.Left, r.Bottom - r.Top, SWP_MOVE);
                if (was.Full) ShowWindow(h, SW_MAXIMIZE);
                lastActive = IntPtr.Zero;
                return;
            }
            MONITORINFO info = new MONITORINFO();
            info.cbSize = Marshal.SizeOf(typeof(MONITORINFO));
            if (FixedSize(h)) { Tell("This window has a fixed size"); return; }
            if (!GetMonitorInfo(MonitorFromWindow(h, 2), ref info)) return;
            was = new Before();
            was.Full = IsZoomed(h);
            was.Top = onTop.Contains(h);
            if (was.Full) ShowWindow(h, SW_RESTORE);
            if (!GetWindowRect(h, out was.Place)) return;
            int wide = (info.work.Right - info.work.Left) * 27 / 100, high = wide * 9 / 16 + 30, taken = 0;
            foreach (IntPtr other in mini.Keys) if (MonitorFromWindow(other, 2) == MonitorFromWindow(h, 2)) taken++;   // the next one goes above it
            Rectangle to = new Rectangle(info.work.Right - wide - 14, info.work.Bottom - (high + 14) * (taken + 1), wide, high);
            if (to.Top < info.work.Top) to.Y = info.work.Top + 14;
            if (!Place(h, to)) { Tell("This window does not allow it"); return; }
            SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0, SWP_KEEP);
            onTop.Add(h);
            mini[h] = was;
            lastActive = IntPtr.Zero;
            Tell("Mini window. Press it again to put it back");
        }

        // ---------------------------------------------------------------- spotlight: everything but your window gets dark

        static Shade shade;
        static IntPtr lit = IntPtr.Zero;

        class Shade : Form
        {
            readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
            double goal;

            public Shade()
            {
                Text = "NebulaMapper spotlight";
                FormBorderStyle = FormBorderStyle.None;
                ShowInTaskbar = false;
                StartPosition = FormStartPosition.Manual;
                BackColor = Color.FromArgb(2, 3, 10);
                Opacity = 0;
                timer.Interval = 20;
                timer.Tick += delegate
                {
                    double step = goal > Opacity ? 0.07 : -0.1;
                    Opacity = Math.Abs(goal - Opacity) <= 0.1 ? goal : Opacity + step;
                    if (Opacity != goal) return;
                    timer.Stop();
                    if (goal == 0) Hide();
                };
            }

            public void Light(double to)
            {
                if (goal == to) return;
                goal = to;
                timer.Start();
            }

            protected override bool ShowWithoutActivation { get { return true; } }

            protected override CreateParams CreateParams
            {
                get
                {
                    CreateParams p = base.CreateParams;
                    p.ExStyle |= 0x08000000 | 0x80 | 0x20;   // never takes the focus, not in Alt+Tab, clicks go through
                    return p;
                }
            }

            protected override void Dispose(bool disposing)
            {
                if (disposing) timer.Dispose();
                base.Dispose(disposing);
            }
        }

        static void UpdateSpotlight()
        {
            bool want = ReadSetting("Spotlight", 0) != 0;
            if (!want)
            {
                if (shade != null && lit != IntPtr.Zero) shade.Light(0);
                lit = IntPtr.Zero;
                return;
            }
            IntPtr h = GetForegroundWindow();
            // The bar, its popups and our own messages leave it as it is
            if (h == IntPtr.Zero || (shade != null && h == shade.Handle) || IsNativeTaskbar(h) || ProcessName(h) == "yasb.exe" || (GetWindowLong(h, GWL_EXSTYLE) & 0x80) != 0) return;
            string c = ClassOf(h);
            if (c == "Progman" || c == "WorkerW" || FullScreen())
            {
                if (shade != null) shade.Light(0);
                lit = h;
                return;
            }
            IntPtr whole = GetAncestor(h, 3);   // a question of a program stays together with its window
            if (whole != IntPtr.Zero && IsWindowVisible(whole)) h = whole;
            if (shade == null) { shade = new Shade(); SetProp(shade.Handle, "NonRudeHWND", new IntPtr(1)); }
            Rectangle all = SystemInformation.VirtualScreen;
            all.Height--;   // Windows must not take it for a game that fills the screen
            if (shade.Bounds != all) shade.Bounds = all;
            if (!shade.Visible) shade.Show();
            shade.Light(0.6);
            if (h == lit && GetWindow(h, 2) == shade.Handle) return;
            lit = h;
            // Right behind it. A window that stays on top would take the shade along above the others, so then it only goes to the front.
            bool top = (GetWindowLong(h, GWL_EXSTYLE) & 8) != 0;
            SetWindowPos(shade.Handle, top ? IntPtr.Zero : h, 0, 0, 0, 0, 0x0013);
        }

        [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h, uint what);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern bool SetProp(IntPtr h, string name, IntPtr value);

        // ---------------------------------------------------------------- remembering where windows are

        // Windows on another desktop, and Store apps that are asleep, count as visible but are not on the screen
        static bool IsHidden(IntPtr h)
        {
            int cloaked;
            return DwmGetNumber(h, 14, out cloaked, 4) == 0 && cloaked != 0;
        }

        static List<IntPtr> OpenWindows()
        {
            List<IntPtr> found = new List<IntPtr>();
            EnumWindows(delegate(IntPtr h, IntPtr l) { if (IsAppWindow(h) && !IsIconic(h) && !IsHidden(h)) found.Add(h); return true; }, IntPtr.Zero);
            return found;
        }

        // One line per window: number, program, left, top, right, bottom, maximized
        static void SaveWindows()
        {
            List<string> lines = new List<string>();
            foreach (IntPtr h in OpenWindows())
            {
                RECT r;
                if (GetWindowRect(h, out r)) lines.Add(string.Join("|", new object[] { h.ToInt64(), ProcessName(h), r.Left, r.Top, r.Right, r.Bottom, IsZoomed(h) ? 1 : 0 }));
            }
            if (lines.Count == 0) { Tell("No windows are open"); return; }
            using (RegistryKey k = Registry.CurrentUser.CreateSubKey(RegKey)) k.SetValue("Windows", lines.ToArray(), RegistryValueKind.MultiString);
            Tell("Remembered " + Count(lines.Count));
        }

        static string Count(int n) { return n == 1 ? "1 window" : n + " windows"; }

        static void RestoreWindows()
        {
            string[] lines;
            using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RegKey)) lines = k == null ? null : k.GetValue("Windows") as string[];
            if (lines == null) { Tell("Remember your windows first"); return; }
            List<IntPtr> open = OpenWindows();
            List<string[]> saved = new List<string[]>();
            foreach (string line in lines) { string[] p = line.Split('|'); if (p.Length == 7) saved.Add(p); }
            int done = 0;
            // The very same windows first, then other windows of the same program, for example after a restart
            for (int round = 0; round < 2; round++)
                for (int i = saved.Count - 1; i >= 0; i--)
                {
                    string[] p = saved[i];
                    IntPtr h = open.Find(delegate(IntPtr w) { return ProcessName(w) == p[1] && (round == 1 || w.ToInt64().ToString() == p[0]); });
                    if (h == IntPtr.Zero) continue;
                    int left = int.Parse(p[2]), top = int.Parse(p[3]);
                    if (IsZoomed(h)) ShowWindow(h, SW_RESTORE);
                    if (SetWindowPos(h, IntPtr.Zero, left, top, int.Parse(p[4]) - left, int.Parse(p[5]) - top, SWP_MOVE)) done++;
                    if (p[6] == "1") ShowWindow(h, SW_MAXIMIZE);
                    open.Remove(h);
                    saved.RemoveAt(i);
                }
            Tell(done == 0 ? "None of those windows are open" : "Put back " + Count(done));
        }

        // ---------------------------------------------------------------- colors and the clipboard

        [StructLayout(LayoutKind.Sequential)]
        struct KEYINPUT { public IntPtr type; public ushort vk, scan; public uint flags, time; public IntPtr extra; public int pad1, pad2; }

        [DllImport("user32.dll", EntryPoint = "SendInput")] static extern uint SendKeys(uint count, [In] KEYINPUT[] keys, int size);
        [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
        [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h, IntPtr dc);
        [DllImport("gdi32.dll")] static extern int GetPixel(IntPtr dc, int x, int y);

        static void PickColor()
        {
            Point p = Cursor.Position;
            IntPtr dc = GetDC(IntPtr.Zero);
            int c = GetPixel(dc, p.X, p.Y);
            ReleaseDC(IntPtr.Zero, dc);
            if (c == -1) return;
            Color color = Color.FromArgb(c & 255, c >> 8 & 255, c >> 16 & 255);
            string text = string.Format("#{0:X2}{1:X2}{2:X2}", color.R, color.G, color.B);
            Clipboard.SetText(text);
            Tell(text + " copied", color);
        }

        static void PastePlain()
        {
            if (!Clipboard.ContainsText()) { Tell("No text copied"); return; }
            Clipboard.SetText(Clipboard.GetText());   // this leaves out fonts, colors and links
            WhenKeysAreUp(delegate { Send(new KEYINPUT[] { Key(0x11, 0, 0), Key(0x56, 0, 0), Key(0x56, 0, 2), Key(0x11, 0, 2) }); });
        }

        static void TypeText(string text)
        {
            WhenKeysAreUp(delegate
            {
                List<KEYINPUT> keys = new List<KEYINPUT>();
                foreach (char c in text) { keys.Add(Key(0, c, 4)); keys.Add(Key(0, c, 6)); }
                Send(keys.ToArray());
            });
        }

        static KEYINPUT Key(int vk, int scan, uint flags)
        {
            KEYINPUT k = new KEYINPUT();
            k.type = new IntPtr(1);
            k.vk = (ushort)vk;
            k.scan = (ushort)scan;
            k.flags = flags;
            return k;
        }

        static void Send(KEYINPUT[] keys)
        {
            // The structure has room for a mouse event too, which makes it 40 bytes in a 64-bit program and 28 in a 32-bit one
            SendKeys((uint)keys.Length, keys, Marshal.SizeOf(typeof(KEYINPUT)));
        }

        // Ctrl and Alt are still down when a shortcut starts. Typing has to wait until you let go.
        static void WhenKeysAreUp(MethodInvoker job)
        {
            int tries = 0;
            System.Windows.Forms.Timer wait = new System.Windows.Forms.Timer();
            wait.Interval = 20;
            wait.Tick += delegate
            {
                bool down = false;
                foreach (int vk in new int[] { 0x10, 0x11, 0x12, 0x5B, 0x5C }) if (GetAsyncKeyState(vk) < 0) down = true;
                if (down && ++tries < 250) return;
                wait.Dispose();
                if (!down) Guard(job); else Tell("Let go of the keys and try again");
            };
            wait.Start();
        }

        // ---------------------------------------------------------------- shortcuts.txt

        [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr h, int id, uint modifiers, uint vk);
        [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr h, int id);

        [DllImport("user32.dll")] static extern bool PostThreadMessage(uint thread, uint msg, IntPtr w, IntPtr l);
        [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();

        class Shortcut
        {
            public string Keys, What, State;   // State: ok, taken (by another program), twice, wrong (no such keys)
            public uint Mods, Vk;
            public int Id;
            public bool Used;   // by the bar
            public int Combo { get { return (int)(Mods << 16 | Vk); } }
        }

        // Where a key goes that the keyboard hook catches: to this program, or to the bar
        class Target
        {
            public uint Thread, Program;
            public int Id;

            public bool Press()
            {
                if (!PostThreadMessage(Thread, 0x0312, new IntPtr(Id), IntPtr.Zero)) return false;
                Unused();   // also gives us the right to open a window in front
                if (Program != 0) AllowSetForegroundWindow(Program);
                return true;
            }
        }

        static readonly List<Shortcut> shortcuts = new List<Shortcut>();
        static DateTime shortcutsTime = DateTime.MinValue, barKeysTime = DateTime.MinValue, nextTry = DateTime.MinValue;
        static List<string[]> barKeys = new List<string[]>();   // number, name, keys, state, place, title: written by the bar
        static uint uiThread, barThread, barProgram;
        static int nextKey = 1;
        static bool shortcutsRead;
        static string keysWritten = "";

        // Keys that Windows did not give us, because another program was first. Replaced as a whole, since the hook runs beside this.
        static volatile Dictionary<int, Target> caught = new Dictionary<int, Target>();

        class HotkeyFilter : IMessageFilter
        {
            public bool PreFilterMessage(ref Message m)
            {
                if (m.Msg != 0x0312) return false;
                int id = m.WParam.ToInt32();
                Shortcut found = shortcuts.Find(delegate(Shortcut s) { return s.Id == id; });
                if (found == null) return false;
                try { Do(found.What); }
                catch (Exception) { Guard(delegate { Tell("That did not work. Try it again"); }); }
                return true;
            }
        }

        static bool OnCaught(int vk)
        {
            Dictionary<int, Target> now = caught;
            if (now.Count == 0) return false;
            int mods = (Down(VK_MENU) ? 1 : 0) | (Down(0x11) ? 2 : 0) | (Down(0x10) ? 4 : 0) | (Down(VK_LWIN) || Down(VK_RWIN) ? 8 : 0);
            Target target;
            if (!now.TryGetValue(mods << 16 | vk, out target)) return false;
            if (kept.Contains(vk)) return true;   // held down
            if (!target.Press()) return false;
            kept.Add(vk);
            return true;
        }

        static string ShortcutsFile()
        {
            string dir = Environment.GetEnvironmentVariable("YASB_CONFIG_HOME");
            if (string.IsNullOrEmpty(dir)) dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), @".config\yasb");
            return Path.Combine(dir, "shortcuts.txt");
        }

        static void FreeKeys()
        {
            foreach (Shortcut s in shortcuts) UnregisterHotKey(IntPtr.Zero, s.Id);
            shortcuts.Clear();
            caught = new Dictionary<int, Target>();
        }

        // Reads shortcuts.txt when it changed, and tries keys again that another program had the last time
        static void LoadShortcuts()
        {
            string file = ShortcutsFile(), dir = Path.Combine(Path.GetDirectoryName(file), "nebula");
            DateTime time = File.GetLastWriteTimeUtc(file);   // a date in 1601 when it is not there
            bool fresh = !shortcutsRead || time != shortcutsTime;
            if (fresh)
            {
                string[] lines = File.Exists(file) ? File.ReadAllLines(file) : new string[0];
                FreeKeys();
                foreach (string raw in lines)
                {
                    string line = raw.Trim();
                    int at = line.IndexOf('=');
                    if (line.Length == 0 || line[0] == '#' || at < 1) continue;
                    Shortcut s = new Shortcut();
                    s.Keys = line.Substring(0, at).Trim();
                    s.What = StripNote(line.Substring(at + 1));
                    if (s.What.Length == 0) continue;
                    // A new number each time, so that a key pressed a moment ago can't start something else
                    s.Id = nextKey;
                    nextKey = nextKey % 40000 + 1;
                    s.State = !ParseKeys(s.Keys, out s.Mods, out s.Vk) ? "wrong" : shortcuts.Exists(delegate(Shortcut o) { return o.State != "wrong" && o.Combo == s.Combo; }) ? "twice" : "new";
                    shortcuts.Add(s);
                }
            }
            bool bar = ReadBarKeys(Path.Combine(dir, "keys-bar.txt"));
            if (!fresh && !bar && DateTime.UtcNow < nextTry) return;
            nextTry = DateTime.UtcNow.AddSeconds(3);

            Dictionary<int, Target> now = new Dictionary<int, Target>();
            foreach (Shortcut s in shortcuts)
            {
                if (s.State == "ok" || s.State == "wrong" || (s.State == "twice" && !s.Used)) continue;
                if (RegisterHotKey(IntPtr.Zero, s.Id, s.Mods | 0x4000, s.Vk)) { s.State = "ok"; s.Used = false; continue; }
                s.Used = barKeys.Exists(delegate(string[] b) { uint m, v; return ParseKeys(b[2], out m, out v) && (int)(m << 16 | v) == s.Combo; });
                s.State = s.Used ? "twice" : "taken";
                if (s.State == "taken") now[s.Combo] = new Target { Thread = uiThread, Id = s.Id };
            }
            foreach (string[] b in barKeys)
            {
                uint m, v;
                int id;
                if (b[3] == "taken" && int.TryParse(b[0], out id) && ParseKeys(b[2], out m, out v) && !shortcuts.Exists(delegate(Shortcut s) { return s.State == "ok" && s.Combo == (int)(m << 16 | v); }))
                    now[(int)(m << 16 | v)] = new Target { Thread = barThread, Program = barProgram, Id = id };
            }
            caught = now;
            WriteKeys(Path.Combine(dir, "keys-own.txt"));
            if (fresh && shortcutsRead)
            {
                Shortcut bad = shortcuts.Find(delegate(Shortcut s) { return s.State == "wrong"; }) ?? shortcuts.Find(delegate(Shortcut s) { return s.State == "twice"; });
                int others = shortcuts.FindAll(delegate(Shortcut s) { return s.State == "wrong" || s.State == "twice"; }).Count - 1;
                Tell(bad == null ? "Shortcuts updated" : bad.Keys + (bad.State == "wrong" ? " can't be used as a shortcut" : " is in use for something else") + (others > 0 ? ", and " + others + " more" : ""));
            }
            shortcutsTime = time;
            shortcutsRead = true;
        }

        // The bar writes which of its keys it did not get. True when that changed.
        static bool ReadBarKeys(string file)
        {
            DateTime time = File.GetLastWriteTimeUtc(file);
            if (time == barKeysTime) return false;
            List<string[]> found = new List<string[]>();
            uint thread = 0, program = 0;
            if (File.Exists(file))
                foreach (string line in File.ReadAllLines(file))
                {
                    string[] p = line.Split('|');
                    if (p.Length == 2) { uint.TryParse(p[0], out thread); uint.TryParse(p[1], out program); }
                    else if (p.Length == 6) found.Add(p);
                }
            barKeysTime = time;
            barThread = thread;
            barProgram = program;
            barKeys = found;
            return true;
        }

        // Which ones work, for Settings > Shortcuts
        static void WriteKeys(string file)
        {
            List<string> lines = new List<string>();
            foreach (Shortcut s in shortcuts) lines.Add(s.Keys.ToLowerInvariant() + "|" + s.State);
            string text = string.Join("\n", lines.ToArray()) + "\n";
            if (text == keysWritten || !Directory.Exists(Path.GetDirectoryName(file))) return;
            keysWritten = text;
            try { File.WriteAllText(file, text); } catch (IOException) { keysWritten = ""; }   // read at this moment, so once more later
        }

        // The part after two or more spaces and a # is only a description
        static string StripNote(string what)
        {
            for (int i = 2; i < what.Length; i++)
                if (what[i] == '#' && char.IsWhiteSpace(what[i - 1]) && char.IsWhiteSpace(what[i - 2])) return what.Substring(0, i).Trim();
            return what.Trim();
        }

        static bool ParseKeys(string text, out uint mods, out uint vk)
        {
            mods = 0;
            vk = 0;
            foreach (string part in text.ToLowerInvariant().Split('+'))
            {
                string k = part.Trim();
                if (k.Length == 0) continue;
                if (k == "alt") mods |= 1;
                else if (k == "ctrl" || k == "control") mods |= 2;
                else if (k == "shift") mods |= 4;
                else if (k == "win" || k == "windows" || k == "super" || k == "meta") mods |= 8;
                else if (vk != 0) return false;
                else if ((vk = KeyCode(k)) == 0) return false;
            }
            return vk != 0 && ((mods & ~4u) != 0 || (vk >= 0x70 && vk <= 0x87) || vk == 0x13 || vk == 0x91 || (vk >= 0xA6 && vk <= 0xB7));   // a single letter, or one with only Shift, would make typing impossible
        }

        static uint KeyCode(string k)
        {
            if (k.Length == 1 && ((k[0] >= 'a' && k[0] <= 'z') || (k[0] >= '0' && k[0] <= '9'))) return char.ToUpperInvariant(k[0]);
            int f;
            if (k.Length > 1 && k[0] == 'f' && int.TryParse(k.Substring(1), out f) && f >= 1 && f <= 24) return (uint)(0x6F + f);
            if (k.Length == 7 && k.StartsWith("numpad", StringComparison.Ordinal) && char.IsDigit(k[6])) return (uint)(0x60 + k[6] - '0');
            switch (k)
            {
                case "space": return 0x20;
                case "tab": return 9;
                case "enter": case "return": return 13;
                case "esc": case "escape": return 27;
                case "backspace": return 8;
                case "delete": case "del": return 0x2E;
                case "insert": case "ins": return 0x2D;
                case "home": return 0x24;
                case "end": return 0x23;
                case "pageup": case "pgup": return 0x21;
                case "pagedown": case "pgdn": return 0x22;
                case "left": return 0x25;
                case "up": return 0x26;
                case "right": return 0x27;
                case "down": return 0x28;
                case "semicolon": case ";": return 0xBA;
                case "equal": case "equals": return 0xBB;
                case "comma": case ",": return 0xBC;
                case "minus": case "-": return 0xBD;
                case "period": case ".": return 0xBE;
                case "slash": case "/": return 0xBF;
                case "grave": case "backquote": case "`": return 0xC0;
                case "bracketleft": case "[": return 0xDB;
                case "backslash": case "\\": return 0xDC;
                case "bracketright": case "]": return 0xDD;
                case "quote": case "'": return 0xDE;
                case "pause": return 0x13;
                case "capslock": case "caps": return 0x14;
                case "numlock": return 0x90;
                case "scrolllock": return 0x91;
                case "printscreen": case "prtsc": return 0x2C;
                case "multiply": return 0x6A;
                case "add": return 0x6B;
                case "subtract": return 0x6D;
                case "decimal": return 0x6E;
                case "divide": return 0x6F;
                case "102": return 0xE2;   // the extra key next to the left Shift on many keyboards
                case "browserback": return 0xA6;
                case "browserforward": return 0xA7;
                case "mute": return 0xAD;
                case "volumedown": return 0xAE;
                case "volumeup": return 0xAF;
                case "nextsong": return 0xB0;
                case "previoussong": return 0xB1;
                case "stop": return 0xB2;
                case "playpause": return 0xB3;
                case "mail": return 0xB4;
                case "launch1": return 0xB6;
                case "launch2": return 0xB7;
            }
            return 0;
        }

        static void Do(string what)
        {
            switch (what.ToLowerInvariant())
            {
                case "@alt-tab":
                    int menu = ReadSetting("AltTab", 1) != 0 ? 0 : 1;
                    WriteSetting("AltTab", menu);
                    UpdateApps();
                    Tell(menu != 0 ? "Alt+Tab opens the NebulaMapper menu" : "Alt+Tab opens the Windows menu");
                    return;
                case "@update":
                    if (StartUpdater("-Auto check")) { checkAsked = true; Tell("Looking for a new version..."); }
                    else Tell("An update is running already");
                    return;
                case "@color": PickColor(); return;
                case "@plain": PastePlain(); return;
                case "@center": PlaceFront(-1); return;
                case "@left-third": PlaceFront(0); return;
                case "@middle-third": PlaceFront(1); return;
                case "@right-third": PlaceFront(2); return;
                case "@see-through": NextClear(); return;
                case "@save-windows": SaveWindows(); return;
                case "@restore-windows": RestoreWindows(); return;
                case "@glow":
                    if (!IsWin11()) { Tell("Glowing window borders need Windows 11"); return; }
                    int glow = ReadSetting("Glow", 1) != 0 ? 0 : 1;
                    WriteSetting("Glow", glow);
                    UpdateGlow();
                    Tell(glow != 0 ? "Glowing window borders: on" : "Glowing window borders: off");
                    return;
                case "@icons": ToggleDesktopIcons(); return;
                case "@maximize": ToggleMaximize(); return;
                case "@minimize": MinimizeFront(); return;
                case "@awake":
                    int awake = ReadSetting("Awake", 0) != 0 ? 0 : 1;
                    WriteSetting("Awake", awake);
                    UpdateAwake();
                    Tell(awake != 0 ? "The PC stays awake" : "The PC can go to sleep again");
                    return;
                case "@top":
                    ToggleOnTop();
                    return;
                case "@spotlight":
                    int light = ReadSetting("Spotlight", 0) != 0 ? 0 : 1;
                    WriteSetting("Spotlight", light);
                    UpdateSpotlight();
                    Tell(light != 0 ? "Spotlight: on" : "Spotlight: off");
                    return;
                case "@mini":
                    IntPtr small;
                    if (Front(out small)) FlipMini(small);
                    return;
            }
            if (what.StartsWith("@type ", StringComparison.OrdinalIgnoreCase)) { TypeText(what.Substring(6).Trim()); return; }
            if (what[0] == '@') { Tell(what + " does not exist"); return; }
            try { Open(what); }
            catch (Exception)
            {
                if (what.ToLowerInvariant() == "wt.exe") { try { Process.Start("powershell.exe"); return; } catch (Exception) { } }
                Tell("Could not open " + what);
            }
        }

        static void Open(string what)
        {
            what = Environment.ExpandEnvironmentVariables(what);
            if (what.StartsWith("nebula:", StringComparison.OrdinalIgnoreCase) && SendText(Uri.UnescapeDataString(what.Substring(7)).Trim('/', ' '))) return;
            string file = what, rest = "";
            if (what.StartsWith("shell:", StringComparison.OrdinalIgnoreCase)) { file = "explorer.exe"; rest = "\"" + what + "\""; }
            else if (what[0] == '"')
            {
                int end = what.IndexOf('"', 1);
                if (end > 0) { file = what.Substring(1, end - 1); rest = what.Substring(end + 1).Trim(); }
            }
            else if (what.IndexOf(' ') > 0 && !File.Exists(what) && !Directory.Exists(what))
            {
                file = what.Substring(0, what.IndexOf(' '));
                rest = what.Substring(what.IndexOf(' ') + 1);
            }
            ProcessStartInfo start = new ProcessStartInfo(file, rest);
            start.UseShellExecute = true;
            start.WorkingDirectory = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            using (Process.Start(start)) { }
        }

        // ---------------------------------------------------------------- automatic updates
        // update.ps1 does the work: it looks on GitHub, downloads and installs. This part only picks the moment,
        // so that the bar never restarts while you are in the middle of something.

        [StructLayout(LayoutKind.Sequential)] struct LASTINPUT { public uint size, time; }
        [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LASTINPUT info);
        [DllImport("shell32.dll")] static extern int SHQueryUserNotificationState(out int state);

        static readonly DateTime started = DateTime.UtcNow;
        static DateTime nextLook = DateTime.MinValue, nextCheck = DateTime.UtcNow.AddSeconds(15), nextInstall = DateTime.MinValue, nextAsk = DateTime.MinValue;
        static Process updater;
        static bool checkAsked;

        static string HomeFolder() { return Path.GetDirectoryName(Application.ExecutablePath); }

        static string UpdateState(string name)
        {
            string file = Path.Combine(HomeFolder(), "update\\state.txt");
            if (File.Exists(file))
                foreach (string line in File.ReadAllLines(file))
                    if (line.StartsWith(name + "=", StringComparison.Ordinal)) return line.Substring(name.Length + 1).Trim();
            return "";
        }

        static bool StartUpdater(string how)
        {
            string script = Path.Combine(HomeFolder(), "app\\files\\update.ps1");
            if (updater != null || !File.Exists(script)) return false;
            string shell = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "WindowsPowerShell\\v1.0\\powershell.exe");
            ProcessStartInfo start = new ProcessStartInfo(shell, "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"" + script + "\" " + how);
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.WorkingDirectory = HomeFolder();
            updater = Process.Start(start);
            return true;
        }

        static double SecondsIdle()
        {
            LASTINPUT info = new LASTINPUT();
            info.size = 8;
            return GetLastInputInfo(ref info) ? unchecked((uint)Environment.TickCount - info.time) / 1000.0 : 0;
        }

        // A game, a video or a presentation fills the screen
        static bool FullScreen()
        {
            int state;
            return SHQueryUserNotificationState(out state) == 0 && state >= 2 && state <= 4;
        }

        // One of our own app windows is open; updating would close it
        static bool AppsOpen()
        {
            bool open = false;
            EnumWindows(delegate(IntPtr h, IntPtr l)
            {
                if (IsWindowVisible(h) && (GetWindowLong(h, GWL_STYLE) & WS_SIZEBOX) != 0 && ProcessName(h) == "nebula.exe") open = true;
                return !open;
            }, IntPtr.Zero);
            return open;
        }

        static void UpdateItself()
        {
            DateTime now = DateTime.UtcNow;
            if (now < nextLook || !barUp) return;
            nextLook = now.AddSeconds(2);
            if (updater != null)
            {
                if (!updater.HasExited) return;
                updater.Dispose();
                updater = null;
                string found = UpdateState("state");
                if (found == "failed") nextCheck = now.AddMinutes(20);   // no internet, for example
                if (checkAsked)
                {
                    checkAsked = false;
                    if (found == "current") Tell("You have the newest version (" + UpdateState("version") + ")");
                    else if (found == "failed" || found == "stopped") Tell("The update did not work. See Settings > Nebula theme");
                    else if (found == "ready") { nextAsk = now.AddHours(24); Offer(); }
                }
                return;
            }

            string state = UpdateState("state"), version = UpdateState("version");
            if (state == "installed" && !FullScreen())
            {
                string file = Path.Combine(HomeFolder(), "update\\state.txt");
                File.WriteAllText(file, File.ReadAllText(file).Replace("state=installed", "state=current"));
                Tell("Updated to version " + version + ". Click the heart to see what is new");
                return;
            }
            if (ReadSetting("AutoUpdate", 1) == 0) return;
            if (now >= nextCheck)
            {
                nextCheck = now.AddHours(3);
                StartUpdater("-Auto check");
                return;
            }
            if (FullScreen()) return;
            if (state == "ready" && now >= nextInstall && !AppsOpen())
            {
                // Right after signing in, or when nobody is using the PC
                if ((now - started).TotalMinutes > 3 && SecondsIdle() < 300) return;
                nextInstall = now.AddMinutes(30);
                StartUpdater("-Auto install");
            }
            else if (state == "ask" && now >= nextAsk && SecondsIdle() < 60)
            {
                nextAsk = now.AddHours(24);
                Offer();
            }
        }

        static void Offer()
        {
            Tell("Version " + UpdateState("version") + " is ready. Click here to install it");
            bubble.OnPress(delegate { if (StartUpdater("-Auto install -Ask")) Tell("Installing it. The bar comes back in a moment"); });
        }

        // ---------------------------------------------------------------- the small message above the bar

        static Bubble bubble;

        static void Tell(string text) { Tell(text, Color.Empty); }

        static void Tell(string text, Color dot)
        {
            if (bubble != null) bubble.Close();
            bubble = new Bubble(text, dot);
            bubble.Show();
        }

        class Bubble : Form
        {
            readonly string text;
            readonly Color dot;   // a sample of the picked color
            readonly float scale;
            readonly Font font;
            readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
            int age, stay = 85;

            public Bubble(string text, Color dot)
            {
                this.text = text;
                this.dot = dot;
                using (Graphics g = Graphics.FromHwnd(IntPtr.Zero)) scale = g.DpiX / 96f;
                font = new Font("Nebula UI", 15 * scale, FontStyle.Bold, GraphicsUnit.Pixel);
                FormBorderStyle = FormBorderStyle.None;
                AutoScaleMode = AutoScaleMode.None;
                ShowInTaskbar = false;
                DoubleBuffered = true;
                StartPosition = FormStartPosition.Manual;
                BackColor = Color.FromArgb(10, 13, 34);
                Size want = TextRenderer.MeasureText(text, font);
                Size = new Size(want.Width + (int)((dot.IsEmpty ? 44 : 72) * scale), (int)(44 * scale));
                Rectangle screen = Screen.FromPoint(Cursor.Position).Bounds;
                Location = new Point(screen.Left + (screen.Width - Width) / 2, screen.Bottom - Height - (int)(76 * scale));
                using (GraphicsPath p = Round(new Rectangle(0, 0, Width, Height), (int)(11 * scale))) Region = new Region(p);
                Opacity = 0;
                timer.Interval = 20;
                timer.Tick += delegate
                {
                    age++;
                    if (age <= 6) Opacity = age * 0.16;
                    else if (age > stay) Opacity = Math.Max(0, 0.96 - (age - stay) * 0.1);
                    if (age > stay + 10) Close();
                };
                timer.Start();
            }

            // Makes the message a button, and keeps it on the screen for 20 seconds
            public void OnPress(MethodInvoker job)
            {
                stay = 1000;
                Cursor = Cursors.Hand;
                SetWindowLong(Handle, -20, GetWindowLong(Handle, -20) & ~0x20);
                Click += delegate { Close(); Guard(job); };
            }

            protected override bool ShowWithoutActivation { get { return true; } }

            protected override CreateParams CreateParams
            {
                get
                {
                    CreateParams p = base.CreateParams;
                    p.ExStyle |= 0x08000000 | 0x80 | 0x20 | 8;   // never takes the focus, not in Alt+Tab, clicks go through, on top
                    return p;
                }
            }

            static GraphicsPath Round(Rectangle r, int d)
            {
                d *= 2;
                GraphicsPath p = new GraphicsPath();
                p.AddArc(r.Left, r.Top, d, d, 180, 90);
                p.AddArc(r.Right - d - 1, r.Top, d, d, 270, 90);
                p.AddArc(r.Right - d - 1, r.Bottom - d - 1, d, d, 0, 90);
                p.AddArc(r.Left, r.Bottom - d - 1, d, d, 90, 90);
                p.CloseFigure();
                return p;
            }

            protected override void OnPaint(PaintEventArgs e)
            {
                Graphics g = e.Graphics;
                g.SmoothingMode = SmoothingMode.AntiAlias;
                using (LinearGradientBrush b = new LinearGradientBrush(ClientRectangle, Color.FromArgb(12, 60, 130), Color.FromArgb(96, 16, 48), 0f)) g.FillRectangle(b, ClientRectangle);
                using (LinearGradientBrush b = new LinearGradientBrush(ClientRectangle, Color.FromArgb(46, 180, 255), Color.FromArgb(255, 42, 85), 0f))
                using (Pen pen = new Pen(b, 2 * scale))
                using (GraphicsPath p = Round(new Rectangle(0, 0, Width, Height), (int)(11 * scale))) g.DrawPath(pen, p);
                Rectangle room = ClientRectangle;
                if (!dot.IsEmpty)
                {
                    RectangleF spot = new RectangleF(16 * scale, 12 * scale, 20 * scale, 20 * scale);
                    using (SolidBrush b = new SolidBrush(dot)) g.FillEllipse(b, spot);
                    using (Pen pen = new Pen(Color.White, 1.5f * scale)) g.DrawEllipse(pen, spot.X, spot.Y, spot.Width, spot.Height);
                    room = Rectangle.FromLTRB((int)(32 * scale), 0, Width, Height);
                }
                TextRenderer.DrawText(g, text, font, room, Color.White, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix);
            }

            protected override void Dispose(bool disposing)
            {
                if (disposing) { timer.Dispose(); font.Dispose(); }
                base.Dispose(disposing);
            }
        }

        static int ReadSaved()
        {
            using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RegKey))
            {
                object v = k == null ? null : k.GetValue(RegValue);
                return v is int ? (int)v : -1;
            }
        }

        static void WriteSaved(int state)
        {
            using (RegistryKey k = Registry.CurrentUser.CreateSubKey(RegKey)) k.SetValue(RegValue, state, RegistryValueKind.DWord);
        }

        static void DeleteSaved()
        {
            using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RegKey, true)) if (k != null) k.DeleteValue(RegValue, false);
        }
    }
}
