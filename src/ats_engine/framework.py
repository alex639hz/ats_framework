"""Author: Alex Zvuluny | Email: alex.639hz@gmail.com"""

import logging
import queue
import threading
import time
from datetime import datetime, timezone

from ats_engine.constants import DEF_CMD, DEF_OK, DEF_DB_COL_RUNTIME, ENGINE_FLAGS
from ats_engine.context import Context
from ats_engine.logger import setup_logging
from ats_engine.pipeline import Pipeline
from ats_engine.procedure import Procedure
from ats_engine.server.server_main import Server
from ats_engine.utils import Utils

# from engine.server.server_main import run_server

DEF_Q_SIZE = 1_000_000

USE_LOGGING = True


class Framework:
    def __init__(self):
        # self.pipe_eng: queue.Queue = self.q_create(DEF_Q_SIZE)
        self.pipe_eng = Pipeline(DEF_Q_SIZE, "engine")
        self.pipe_timer = Pipeline(DEF_Q_SIZE, "timer")
        self.pipe_log = Pipeline(DEF_Q_SIZE, "timer")
        self.event_shutdown = threading.Event()
        self._procedure_dict: dict[str, Procedure] = {}
        self.context: Context = Context(self)
        self.context.attribute_set("start_time", self.get_time_datetime())
        self.server = Server()

        if ENGINE_FLAGS["enable_api_user"]:
            # imported here so fastapi is only needed when the user API is enabled
            from ats_engine.server.user_api import routerUser

            self.api_router_add(routerUser)

        if USE_LOGGING:
            self.log_listener = setup_logging(self.pipe_log.get_pipe())
            self.logger = logging.getLogger("[framework]")

        self.engine_thread = Utils.thread_define("Engine", self._thread_engine)
        self.engine_timer = Utils.thread_define("Timer", self._thread_timer)

    def _thread_engine(self):
        PROCESSOR_RATE = 0.01

        while not self.event_shutdown.is_set():
            try:
                element = self.pipe_eng.element_pop(block=True, timeout=PROCESSOR_RATE)
                self._command_processor(element)
                continue
            except queue.Empty:
                pass
            self._procedure_loop()

    def _thread_timer(self):
        INTERVAL_SECONDS = 0.2
        arr = []
        while not self.event_shutdown.is_set():
            try:
                element = None
                element = self.pipe_timer.element_pop()
                is_ready = self.check_timer(element)
                if is_ready:
                    procedure: Procedure = element["payload"]["procedure"]
                    if not procedure.is_halted():
                        procedure.start()
                else:
                    arr.append(element)
                continue
            except queue.Empty:
                pass

            for waiting_element in arr:
                self.pipe_timer.element_push(
                    waiting_element["command"], waiting_element["payload"]
                )
            arr = []
            time.sleep(INTERVAL_SECONDS)

    def check_timer(self, element):
        # command = element["command"]
        payload = element["payload"]
        present_time = self.get_time_monotonic()
        start_at = payload["start_at"]
        future_time = start_at + payload["sleep_seconds"]

        return present_time >= future_time

    def start(self):
        self.engine_thread.start()
        self.engine_timer.start()

    def get_label(self):
        return "framework 0.0.1"

    def is_procedure_exist(self, label, throw_if_not_exist=False) -> bool:
        is_exist = label in self._procedure_dict
        if throw_if_not_exist and not is_exist:
            raise Exception(f"Procedure '{label}' not exists.")
        return is_exist

    def _command_processor(self, element):
        command = DEF_CMD(element["command"])
        payload = element["payload"]
        # command = DEF_CMD(command)
        handler = self._command_handlers(command)
        if not callable(handler):
            raise Exception(f"invalid command: {command}")
        res = handler(payload)
        return

    def _command_handlers(self, func_name: DEF_CMD):
        def func(args):
            return "null func"

        def procedure_init(args):
            pass

        def add_new_procedure(args={}):
            procedure: Procedure = args["procedure"]
            procedure_label = procedure.label
            if self.is_procedure_exist(procedure_label):
                raise Exception(
                    f"Failed add_new_procedure. Procedure '{procedure_label}' already exists."
                )
            procedure.framework_set(self)
            self._procedure_dict[procedure_label] = procedure
            return DEF_OK

        def delete_procedure(args={}):
            procedure: Procedure = args["procedure"]
            procedure_label = procedure.label
            # match the object, not just the label: a completed procedure queues its
            # own delete, and by then it may already be gone or replaced by a new
            # procedure with the same label. Log instead of raising, since an
            # exception here would kill the engine thread.
            if self._procedure_dict.get(procedure_label) is not procedure:
                self.log_msg(
                    f"delete_procedure: procedure '{procedure_label}' not registered, skipped"
                )
                return DEF_OK
            del self._procedure_dict[procedure_label]
            return DEF_OK

        def procedure_replace_steps(args={}):
            """Copy the steps of args["procedure"] into the registered procedure
            labelled args["destination"] (defaults to the source's own label)."""
            source: Procedure = args["procedure"]
            destination_label = args.get("destination") or source.label
            destination = self._procedure_dict.get(destination_label)
            if destination is None:
                raise Exception(
                    f"ERR replace_procedure_steps: procedure '{destination_label}' not found"
                )
            destination.steps_replace(source.steps_get())
            return DEF_OK

        def exit(args={}):
            self.log_listener.stop()
            self.log_listener
            self.event_shutdown.set()
            return DEF_OK

        def procedure_awake(args={}):
            # start_at = 0
            # sleep_seconds = 0
            procedure: Procedure = args["procedure"]
            start_at: float = args["start_at"]
            sleep_seconds: float = args["sleep_seconds"]
            now = self.get_time_monotonic()
            delta = now - start_at
            if delta > sleep_seconds:
                # TODO call q_eng.set("start_procedure",procedure)
                if not procedure.is_halted():
                    procedure.start()
                pass
            else:
                self.pipe_eng.element_push(
                    DEF_CMD.PROCEDURE_AWAKE,
                    args,
                )
            return

        def procedure_start(args={}):
            procedure: Procedure = args["procedure"]
            procedure.resume()

            return

        def procedure_stop(args={}):
            procedure: Procedure = args["procedure"]
            procedure.halt()

            return

        func_dict = {
            DEF_CMD.PROCEDURE_INIT: procedure_init,
            DEF_CMD.PROCEDURE_START: procedure_start,
            DEF_CMD.PROCEDURE_STOP: procedure_stop,
            DEF_CMD.PROCEDURE_PAUSE: func,
            DEF_CMD.PROCEDURE_APPEND: add_new_procedure,
            DEF_CMD.PROCEDURE_DELETE: delete_procedure,
            DEF_CMD.PROCEDURE_AWAKE: procedure_awake,
            DEF_CMD.PROCEDURE_REPLACE_STEPS: procedure_replace_steps,
            DEF_CMD.FRAMEWORK_EXIT: exit,
        }
        return func_dict[func_name]

    def _procedure_loop(self):
        for procedure in list(self._procedure_dict.values()):
            should_run = procedure.is_running()
            if should_run:
                procedure.execute(self)

        return

    def call_shutdown(self, msg=""):
        """Request framework shutdown by enqueueing the exit command."""
        self.pipe_eng.element_push(DEF_CMD.FRAMEWORK_EXIT)

    def log_msg(self, msg, params={}):
        self.logger.info(msg, extra=params)

    def log_command(self, command, args):
        command = DEF_CMD(command).value
        # res = args["result"]
        params = {
            "params": {
                "command": command,
                # "result": res,
            }
        }
        self.logger.info("CMD", extra=params)

    def request_procedure_append(self, procedure: Procedure):
        self.pipe_eng.element_push(DEF_CMD.PROCEDURE_APPEND, {"procedure": procedure})

    def request_procedure_delete(self, procedure: Procedure):
        self.pipe_eng.element_push(DEF_CMD.PROCEDURE_DELETE, {"procedure": procedure})

    def request_procedure_replace_steps(
        self, procedure: Procedure, destination_label: str | None = None
    ):
        """Queue replacing the steps of the registered procedure `destination_label`
        (default: procedure.label) with the steps of `procedure`."""
        self.pipe_eng.element_push(
            DEF_CMD.PROCEDURE_REPLACE_STEPS,
            {"procedure": procedure, "destination": destination_label},
        )

    def get_procedure_by_label(self, label) -> Procedure:
        """Raises KeyError if no procedure with this label is registered."""
        return self._procedure_dict[label]

    def get_all_procedures(self) -> list[Procedure]:
        """Registered procedures, in registration order."""
        return list(self._procedure_dict.values())

    def wait_shutdown(self):
        while not self.event_shutdown.is_set():
            time.sleep(0.1)

    def api_router_add(self, router, **include_kwargs):
        """Add a user FastAPI APIRouter to the API server.

        include_kwargs go to FastAPI.include_router (prefix, tags, ...).
        Call it before start_api_server(); calling it afterwards also works.
        """
        self.server.router_add(router, **include_kwargs)

    def start_api_server(self, routers=None):
        """Start the API server. routers: optional list of APIRouter to include first."""
        for router in routers or []:
            self.api_router_add(router)
        self.server.run_server()

    def register_runtime(self):
        """Insert a record for this run into the 'runtime' collection (keyed by start_time)."""
        # imported here: engine.db connects to MongoDB on import
        from ats_engine.db import database

        start_time = self.context.attribute_get("start_time")
        try:
            res = database.insert_one(
                DEF_DB_COL_RUNTIME,
                {"start_time": start_time, "last_ping": start_time},
            )
            self.log_msg(f"runtime record created: {res.inserted_id}")
        except Exception as err:
            self.logger.error(f"runtime record not saved: {err}")

    def apply_engine_flags(self):
        """Start the features enabled in ENGINE_FLAGS (see engine/constants.py)."""
        if ENGINE_FLAGS["start_api_server"]:
            self.start_api_server()

    @staticmethod
    def get_time_monotonic():
        return time.monotonic()

    @staticmethod
    def get_time_datetime():
        return datetime.now(timezone.utc)


framework = Framework()
framework.apply_engine_flags()
framework.start()
