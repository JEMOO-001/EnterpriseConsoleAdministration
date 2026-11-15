"""Backend-configured HTTPS destinations; discovery cannot expand their trust.

The definition lives in :mod:`app.core.targets` so ``app.core.config`` can use it
without importing the feature tree. This module re-exports it for existing sites.
"""

from app.core.targets import TrustedTarget as TrustedTarget
