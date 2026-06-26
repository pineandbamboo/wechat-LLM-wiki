from app.models.item import ItemStatus
from app.repositories.items import ItemRepository


def test_item_repository_create_update_get_list(isolated_app):
    repo = ItemRepository()

    item = repo.create(
        "https://example.com/post",
        text=None,
        note="save this",
        tags=["ai", "wiki"],
        source_hint="web",
        payload_path="tests/fixtures/source.html",
    )

    assert item.status == ItemStatus.received.value
    assert item.original_url == "https://example.com/post"
    assert item.source_hint == "web"
    assert item.payload_path == "tests/fixtures/source.html"
    assert item.tags == ["ai", "wiki"]
    assert item.weknora_sync_status == "pending"

    updated = repo.update(item.id, status=ItemStatus.identified.value, platform="web")
    assert updated.status == ItemStatus.identified.value
    assert repo.get(item.id).platform == "web"
    assert repo.list()[0].id == item.id
