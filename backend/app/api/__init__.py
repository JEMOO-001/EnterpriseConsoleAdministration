"""The Console's API routers, in registration order.

Adding an API module needs exactly one edit: one line here. ``main.py`` loops
over this table to include every router and to register the fixed validation
message for the routers that define ``INPUT_ERROR``. The order is the route
matching order (first match wins), so keep it stable; the validation-message
registration is order-independent (it is keyed by route path).

A router with no ``INPUT_ERROR`` (``None`` here) keeps FastAPI's default
validation response.
"""

from fastapi import APIRouter

from app.api import (
    activity,
    administration,
    alerts,
    auth,
    certificate_notices,
    cohort_probes,
    content,
    data_validation,
    database_metrics,
    directory,
    group_sharing,
    health,
    host_metrics,
    incidents,
    inventory,
    investigations,
    job_notices,
    log_debug,
    log_settings,
    logging_changes,
    metric_history,
    monitoring,
    notice_archives,
    operations,
    people_admin,
    performance,
    reverse_references,
    setup,
    usage_associations,
    usage_history,
)

# Areas that read or change the servers themselves, or data collected with the Console's own
# identity: only people whose Portal role is administrative may use them (see app.auth.access).
# Everything else is open to any signed-in person, and Portal itself still enforces its own rules.
ADMIN_ONLY: tuple[APIRouter, ...] = (
    activity.router,
    administration.router,
    cohort_probes.router,
    data_validation.router,
    database_metrics.router,
    host_metrics.router,
    inventory.router,
    log_debug.router,
    log_settings.router,
    logging_changes.router,
    metric_history.router,
    monitoring.router,
    usage_associations.router,
    usage_history.router,
)

# (router, fixed validation message or None), in route-matching order.
ROUTERS: tuple[tuple[APIRouter, str | None], ...] = (
    (activity.router, None),
    (administration.router, administration.INPUT_ERROR),
    (alerts.router, alerts.INPUT_ERROR),
    (job_notices.router, job_notices.INPUT_ERROR),
    (certificate_notices.router, certificate_notices.INPUT_ERROR),
    (notice_archives.router, notice_archives.INPUT_ERROR),
    (incidents.router, None),
    (health.router, None),
    (auth.router, None),
    (content.router, None),
    (reverse_references.router, reverse_references.INPUT_ERROR),
    (directory.router, directory.INPUT_ERROR),
    (operations.router, operations.INPUT_ERROR),
    (performance.router, performance.INPUT_ERROR),
    (cohort_probes.router, cohort_probes.INPUT_ERROR),
    (data_validation.router, data_validation.INPUT_ERROR),
    (group_sharing.router, group_sharing.INPUT_ERROR),
    (inventory.router, None),
    (monitoring.router, monitoring.INPUT_ERROR),
    (log_settings.router, log_settings.INPUT_ERROR),
    (log_debug.router, log_debug.INPUT_ERROR),
    (metric_history.router, metric_history.INPUT_ERROR),
    (logging_changes.router, logging_changes.INPUT_ERROR),
    (usage_associations.router, usage_associations.INPUT_ERROR),
    (database_metrics.router, database_metrics.INPUT_ERROR),
    (host_metrics.router, host_metrics.INPUT_ERROR),
    (investigations.router, investigations.INPUT_ERROR),
    (people_admin.router, None),
    (setup.router, None),
    (usage_history.router, usage_history.INPUT_ERROR),
)

__all__ = ["ROUTERS"]
