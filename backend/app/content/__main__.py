import asyncio
import ssl

import httpx

from app.clients.sharing import SharingClient
from app.content.extractor import ReferenceExtractor
from app.content.service import ContentService
from app.core.config import Settings


async def main():
    settings = Settings()
    async with httpx.AsyncClient(
        timeout=settings.probe_timeout_seconds,
        verify=ssl.create_default_context(cafile=settings.ca_bundle or None),
        follow_redirects=False,
    ) as http:
        content = ContentService(
            SharingClient(http, settings.portal_url, settings.portal_token),
            ReferenceExtractor(settings.portal_url),
        )
        page = await content.search("", 1, 5, "", "", "")
        print(page.model_dump_json())


asyncio.run(main())
