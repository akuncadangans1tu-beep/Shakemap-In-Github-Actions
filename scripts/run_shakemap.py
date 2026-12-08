#!/usr/bin/env python3
"""Runner ShakeMap v4 untuk GitHub Actions: mode preset & custom."""
from __future__ import annotations

import argparse
import json
import os
import signal
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import yaml

WS = Path(os.environ.get("GITHUB_WORKSPACE") or Path.cwd()).resolve()
OUT = Path(os.environ.get("SM_OUT") or WS / "out").resolve()
DATA = Path(os.environ.get("SHAKE_DATA_DIR") or WS / ".sm_data").resolve()
SHOME = Path(os.environ.get("SHAKE_HOME_DIR") or WS / ".shake").resolve()
PRUNE = {".git", "out", ".sm_data", "__pycache__", "node_modules"}


def log(msg: str) -> None:
    print(f"[runner] {msg}", flush=True)


def load_yaml(p: Path) -> dict:
    with p.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


class Ctx(dict):
    def __missing__(self, key):
        raise KeyError(f"Placeholder {{{key}}} di commands.yml tidak dikenal")


def tail(p: Path, n: int = 40) -> None:
    try:
        lines = p.read_text(errors="replace").splitlines()
    except OSError:
        return
    print(f"----- tail {p.name} -----", flush=True)
    for ln in lines[-n:]:
        print(ln, flush=True)
    print("--------------------------", flush=True)


def run_cmd(template: str, ctx: Ctx, logfile: Path, timeout: int) -> int:
    cmd = template.format_map(ctx)
    cwd = Path(str(ctx.get("cwd") or WS))
    cwd.mkdir(parents=True, exist_ok=True)
    logfile.parent.mkdir(parents=True, exist_ok=True)
    log(f"$ {cmd}    (cwd={cwd})")
    t0 = time.time()
    with logfile.open("w", encoding="utf-8") as lf:
        lf.write(f"$ {cmd}\n\n")
        lf.flush()
        proc = subprocess.Popen(
            cmd, shell=True, cwd=str(cwd), env=os.environ.copy(),
            stdout=lf, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, start_new_session=True,
        )
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            log(f"TIMEOUT {timeout}s -> kill process group")
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            rc = 124
    log(f"exit={rc} dalam {time.time() - t0:.1f}s")
    tail(logfile)
    return rc


def run_stage(name: str, spec: dict, ctx: Ctx, logdir: Path, defaults: dict) -> bool:
    candidates = spec.get("candidates") or []
    if not candidates:
        log(f"stage '{name}': tidak ada perintah -> skip")
        return True

    timeout = int(spec.get("timeout", defaults.get("timeout", 2400)))
    retries = int(spec.get("retries", defaults.get("retries", 0)))
    optional = bool(spec.get("optional", False))

    stage_ctx = Ctx(ctx)
    tmpl_cwd = spec.get("cwd") or defaults.get("cwd") or "{shake_home}"
    stage_ctx["cwd"] = str(tmpl_cwd).format_map(ctx)

    for i, cand in enumerate(candidates, 1):
        for attempt in range(retries + 1):
            lf = logdir / f"{name}__c{i}__try{attempt + 1}.log"
            if run_cmd(cand, stage_ctx, lf, timeout) == 0:
                log(f"stage '{name}' OK (kandidat #{i})")
                return True
            log(f"stage '{name}' kandidat #{i} gagal (percobaan {attempt + 1})")
            if attempt < retries:
                time.sleep(15)

    if optional:
        log(f"stage '{name}' GAGAL tapi optional -> lanjut")
        return True
    log(f"stage '{name}' GAGAL (fatal)")
    return False


def find_event_dir(event_id: str) -> Path | None:
    for root in (SHOME, WS):
        if not root.is_dir():
            continue
        for dirpath, dirnames, _ in os.walk(root):
            here = Path(dirpath)
            if here.name == event_id:
                return here
            depth = len(here.relative_to(root).parts)
            dirnames[:] = [] if depth >= 4 else [d for d in dirnames if d not in PRUNE]
    return None


def package_dir() -> Path | None:
    import importlib.util
    spec = importlib.util.find_spec("shakemap")
    return Path(spec.origin).parent if spec and spec.origin else None


def copy_default_configs(dest: Path) -> None:
    """Best-effort: salin config bawaan paket kalau event dir belum punya config."""
    pkg = package_dir()
    if not pkg:
        log("WARNING: paket shakemap tidak ditemukan untuk copy config")
        return
    n = 0
    for src in sorted(pkg.rglob("*.conf")):
        target = dest / src.name
        if not target.exists():
            shutil.copy2(src, target)
            n += 1
    log(f"copy {n} config bawaan -> {dest}")


