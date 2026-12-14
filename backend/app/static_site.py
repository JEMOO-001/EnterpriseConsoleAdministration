"""Serve the built frontend (frontend/dist) from the backend, for production run mode.

One process and one port then carry both the pages and the API, so a team needs a single
HTTPS address. Only files inside the dist folder are ever read, `/api/...` is never answered
with a page, and every other path falls back to index.html so the client-side router works.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
IMMUTABLE = "public, max-age=31536000, immutable"


class FrontendNotBuilt(RuntimeError):
    pass


def mount_frontend(app: FastAPI, dist: Path | None = None) -> None:
    """Add the page routes. Call after every API router so the API always wins."""
    root = (dist or DIST).resolve()
    index = root / "index.html"
    if not index.is_file():
        raise FrontendNotBuilt("The frontend is not built. Run `npm run build` in frontend/ first.")

    @app.get("/{path:path}", include_in_schema=False)
    async def page(path: str, request: Request) -> Response:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not found.")
        candidate = (root / path).resolve() if path else index
        if candidate != index and candidate.is_relative_to(root) and candidate.is_file():
            # Vite names built assets by content hash, so they can be cached for good.
            headers = {"Cache-Control": IMMUTABLE} if candidate.parent.name == "assets" else {}
            return FileResponse(candidate, headers=headers)
        # An unknown file name (a dotted path) is a missing file, not a page to route to.
        if "." in path.rsplit("/", 1)[-1]:
            raise HTTPException(404, "Not found.")
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
