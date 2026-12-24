"""Run one model variant (joint fit 53 with its validation) in its own folder; Python twin of run_variant.sh, so that
the NFS agent can start it through scripts/run_bg.sh.

    python3 scripts/94_run_variant.py <NAME> [VAR=value ...]
    e.g. sh scripts/run_bg.sh KRU_E2 '.venv/bin/python scripts/94_run_variant.py E2 STREAMFLOW=1'

The folder $VARIANTS_DIR/<NAME> links config/, scripts/, data/raw and data/interim back to this repo and gets its own
copy of data/processed, so variants run side by side. The defaults are the current model (CLOSED5, methodology §10);
VAR=value pairs go on top. The run's output goes to <folder>/run.log and to this process's output. A value may name a
file in another variant's folder as var:<NAME>/<path>, resolved against $VARIANTS_DIR, or in the main repo's gw-var
as main:<NAME>/<path> (e.g. TRANSFER_FROM=main:B4/data/processed).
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
    import json
    (d / "switches.json").write_text(json.dumps(dict(kv.split("=", 1) for kv in sys.argv[2:] if "=" in kv), indent=1))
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
