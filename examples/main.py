"""Author: Alex Zvuluny | Email: alex.639hz@gmail.com"""

from ats_engine.procedure_builder import ProcedureBuilder
from ats_engine.types import StepInterface
from ats_engine.utils import Utils
from ats_engine.framework import framework
from project_example import ProjectExample

project = ProjectExample()
project.export_project_to_engine()


try:
    framework.wait_shutdown()

except KeyboardInterrupt:
    framework.call_shutdown(" ----- KeyboardInterrupt ----- ")
except Exception as err:
    msg = f" ----- Main EXCEPTION: Error: {err}"
    print(f"main error: {msg}")
