"""Leaf archive capacity policy; facades may explicitly supply a stricter floor."""

# Raw capture must stop cleanly before its archive volume fills.
MIN_FREE_BYTES = 5 * 1024**3
