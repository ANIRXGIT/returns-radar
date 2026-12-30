# Returns Radar — Phase 01 Environment Report

**Generated:** 2026-12-30 (Local Time, UTC+05:30)  
**Phase:** 01 — Environment Inspection and Project Initialisation  
**Project Root:** `<PROJECT_ROOT>`

---

## SECTION A: Environment Information

| Property | Detected Value |
| --- | --- |
| Operating System | Microsoft Windows 11 Home (64-bit) *(Note: Registry `ProductName` reports legacy string `Windows 10 Home`, while WMI `Caption` confirms `Microsoft Windows 11 Home`)* |
| OS Version / Build | `10.0.26300` (Build `26300`, UBR `10253`, DisplayVersion `26H2`) |
| Shell | PowerShell (`pwsh`) `7.6.11` |
| Active Workspace Directory | `<WORKSPACE_ROOT>` |
| Project Directory | `<PROJECT_ROOT>` |
| Disk Space — Drive `D:` (Workspace) | `183.11 GB` free / `400.00 GB` total (`216.89 GB` used) |
| Disk Space — Drive `C:` (System/Temp) | `72.75 GB` free / `551.65 GB` total (`478.89 GB` used) |

---

## SECTION B: Installed Tools and Versions

| Tool | Status | Version / Details | Path / Notes |
| --- | --- | --- | --- |
| Python | Installed | `Python 3.13.0` (64-bit) | `C:\Users\<local-user>\AppData\Local\Programs\Python\Python313\python.exe` (`py -V:3.13 *` also available). Note: `python3` resolves to the Microsoft Store alias stub (`WindowsApps\python3.exe`) and is not linked to Python 3.13. |
| pip | Installed | `26.2.1` | `C:\Users\<local-user>\AppData\Local\Programs\Python\Python313\Scripts\pip.exe` (bound to Python 3.13) |
| Git | Installed | `2.55.0.windows.4` | `D:\Git\cmd\git.exe` (`init.defaultBranch=master`, `core.autocrlf=true`, `user.name` and `user.email` configured) |
| SQLite (Python module) | Installed | `3.45.3` | Standard library `sqlite3` (`...\Python313\Lib\sqlite3\__init__.py`) |
| SQLite CLI (`sqlite3.exe`) | Not Installed / Not Found | N/A | Not on `PATH`; no folder matching `*sqlite*` found in `D:\` (depth 2) or standard `Program Files` / `LocalAppData\Programs` (depth 1). |
| SQL Client (GUI / Server) | Partial (MySQL only) | MySQL Server `8.0.42`, MySQL Workbench `8.0.42 CE` | `C:\Program Files\MySQL\MySQL Workbench 8.0\MySQLWorkbench.exe` and `mysql.exe` present. **No dedicated SQLite GUI client** (e.g., DB Browser for SQLite, DBeaver, SQLiteStudio, DataGrip) was detected in `PATH`, registry uninstall entries, or standard install paths. |
| Jupyter Notebook (standalone) | Partial (Core / Kernel only) | `ipykernel 7.1.0`, `IPython 9.9.0`, `jupyter_client 8.8.0`, `jupyter_core 5.9.1`, `traitlets 5.14.3` | `jupyter` CLI is **not on `PATH`**, and `jupyter` metapackage, `notebook`, `jupyterlab`, `jupyter_server`, `nbclient`, `nbconvert`, and `nbformat` are **not installed**. Notebooks can run inside VS Code via `ms-toolsai.jupyter@2025.9.1` + `ipykernel`. |
| VS Code | Installed | `1.146.0` (x64, commit `69047191fc427f2f92828279aae1d90d8eeda7ab`) | `C:\Users\<local-user>\AppData\Local\Programs\Microsoft VS Code\bin\code.cmd`. Extensions include `ms-python.python@2026.10.0`, `ms-python.vscode-pylance@2026.4.1`, `ms-python.debugpy@2026.6.0`, `ms-python.vscode-python-envs@1.44.0`, and `ms-toolsai.jupyter@2025.9.1`. |
| Antigravity IDE / App | Installed | IDE `2.10.0`, App `2.41.1` | Registry entries present; CLI not on `PATH`. |
| Microsoft Power BI Desktop | Not Installed / Not Detected | N/A | Not found in registry uninstall entries, Appx/Store packages (`*PowerBI*`), `PATH`, `WindowsApps`, `Program Files`, or `D:\` (depth 2). If installed as a custom portable copy outside scanned locations, availability could not be verified. |
| Microsoft Excel | Installed | `16.0.20625.20254` (Microsoft 365 - en-us) | `C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE` |
| Other env managers (`uv`, `conda`) | Not Installed | N/A | Neither `uv` nor `conda` found on `PATH`. |

---

## SECTION C: Python Dependency Audit

Inspected using `C:\Users\<local-user>\AppData\Local\Programs\Python\Python313\python.exe` (`importlib.metadata` and `pip show` / `pip list`). No packages were installed or upgraded during Phase 01.

| Library | Status | Installed Version | Required for Project | Notes |
| --- | --- | --- | --- | --- |
| `pandas` | Installed | `3.0.0` | Yes (in `requirements.txt`) | Major version 3.x installed globally/user; monitor compatibility with downstream code and notebooks. |
| `numpy` | Installed | `2.2.4` | Yes (in `requirements.txt`) | Available for numerical computation. |
| `matplotlib` | Installed | `3.10.8` | Yes (in `requirements.txt`) | Available for static charting and exploratory plots. |
| `seaborn` | Not Installed | — | Optional (not in minimal `requirements.txt`) | Audited per Phase 01 spec; omitted from initial `requirements.txt` as instructed. |
| `jupyter` | Not Installed (metapackage) | — | Yes (in `requirements.txt`) | `pip show jupyter` reports package not found. Only `jupyter_core 5.9.1`, `jupyter_client 8.8.0`, `ipykernel 7.1.0`, and `IPython 9.9.0` are installed (causing `import jupyter` to resolve to `jupyter_core`'s shim `jupyter.py`). `notebook`, `jupyterlab`, `jupyter_server`, `nbconvert`, and `nbformat` are also not installed. |
| `pytest` | Not Installed | — | Yes (in `requirements.txt`) | Required for automated testing in later phases. |
| `openpyxl` | Not Installed | — | Yes (in `requirements.txt`) | Required for Excel `.xlsx` read/write automation in later phases. |

---

## SECTION D: Existing Workspace Inspection

Performed prior to creating any directories or files:

1. **Workspace path:** `<WORKSPACE_ROOT>`
2. **Existing project directory:** None — the workspace directory was completely empty.
3. **Existing Git repository:** None (`.git` not present in workspace root).
4. **Existing files or folders:** None.
5. **Potential conflicts:** None.
6. **Action taken:** Created the project root at `<PROJECT_ROOT>\` in accordance with Task 3. No pre-existing files were modified or overwritten.

---

## SECTION E: Created Project Structure

```text
returns-radar/
├── .gitignore
├── README.md
├── requirements.txt
├── data/
│   ├── raw/
│   │   └── .gitkeep
│   ├── processed/
│   │   └── .gitkeep
│   └── reference/
│       └── .gitkeep
├── database/
│   └── .gitkeep
├── src/
│   └── .gitkeep
├── sql/
│   └── .gitkeep
├── notebooks/
│   └── .gitkeep
├── dashboard/
│   └── screenshots/
│       └── .gitkeep
├── reports/
│   └── phase_01_environment_report.md
├── tracker/
│   └── .gitkeep
├── docs/
│   ├── architecture.md
│   ├── assumptions.md
│   ├── metric_dictionary.md
│   └── methodology.md
└── tests/
    └── .gitkeep
