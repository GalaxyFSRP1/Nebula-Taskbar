// The bridge between NebulaMapper Taskbar and GNOME: which windows there are, what to do with them, and the shortcuts.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const FACE = `<node><interface name="org.nebula.Taskbar">
  <method name="Windows"><arg type="s" direction="out"/></method>
  <method name="Do"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="ad" direction="in"/><arg type="s" direction="out"/></method>
  <method name="Keys"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
  <signal name="Changed"><arg type="s"/></signal>
  <signal name="Key"><arg type="s"/></signal>
</interface></node>`;

const KINDS = [Meta.WindowType.NORMAL, Meta.WindowType.DIALOG, Meta.WindowType.MODAL_DIALOG];

export default class NebulaTaskbar extends Extension {
    enable() {
        this._on = [];
        this._ofWindow = new Map();
        this._keys = new Map();
        this._last = '';
        this._soon = 0;
        this._put = null;
        this._bus = Gio.DBusExportedObject.wrapJSObject(FACE, this);
        this._bus.export(Gio.DBus.session, '/org/nebula/Taskbar');
        const look = () => this._tell();
        const listen = (thing, ...names) => names.forEach(name => this._on.push([thing, thing.connect(name, look)]));
        listen(global.display, 'notify::focus-window', 'window-demands-attention', 'window-marked-urgent', 'in-fullscreen-changed', 'restacked');
        listen(global.workspace_manager, 'active-workspace-changed', 'notify::n-workspaces', 'workspaces-reordered');
        this._on.push([global.display, global.display.connect('window-created', (_d, window) => {
            this._follow(window);
            this._tell();
        })]);
        this._on.push([global.display, global.display.connect('accelerator-activated', (_d, action) => {
            for (const [name, number] of this._keys) {
                if (number === action)
                    this._bus.emit_signal('Key', new GLib.Variant('(s)', [name]));
            }
        })]);
        this._everyWindow().forEach(window => this._follow(window));
    }

    disable() {
        // Also runs when the screen gets locked
        this._free();
        this._on.forEach(([thing, id]) => thing.disconnect(id));
        this._ofWindow.forEach((ids, window) => ids.forEach(id => window.disconnect(id)));
        this._on = [];
        this._ofWindow.clear();
        if (this._soon)
            GLib.source_remove(this._soon);
        this._soon = 0;
        this._bus.unexport();
        this._bus = null;
        this._keyboard = null;
    }

    _everyWindow() {
        return global.get_window_actors().map(actor => actor.meta_window).filter(window => window);
    }

    _follow(window) {
        if (this._ofWindow.has(window))
            return;
        const names = ['notify::title', 'notify::minimized', 'notify::above', 'notify::fullscreen', 'notify::wm-class', 'notify::urgent',
            'notify::demands-attention', 'notify::on-all-workspaces', 'workspace-changed', 'position-changed', 'size-changed'];
        const ids = names.map(name => window.connect(name, () => this._tell()));
        ids.push(window.connect('unmanaged', () => {
            this._ofWindow.get(window)?.forEach(id => window.disconnect(id));
            this._ofWindow.delete(window);
            this._tell();
        }));
        this._ofWindow.set(window, ids);
    }

    // Many things change at once, so they are told together
    _tell() {
        if (this._soon)
            return;
        this._soon = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 60, () => {
            this._soon = 0;
            const now = this.Windows();
            if (now !== this._last) {
                this._last = now;
                this._bus.emit_signal('Changed', new GLib.Variant('(s)', [now]));
            }
            return GLib.SOURCE_REMOVE;
        });
    }

    _kind(window) {
        const app = Shell.WindowTracker.get_default().get_window_app(window);
        const id = app?.get_id() ?? '';
        const name = window.get_wm_class() ?? '';
        if (name.startsWith('nebula-') || !id || id.startsWith('window:'))
            return name || window.get_wm_class_instance() || '';
        return id.replace(/\.desktop$/, '');
    }

    Windows() {
        const front = global.display.focus_window;
        const windows = [];
        for (const window of global.display.sort_windows_by_stacking(this._everyWindow()).reverse()) {
            const kind = this._kind(window);
            if (!KINDS.includes(window.get_window_type()) || window.is_skip_taskbar() || window.is_override_redirect() || kind === 'nebula-taskbar-bar')
                continue;
            const box = window.get_frame_rect();
            windows.push({
                key: `${window.get_id()}`,
                title: window.get_title() ?? '',
                kind,
                pid: window.get_pid(),
                desktop: window.is_on_all_workspaces() ? 0 : (window.get_workspace()?.index() ?? 0) + 1,
                small: window.minimized,
                front: window === front,
                wants: window.urgent || window.demands_attention,
                whole: window.is_fullscreen(),
                above: window.is_above(),
                box: [box.x, box.y, box.width, box.height],
            });
        }
        const spaces = global.workspace_manager;
        return JSON.stringify({windows, spaces: spaces.get_n_workspaces(), space: spaces.get_active_workspace_index() + 1});
    }

    DoAsync([what, key, numbers], call) {
        this._do(what, key, numbers).catch(error => {
            console.error(`NebulaMapper Taskbar: ${what}: ${error}`);
            return '';
        }).then(answer => call.return_value(new GLib.Variant('(s)', [answer])));
    }

    async _do(what, key, numbers) {
        const window = key ? this._everyWindow().find(one => `${one.get_id()}` === key) : null;
        const now = global.get_current_time();
        const spaces = global.workspace_manager;
        if (key && !window)
            return '';
        switch (what) {
        case 'activate':
            Main.activateWindow(window, now);
            break;
        case 'minimize':
            window.minimize();
            break;
        case 'close':
            window.delete(now);
            break;
        case 'go':
            spaces.get_workspace_by_index(numbers[0])?.activate(now);
            break;
        case 'send':
            if (numbers[0] < 0) {
                window.stick();
            } else {
                window.unstick();
                window.change_workspace_by_index(numbers[0], true);
            }
            break;
        case 'above':
            if (numbers[0])
                window.make_above();
            else
                window.unmake_above();
            break;
        case 'place':
            if (window.is_fullscreen())
                window.unmake_fullscreen();
            // GNOME 49 took the flags away
            if (window.set_unmaximize_flags)
                window.unmaximize();
            else
                window.unmaximize(Meta.MaximizeFlags.BOTH);
            window.move_resize_frame(true, ...numbers.map(n => Math.round(n)));
            break;
        case 'fade':
            window.get_compositor_private()?.set_opacity(Math.round(numbers[0] * 255));
            break;
        case 'desktop': {
            const here = spaces.get_active_workspace();
            const open = here.list_windows().filter(one => !one.minimized && KINDS.includes(one.get_window_type()) && !one.is_skip_taskbar());
            if (open.length) {
                this._put = open;
                open.forEach(one => one.minimize());
            } else {
                this._put?.forEach(one => {
                    if (this._ofWindow.has(one))
                        one.unminimize();
                });
                this._put = null;
            }
            break;
        }
        case 'paste':
            await this._paste();
            break;
        case 'picture':
            return window ? await this._pictureOf(window) : await this._picture();
        default:
            return '';
        }
        return 'ok';
    }

    async _paste() {
        this._keyboard ??= Clutter.get_default_backend().get_default_seat().create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
        const press = (key, state) => this._keyboard.notify_keyval(GLib.get_monotonic_time(), key, state);
        press(Clutter.KEY_Control_L, Clutter.KeyState.PRESSED);
        press(Clutter.KEY_v, Clutter.KeyState.PRESSED);
        press(Clutter.KEY_v, Clutter.KeyState.RELEASED);
        press(Clutter.KEY_Control_L, Clutter.KeyState.RELEASED);
    }

    _file() {
        const [file, stream] = Gio.File.new_tmp('nebula-XXXXXX.png');
        return [file.get_path(), stream.get_output_stream()];
    }

    async _picture() {
        const [path, out] = this._file();
        const shot = new Shell.Screenshot();
        await new Promise((good, bad) => shot.screenshot(false, out, (_s, result) => {
            try {
                good(shot.screenshot_finish(result));
            } catch (error) {
                bad(error);
            }
        }));
        out.close(null);
        return path;
    }

    async _pictureOf(window) {
        const content = window.get_compositor_private()?.paint_to_content(null);
        const texture = content?.get_texture();
        if (!texture)
            return '';
        const [path, out] = this._file();
        await new Promise((good, bad) => Shell.Screenshot.composite_to_stream(texture, 0, 0, texture.get_width(), texture.get_height(), 1, null, 0, 0, 1, out, (_s, result) => {
            try {
                good(Shell.Screenshot.composite_to_stream_finish(result));
            } catch (error) {
                bad(error);
            }
        }));
        out.close(null);
        return path;
    }

    _free() {
        for (const [, number] of this._keys)
            global.display.ungrab_accelerator(number);
        this._keys.clear();
    }

    Keys(text) {
        this._free();
        // After signing in GNOME shows its overview. The bar has just started, so the desktop may be seen.
        if (!this._greeted && Main.overview.visible)
            Main.overview.hide();
        this._greeted = true;
        for (const name of JSON.parse(text)) {
            const number = global.display.grab_accelerator(name, Meta.KeyBindingFlags.NONE);
            if (number === Meta.KeyBindingAction.NONE)
                continue;
            Main.wm.allowKeybinding(Meta.external_binding_name_for_action(number), Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW);
            this._keys.set(name, number);
        }
        return JSON.stringify([...this._keys.keys()]);
    }
}
