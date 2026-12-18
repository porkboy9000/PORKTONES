"""Time-boxed, review-only PORKTONES training. Standard library only."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import time
import uuid
import xml.etree.ElementTree as ET

APP = Path(__file__).resolve().parent
PYTHON = Path(sys.executable).resolve()
ENGINE = APP / "engine.py"
FLAGS = getattr(sp, "CREATE_NO_WINDOW", 0)
NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"

def scan(project):
    proc = sp.run([str(PYTHON), "-B", "-u", str(ENGINE), "scan", str(project)],
                  cwd=APP, encoding="utf-8", capture_output=True,
                  timeout=15, creationflags=FLAGS)
    if proc.returncode:
        raise ValueError(proc.stderr.strip() or "Preset scan failed")
    return [s.split("\t") for s in proc.stdout.splitlines() if s.strip()]

def pick(rows, names):
    chosen = []
    for name in names:
        hits = [r for r in rows if r[0] == name or r[3].casefold() == name.casefold()]
        if len(hits) != 1:
            raise ValueError(f"Select a unique preset name or exact scan key: {name}")
        if hits[0] not in chosen:
            chosen.append(hits[0])
    return chosen

def make_xml(args, rows, at):
    ET.register_namespace("", NS)
    def sub(node, tag, value=None):
        el = ET.SubElement(node, f"{{{NS}}}{tag}")
        el.text = value
        return el
    root = ET.Element(f"{{{NS}}}Task", version="1.2")
    trig = sub(sub(root, "Triggers"), "TimeTrigger")
    sub(trig, "StartBoundary", at.isoformat(timespec="seconds"))
    sub(trig, "EndBoundary", (at + dt.timedelta(seconds=59)).isoformat(timespec="seconds"))
    acct = sp.check_output(["whoami.exe"], text=True, creationflags=FLAGS).strip()
    principal = sub(sub(root, "Principals"), "Principal")
    principal.set("id", "Player")
    sub(principal, "UserId", acct)
    sub(principal, "LogonType", "InteractiveToken")
    sub(principal, "RunLevel", "LeastPrivilege")
    settings = sub(root, "Settings")
    sub(settings, "MultipleInstancesPolicy", "IgnoreNew")
    sub(settings, "DisallowStartIfOnBatteries", "true")
    sub(settings, "StopIfGoingOnBatteries", "true")
    sub(settings, "StartWhenAvailable", "false")
    sub(settings, "WakeToRun", "false")
    sub(settings, "ExecutionTimeLimit", f"PT{args.minutes + 1}M")
    actions = sub(root, "Actions")
    actions.set("Context", "Player")
    execute = sub(actions, "Exec")
    sub(execute, "Command", str(PYTHON))
    cmd = ["-B", "-u", str(Path(__file__).resolve()), "run",
           "--project", str(args.project), "--minutes", str(args.minutes),
           "--steps", str(args.steps), "--seed", str(args.seed),
           "--output", str(args.output), "--not-after",
           (at + dt.timedelta(minutes=args.minutes)).isoformat(timespec="seconds")]
    for row in rows:
        cmd += ["--preset", row[0]]
    sub(execute, "Arguments", sp.list2cmdline(cmd))
    sub(execute, "WorkingDirectory", str(APP))
    with args.xml.open("xb") as f:
        ET.ElementTree(root).write(f, encoding="utf-16", xml_declaration=True)
    print(f"Import in Windows Task Scheduler when ready: {args.xml}")
    print("XML created only. No task was registered.")

def run_job(project, row, group, steps, seed, deadline):
    group.mkdir()
    started = time.monotonic()
    cmd = [str(PYTHON), "-B", "-u", str(ENGINE), "test", str(project),
           str(steps), str(seed), str(group), "-", row[0]]
    status, code = "complete", None
    with (group / "worker.log").open("xb") as log:
        with sp.Popen(cmd, cwd=APP, stdout=log, stderr=sp.STDOUT,
                      creationflags=FLAGS) as p:
            try:
                code = p.wait(timeout=max(0, deadline - time.monotonic() - 5))
            except (sp.TimeoutExpired, KeyboardInterrupt):
                status = "stopped"
                (group / "stop").touch()
                try:
                    code = p.wait(timeout=max(0, min(4, deadline - time.monotonic())))
                except sp.TimeoutExpired:
                    sp.run(["taskkill.exe", "/PID", str(p.pid), "/T", "/F"],
                           stdout=sp.DEVNULL, stderr=sp.DEVNULL,
                           creationflags=FLAGS, timeout=5, check=False)
                    if p.poll() is None:
                        p.kill()
                    code = p.wait(timeout=5)
    if status == "complete" and code:
        status = "failed"
    metrics = None
    report = group / row[0][:12] / "run.json"
    if report.is_file():
        m = json.loads(report.read_text(encoding="utf-8"))
        metrics = {k: m[k] for k in ("esr", "level_db", "silence_peak",
                                     "correlation", "stimulus", "status") if k in m}
    elif status == "complete":
        status = "failed"
    return {"preset": row[3], "key": row[0], "status": status, "exit": code,
            "seconds": round(time.monotonic() - started, 1), "metrics": metrics,
            "log": str(group / "worker.log")}

def run(args, rows, deadline):
    import msvcrt
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "training.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as err:
            raise ValueError("Another training block is running in this output folder") from err
        tag = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        folder = args.output / tag
        folder.mkdir()
        report = folder / "summary.json"
        summary = {"minutes": args.minutes, "steps": args.steps, "seed": args.seed,
                   "mode": "review only", "results": []}
        def save():
            temp = report.with_suffix(".tmp")
            temp.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
            temp.replace(report)
        save()
        stopped = False
        for i, row in enumerate(rows, 1):
            if stopped or time.monotonic() + 10 >= deadline:
                result = {"preset": row[3], "status": "not started"}
            else:
                result = run_job(args.project, row, folder / f"preset-{i:02d}",
                                 args.steps, args.seed, deadline)
            stopped = stopped or result["status"] == "stopped"
            summary["results"].append(result)
            save()
        print(report)
        return 0 if all(r["status"] == "complete" for r in summary["results"]) else 1

def main():
    start = time.monotonic()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("plan", "run", "schedule"))
    p.add_argument("--project", type=Path, required=True)
    p.add_argument("--minutes", type=int, default=30)
    p.add_argument("--steps", type=int, default=5000)
    p.add_argument("--seed", type=int, default=19)
    p.add_argument("--preset", action="append", required=True, help="Exact preset name/key; repeat to queue")
    p.add_argument("--output", type=Path, default=APP / "TrainingBlocks")
    p.add_argument("--at", help="Future local Windows time, e.g. YYYY-MM-DDTHH:MM")
    p.add_argument("--xml", type=Path, help="New task XML file (not registered)")
    p.add_argument("--not-after", help=argparse.SUPPRESS)
    args = p.parse_args()
    if not 1 <= args.minutes <= 480 or not 1000 <= args.steps <= 100000:
        p.error("Expected 1-480 minutes and 1,000-100,000 steps")
    args.project = args.project.resolve(strict=True)
    args.output = args.output.resolve()
    deadline = start + 60 * args.minutes
    if args.not_after:
        until = dt.datetime.fromisoformat(args.not_after)
        remain = until.timestamp() - time.time()
        if remain <= 10:
            raise ValueError("Training window has already ended")
        deadline = min(deadline, time.monotonic() + remain)
    rows = pick(scan(args.project), args.preset)
    if args.mode == "schedule":
        if not args.at or not args.xml:
            p.error("schedule needs --at and --xml")
        at = dt.datetime.fromisoformat(args.at)
        if at.tzinfo or at <= dt.datetime.now():
            p.error("--at must be a future local Windows time without a UTC offset")
        make_xml(args, rows, at)
    elif args.mode == "plan":
        print(json.dumps({"project": str(args.project), "minutes": args.minutes,
                          "steps": args.steps, "presets": [r[1:4] for r in rows],
                          "output": str(args.output), "mode": "review only"}, indent=2))
    else:
        return run(args, rows, deadline)
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, sp.SubprocessError) as err:
        sys.exit(f"PORKTONES training block: {err}")
