import os

# Set before copilot.main is imported: it builds a module-level app.
os.environ.setdefault("COPILOT_DB", os.path.join(os.path.dirname(__file__), ".import-only.sqlite"))
os.environ["FAKE_TOKEN_DELAY_MS"] = "0"
os.environ["LLM_PROVIDER"] = "fake"

import httpx  # noqa: E402
import pytest  # noqa: E402

from copilot.db import DB  # noqa: E402
from copilot.llm import FakeLLM  # noqa: E402
from copilot.main import create_app  # noqa: E402
from copilot.platform_client import PlatformClient  # noqa: E402
from evals.sse import parse_sse  # noqa: E402
from mock_platform.main import create_app as create_mock  # noqa: E402


class Chat:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def post(self, **body):
        r = await self.client.post("/api/chat", json=body)
        return r.status_code, (parse_sse(r.text) if r.status_code == 200 else r.json())


@pytest.fixture
async def env(tmp_path):
    db = DB(str(tmp_path / "t.sqlite"))
    mock = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_mock()), base_url="http://mock")
    app = create_app(db=db, llm=FakeLLM(), platform=PlatformClient(client=mock))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://copilot") as client:
        yield Chat(client), client, db
    await mock.aclose()
