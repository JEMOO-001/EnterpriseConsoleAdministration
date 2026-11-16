"""The owned-row predicate for alert tables, as seen from ``alerts/``.

The predicate itself lives in ``app.operations.request_repository`` (the
request repositories use it too); this module is the alerts-side entry point
so alert stores import from here instead of from ``alerts/store.py``, which
used to make every store depend on the store module and form a
``store`` <-> ``maintenance_store`` import cycle.
"""

from app.operations.request_repository import owned as owned

__all__ = ["owned"]
