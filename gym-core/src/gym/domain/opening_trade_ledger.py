"""Compatibility imports for the exact rational receipt FIFO owner.

The arithmetic lives with the shared receipt-ledger functions in trade_ledger.
"""

from .trade_ledger import _consume as _consume
from .trade_ledger import _initial_lots as _initial_lots
from .trade_ledger import _sell as _sell
from .trade_ledger import _text as _text
from .trade_ledger import opening_trade_ledger as opening_trade_ledger
