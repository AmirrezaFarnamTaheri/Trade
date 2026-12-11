"""Compatibility imports for signal blending; implementation lives in signal_blend."""

from .registry import blend_from_names as blend_from_names
from .signal_blend import (
    FORMS as FORMS,
    MEMBERS as MEMBERS,
    RULES as RULES,
    SIGNAL_MEMBERS as SIGNAL_MEMBERS,
    TARGET as TARGET,
    WINDOW_BARS as WINDOW_BARS,
    WINDOWED_SIGNALS as WINDOWED_SIGNALS,
    SignalBlend as SignalBlend,
    SignalMember as SignalMember,
)
