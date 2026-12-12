"""Explicit backend connection configuration; reported addresses never become targets.

The definitions live in :mod:`app.core.config_models` so ``app.core.config`` can use
them without importing the feature tree. This module re-exports them for existing sites.
"""

from app.core.config_models import MAX_INVENTORY_TARGETS as MAX_INVENTORY_TARGETS
from app.core.config_models import InventoryTarget as InventoryTarget
from app.core.config_models import TargetRegistry as TargetRegistry
