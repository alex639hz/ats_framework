from datetime import datetime
from time import time
from typing import TYPE_CHECKING
import logging


from ats_engine.constants import *
from ats_engine.utils import *
from ats_engine.step import Step
from ats_engine.worker import Worker

from ats_engine.context import Context

if TYPE_CHECKING:
    from ats_engine.framework import Framework

SHOULD_LOG_STEP = True
IGNORE_SLEEP = -1.0


class Procedure:

    def __init__(self, label):
        # private initialized by constructor
        self.label: str = label

        # private uninitialized by constructor
        self._steps: list["Step"] = []
        self._index = 0
        self._is_running = False
        # stopped from outside (API); sleep timers must not wake it until resumed
        self._is_halted = False
        self._is_first_run = True
        self._nextstate = (DEF_NEXTSTATE_OP.INIT, None)

        # public
        self.logger: logging.Logger  # = logging.getLogger("[procedure]")
        self.context = Context(self)
        self.framework: Framework

    def framework_set(self, framework: Framework):
        self.logger = framework.logger
        self.framework = framework
        return self

    def get_worker_from_active_step(self) -> Worker:
        """return worker reference from procedure session. This function valid ONLY for WORKER_START step"""
        step_args = self.get_active_step().get_args()
        worker_name = step_args.get(STEP_ARG.TITLE)  # [STEP_ARG.TITLE]
        if not worker_name:
            raise Exception(f"missing worker in active step")
        worker: Worker | None = self.context.attribute_get(worker_name)
        if not worker:
            raise Exception(f"missing worker in active step")
        return worker

    def execute(self, framework: Framework):
        step = self.get_active_step()
        self.nextstate_next()

        try:

            RUNTIME_ERROR_EXAMPLE = False
            if RUNTIME_ERROR_EXAMPLE:
                raise Exception("example error....")

            res = step.func(self)
        except Exception as e:
            msg = f"step exception: {step.label or step.func.__name__ or "No step"} {e}"
            self.log_err(msg)
            self.nextstate_stop()
            raise

        if res and SHOULD_LOG_STEP:
            step.log(self, res)

        self._nextstate_processor()
        return

    def log_err(self, msg, params={}):
        self.framework.logger.error(msg, extra=params)

    def step_append(self, step: Step):
        self._steps.append(step)
        return self

    def get_active_step(self) -> Step:
        return self._steps[self._index]

    def add_steps(self, new_steps: list[Step]):
        self._steps.extend(new_steps)
        return self

    def steps_get(self) -> list[Step]:
        return list(self._steps)

    # TODO fix steps_replace to input a procedure and get its steps
    # from the procedure instead of getting steps using steps_get()
    def steps_replace(self, new_steps: list[Step]):
        """Replace all steps and restart from the first step on the next run."""
        self._steps = list(new_steps)
        self._index = 0
        # when called from inside a running step, the pending NEXT would be applied
        # to the new step list (advancing past step 0, or halting if it is the last
        # step); pin the next state to step 0 instead
        self.nextstate_set(DEF_NEXTSTATE_OP.JUMP, 0)
        self.reset_is_first_run()
        return self

    def get_step_by_label(self, label: str):
        for step in self._steps:
            if step.label == label:
                return step
        raise Exception(f"Step with label {label} not found in procedure {self.label}")

    def is_running(self):
        """returns is_running state"""
        return self._is_running

    def is_first_run(self):

        if self._is_first_run:
            self._is_first_run = False
            return True

        return False

    def reset_is_first_run(self):
        self._is_first_run = True

    def start(self):
        self._is_running = True
        return self

    def stop(self):
        self._is_running = False
        return self

    def is_halted(self):
        return self._is_halted

    def halt(self):
        """Stop the procedure and keep it stopped: pending sleep timers will not wake it."""
        self._is_halted = True
        return self.stop()

    def resume(self):
        """Clear a halt and run the procedure again from its current step."""
        self._is_halted = False
        return self.start()

    def push_awake_request(self, sleep_seconds=0):
        if sleep_seconds > 0:
            start_at = self.framework.get_time_monotonic()

            cmd = DEF_CMD.PROCEDURE_AWAKE.value
            payload = {
                "procedure": self,
                "start_at": start_at,
                "sleep_seconds": sleep_seconds,
            }

            self.framework.pipe_timer.element_push(cmd, payload)

    def push_start_request(self):
        start_at = self.framework.get_time_monotonic()

        cmd = DEF_CMD.PROCEDURE_START
        args = {
            "procedure": self,
        }

        self.framework.pipe_eng.element_push(cmd, args)

    def push_stop_request(self):
        self.framework.pipe_eng.element_push(
            DEF_CMD.PROCEDURE_STOP, {"procedure": self}
        )

    def call_init(self):
        self.framework.pipe_eng.element_push(
            DEF_CMD.PROCEDURE_INIT, {"procedure": self}
        )

    def sleep_if_required(self, sleep_seconds=IGNORE_SLEEP):
        """set procedure is_running to False if sleep_seconds is a number above zero"""
        if sleep_seconds and sleep_seconds > 0:
            self.stop()
            self.push_awake_request(sleep_seconds)

    def _nextstate_processor(self):

        final_index = len(self._steps) - 1
        nextstate_op = self._nextstate[0]
        payload = self._nextstate[1]
        is_index_range_ok = self._index < final_index

        if nextstate_op == DEF_NEXTSTATE_OP.NEXT and is_index_range_ok:
            self._increase_index()
        elif nextstate_op == DEF_NEXTSTATE_OP.NEXT and not is_index_range_ok:
            # past the last step: the procedure is complete
            self._complete()
        elif nextstate_op == DEF_NEXTSTATE_OP.COMPLETE:
            self._complete()
        elif nextstate_op == DEF_NEXTSTATE_OP.STAY:
            pass
        elif nextstate_op == DEF_NEXTSTATE_OP.INIT:
            self.call_init()
        elif nextstate_op == DEF_NEXTSTATE_OP.PAUSE:
            self.stop()
        elif nextstate_op == DEF_NEXTSTATE_OP.JUMP:
            if not isinstance(payload, int):
                raise Exception(f"invalid payload for JUMP: {payload}")
            self._index = payload

        elif nextstate_op == DEF_NEXTSTATE_OP.ERROR:
            pass
        else:
            raise Exception(f"Undefined nextstate_op: {nextstate_op}")

        return self

    # def nextstate_init(self, sleep_seconds=None):
    # self.push_awake_request(sleep_seconds)
    # self._nextstate = (DEF_NEXTSTATE_OP.INIT, None)
    # return self._nextstate

    def nextstate_set(self, nextstate_op: DEF_NEXTSTATE_OP, idx=None):
        self._nextstate = (nextstate_op, idx)

    def nextstate_next(self, sleep_seconds: float = -1):
        self.nextstate_set(DEF_NEXTSTATE_OP.NEXT)
        self.sleep_if_required(sleep_seconds)

    def nextstate_sleep_and_repeat(self, sleep_seconds=IGNORE_SLEEP):
        """go to sleep for x seconds and repeat step"""
        self.stop()
        self.nextstate_set(DEF_NEXTSTATE_OP.STAY)
        self.sleep_if_required(sleep_seconds)

    def nextstate_complete(self):
        """finish the procedure after this step and remove it from the framework"""
        self.nextstate_set(DEF_NEXTSTATE_OP.COMPLETE)

    def nextstate_stop(self):
        self.stop()

    def nextstate_stay(self, sleep_seconds=IGNORE_SLEEP):
        self.nextstate_set(DEF_NEXTSTATE_OP.STAY)
        self.sleep_if_required(sleep_seconds)

    def nextstate_jump_by_label(self, label: str, sleep_seconds=IGNORE_SLEEP):
        for index, step in enumerate(self._steps):
            if step.label == label:
                self.nextstate_set(DEF_NEXTSTATE_OP.JUMP, index)
                self.sleep_if_required(sleep_seconds)
                return DEF_OK
        raise Exception(
            f"step with label '{label}' not found in procedure '{self.label}'"
        )

    def nextstate_exit(self, msg=None):
        """call app shutdown"""
        if msg:
            self.framework.log_msg(msg)
        self.framework.call_shutdown()

    def _increase_index(self):
        self._index += 1
        return self

    def _complete(self):
        """Last step done: halt (not just stop) so a pending sleep timer from
        nextstate_next(sleep_seconds=...) cannot wake it up again, then queue its
        removal from the framework. The removal goes through the engine queue so
        it runs after the current procedure loop, not while it iterates."""
        self.halt()
        self.framework.log_msg(f"procedure '{self.label}' completed")
        self.framework.request_procedure_delete(self)
        return self


class Procedures:
    def __init__(self) -> None:
        self.procedures: list["Procedure"] = []

    def add_procedure(self, new_procedure: Procedure):
        self.procedures.append(new_procedure)

    def get_procedure_by_label(self, label: str) -> Procedure | None:
        for procedure in self.procedures:
            if procedure.label == label:
                return procedure
        return None