```

### Files Created

- `returns-radar/README.md`
- `returns-radar/requirements.txt`
- `returns-radar/.gitignore`
- `returns-radar/docs/architecture.md`
- `returns-radar/docs/assumptions.md`
- `returns-radar/docs/metric_dictionary.md`
- `returns-radar/docs/methodology.md`
- `returns-radar/reports/phase_01_environment_report.md`
- `.gitkeep` placeholders inside: `data/raw/`, `data/processed/`, `data/reference/`, `database/`, `src/`, `sql/`, `notebooks/`, `dashboard/screenshots/`, `tracker/`, `tests/`.

No Python analytical scripts, CSV datasets, SQL scripts, notebooks, or database files were created.

---

## SECTION F: Git Status

- **Repository Location:** `<PROJECT_ROOT>\.git\` (local repository newly initialized with `git init`).
- **Workspace Root `.git`:** Absent (untouched).
- **Current Branch (unborn):** `master` (per local Git default `init.defaultBranch=master`; no commits exist yet).
- **Remotes:** None configured.
- **Commits:** None created (as instructed).
- **Push:** None performed (as instructed).
- **Status (`git status`):** All project directories/files are untracked and ready for initial review/commit in a later step:
  - `.gitignore`, `README.md`, `requirements.txt`, `dashboard/`, `data/`, `database/`, `docs/`, `notebooks/`, `reports/`, `sql/`, `src/`, `tests/`, `tracker/`.

---

## SECTION G: Validation Results

All checks executed against `<PROJECT_ROOT>`:

| # | Check | Result | Details |
| --- | --- | --- | --- |
| 1 | Every required directory exists | PASS | All 14 required directories (`data`, `data/raw`, `data/processed`, `data/reference`, `database`, `src`, `sql`, `notebooks`, `dashboard`, `dashboard/screenshots`, `reports`, `tracker`, `docs`, `tests`) verified present. |
| 2 | `README.md` exists (with synthetic data disclaimer) | PASS | Verified present and includes non-Myntra synthetic data disclaimer and all 8 required sections. |
| 3 | `requirements.txt` exists (minimal 6 packages) | PASS | Contains `pandas`, `numpy`, `matplotlib`, `jupyter`, `pytest`, `openpyxl` only. |
| 4 | `.gitignore` exists (preserves deliverables) | PASS | Ignores caches, venvs, `.env`, IDE configs, `.ipynb_checkpoints`, temp/OS files, and DB files; keeps `.py`, `.md`, `.sql`, `.csv`, `.xlsx`, `.pbix`, and `.gitkeep` tracked (verified with `git check-ignore`). |
| 5 | All four `docs/` placeholders exist | PASS | `architecture.md`, `assumptions.md`, `metric_dictionary.md`, `methodology.md` verified present. |
| 6 | No unrelated existing files overwritten | PASS | Workspace was empty prior to initialisation. |
| 7 | Git initialisation handled safely | PASS | Local repo initialized inside `returns-radar/`; branch `master`, no commits, no remotes, no push. |
| 8 | No unnecessary packages installed | PASS | Zero `pip install` / upgrade commands were executed. |
| 9 | No datasets or databases generated | PASS | Zero `.csv`, `.xlsx`, `.db`, `.sqlite`, `.sqlite3`, `.sql`, `.py`, or `.ipynb` files exist under `returns-radar/`. |
| 10 | Environment report generated | PASS | `reports/phase_01_environment_report.md` created. |

---

## SECTION H: Outstanding Issues

1. **Missing Python dependencies (`pytest`, `openpyxl`, `jupyter` metapackage):** Not installed in Python 3.13. Standalone `notebook`/`jupyterlab`/`jupyter_server`/`nbconvert`/`nbformat` are also missing, and `seaborn` (optional) is not installed. Create a project-local virtual environment (`.venv`) and install `requirements.txt` when approved in a subsequent phase.
2. **Microsoft Power BI Desktop not detected:** Power BI Desktop is not installed (or could not be detected via registry, Store packages, `PATH`, `Program Files`, or `D:\` depth 2). It will be required before the Power BI Dashboard phase.
3. **No SQLite CLI or dedicated SQLite GUI client:** Python's built-in `sqlite3` (`3.45.3`) works programmatically, but neither `sqlite3.exe` nor a SQLite GUI (e.g., DB Browser for SQLite, DBeaver, or VS Code SQLite extension) is installed. MySQL Workbench `8.0.42 CE` is installed, but it targets MySQL rather than SQLite.
4. **`python3` Microsoft Store alias:** Calling `python3` triggers the Windows Store alias stub rather than Python 3.13. Use `python`, `py -3.13`, or an explicit `.venv\Scripts\python.exe` path in future scripts and documentation.
5. **Default Git branch name (`master` vs `main`):** Git initialized the unborn branch as `master` due to global config `init.defaultBranch=master`. Rename locally to `main` before the first commit if preferred.
6. **`pandas 3.0.0` installed globally:** Because `pandas 3.0.0` introduces breaking changes relative to 2.x, pin tested package versions once a project-local `.venv` is established in a later phase.
7. **System/Temp drive space (`C:`):** `C:` has `72.75 GB` free (sufficient for development), while workspace drive `D:` has `183.11 GB` free.
