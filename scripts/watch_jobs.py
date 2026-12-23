#!/usr/bin/env python3
"""A live view of the background jobs and basin builds, like top. Read only; standard library only.

    python3 scripts/watch_jobs.py            # refresh every 10 s; Ctrl-C to quit
    python3 scripts/watch_jobs.py -n 30      # every 30 s
    python3 scripts/watch_jobs.py --once     # print once and exit

Run from the main repo or a basin clone. Shows:
  * every job in handoff/jobs.txt: alive or not (ps), elapsed time, exit status, the log's last line;
  * each basin clone (gw-*/ with config/local): pipeline steps done / total, the step running, MWS fetched / target,
    failed API calls;
  * each model variant (gw-var/*/run.log, in the main repo and in clones): rounds, folds left out, last line, total time.
"""
import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
MAIN = HERE.parent if (HERE.parent / "scripts" / "watch_jobs.py").exists() and HERE.name.startswith("gw-") else HERE
BOLD, DIM, RED, GREEN, YEL, RST = "\033[1m", "\033[2m", "\033[31m", "\033[32m", "\033[33m", "\033[0m"


def tail(p, n=1):
    try:
        with open(p, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(size - 8192, 0))
            lines = f.read().decode("utf-8", "replace").splitlines()
        return [l for l in lines if l.strip() and "eprecat" not in l][-n:]
    except OSError:
        return []


def ps(pid):
    try:
        out = subprocess.run(["ps", "-p", str(pid), "-o", "etime=,pcpu=,rss="], capture_output=True, text=True).stdout
        return out.split() if out.strip() else None
    except Exception:
        return None


def cut(s, w):
    s = s.replace("\t", " ")
    return s if len(s) <= w else s[:w - 1] + "…"


def jobs(W):
    out = [f"{BOLD}Jobs (handoff/jobs.txt){RST}"]
    f = MAIN / "handoff" / "jobs.txt"
    if not f.exists():
        return out + [f"{DIM}  none{RST}"]
    rows = [l.split("|") for l in f.read_text().splitlines() if l.count("|") >= 3]
    for r in rows[-12:]:
        name, pid, log, start = (x.strip() for x in r[:4])
        logp = Path(log) if Path(log).is_absolute() else None
        if logp is None:  # relative to the folder the job ran in: main repo or a clone
            cands = [MAIN / log] + [c / log for c in MAIN.glob("gw-*") if c.is_dir()]
            logp = next((c for c in cands if c.exists()), MAIN / log)
        last = tail(logp, 1)
        ex = next((l for l in reversed(tail(logp, 5)) if l.startswith("EXIT")), None)
        st = ps(pid) if pid.isdigit() else None
        if st:
            state = f"{GREEN}running{RST} {st[0]:>11} cpu {st[1]:>5}% mem {int(st[2]) // 1024:>5} MB"
        elif ex:
            ok = ex.split()[-1] == "0"
            state = f"{GREEN if ok else RED}{ex:<8}{RST}{'':34}"
        else:
            state = f"{DIM}ended{RST}{'':37}"
        out.append(f"  {name:<14} {pid:>8}  {state}")
        if last:
            out.append(f"    {DIM}{cut(last[0], W - 4)}{RST}")
    return out


def n_steps(c):
    """number of steps the clone's pipeline runner defines (imports it; it only defines functions)"""
    try:
        import importlib.util
        import types
        sys.path.insert(0, str(c / "scripts"))
        spec = importlib.util.spec_from_file_location("p92", c / "scripts" / "92_run_subbasin_pipeline.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return len(m.steps(types.SimpleNamespace(basin="04", sub="X")))
    except Exception:
        return 0
    finally:
        if sys.path and sys.path[0] == str(c / "scripts"):
            sys.path.pop(0)


def builds(W):
    out = []
    for c in sorted(MAIN.glob("gw-*")):
        loc = c / "config" / "local"
        if not loc.is_dir():
            continue
        out.append(f"{BOLD}Basin build {c.name}{RST}")
        I = c / "data" / "interim"
        done = sorted(p.name[5:-5] for p in I.glob("_sub_*.done"))
        total = n_steps(c)
        logs = sorted(I.glob("_*.log"), key=lambda p: p.stat().st_mtime)
        steps = [l for lg in logs[-1:] for l in tail(lg, 200) if l.startswith("== ")]
        cur = steps[-1] if steps else ""
        out.append(f"  steps done {len(done)}/{total or '?'}   now: {cut(cur, W - 30)}")
        uids = next(loc.glob("*_uids.txt"), None)
        target = len(uids.read_text().split()) if uids else 0
        fd = c / "data" / "raw" / "core_stack" / "mws_fortnight"
        if fd.exists():
            n = sum(1 for p in fd.rglob("*.json") if p.name != "_mws.json")
            fail = max(sum(1 for _ in open(fd / "_log.csv")) if (fd / "_log.csv").exists() else 0, 0)
            pct = 100 * n / target if target else 0
            bar = "#" * int(pct / 4) + "." * (25 - int(pct / 4))
            out.append(f"  MWS fetched {n:>5}/{target}  [{bar}] {pct:5.1f}%   failed calls {fail}")
        fl = [l for lg in logs[-1:] for l in tail(lg, 200) if "FAILED" in l or "Traceback" in l]
        if fl:
            out.append(f"  {RED}{cut(fl[-1], W - 2)}{RST}")
    return out


def variants(W):
    out = []
    for vd in [MAIN / "gw-var"] + sorted(c / "gw-var" for c in MAIN.glob("gw-*") if (c / "gw-var").is_dir()):
        logs = sorted(vd.glob("*/run.log"), key=lambda p: p.stat().st_mtime) if vd.is_dir() else []
        if not logs:
            continue
        out.append(f"{BOLD}Variants in {vd.relative_to(MAIN.parent)}{RST}")
        for lg in logs[-8:]:
            lines = tail(lg, 400)
            rounds = sum(1 for l in lines if l.strip().startswith("round"))
            folds = sum(1 for l in lines if l.strip().startswith("left out"))
            tot = next((l for l in reversed(lines) if l.startswith("total ")), None)
            err = next((l for l in reversed(lines) if "Error" in l or "Traceback" in l), None)
            age = time.time() - lg.stat().st_mtime
            state = (f"{GREEN}{tot}{RST}" if tot else f"{RED}error{RST}" if err else
                     f"{YEL}running{RST}" if age < 900 else f"{DIM}quiet {age / 60:.0f} min{RST}")
            out.append(f"  {lg.parent.name:<10} {state:<22} rounds {rounds:>2}  folds left out {folds:>3}")
            if lines:
                out.append(f"    {DIM}{cut(err or lines[-1], W - 4)}{RST}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=float, default=10)
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    try:
        while True:
            W = os.get_terminal_size().columns if sys.stdout.isatty() else 120
            lines = [f"{BOLD}{time.strftime('%Y-%m-%d %H:%M:%S')}  {MAIN}{RST}", ""] + jobs(W) + [""] + builds(W) + \
                [""] + variants(W)
            if not a.once:
                sys.stdout.write("\033[2J\033[H")
            sys.stdout.write("\n".join(lines) + "\n")
            sys.stdout.flush()
            if a.once:
                break
            time.sleep(a.n)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
