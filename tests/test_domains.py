from app.api.wiki import list_domains
from app.core.config import settings
from app.wiki.domains import (
    INBOX_DOMAIN,
    configured_domains,
    domain_names,
    is_valid_domain,
    resolve_domain_tag,
)


def test_configured_domains_parses_pairs_and_appends_inbox(monkeypatch):
    monkeypatch.setattr(settings, "wiki_domains", "finance:金融投资, tech:技术")
    names = domain_names()
    assert names == ["finance", "tech", INBOX_DOMAIN]
    domains = configured_domains()
    assert domains[0].description == "金融投资"
    assert domains[-1].name == INBOX_DOMAIN


def test_configured_domains_drops_malformed_and_reserved_entries(monkeypatch):
    monkeypatch.setattr(settings, "wiki_domains", "Bad Domain!:x, inbox:override, ,finance:ok")
    assert domain_names() == ["finance", INBOX_DOMAIN]


def test_empty_vocabulary_disables_domain_layer(monkeypatch):
    monkeypatch.setattr(settings, "wiki_domains", "")
    assert domain_names() == [INBOX_DOMAIN]


def test_domain_without_description_uses_name(monkeypatch):
    monkeypatch.setattr(settings, "wiki_domains", "tech")
    assert configured_domains()[0].description == "tech"


def test_is_valid_domain(monkeypatch):
    monkeypatch.setattr(settings, "wiki_domains", "finance:金融")
    assert is_valid_domain("finance")
    assert is_valid_domain(INBOX_DOMAIN)
    assert not is_valid_domain("unknown")
    assert not is_valid_domain(None)


def test_resolve_domain_tag_variants(monkeypatch):
    monkeypatch.setattr(settings, "wiki_domains", "finance:金融, tech:技术")
    assert resolve_domain_tag(["domain/finance"]) == "finance"
    assert resolve_domain_tag(["domain:tech"]) == "tech"
    assert resolve_domain_tag(["Finance"]) == "finance"
    assert resolve_domain_tag(["ai", "投研"]) is None
    assert resolve_domain_tag(["domain/unknown"]) is None
    assert resolve_domain_tag(None) is None
    assert resolve_domain_tag(["inbox"]) == INBOX_DOMAIN


def test_list_domains_endpoint_exposes_vocabulary(monkeypatch):
    monkeypatch.setattr(settings, "wiki_domains", "finance:金融")
    payload = list_domains()
    assert payload["domains"] == [
        {"name": "finance", "description": "金融"},
        {"name": INBOX_DOMAIN, "description": "未归域内容的收件箱，等待人工一键归域"},
    ]
