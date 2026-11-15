"""Exact backend Console grants for the single temporary FINE logging action.

The definitions live in :mod:`app.core.config_models` so ``app.core.config`` can use
them without importing the feature tree. This module re-exports them for existing sites.
"""

from app.core.config_models import ConfiguredLogDebugGrant as ConfiguredLogDebugGrant
from app.core.config_models import LogDebugSource as LogDebugSource
