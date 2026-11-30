import pytest
from fastapi.testclient import TestClient

from mock import techwolf_api
from mock.sign import new_keypair
from receiver.app import create_app
from receiver.client import SkillEngineClient
from receiver.config import Settings


@pytest.fixture
def keys():
    return new_keypair()


@pytest.fixture
def env(tmp_path, keys):
    sk, pk_hex = keys
    settings = Settings(public_keys=[pk_hex], tenant="acme", region="eu3",
                        client_id="id", client_secret="secret",
                        api_base_url="http://testserver", token_url="http://testserver/oauth/token",
                        db_path=str(tmp_path / "t.db"))
    techwolf_api.CALLS.clear()
    api = TestClient(techwolf_api.app)
    app = create_app(settings, SkillEngineClient(settings, http=api), run_worker=False)

    def drain():
        q = app.state.queue
        while not q.empty():
            app.state.process(q.get())

    return TestClient(app), app, sk, drain
