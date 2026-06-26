from app.models.input_event import InputEvent
from app.models.item import CreateItemRequest


REQUIRED_INPUT_EVENT_FIELDS = {
    "url",
    "text",
    "payload_path",
    "note",
    "tags",
    "source_hint",
    "process_now",
}


def test_input_event_schema_fields_and_defaults_are_stable():
    assert REQUIRED_INPUT_EVENT_FIELDS.issubset(InputEvent.model_fields.keys())

    event = InputEvent.model_validate({"url": "https://example.test/a"})
    assert str(event.url) == "https://example.test/a"
    assert event.text is None
    assert event.payload_path is None
    assert event.note is None
    assert event.tags == []
    assert event.source_hint is None
    assert event.process_now is True


def test_create_item_request_preserves_input_event_contract():
    payload = CreateItemRequest.model_validate(
        {
            "url": "https://example.test/a",
            "note": "save this",
            "tags": ["contract"],
            "source_hint": "web",
            "payload_path": "tests/fixtures/source.html",
            "process_now": False,
        }
    )

    assert isinstance(payload, InputEvent)
    assert str(payload.url) == "https://example.test/a"
    assert payload.note == "save this"
    assert payload.tags == ["contract"]
    assert payload.source_hint == "web"
    assert payload.payload_path == "tests/fixtures/source.html"
    assert payload.process_now is False
