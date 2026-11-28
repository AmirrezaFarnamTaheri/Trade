"""Compatibility module for legacy portfolio imports."""

import sys

from .trading import promoted_portfolio

sys.modules[__name__] = promoted_portfolio
