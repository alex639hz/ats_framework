# Production-grade Python Automation Framework

A Python framework and runtime engine for industrial automation. Build highly configurable automation from well-organized procedures and steps, with plug-and-play drivers and APIs. The runtime engine supports programmable logic, executes on a single-threaded architecture, and includes a built-in API server for system connectivity.

## Installation

From the repository root, create and activate a virtual environment, then install
the package in editable mode:

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
python -m pip install -e .
```

Editable mode links the environment to this checkout, so changes under `src/ats_engine`
are available without reinstalling. To include the development/test dependencies:

```bash
python -m pip install .
python -m pip install -e ".[dev]"
```

To install this checkout in another project, activate that project's environment and
run `python -m pip install -e "C:\path\to\ats_framework"` (replace the path with
the location of this repository). Use a regular `pip install` instead of `-e` when
you do not need source changes to be picked up immediately.

## Using the library

The package is named `ats-engine` for installation, but its Python import name is
`ats_engine`. For example:

```python
from ats_engine.framework import framework
from ats_engine.procedure_builder import ProcedureBuilder
from ats_engine.types import StepInterface
from ats_engine.utils import Utils
```

Build procedures with `ProcedureBuilder` and implement their steps using
`StepInterface`. The runnable project example demonstrates creating a procedure,
adding project-specific API routes, and starting the runtime:

```bash
python examples/main.py
```

See [examples/project_example.py](examples/project_example.py) for the procedure
and route implementation, and [examples/main.py](examples/main.py) for the entry
point. The example API listens on `http://127.0.0.1:8088`; its project routes are
available under `/example` (for example, `/example/config`).

## Rebuilding after changes

See [docs/REBUILD.md](docs/REBUILD.md) for how to pick up framework changes, fix a
stale editable install, update dependent projects, and build a wheel.
