"""Compatibility exports for native controller supervision and source production."""

from .paper_controller import (
    produce_next_owned as produce_next_owned,
)
from .paper_controller import (
    run_native_paper_controller as run_native_paper_controller,
)
from .paper_controller_source import (
    _next_request as _next_request,
)
from .paper_controller_source import (
    _source_paths as _source_paths,
)
from .paper_controller_source import (
    execute_native_producer_step as execute_native_producer_step,
)
from .paper_controller_source import (
    native_request_id as native_request_id,
)
from .paper_controller_source import (
    verify_source_binding,
    verify_source_receipt,
)

_matches_plan = verify_source_binding
_verify_receipt = verify_source_receipt
