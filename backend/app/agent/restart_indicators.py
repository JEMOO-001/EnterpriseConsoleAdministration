"""Optional fixed restart-indicator presence checks; each check fails independently."""

from .models import (
    RESTART_INDICATORS,
    IssueCode,
    RestartIndicatorMeasurement,
    RestartIndicatorName,
    RestartIndicatorObservation,
    issues,
    restart_completeness,
)
from .native_restart_indicators import NativeRestartIndicatorDriver, RegistryProbe, RestartIndicatorDriver


class RestartIndicatorReader:
    """No baseline or history. The checks run sequentially inside one agent sample; they are
    separate observations, not an atomic registry snapshot."""

    def __init__(self, driver: RestartIndicatorDriver | None = None) -> None:
        self._driver = driver or NativeRestartIndicatorDriver()

    def read(self) -> RestartIndicatorMeasurement:
        if not self._driver.supported:
            indicators = tuple(
                self._unknown(name, IssueCode.PLATFORM_UNSUPPORTED) for name in RESTART_INDICATORS
            )
        else:
            indicators = tuple(self._check(name) for name in RESTART_INDICATORS)
        return RestartIndicatorMeasurement(
            completeness=restart_completeness(indicators), indicators=indicators
        )

    def _check(self, name: RestartIndicatorName) -> RestartIndicatorObservation:
        try:
            probe = self._driver.probe(name)
        except Exception:
            return self._unknown(name, IssueCode.SOURCE_UNAVAILABLE)
        if type(probe) is not RegistryProbe:
            return self._unknown(name, IssueCode.INVALID_RESTART_INDICATOR_SAMPLE)
        if probe is RegistryProbe.DENIED:
            return self._unknown(name, IssueCode.RESTART_INDICATOR_ACCESS_DENIED)
        state = "observed" if probe is RegistryProbe.PRESENT else "not_observed"
        return RestartIndicatorObservation(completeness="complete", indicator=name, state=state)

    @staticmethod
    def _unknown(name: RestartIndicatorName, code: IssueCode) -> RestartIndicatorObservation:
        return RestartIndicatorObservation(
            completeness="unavailable", indicator=name, state="unknown", issues=issues(code)
        )
