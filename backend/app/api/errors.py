from fastapi import APIRouter, FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def register_input_errors(app: FastAPI, *routers: tuple[APIRouter, str]) -> None:
    """Validation errors on the given routers use the safe {detail, code} shape with a fixed
    message: submitted values and validator messages are never echoed. Other routes keep
    FastAPI's default response."""
    messages = {route.path: message for router, message in routers for route in router.routes}

    @app.exception_handler(RequestValidationError)
    async def input_error(request: Request, exc: RequestValidationError):
        message = messages.get(getattr(request.scope.get("route"), "path", None))
        if message is None:
            return await request_validation_exception_handler(request, exc)
        return JSONResponse(status_code=422, content={"detail": message, "code": "INVALID_INPUT"})
