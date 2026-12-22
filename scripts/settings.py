"""Machine-specific settings, read from a .env file at the repository root (see .env.example).

Relative paths in .env are taken from the repository folder. Every value has a default that reproduces the original single-machine setup, and every script's own command-line
flag still overrides it. Keys are never stored here: only the paths of the files that hold them. Scripts read a key
file at the moment of each request and send it only to that service's host.
"""
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _load_env(path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        os.environ.setdefault(k, v)  # a variable already set in the shell wins


_load_env(REPO / ".env")


def _path(name, default):
    v = os.environ.get(name)
    if not v:
        return default
    p = Path(os.path.expanduser(v))
    return str(p if p.is_absolute() else REPO / p)


# NFS mount of the CoRE Stack base layers (used by 09c, 09d, 09e, 09h, 09k)
ACT4D_ROOT = _path("ACT4D_ROOT", "/mnt/act4d/core_stack_data")
# key files (paths, not keys)
CORE_API_KEY_FILE = _path("CORE_API_KEY_FILE", str(REPO / "core-stack-key.txt"))
DATA_GOV_KEY_FILE = _path("DATA_GOV_KEY_FILE", str(REPO / "data.gov.in.txt"))
# SEFT v2-reconciled folder (only a fallback in 45)
SEFT_DIR = _path("SEFT_DIR", str(REPO.parents[1] / "social-ecological-functional-types" / "v2-reconciled"))
# folder holding one sub-folder per model variant (scripts/run_variant.sh, 59, 66, 69)
VARIANTS_DIR = _path("VARIANTS_DIR", str(REPO.parent / "gw-var"))
