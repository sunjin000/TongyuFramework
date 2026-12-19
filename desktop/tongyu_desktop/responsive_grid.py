"""Shared geometry rules for catalog card grids."""

from .ui_perf682 import responsive_columns

RESPONSIVE_GRID_MIN_CARD_WIDTH = 296
RESPONSIVE_GRID_GAP = 14
RESPONSIVE_GRID_CARD_HEIGHT = 158
RESPONSIVE_GRID_MAX_COLUMNS = 3


def catalog_columns(width):
    """Return the number of catalog columns that fit in a scroll viewport."""
    return responsive_columns(width, minimum=RESPONSIVE_GRID_MIN_CARD_WIDTH,
                              gap=RESPONSIVE_GRID_GAP,
                              maximum=RESPONSIVE_GRID_MAX_COLUMNS)


def expert_catalog_columns(width):
    """Return uncapped expert-market columns for the real scroll viewport."""
    available = max(1, int(width))
    return max(1, (available + RESPONSIVE_GRID_GAP) //
               (RESPONSIVE_GRID_MIN_CARD_WIDTH + RESPONSIVE_GRID_GAP))
