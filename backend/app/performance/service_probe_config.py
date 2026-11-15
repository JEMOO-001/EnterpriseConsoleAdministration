"""Backend-only, bounded destinations for one fixed service query shape.

The definitions live in :mod:`app.core.config_models` so ``app.core.config`` can use
them without importing the feature tree. This module re-exports them for existing sites.
"""

from app.core.config_models import ConfiguredServiceProbe as ConfiguredServiceProbe
from app.core.config_models import ServiceProbeRegistry as ServiceProbeRegistry
