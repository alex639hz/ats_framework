# Using `ats_engine` as a library

This guide shows how to install the framework with `pip install -e` and use it from your own project.

## 1. Install

From the repository root (the folder that contains `pyproject.toml`):

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (Git Bash: source .venv/Scripts/activate)

pip install -e .                # editable install
pip install -e .[dev]           # also installs pytest + pytest-mock
```

`-e` (editable) links the environment to the `src/` folder instead of copying the code. Any change you make in `src/ats_engine/` takes effect the next time Python starts. You only need to run `pip install -e .` again when `pyproject.toml` changes (new dependencies, new package layout).

Dependencies installed automatically: `pymongo`, `fastapi`, `uvicorn`.

Check the install:

```bash
python -c "import ats_engine, importlib.metadata as m; print(ats_engine.__file__, m.version('ats-engine'))"
```

The path should point into `src\ats_engine`, not into `site-packages`.

## 2. Use it from another project

You can install the editable package into any project's venv. Use an absolute or relative path to this repository:

```bash
pip install -e C:\dev\ats\ats_framework
```

After that, your project imports it like any other package:

```python
from ats_engine.framework import framework
from ats_engine.procedure_builder import ProcedureBuilder
from ats_engine.types import StepInterface
from ats_engine.utils import Utils
```

The import name is `ats_engine` (the distribution name is `ats-engine`).

## 3. What happens on import

`ats_engine.framework` creates a single module-level object, `framework`, and **starts it as soon as the module is imported**:

- an engine thread and a timer thread start;
- a runtime record is written to MongoDB (if it is reachable; failure is only logged);
- the API server starts on `http://127.0.0.1:8088` (`/docs` for the Swagger UI);
- the user CRUD router (`/users`) is added.

These switches are in [src/ats_engine/constants.py](../src/ats_engine/constants.py):

```python
ENGINE_FLAGS = {
    "start_api_server": True,   # False = do not start uvicorn on import
    "enable_api_user": True,    # False = do not add /users
}
```

Set them to `False` before importing `ats_engine.framework` if you do not want the server or the user router. The API port and host are in [src/ats_engine/server/server_main.py](../src/ats_engine/server/server_main.py) (`HOST`, `PORT`).

Log files are written to `C:/ats_pack_log` (see `LOG_FOLDER` in `constants.py`).

MongoDB is optional for the engine itself. It is required only by features that use `ats_engine.db` and by the user API. Its URL is in `db.py` (`URL`, `DB`).

## 4. Minimal example

A *procedure* is a list of steps that runs on the engine thread. A *step* is a function that receives a `StepInterface` and returns a message string.

```python
# my_app.py
from ats_engine.framework import framework
from ats_engine.procedure_builder import ProcedureBuilder
from ats_engine.types import StepInterface
from ats_engine.utils import Utils


def count_to_five(step_interface: StepInterface):
    procedure, args = Utils.extract_step_interface(step_interface)

    counter = procedure.context.attribute_get("counter", 0) + 1
    procedure.context.attribute_set("counter", counter)

    if counter < 5:
        procedure.nextstate_sleep_and_repeat(1)   # run this step again after 1 s
    else:
        procedure.nextstate_exit()                # remove the procedure

    return f"counter: {counter}"


builder = ProcedureBuilder("counter_demo")
builder.step_call(count_to_five)
procedure = builder.generate_procedure()
procedure.start()

framework.procedure_append(procedure)

try:
    framework.wait_shutdown()                     # block until shutdown is requested
except KeyboardInterrupt:
    framework.call_shutdown("KeyboardInterrupt")
```

Run it:

```bash
python my_app.py
```

The script keeps running after the procedure finishes, because `wait_shutdown()` blocks until shutdown is requested. Stop it with Ctrl+C.

Useful calls on `framework`:

| Call | Purpose |
| --- | --- |
| `framework.procedure_append(proc)` | register a procedure with the engine |
| `framework.procedure_get_by_label("label")` | get a registered procedure by its label |
| `framework.procedure_delete(proc)` | remove a procedure |
| `framework.procedure_replace_steps(proc, "label")` | replace the steps of registered procedure `label` (default: `proc.label`) with the steps of `proc`; it restarts from its first step |
| `framework.procedures_get()` | list the registered procedures |
| `framework.api_router_add(router, prefix="/x", tags=["x"])` | add your own FastAPI routes |
| `framework.wait_shutdown()` | block the main thread until shutdown |
| `framework.call_shutdown(msg)` | request shutdown |

Inside a step, `procedure` gives you:

| Call | Purpose |
| --- | --- |
| `procedure.context.attribute_get(name, default)` / `attribute_set(name, value)` | per-procedure state that survives between steps |
| `procedure.nextstate_sleep_and_repeat(seconds)` | wait, then run the same step again |
| `procedure.nextstate_exit()` | finish the procedure |

Building procedures: `ProcedureBuilder` has `step_call(func, args=..., label=...)`, `step_sleep(seconds)`, `add_step_worker_start(...)` and `add_step_worker_wait(...)`. `generate_procedure()` returns the procedure object; call `procedure.start()` before or after `framework.procedure_append(...)`, as the example project does.

## 5. Recommended project layout

[examples/project_example.py](../examples/project_example.py) shows the pattern used for a real project. Keep the procedure logic in a class, and register its routes and procedures in `__init__`:

```python
class MyProject:
    def __init__(self):
        self.router = self.build_router()
        procedure = self.build_procedure()
        procedure.start()
        framework.procedure_append(procedure)

    def build_router(self):
        from fastapi import APIRouter
        router = APIRouter()

        @router.get("/status")
        def status():
            return {"ok": True}

        return router

    def build_procedure(self):
        builder = ProcedureBuilder("main_flow")
        builder.step_call(self.step_one)
        return builder.generate_procedure()

    def step_one(self, step_interface: StepInterface):
        procedure, args = Utils.extract_step_interface(step_interface)
        procedure.nextstate_exit()
        return "done"
```

`examples/main.py` ties it together:

```python
from my_project import MyProject
from ats_engine.framework import framework

project = MyProject()
framework.api_router_add(project.router, prefix="/my", tags=["my"])
framework.start_api_server()      # no-op if ENGINE_FLAGS already started it

try:
    framework.wait_shutdown()
except KeyboardInterrupt:
    framework.call_shutdown("KeyboardInterrupt")
```

Routers can be added before or after the server starts. Once the server is running, check `http://127.0.0.1:8088/docs` for your routes.

## 6. Run the tests

```bash
pip install -e .[dev]
pytest
```

`tests/test_user_api_e2e.py` uses a real MongoDB database named `ATSDB_TEST`. It is skipped when MongoDB is not reachable.

## 7. Troubleshooting

- **`ModuleNotFoundError: ats_engine`** – the venv used to run the script does not have the package. Activate the venv and run `pip install -e .` from the repository root.
- **Port 8088 already in use** – another process (often a second copy of your app) holds the API port. Stop it, or set `ENGINE_FLAGS["start_api_server"] = False`.
- **Log messages about MongoDB / `runtime record not saved`** – MongoDB is not reachable. The engine still runs; database features will fail.
- **Changes not picked up** – make sure the module you edited is the one under `src\ats_engine` (see step 1), and restart the Python process. Re-run `pip install -e .` only if you changed `pyproject.toml`.
