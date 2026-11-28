"""Compatibility module for legacy portfolio imports."""

import sys

from .trading import shadow_portfolio_journal

if __name__ == "__main__":
    shadow_portfolio_journal.main()
else:
    sys.modules[__name__] = shadow_portfolio_journal
