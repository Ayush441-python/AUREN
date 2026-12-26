from backend.app.services.analytics import generate_report_narrative
from engine import report as report_engine


class FakeResponse:
    def __init__(self, *, status_code: int, body: dict, text: str = ""):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self._body = body
        self.text = text
        self.reason = "OK" if self.ok else "Bad Request"

    def json(self):
        return self._body


def test_generated_report_keeps_the_requested_model_when_it_succeeds(monkeypatch):
    """The provenance fix must preserve the normal, non-fallback response."""
    requested_model = "openai/gpt-oss-120b"
    response = FakeResponse(
        status_code=200,
        body={
            "model": requested_model,
            "choices": [
                {"message": {"content": "A primary-model report."}}
            ],
        },
    )
    monkeypatch.setattr(report_engine.requests, "post", lambda *args, **kwargs: response)

    result = generate_report_narrative(
        {"score": 40},
        requested_model,
        "https://api.groq.com/openai/v1",
        "offline-dummy-key",
    )

    assert result["report"] == "A primary-model report."
    assert result["model"] == requested_model


def test_generated_report_uses_the_successful_provider_model(monkeypatch):
    """A successful Groq fallback must not be labeled as the rejected model."""
    requested_model = "openai/gpt-oss-120b"
    fallback_model = "llama-3.3-70b-versatile"
    responses = [
        FakeResponse(status_code=400, body={}, text="requested model rejected"),
        FakeResponse(
            status_code=200,
            body={
                "model": fallback_model,
                "choices": [
                    {"message": {"content": "A deterministic fallback report."}}
                ],
            },
        ),
    ]
    sent_models = []

    def fake_post(*args, **kwargs):
        sent_models.append(kwargs["json"]["model"])
        return responses.pop(0)

    monkeypatch.setattr(report_engine.requests, "post", fake_post)

    result = generate_report_narrative(
        {"score": 40},
        requested_model,
        "https://api.groq.com/openai/v1",
        "offline-dummy-key",
    )

    assert sent_models == [requested_model, fallback_model]
    assert result["report"] == "A deterministic fallback report."
    assert result["model"] == fallback_model
