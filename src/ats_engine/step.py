import sys
from time import time
from typing import TYPE_CHECKING, Callable

from ats_engine.constants import *
from ats_engine.types import LogInterface
from ats_engine.utils import *

if TYPE_CHECKING:
    from ats_engine.procedure import Procedure


class Step:
    def __init__(self, op, args, label, step_function):
        self.label = label
        self.op: STEP = op
        self.args = args
        self.func: Callable[..., str] = step_function

    def execute(self, procedure: Procedure):
        log = self.func(procedure)
        if log is not None:
            self.log(procedure, log)

        return

    def build_log(self, procedure, log):
        pass

    def log(self, procedure: Procedure, log: str | LogInterface):
        step = procedure.get_active_step()
        if log == None:
            return

        if isinstance(log, str):
            msg = log
            args = None
        elif isinstance(log, dict):
            msg = log["msg"]
            args = log["args"]
        else:
            raise Exception()

        params = {
            "params": {"proc": self.label, "op": step.op.value, "step": step.label}
        }

        if args:
            params["params"]["args"] = args

        procedure.logger.info(msg, extra=params)

    def get_arg(self, key):
        return self.args.get(key)

    def get_args(self) -> dict:
        return self.args

    def get_op(self):
        return self.op