def write_event_xml(ev: dict, path: Path) -> None:
    raw = str(ev.get("origin_time") or "2026-01-01T00:00:00Z").replace("Z", "+00:00")
    t = datetime.fromisoformat(raw).astimezone(timezone.utc)
    attrs = {
        "id": str(ev["id"]),
        "lat": f"{float(ev['lat']):.4f}",
        "lon": f"{float(ev['lon']):.4f}",
        "mag": f"{float(ev['mag']):.2f}",
        "depth": f"{float(ev['depth']):.2f}",
        "year": str(t.year), "month": str(t.month), "day": str(t.day),
        "hour": str(t.hour), "minute": str(t.minute), "second": str(t.second),
        "timezone": "GMT",
        "locstring": str(ev.get("locstring") or "Custom scenario"),
        "created": str(int(datetime.now(timezone.utc).timestamp())),
        "netid": str(ev.get("netid") or "sc"),
        "network": str(ev.get("network") or "Scenario"),
        "source": str(ev.get("source") or "custom"),
        "agency": str(ev.get("agency") or "CI-custom"),
        "version": "1",
        "mech": str(ev.get("mech") or "ALL"),
        "rake": f"{float(ev.get('rake') or 0.0):.1f}",
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(ET.Element("earthquake", attrs)).write(
        path, encoding="UTF-8", xml_declaration=True
    )
    log(f"tulis {path}")


def ensure_custom_inputs(ev: dict, ed: Path) -> Path:
    (ed / "current").mkdir(parents=True, exist_ok=True)
    (ed / "config").mkdir(parents=True, exist_ok=True)
    write_event_xml(ev, ed / "current" / "event.xml")
    copy_default_configs(ed / "config")

    sl = ev.get("stationlist")
    if sl:
        src = WS / sl
        if src.is_file():
            shutil.copy2(src, ed / "current" / "stationlist.xml")
            log(f"stationlist: {src.name}")
        else:
            log(f"WARNING: stationlist tidak ada: {src}")

    for ov in ev.get("overrides") or []:
        src = WS / ov
        if src.is_file():
            shutil.copy2(src, ed / "config" / src.name)
            log(f"override: {src.name}")
        else:
            log(f"WARNING: override tidak ada: {src}")

    for xf in ev.get("extra_files") or []:
        src = WS / xf
        if src.is_file():
            shutil.copy2(src, ed / "current" / src.name)
            log(f"extra: {src.name}")
    return ed


def env_str(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def select_events(mode: str, cfg: dict) -> tuple[list[dict], str]:
    section = cfg.get(mode) or {}
    events = list(section.get("events") or [])
    modules = env_str("SM_MODULES") or section.get("modules") or "model mapping output"

    wanted = env_str("SM_EVENT_ID")
    if mode == "preset":
        if wanted:
            events = [{"id": wanted, "label": wanted}]
    else:
        if wanted:
            events = [e for e in events if e["id"] == wanted]
        overrides = {"mag": "SM_MAG", "lat": "SM_LAT", "lon": "SM_LON", "depth": "SM_DEPTH"}
        if events:
            for key, var in overrides.items():
                val = env_str(var)
                if val:
                    events[0][key] = float(val)
                    log(f"override custom.{key} = {val}")
    if not events:
        raise SystemExit(f"Tidak ada event untuk mode '{mode}' (cek config/events.yml / input).")
    return events, modules


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["preset", "custom"])
    ap.add_argument("--events", default="config/events.yml")
    ap.add_argument("--commands", default="config/commands.yml")
    args = ap.parse_args()

    cfg = load_yaml(WS / args.events)
    cmds = load_yaml(WS / args.commands)
    defaults = cmds.get("defaults") or {}
    stages = cmds.get("stages") or {}

    SHOME.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    base = Ctx(
        workspace=str(WS), shake_home=str(SHOME), data_dir=str(DATA), out=str(OUT),
        python=sys.executable, event_id="", event_dir="", label="", modules="",
        cwd=str(SHOME),
    )
    for k, v in (cmds.get("env") or {}).items():
        os.environ[k] = str(v).format_map(base)
        log(f"export {k}={os.environ[k]}")

    events, modules = select_events(args.mode, cfg)
    run_log = OUT / "logs" / args.mode
    run_stage("setup", stages.get("setup") or {}, base, run_log / "setup", defaults)

    results = []
    for ev in events:
        label = ev.get("label") or ev["id"]
        logdir = run_log / label
        ctx = Ctx(base)
        ctx.update(event_id=ev["id"], label=label, modules=modules,
                   event_dir=str(SHOME / ev["id"]))
        log(f"=== mode={args.mode} event={ev['id']} label={label} ===")

        status: dict[str, str] = {}
        if args.mode == "preset":
            ok = run_stage("create_preset", stages.get("create_preset") or {}, ctx, logdir, defaults)
            status["create_preset"] = "ok" if ok else "fail"
        else:
            ok = run_stage("create_custom", stages.get("create_custom") or {}, ctx, logdir, defaults)
            status["create_custom"] = "ok" if ok else "skipped/failed (optional)"

        ed = find_event_dir(ev["id"]) or (SHOME / ev["id"])
        if args.mode == "custom":
            ed = ensure_custom_inputs(ev, ed)
        ctx["event_dir"] = str(ed)
        log(f"event_dir = {ed}")

        if ok:
            ok = run_stage("run", stages.get("run") or {}, ctx, logdir, defaults)
            status["run"] = "ok" if ok else "fail"
        else:
            status["run"] = "skipped"

        results.append({"id": ev["id"], "label": label, "event_dir": str(ed),
                        "ok": bool(ok), "stages": status})

    payload = {"mode": args.mode, "generated_at": datetime.now(timezone.utc).isoformat(),
               "modules": modules, "events": results}
    (OUT / f"run-{args.mode}.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    failed = [r["id"] for r in results if not r["ok"]]
    log(f"selesai. gagal: {failed or 'tidak ada'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
