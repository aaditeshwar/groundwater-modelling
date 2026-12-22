# Running on a new machine

## 1. Code and settings

```bash
git clone https://github.com/aaditeshwar/groundwater-modelling && cd groundwater-modelling
python3 -m venv ~/venv-gw && . ~/venv-gw/bin/activate && pip install -r requirements.txt
cp .env.example .env    # then edit the paths
```

`.env` holds only paths: the NFS mount (`ACT4D_ROOT`), the files that hold the API keys (`CORE_API_KEY_FILE`,
`DATA_GOV_KEY_FILE`), SEFT (`SEFT_DIR`) and the folder for model variants (`VARIANTS_DIR`). Put each key in its own
one-line file outside git (`*key*.txt` and `.env` are ignored). Scripts read the key file at each request and send the
key only to that service's host; they never print it. Command-line flags (`--key-file`, `--src`, `--root`) override
`.env`.

## 2. Data

`data/` is not in git. Copy what the steps you run need:

| Steps | Needs | Size |
|---|---|---|
| NFS steps: `run_batch4.sh` (07, 08, 08b, 08c, 71 by API; 09c, 09d, 09e, 09h, 09k, 09l on the mount) | `config/`, `data/interim/`, `data/raw/core_stack/`, `data/raw/external/dem/` (09l downloads missing tiles itself) | about 0.2 GB + DEM |
| Model and evaluation (49, 53, 66, 69, run_variant.sh) | `data/interim/`, `data/processed/` | about 0.6 GB |
| Full rebuild from raw (10-12, 20, 40-48, 51, 61-68) | all of `data/raw/` (MI Census 8.2 GB, wells 3.1 GB, external rasters 1.1 GB, CGWB PDFs 1 GB) | about 14.5 GB |

After the NFS steps, copy back what they wrote: `config/pilot_tehsils.csv`, `config/batch4_only.txt`,
`data/interim/` and `data/raw/core_stack/`.

## 3. NFS steps (batch 4: more tehsils, new adjacency)

```bash
. ~/venv-gw/bin/activate
bash scripts/run_batch4.sh 2>&1 | tee data/interim/_batch4.log
```
Each step leaves `data/interim/_batch4_step_<n>.done` and is skipped on a re-run.

## 4. Model variants

```bash
bash scripts/run_variant.sh ALL3 DUAL_S2=1 T_PRIORS=pdf CANAL_RO=3     # about 45 minutes on one core
python scripts/66_usecase_eval.py "$VARIANTS_DIR" BASE ALL3
```
The switches are listed in `docs/BALANCE_PROCESS_FLOW.md` and in the header of `scripts/49_balance_pilots.py`.
