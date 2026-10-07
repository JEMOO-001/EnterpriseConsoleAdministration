from fastapi import Request

from app.health.service import HealthService


def get_health_service(request: Request) -> HealthService:
    return request.app.state.health_service
