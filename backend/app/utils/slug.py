from slugify import slugify

def make_slug(text: str | None, fallback: str = "untitled", max_length: int = 80) -> str:
    base = slugify(text or fallback, lowercase=True, separator="-")
    base = base.strip("-") or fallback
    return base[:max_length].strip("-")
