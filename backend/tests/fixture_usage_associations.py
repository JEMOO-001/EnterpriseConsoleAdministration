"""Fixed synthetic declarations for the local fixture, never discovered or historical relations."""

from app.monitoring.metrics.metric_collector_models import MetricCollectionPlan
from app.monitoring.usage.usage_association_config import ConfiguredUsageResourceAssociation
from tests.fixture_database_metrics import COMPLETE
from tests.fixture_host_metrics import COMPLETE_SOURCE
from tests.fixture_usage_comparison import COMPARISON_RESOURCE
from tests.inventory_fixture import SERVER

USAGE_ASSOCIATIONS_FIXTURE_LABEL = (
    "Synthetic configured resource associations — no verified or historical dependency"
)
DEFAULT_RESOURCE = "services/Maps/Parcels.MapServer"


def usage_association_configuration(enabled: bool) -> list[ConfiguredUsageResourceAssociation]:
    if not enabled:
        return []
    return [
        ConfiguredUsageResourceAssociation(
            server_source=SERVER["key"],
            resource_uri=resource,
            metrics=(
                MetricCollectionPlan(kind="database", source=COMPLETE),
                MetricCollectionPlan(kind="host", source=COMPLETE_SOURCE),
            ),
        )
        for resource in (DEFAULT_RESOURCE, COMPARISON_RESOURCE)
    ]
