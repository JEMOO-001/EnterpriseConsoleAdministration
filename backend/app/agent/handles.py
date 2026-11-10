"""Optional system-wide open-handle count as one independent point observation."""

from .models import U32_MAX, IssueCode, SystemHandleMeasurement, issues
from .native_handles import NativeSystemHandleDriver, SystemHandleDriver


def _dword(value: object) -> bool:
    # Exactly int: bool, float and int-like objects are refused.
    return type(value) is int and 0 <= value <= U32_MAX


class SystemHandleReader:
    """No baseline or history: each read stands alone and failure never affects other evidence."""

    def __init__(self, driver: SystemHandleDriver | None = None) -> None:
        self._driver = driver or NativeSystemHandleDriver()

    def read(self) -> SystemHandleMeasurement:
        if not self._driver.supported:
            return self._unavailable(IssueCode.PLATFORM_UNSUPPORTED)
        try:
            count = self._driver.handle_count()
        except Exception:
            return self._unavailable(IssueCode.SOURCE_UNAVAILABLE)
        if not _dword(count):
            return self._unavailable(IssueCode.INVALID_HANDLE_SAMPLE)
        return SystemHandleMeasurement(completeness="complete", handle_count=count)

    @staticmethod
    def _unavailable(code: IssueCode) -> SystemHandleMeasurement:
        return SystemHandleMeasurement(completeness="unavailable", issues=issues(code))
