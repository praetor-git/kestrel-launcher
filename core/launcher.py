"""Game launcher and child-process playtime tracker (psutil)."""

from __future__ import annotations

import ctypes
import os
import shlex
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

import psutil

from .saves import create_backup
from .storage import Storage


class GameLauncher:
    """Runs games, tracks process trees via psutil, handles pre/post save backups, and records playtime."""

    def __init__(self, storage: Storage, on_event: Callable[[dict[str, Any]], None] | None = None) -> None:
        self.storage = storage
        self.on_event = on_event
        self._lock = threading.Lock()
        self._active: dict[str, dict[str, Any]] = {}  # game_id -> session runtime info

    def _emit(self, payload: dict[str, Any]) -> None:
        if self.on_event:
            try:
                self.on_event(payload)
            except Exception:
                pass

    def get_running_games(self) -> list[dict[str, Any]]:
        with self._lock:
            now = time.time()
            return [
                {
                    "game_id": gid,
                    "title": info["title"],
                    "pid": info["pid"],
                    "started_at": info["started_at"],
                    "elapsed_sec": int(now - info["started_at"]),
                    "ram_mb": info.get("ram_mb", 0),
                    "profile_id": info.get("profile_id", ""),
                    "profile_name": info.get("profile_name", ""),
                }
                for gid, info in self._active.items()
            ]

    def is_running(self, game_id: str) -> bool:
        with self._lock:
            return game_id in self._active

    def launch(self, game_id: str, profile_id: str = "") -> dict[str, Any]:
        game = self.storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        if self.is_running(game_id):
            return {"ok": False, "error": f"{game['title']} is already running."}

        # Resolve optional per-game Launch Profile overrides
        active_profile: dict[str, Any] | None = None
        if profile_id:
            for pr in (game.get("launch_profiles") or []):
                if str(pr.get("id") or "") == str(profile_id):
                    active_profile = pr
                    break

        profile_name = str(active_profile.get("name") or "") if active_profile else ""
        exe_str = str((active_profile.get("exe_path") if active_profile else "") or game.get("exe_path") or "")
        exe = Path(exe_str)
        if not exe.is_file():
            return {"ok": False, "error": f"Executable not found:\n{exe}"}

        settings = self.storage.get_settings()
        work_dir = str((active_profile.get("working_dir") if active_profile else "") or game.get("working_dir") or exe.parent)
        if not Path(work_dir).is_dir():
            work_dir = str(exe.parent)

        # Pre-launch automatic backup
        pre_backup_name = ""
        if game.get("auto_backup", True) and settings.get("auto_backup_on_launch", True):
            bres = create_backup(
                game,
                trigger="pre_launch",
                retention=int(settings.get("backup_retention", 15)),
            )
            if bres.get("ok") and not bres.get("skipped"):
                pre_backup_name = bres.get("backup", {}).get("filename", "")
                self._emit({"type": "toast", "level": "success", "message": f"Auto-backed up saves for {game['title']}"})

        if active_profile is not None and active_profile.get("launch_args") is not None:
            raw_args = str(active_profile.get("launch_args") or "").strip()
        else:
            raw_args = (game.get("launch_args") or "").strip()
        args_list = shlex.split(raw_args, posix=False) if raw_args else []
        run_admin = bool(active_profile.get("run_as_admin")) if (active_profile is not None and "run_as_admin" in active_profile) else bool(game.get("run_as_admin"))

        started_at = time.time()
        pid = 0
        proc: subprocess.Popen[bytes] | None = None

        try:
            if run_admin and os.name == "nt":
                arg_str = " ".join(args_list)
                ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", str(exe), arg_str or None, work_dir, 1)
                if ret <= 32:
                    return {"ok": False, "error": f"Failed to launch as administrator (code {ret})."}
                # Find spawned process by exe name shortly after
                time.sleep(0.8)
                target_name = exe.name.lower()
                for p in psutil.process_iter(["pid", "name", "create_time"]):
                    try:
                        if (p.info["name"] or "").lower() == target_name and p.info["create_time"] >= started_at - 2:
                            pid = p.info["pid"]
                            break
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
            else:
                try:
                    proc = subprocess.Popen(
                        [str(exe), *args_list],
                        cwd=work_dir,
                        close_fds=True,
                    )
                    pid = proc.pid
                except OSError as ose:
                    if os.name == "nt" and getattr(ose, "winerror", None) == 740:
                        arg_str = " ".join(args_list)
                        ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", str(exe), arg_str or None, work_dir, 1)
                        if ret <= 32:
                            return {"ok": False, "error": f"Failed to launch as administrator (code {ret})."}
                        time.sleep(0.8)
                        target_name = exe.name.lower()
                        for p in psutil.process_iter(["pid", "name"]):
                            if (p.info.get("name") or "").lower() == target_name:
                                pid = p.info["pid"]
                                break
                    else:
                        raise
        except Exception as exc:
            return {"ok": False, "error": f"Could not launch game: {exc}"}

        with self._lock:
            self._active[game_id] = {
                "title": game["title"],
                "exe_name": exe.name.lower(),
                "install_dir": str(Path(game.get("install_dir", exe.parent))).lower(),
                "pid": pid,
                "started_at": started_at,
                "ram_mb": 0,
                "pre_backup": pre_backup_name,
                "profile_id": profile_id if active_profile else "",
                "profile_name": profile_name,
                "stopped_by_user": False,
            }

        self._emit({
            "type": "game_started",
            "game_id": game_id,
            "title": game["title"],
            "pid": pid,
            "profile_name": profile_name,
        })

        # Background monitor thread that follows child processes too (critical for UE bootstrappers!)
        t = threading.Thread(
            target=self._monitor_session,
            args=(game_id, proc, pid, started_at, pre_backup_name),
            daemon=True,
        )
        t.start()
        return {"ok": True, "pid": pid, "pre_backup": pre_backup_name, "profile_name": profile_name}

    def _find_game_pids(
        self,
        install_dir_low: str,
        exe_name_low: str,
        root_pid: int,
        allow_full_scan: bool = True,
    ) -> list[psutil.Process]:
        alive: list[psutil.Process] = []
        seen: set[int] = set()
        if root_pid:
            try:
                rp = psutil.Process(root_pid)
                if rp.is_running() and rp.status() != psutil.STATUS_ZOMBIE:
                    alive.append(rp)
                    seen.add(rp.pid)
                    for ch in rp.children(recursive=True):
                        if ch.pid not in seen and ch.is_running():
                            alive.append(ch)
                            seen.add(ch.pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        # Only run full system process_iter when root PID is gone OR periodically to catch detached launchers
        if install_dir_low and (not alive or allow_full_scan):
            for p in psutil.process_iter(["pid", "name", "exe"]):
                try:
                    if p.pid in seen:
                        continue
                    pe = (p.info.get("exe") or "").lower()
                    pn = (p.info.get("name") or "").lower()
                    if (pe and pe.startswith(install_dir_low)) or (pn == exe_name_low and not alive):
                        if "crash" in pn or "reporter" in pn or "unitycrashhandler" in pn:
                            continue
                        alive.append(p)
                        seen.add(p.pid)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        return alive

    def _monitor_session(
        self,
        game_id: str,
        proc: subprocess.Popen[bytes] | None,
        root_pid: int,
        started_at: float,
        pre_backup_name: str,
    ) -> None:
        settings = self.storage.get_settings()
        break_mins = int(settings.get("break_reminder_minutes", 0) or 0)
        reminded = False
        exit_code = None

        with self._lock:
            rt = self._active.get(game_id, {})
            install_low = rt.get("install_dir", "")
            exe_low = rt.get("exe_name", "")

        # Grace period for launchers/bootstrappers spawning the real *-Shipping.exe
        time.sleep(2.0)
        miss_count = 0
        last_full_scan = 0.0

        while True:
            if proc is not None and exit_code is None:
                rc = proc.poll()
                if rc is not None:
                    exit_code = rc

            now_loop = time.monotonic()
            do_full = (now_loop - last_full_scan) >= 15.0
            procs = self._find_game_pids(install_low, exe_low, root_pid, allow_full_scan=do_full)
            if do_full:
                last_full_scan = now_loop
            if procs:
                miss_count = 0
                ram_bytes = 0
                for p in procs:
                    try:
                        ram_bytes += p.memory_info().rss
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                with self._lock:
                    if game_id in self._active:
                        self._active[game_id]["ram_mb"] = round(ram_bytes / (1024 * 1024))
                        self._active[game_id]["pid"] = procs[0].pid
            else:
                miss_count += 1
                if miss_count >= 3:
                    break

            elapsed = time.time() - started_at
            if break_mins > 0 and not reminded and elapsed >= break_mins * 60:
                reminded = True
                self._emit({
                    "type": "toast",
                    "level": "info",
                    "message": f"You've been playing for {break_mins} min — stretch & hydrate!",
                })
            time.sleep(2.0)

        ended_at = time.time()
        duration = max(1, int(ended_at - started_at))

        game = self.storage.get_game(game_id)
        settings = self.storage.get_settings()
        post_backup_name = ""
        if game and game.get("auto_backup", True) and settings.get("auto_backup_on_exit", True):
            bres = create_backup(
                game,
                trigger="post_exit",
                retention=int(settings.get("backup_retention", 15)),
            )
            if bres.get("ok") and not bres.get("skipped"):
                post_backup_name = bres.get("backup", {}).get("filename", "")

        with self._lock:
            rt_end = self._active.get(game_id, {})
            stopped_by_user = bool(rt_end.get("stopped_by_user", False))
            profile_name = str(rt_end.get("profile_name") or "")

        final_rc = exit_code if exit_code is not None else 0
        # Crash Watchdog: short session (<30s) ending with non-zero exit code without user Stop
        crashed = bool((not stopped_by_user) and final_rc != 0 and duration < 30)

        session = {
            "id": uuid.uuid4().hex[:10],
            "game_id": game_id,
            "game_title": game["title"] if game else "Unknown",
            "started_at": started_at,
            "ended_at": ended_at,
            "duration_sec": duration,
            "exit_code": final_rc,
            "crashed": crashed,
            "profile_name": profile_name,
            "backup_pre": pre_backup_name,
            "backup_post": post_backup_name,
            "note": "Possible early crash" if crashed else "",
        }
        self.storage.add_session(session)

        with self._lock:
            self._active.pop(game_id, None)

        self._emit({
            "type": "game_exited",
            "game_id": game_id,
            "title": game["title"] if game else "Unknown",
            "duration_sec": duration,
            "exit_code": final_rc,
            "crashed": crashed,
            "profile_name": profile_name,
            "pre_backup": pre_backup_name,
            "post_backup": post_backup_name,
            "session": session,
        })

    def stop_game(self, game_id: str) -> dict[str, Any]:
        with self._lock:
            rt = self._active.get(game_id)
            if rt:
                rt["stopped_by_user"] = True
        if not rt:
            return {"ok": False, "error": "Game is not running."}
        procs = self._find_game_pids(rt.get("install_dir", ""), rt.get("exe_name", ""), rt.get("pid", 0))
        killed = 0
        for p in procs:
            try:
                p.terminate()
                killed += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return {"ok": killed > 0, "terminated": killed}
