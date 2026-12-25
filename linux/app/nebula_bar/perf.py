"""Memory and CPU measurements, and releasing memory that is no longer needed.

`nebula perf` measures the whole Nebula process tree with PSS and RSS (the numbers Linux actually
charges to memory), either once or over time, so startup, 30 minutes and several hours can be
compared. `nebula --perf` writes samples to the log by itself. Everything here is on demand: when
neither is used, no timer or thread is created.
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Any

MILLION = 1024 * 1024


def _path(pid: int | str, name: str) -> str:
    return f"/proc/{pid}/{name}"


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as file:
            return file.read()
    except OSError:
        return ""


def _smaps(pid: int) -> dict[str, int]:
    """PSS, RSS and the private/shared split of one process, in bytes."""
    text = _read(_path(pid, "smaps_rollup")) or _read(_path(pid, "smaps"))
    found: dict[str, int] = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        if key in ("Pss", "Pss_Anon", "Pss_File", "Rss", "Private_Clean", "Private_Dirty", "Shared_Clean", "Shared_Dirty", "Swap"):
            parts = rest.split()
            if parts and parts[0].isdigit():
                found[key] = found.get(key, 0) + int(parts[0]) * 1024
    if "Rss" not in found:
        # Older kernels without smaps_rollup: VmRSS from status is still useful
        for line in _read(_path(pid, "status")).splitlines():
            if line.startswith("VmRSS:"):
                parts = line.split()
                if len(parts) > 1 and parts[1].isdigit():
                    found["Rss"] = found.get("Rss", 0) + int(parts[1]) * 1024
    found.setdefault("Pss", found.get("Rss", 0))
    found.setdefault("Rss", found.get("Pss", 0))
    return found


def _stat(pid: int) -> dict[str, Any]:
    """Parent, CPU ticks (user + system), start time and threads of one process."""
    text = _read(_path(pid, "stat"))
    left, right = text.find("("), text.rfind(")")
    if left < 0 or right < left:
        return {}
    parts = text[right + 2 :].split()
    if len(parts) < 20:
        return {}
    try:
        return {
            "state": parts[0],
            "ppid": int(parts[1]),
            "ticks": int(parts[11]) + int(parts[12]),
            "started": int(parts[19]),
            "threads": int(parts[17]),
        }
    except (ValueError, IndexError):
        return {}


def _cmdline(pid: int) -> str:
    data = _read(_path(pid, "cmdline"))
    return " ".join(p for p in data.replace("\x00", " ").split() if p)


def _all_pids() -> list[int]:
    try:
        return [int(name) for name in os.listdir("/proc") if name.isdigit()]
    except OSError:
        return []


def _children_map() -> dict[int, list[int]]:
    children: dict[int, list[int]] = {}
    for pid in _all_pids():
        info = _stat(pid)
        if info:
            children.setdefault(info["ppid"], []).append(pid)
    return children


def tree(pid: int | None = None) -> list[int]:
    """The process and everything below it, parents first."""
    root = int(pid if pid is not None else os.getpid())
    children = _children_map()
    found: list[int] = []
    todo = [root]
    seen: set[int] = set()
    while todo:
        one = todo.pop(0)
        if one in seen:
            continue
        seen.add(one)
        found.append(one)
        todo.extend(children.get(one, []))
    return found


def snapshot(pid: int | None = None, previous: dict[str, Any] | None = None) -> dict[str, Any]:
    """PSS/RSS/CPU for the whole process tree below pid (by default this process)."""
    root = int(pid if pid is not None else os.getpid())
    pids = tree(root)
    totals = {"pss": 0, "rss": 0, "private": 0, "shared": 0, "swap": 0, "pss_anon": 0, "pss_file": 0}
    ticks = 0
    threads = 0
    rows = []
    for one in pids:
        memory = _smaps(one)
        info = _stat(one)
        pss, rss = memory.get("Pss", 0), memory.get("Rss", 0)
        private = memory.get("Private_Clean", 0) + memory.get("Private_Dirty", 0)
        shared = memory.get("Shared_Clean", 0) + memory.get("Shared_Dirty", 0)
        totals["pss"] += pss
        totals["rss"] += rss
        totals["private"] += private
        totals["shared"] += shared
        totals["swap"] += memory.get("Swap", 0)
        totals["pss_anon"] += memory.get("Pss_Anon", 0)
        totals["pss_file"] += memory.get("Pss_File", 0)
        ticks += int(info.get("ticks", 0))
        threads += int(info.get("threads", 0))
        rows.append({
            "pid": one, "ppid": int(info.get("ppid", 0)), "pss": pss, "rss": rss,
            "private": private, "shared": shared, "swap": memory.get("Swap", 0),
            "threads": int(info.get("threads", 0)), "ticks": int(info.get("ticks", 0)),
            "started": int(info.get("started", 0)), "cmd": _cmdline(one),
        })
    now = time.time()
    measured = {
        "time": now,
        "root": root,
        "pss": totals["pss"], "rss": totals["rss"], "private": totals["private"],
        "shared": totals["shared"], "swap": totals["swap"], "pss_anon": totals["pss_anon"],
        "pss_file": totals["pss_file"], "processes": len(pids), "threads": threads,
        "ticks": ticks, "children": rows,
    }
    if previous:
        elapsed = now - float(previous.get("time") or now)
        if elapsed > 0:
            hz = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
            gone = max(0, ticks - int(previous.get("ticks") or 0)) / float(hz)
            measured["cpu_percent"] = max(0.0, 100.0 * gone / elapsed)
            measured["elapsed"] = elapsed
            measured["pss_delta"] = measured["pss"] - int(previous.get("pss") or 0)
            measured["rss_delta"] = measured["rss"] - int(previous.get("rss") or 0)
    return measured


def _is_bar_command(parts: list[str]) -> bool:
    text = " ".join(parts)
    if not any(name in text for name in ("nebula.py", "nebula_bar", "nebula_apps.hub", "nebula-taskbar")):
        return False
    if any(word in parts for word in ("perf", "doctor", "diagnose", "--version", "--help", "-v", "-h", "--update", "--uninstall", "--quit", "keys", "waybar")):
        return False
    return True


def bar_roots() -> list[int]:
    """The running bar process (and any other long-lived Nebula copy), without this helper."""
    mine = os.getpid()
    roots = []
    for pid in _all_pids():
        if pid == mine:
            continue
        text = _read(_path(pid, "cmdline"))
        if not text:
            continue
        parts = [part for part in text.replace("\x00", " ").split() if part]
        if not _is_bar_command(parts):
            continue
        info = _stat(pid)
        if int(info.get("ppid", 0)) not in roots:
            roots.append(pid)
    return roots


def _size(number: float) -> str:
    if number >= 1024 * MILLION:
        return f"{number / (1024 * MILLION):.2f} GB"
    return f"{number / MILLION:.1f} MB"


def _row(one: dict[str, Any], top: bool = False) -> str:
    cpu = f"  cpu {one['cpu_percent']:.2f}%" if "cpu_percent" in one else ""
    name = one.get("cmd") or ""
    if len(name) > 72:
        name = name[:69] + "..."
    mark = "" if top else "  "
    return f"{mark}pid {one['pid']:<7} PSS {_size(one['pss']):>9}  RSS {_size(one['rss']):>9}{cpu}  {name}"


def lines(data: dict[str, Any], detail: bool = True) -> list[str]:
    found = [
        f"Process tree root {data['root']}: {data['processes']} process{'es' if data['processes'] != 1 else ''}, {data['threads']} threads",
        f"  Total PSS {_size(data['pss'])} (private {_size(data['private'])}, shared {_size(data['shared'])}, swap {_size(data['swap'])})",
        f"  Total RSS {_size(data['rss'])} (PSS is the fairer number for shared Qt libraries)",
    ]
    if "cpu_percent" in data:
        found.append(f"  CPU over last interval {data['cpu_percent']:.2f}%  (PSS change {data.get('pss_delta', 0) / MILLION:+.1f} MB over {data.get('elapsed', 0):.1f}s)")
    if detail:
        for one in data.get("children") or []:
            found.append(_row(one, top=one["pid"] == data["root"]))
    return found


def report(pid: int | None = None, detail: bool = True) -> str:
    if pid is not None:
        roots = [int(pid)]
    else:
        roots = bar_roots()
    if not roots:
        roots = [os.getpid()]
    chunks = ["NebulaMapper Taskbar performance", f"  time {time.strftime('%Y-%m-%d %H:%M:%S')}"]
    for root in roots:
        chunks.extend(lines(snapshot(root, None), detail=detail))
    try:
        hz = os.sysconf("SC_CLK_TCK")
        ticks = sum(_stat(pid).get("ticks", 0) for pid in tree(os.getpid()))
        chunks.append(f"  This helper used {ticks / float(hz):.2f}s CPU")
    except (ValueError, OSError, AttributeError):
        pass
    return "\n".join(chunks)


def summary(samples: list[dict[str, Any]]) -> list[str]:
    """First/last/peak PSS and the growth trend of a benchmark run."""
    if not samples:
        return ["No samples were taken."]
    first, last = samples[0], samples[-1]
    peak = max(samples, key=lambda s: s["pss"])
    low = min(samples, key=lambda s: s["pss"])
    span = max(0.0, last["time"] - first["time"])
    hours = span / 3600.0
    growth = (last["pss"] - first["pss"]) / MILLION
    per_hour = growth / hours if hours > 0.0001 else 0.0
    cpus = [s["cpu_percent"] for s in samples if "cpu_percent" in s]
    found = [
        f"  Samples: {len(samples)} over {span:.1f}s ({span / 60:.1f} min)",
        f"  PSS: first {_size(first['pss'])}, last {_size(last['pss'])}, peak {_size(peak['pss'])}, lowest {_size(low['pss'])}",
        f"  RSS: first {_size(first['rss'])}, last {_size(last['rss'])}, peak {_size(max(s['rss'] for s in samples))}",
        f"  PSS change: {growth:+.1f} MB ({per_hour:+.2f} MB/hour)",
    ]
    if cpus:
        average = sum(cpus) / len(cpus)
        found.append(f"  CPU (whole tree): average {average:.2f}%, peak {max(cpus):.2f}%")
    return found


def benchmark(args: list[str]) -> int:
    """`nebula perf` command line."""
    import argparse

    parser = argparse.ArgumentParser(prog="nebula perf", description="Measure Nebula's whole process tree with PSS and RSS")
    parser.add_argument("--pid", type=int, help="measure this process and its children instead of the running bar")
    parser.add_argument("--samples", type=int, default=1, help="how many samples (default 1)")
    parser.add_argument("--interval", type=float, default=10.0, help="seconds between samples (default 10)")
    parser.add_argument("--seconds", type=float, help="sample for this many seconds instead of --samples")
    parser.add_argument("--json", action="store_true", help="JSON output")
    parser.add_argument("--csv", action="store_true", help="CSV output, useful for spreadsheets")
    parser.add_argument("--out", help="write CSV to this file too")
    parser.add_argument("--tag", default="", help="label for this run, like before or after")
    parser.add_argument("--brief", action="store_true", help="totals only, without each process")
    known = parser.parse_args(args)
    roots = [known.pid] if known.pid else (bar_roots() or [os.getpid()])
    every = max(0.2, float(known.interval))
    count = max(1, int(known.samples))
    if known.seconds is not None:
        count = max(count, int(known.seconds / every) + 1)
    samples: list[dict[str, Any]] = []
    previous: dict[str, Any] | None = None
    for index in range(count):
        if index:
            time.sleep(every)
        one = snapshot(roots[0], previous)
        previous = one
        samples.append(one)
        if not (known.json or known.csv) and not known.tag:
            print("\n".join(lines(one, detail=not known.brief)))
            print()
    if known.json:
        print(json.dumps({"tag": known.tag, "samples": samples}, indent=2))
    elif known.csv:
        header = ["sample", "time", "pss", "rss", "private", "shared", "swap", "processes", "threads", "cpu_percent"]
        rows = [",".join(header)]
        for index, one in enumerate(samples):
            rows.append(",".join(str(value) for value in (
                index, f"{one['time']:.3f}", one["pss"], one["rss"], one["private"], one["shared"], one["swap"],
                one["processes"], one["threads"], f"{one.get('cpu_percent', 0.0):.2f}",
            )))
        text = "\n".join(rows) + "\n"
        if known.out:
            try:
                with open(known.out, "w", encoding="utf-8", newline="") as file:
                    file.write(text)
            except OSError as error:
                print(f"Could not write {known.out}: {error}", file=sys.stderr)
        else:
            print(text, end="")
    elif known.tag:
        print(f"[{known.tag}]")
        print("\n".join(lines(samples[-1], detail=not known.brief)))
    print("Summary" + (f" ({known.tag})" if known.tag else ""))
    print("\n".join(summary(samples)))
    return 0


def _log_file() -> str:
    place = os.environ.get("NEBULA_PERF_LOG")
    if place:
        return place
    config = os.environ.get("YASB_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config", "nebula-taskbar")
    return os.path.join(config, "nebula", "perf.log")


# Samples after startup, then at 30 minutes and every hour up to several hours. A single shot
# timer is chained, so nothing wakes up between samples.
_SCHEDULE = (0.0, 15.0, 60.0, 300.0, 1800.0, 3600.0, 7200.0, 10800.0, 14400.0)
_REPEAT_EVERY = 10800.0

_sampling = False
_started = 0.0
_last: dict[str, Any] | None = None


def _sample_once(stage: str = "") -> None:
    global _last
    try:
        one = snapshot(os.getpid(), _last)
        _last = one
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {stage:<8} PSS {_size(one['pss'])} RSS {_size(one['rss'])} private {_size(one['private'])} shared {_size(one['shared'])} procs {one['processes']} threads {one['threads']}"
        if "cpu_percent" in one:
            line += f" cpu {one['cpu_percent']:.2f}%"
        path = _log_file()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as file:
            file.write(line + "\n")
    except Exception:
        pass


def start_sampler() -> None:
    """Only when NEBULA_PERF is set or `nebula --perf` was asked for."""
    global _sampling, _started
    if _sampling or not (os.environ.get("NEBULA_PERF") or "--perf" in sys.argv or os.environ.get("NEBULA_BENCHMARK")):
        return
    try:
        from PyQt6.QtCore import QTimer
    except ImportError:
        return
    _sampling, _started = True, time.monotonic()
    path = _log_file()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as file:
            file.write(f"--- Nebula performance log started {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
    except OSError:
        pass

    def step(index: int) -> None:
        elapsed = time.monotonic() - _started
        if index < len(_SCHEDULE):
            label = f"{_SCHEDULE[index]:.0f}s"
            _sample_once(label)
            index += 1
            wait = max(0.2, _SCHEDULE[index] - elapsed) if index < len(_SCHEDULE) else _REPEAT_EVERY
            QTimer.singleShot(int(wait * 1000), lambda: step(index if index < len(_SCHEDULE) else len(_SCHEDULE) - 1))
        else:
            _sample_once("periodic")
            QTimer.singleShot(int(_REPEAT_EVERY * 1000), lambda: step(index))

    QTimer.singleShot(300, lambda: step(0))


def trim_memory() -> None:
    """Releases caches and returns freed arenas to the system. Never drops user data."""
    import gc

    for name, function in (
        ("nebula_apps.look", "clear_caches"),
        ("nebula_apps.walls", "clear_caches"),
        ("nebula_bar.programs", "forget_icons"),
        ("nebula_bar.bar", "forget_paper"),
        ("nebula_bar.finder", "forget_caches"),
        ("nebula_bar.players", "forget_covers"),
        ("nebula_bar.desk", "forget_caches"),
        ("nebula_bar.weather", "forget_caches"),
    ):
        module = sys.modules.get(name)
        call = getattr(module, function, None) if module is not None else None
        if call is not None:
            try:
                call()
            except Exception:
                pass
    if "PyQt6.QtGui" in sys.modules:
        try:
            from PyQt6.QtGui import QPixmapCache

            QPixmapCache.clear()
        except Exception:
            pass
    gc.collect()
    if sys.platform.startswith("linux"):
        try:
            import ctypes

            libc = ctypes.CDLL(None)
            trim = getattr(libc, "malloc_trim", None)
            if trim is not None:
                trim.argtypes = [ctypes.c_size_t]
                trim.restype = ctypes.c_int
                trim(0)
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(benchmark(sys.argv[1:]))
