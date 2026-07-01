from app.ingest.input_router import InputKind, InputRouter
from app.models.item import Item


def _item(**fields) -> Item:
    base = {
        "id": "item-1",
        "status": "received",
        "created_at": "2026-06-26T00:00:00+00:00",
        "updated_at": "2026-06-26T00:00:00+00:00",
    }
    base.update(fields)
    return Item(**base)


def test_input_router_dispatches_payload_path_as_file():
    route = InputRouter().route(_item(payload_path="/tmp/report.pdf"))

    assert route.kind == InputKind.file
    assert route.payload_path == "/tmp/report.pdf"


def test_input_router_dispatches_url_before_text_note():
    route = InputRouter().route(_item(original_url="https://example.com/report.pdf", note="saved"))

    assert route.kind == InputKind.url
    assert route.url == "https://example.com/report.pdf"


def test_input_router_dispatches_text_without_url_or_file():
    route = InputRouter().route(_item(note="plain note"))

    assert route.kind == InputKind.text
    assert route.text == "plain note"
