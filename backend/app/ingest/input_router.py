from dataclasses import dataclass

from app.compat import StrEnum
from app.models.item import Item


class InputKind(StrEnum):
    url = "url"
    file = "file"
    text = "text"


@dataclass(frozen=True)
class InputRoute:
    kind: InputKind
    url: str | None = None
    payload_path: str | None = None
    text: str | None = None


class InputRouter:
    def route(self, item: Item) -> InputRoute:
        if item.original_url:
            return InputRoute(kind=InputKind.url, url=item.original_url)
        if item.payload_path:
            return InputRoute(kind=InputKind.file, payload_path=item.payload_path)
        if item.text:
            return InputRoute(kind=InputKind.text, text=item.text)
        if item.note:
            return InputRoute(kind=InputKind.text, text=item.note)
        return InputRoute(kind=InputKind.text, text=None)
