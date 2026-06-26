from app.utils.slug import make_slug
from app.utils.hash import sha256_text

def test_slug():
    assert make_slug("LLM Wiki 搭建教程")

def test_hash():
    assert sha256_text("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
