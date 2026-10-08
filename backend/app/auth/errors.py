class ConsoleAuthError(Exception):
    """A safe Console sign-in or request-guard failure with its HTTP status."""

    def __init__(self, status: int, code: str, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retry_after = retry_after


def csrf_rejected() -> ConsoleAuthError:
    return ConsoleAuthError(
        403, "CSRF_REJECTED", "The Console session check failed. Reload the session and try again."
    )


def sign_in_required() -> ConsoleAuthError:
    return ConsoleAuthError(403, "SIGN_IN_REQUIRED", "Sign in with a Portal account to use this view.")


def invalid_input(message: str) -> ConsoleAuthError:
    return ConsoleAuthError(422, "INVALID_INPUT", message)
