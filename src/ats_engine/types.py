from typing import TYPE_CHECKING, Any, Tuple, NewType, TypeAlias, TypedDict

if TYPE_CHECKING:
    from ats_engine.procedure import Procedure

from typing import Any, TypeAlias

Args: TypeAlias = dict[str, Any]


class StepInterface(TypedDict):
    procedure: Procedure
    args: Args


class LogInterface(TypedDict):
    msg: str
    args: Args

def extract_step_interface(step_interface: StepInterface):
    procedure = step_interface["procedure"]
    args = step_interface["args"]
    return (procedure, args)
