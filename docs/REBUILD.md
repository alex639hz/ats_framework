# Rebuilding `ats_engine` after changes

This guide explains what to do after you change the framework so that your environment, and any project that uses it, picks up the new code.

All commands run from the repository root (the folder that contains `pyproject.toml`) with the virtual environment activated:

```powershell
.\.venv\Scripts\Activate.ps1      # Windows PowerShell
# source .venv/Scripts/activate   # Git Bash
# source .venv/bin/activate       # macOS/Linux
```

## 1. Quick reference

| What changed | What to do |
|---|---|
| Python code under `src/ats_engine/` (editable install) | Nothing to rebuild. Restart the Python process that uses it. |
| `pyproject.toml` (dependencies, version, package layout) | `python -m pip install -e ".[dev]"` |
| The repository folder was moved or renamed | Reinstall: see [section 3](#3-fix-a-broken-editable-install) |
| A project uses a regular (non-editable) install | Reinstall into that project: see [section 4](#4-update-projects-that-use-the-framework) |
| You need a file to distribute | Build a wheel: see [section 5](#5-build-a-distributable-wheel) |

## 2. Editable install: changes are live

An editable install (`pip install -e .`) links the environment to `src/` instead of copying the code. Changes to `.py` files take effect the next time Python starts, so:

1. Save your changes.
2. Stop the running runtime or API server (`Ctrl+C`).
3. Start it again, for example `python examples/main.py`.

Run the tests to confirm nothing broke:

```powershell
python -m pytest
```

Re-run the install only when `pyproject.toml` changes:

```powershell
python -m pip install -e ".[dev]"
```

## 3. Fix a broken editable install

An editable install stores the absolute path of the repository. If the folder was moved or renamed, `import ats_engine` fails with `ModuleNotFoundError`, or loads an old copy.

Check where the install points:

```powershell
python -m pip show ats-engine        # look at "Editable project location"
python -c "import ats_engine; print(ats_engine.__file__)"
```

The path must point into this repository's `src\ats_engine`. If it doesn't, reinstall:

```powershell
python -m pip uninstall -y ats-engine
python -m pip install -e ".[dev]"
```

## 4. Update projects that use the framework

Run these commands in **the other project's** environment, not in this one.

**Editable install (recommended during development).** Changes appear automatically. Restart that project's process after you change the framework:

```powershell
python -m pip install -e "C:\path\to\ats_framework"
```

**Regular install.** This copies the code into `site-packages`, so you must reinstall after every change:

```powershell
python -m pip install --force-reinstall --no-deps "C:\path\to\ats_framework"
```

Leave out `--no-deps` if the framework's dependencies changed too.

## 5. Build a distributable wheel

1. Bump `version` in `pyproject.toml` (for example `0.1.0` → `0.1.1`) so installers can tell the builds apart.
2. Remove old build output:

   ```powershell
   Remove-Item -Recurse -Force build, dist, src\*.egg-info -ErrorAction SilentlyContinue
   ```

3. Build:

   ```powershell
   python -m pip install --upgrade build
   python -m build
   ```

   This creates `dist\ats_engine-<version>-py3-none-any.whl` and a source archive (`.tar.gz`).

4. Install the wheel in the target environment:

   ```powershell
   python -m pip install "C:\path\to\ats_framework\dist\ats_engine-<version>-py3-none-any.whl"
   ```

   If the version number didn't change, add `--force-reinstall`.

## 6. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ModuleNotFoundError: No module named 'ats_engine'` | The wrong environment is active, or the editable path is stale. See [section 3](#3-fix-a-broken-editable-install). |
| Old behavior still runs after a change | The process wasn't restarted, or the project uses a regular install. See [section 4](#4-update-projects-that-use-the-framework). |
| A new dependency is missing at import time | `pyproject.toml` changed but the package wasn't reinstalled. Run `python -m pip install -e .` |
| A stale module is picked up from `build/` | Delete `build/`, `dist/` and `src/*.egg-info`, then reinstall. |
