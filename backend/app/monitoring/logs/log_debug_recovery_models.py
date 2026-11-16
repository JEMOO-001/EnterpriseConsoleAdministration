"""Backend-only restoration configuration, separate from interactive and collector credentials.

The definition lives in :mod:`app.core.config_models` so ``app.core.config`` can use
it without importing the feature tree. This module re-exports it for existing sites.
"""

from app.core.config_models import ConfiguredLogDebugRecovery as ConfiguredLogDebugRecovery
