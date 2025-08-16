from paper_analysis_app.a2a_server import _extract_text_from_a2a_message
from paper_analysis_app.a2a_server import build_fastapi_app


class _Root:
    def __init__(self, text: str | None):
        self.text = text


class _Part:
    def __init__(self, text: str | None):
        self.root = _Root(text)


class _Message:
    def __init__(self, parts):
        self.parts = parts


def test_extract_text_from_a2a_message_concatenates_text_parts():
    msg = _Message(parts=[_Part("hello"), _Part("world")])
    assert _extract_text_from_a2a_message(msg) == "hello\nworld"


def test_extract_text_from_a2a_message_ignores_empty_text():
    msg = _Message(parts=[_Part(""), _Part(None), _Part("ok")])
    assert _extract_text_from_a2a_message(msg) == "ok"


def test_build_fastapi_app_mounts_a2a_routes_and_exposes_executor():
    from a2a.server.agent_execution import AgentExecutor

    app = build_fastapi_app(host="127.0.0.1", port=8072, mount_path="/a2a/v1")

    assert hasattr(app.state, "a2a_agent_card")
    assert hasattr(app.state, "a2a_executor")
    assert isinstance(app.state.a2a_executor, AgentExecutor)

    # FastAPI exposes mounts as routes; verify the mount path exists.
    assert any(getattr(route, "path", None) == "/a2a/v1" for route in app.routes)
