import asyncio
import os
import sys
from pathlib import Path

import httpx
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


class SyncASGIClient:
    """Synchronous wrapper over httpx.AsyncClient + ASGITransport (avoids Starlette TestClient/httpx0.29 portal hang)."""

    def __init__(self, app):
        self.app = app
        self._runner = asyncio.Runner()
        self._lifespan_cm = None
        self._client = None

    def __enter__(self):
        async def _start():
            self._lifespan_cm = self.app.router.lifespan_context(self.app)
            await self._lifespan_cm.__aenter__()
            self._client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app),
                base_url="http://testserver",
            )
            await self._client.__aenter__()

        self._runner.run(_start())
        return self

    def __exit__(self, exc_type, exc, tb):
        async def _stop():
            if self._client is not None:
                await self._client.__aexit__(exc_type, exc, tb)
            if self._lifespan_cm is not None:
                await self._lifespan_cm.__aexit__(exc_type, exc, tb)

        try:
            self._runner.run(_stop())
        finally:
            self._runner.close()

    def request(self, method: str, url: str, **kwargs):
        return self._runner.run(self._client.request(method, url, **kwargs))

    def get(self, url: str, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs):
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs):
        return self.request("PUT", url, **kwargs)

    def delete(self, url: str, **kwargs):
        return self.request("DELETE", url, **kwargs)


@pytest.fixture(scope="session")
def test_client(tmp_path_factory):
    db_file = tmp_path_factory.mktemp("db") / "test_pharmacy.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["ENABLE_SCHEDULER"] = "false"
    os.environ["AUTO_SEED_ON_STARTUP"] = "true"

    from app.main import app

    with SyncASGIClient(app) as client:
        yield client


def auth_headers(client, username: str, password: str) -> dict[str, str]:
    res = client.post("/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
