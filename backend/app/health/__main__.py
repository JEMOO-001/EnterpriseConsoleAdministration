"""Run one read-only health cycle from the command line."""

import asyncio

from app.main import create_app


async def main() -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        result = await app.state.health_service.overview()
        print(result.model_dump_json(indent=2))


asyncio.run(main())
