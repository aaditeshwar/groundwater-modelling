"""Run one model variant (joint fit 53 with its validation) in its own folder; Python twin of run_variant.sh, so that
the NFS agent can start it through scripts/run_bg.sh.

    python3 scripts/94_run_variant.py <NAME> [VAR=value ...]
    e.g. sh scripts/run_bg.sh KRU_E2 '.venv/bin/python scripts/94_run_variant.py E2 STREAMFLOW=1'

The folder $VARIANTS_DIR/<NAME> links config/, scripts/, data/raw and data/interim back to this repo and gets its own
copy of data/processed, so variants run side by side. The defaults are the current model (CLOSED5, methodology §10);
VAR=value pairs go on top. The run's output goes to <folder>/run.log and to this process's output. A value may name a
file in another variant's folder as var:<NAME>/<path>, resolved against $VARIANTS_DIR, or in the main repo's gw-var
as main:<NAME>/<path> (e.g. TRANSFER_FROM=main:B4/data/processed).

    python3 scripts/94_run_variant.py <NAME> REDRAW=1 DRAW_CHECK=0.95
remakes the parameter draws and intervals of the finished run <NAME> from its saved fit (no fitting, nothing copied;
its switches are read from switches.json; output to <folder>/redraw.log).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import settings

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = dict(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", CLOSED="1", ROOT_SCALE="2.5", HOMES="1", PUMP_YEAR="1",
                DEEP_TREND="1", SY_NORMS="1", SEEP_MAX="10", RECESSION="1", SEMI="1", DEEP_RULE="thick",
                WEIGHTS="cgwb", DUAL_S2="1", T_PRIORS="pdf", CANAL_RO="3")


def resolve(v, vd):
    if v.startswith("main:"):
        main = Path(os.environ.get("MAIN_REPO", ROOT.parent))  # a basin clone sits inside the main repo
        return str(main / "gw-var" / v[5:])
    if v.startswith("var:"):
        return str(vd / v[4:])
    return v


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    name = sys.argv[1]
    vd = Path(os.environ.get("VARIANTS_DIR") or ROOT.parent / "gw-var")
    d = vd / name
    import json
    extra = dict(kv.split("=", 1) for kv in sys.argv[2:] if "=" in kv)
    if extra.get("REDRAW"):
        # REDRAW=1 (2027-01-02): an existing run's parameter draws and intervals are remade from its saved fit (53).
        # Nothing is copied or linked, switches.json is read and not rewritten, and the output goes to redraw.log.
        # The run's own switches come first, then the ones given here (REDRAW, DRAW_CHECK). The defaults are today's:
        # for a run made before a default changed, give the old value here.
        if not (d / "switches.json").exists():
            sys.exit(f"{d}/switches.json not found: REDRAW needs a finished run")
        own = json.loads((d / "switches.json").read_text())
        env = dict(os.environ, **DEFAULTS)
        for k, v in {**own, **extra}.items():
            env[k] = resolve(v, vd)
        print(f"redraw of {name} in {d}; the run's switches {own}; on top {extra}", flush=True)
        with open(d / "redraw.log", "w") as log:
            p = subprocess.Popen([sys.executable, "scripts/53_joint_wells.py", "."], cwd=d, env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in p.stdout:
                log.write(line)
                log.flush()
                sys.stdout.write(line)
                sys.stdout.flush()
            rc = p.wait()
        print(f"redraw of {name} finished, exit {rc}", flush=True)
        sys.exit(rc)
    if d.exists():
        sys.exit(f"{d} exists already: pick another name")
    (d / "data" / "processed").mkdir(parents=True)
    for sub in ["config", "scripts"]:
        (d / sub).symlink_to(ROOT / sub)
    for sub in ["raw", "interim"]:
        (d / "data" / sub).symlink_to(ROOT / "data" / sub)
    shutil.copytree(ROOT / "data" / "processed", d / "data" / "processed", dirs_exist_ok=True)
    env = dict(os.environ, **DEFAULTS)
    for kv in sys.argv[2:]:
        k, v = kv.split("=", 1)
        env[k] = resolve(v, vd)
    print(f"variant {name} in {d}; switches on top of CLOSED5: {sys.argv[2:]}", flush=True)
    (d / "switches.json").write_text(json.dumps(extra, indent=1))
    with open(d / "run.log", "w") as log:
        p = subprocess.Popen([sys.executable, "scripts/53_joint_wells.py", "."], cwd=d, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in p.stdout:
            log.write(line)
            log.flush()
            sys.stdout.write(line)
            sys.stdout.flush()
        rc = p.wait()
    print(f"variant {name} finished, exit {rc}", flush=True)
    sys.exit(rc)


if __name__ == "__main__":
    main()
