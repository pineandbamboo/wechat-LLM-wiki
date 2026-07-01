import sys
import types

from app.services.markitdown_converter import MarkItDownConverter


class FakeResult:
    text_content = "converted body"
    title = "Converted"


class FakeMarkItDown:
    def convert(self, path: str) -> FakeResult:
        print("font warning", file=sys.stderr)
        print("font warning", file=sys.stderr)
        print("layout warning", file=sys.stderr)
        return FakeResult()


def test_markitdown_converter_captures_and_deduplicates_stderr(monkeypatch, tmp_path):
    module = types.SimpleNamespace(MarkItDown=FakeMarkItDown)
    monkeypatch.setitem(sys.modules, "markitdown", module)
    path = tmp_path / "fixture.pdf"
    path.write_bytes(b"%PDF-1.4\n")

    result = MarkItDownConverter().convert(path)

    assert result.text == "converted body"
    assert result.metadata["title"] == "Converted"
    assert result.warnings == [
        "converter stderr: font warning",
        "converter stderr: layout warning",
    ]
