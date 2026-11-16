"""Bounded operator-declared relations; raw native resource URIs stay backend-only.

The definitions live in :mod:`app.core.config_models` so ``app.core.config`` can use
them without importing the feature tree. This module re-exports them for existing sites.
"""

from app.core.config_models import ConfiguredUsageResourceAssociation as ConfiguredUsageResourceAssociation
from app.core.config_models import UsageAssociationRegistry as UsageAssociationRegistry
