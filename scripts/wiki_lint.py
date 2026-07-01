#!/usr/bin/env python3
import argparse
import re
from datetime import datetime, timezone
from pathlib import Path
import yaml

RE_WIKILINK = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")


def read_frontmatter(path: Path):
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None, text
    try:
        return yaml.safe_load(parts[1]) or {}, parts[2]
    except Exception:
        return None, text


def is_template_path(path: Path, wiki: Path) -> bool:
    try:
        return "templates" in path.relative_to(wiki).parts
    except ValueError:
        return False


def wikilink_scan_body(fm: dict, body: str) -> str:
    if fm.get("type") != "source":
        return body
    start = body.find("\n## Extracted Content")
    if start == -1:
        return body
    next_section = body.find("\n## Transcript", start + 1)
    if next_section == -1:
        next_section = body.find("\n## Images / Assets", start + 1)
    if next_section == -1:
        next_section = body.find("\n## Concepts Extracted", start + 1)
    if next_section == -1:
        return body[:start]
    return body[:start] + body[next_section:]


def append_log(root: Path, status: str, message: str) -> None:
    log_path = root / "wiki" / "log.md"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if not log_path.exists():
        log_path.write_text("---\ntype: system-log\ngraph-excluded: true\n---\n# Log\n", encoding="utf-8")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with log_path.open("a", encoding="utf-8") as f:
        f.write(f"\n{now} | lint | system | {status} | {message}\n")


def collect_issues(root: Path):
    wiki = root / "wiki"
    issues = []
    files = list(wiki.rglob("*.md")) if wiki.exists() else []
    slugs = {p.stem for p in files}
    for p in files:
        fm, body = read_frontmatter(p)
        if fm is None:
            issues.append(("frontmatter", p, "missing or invalid YAML frontmatter"))
            continue
        if "type" not in fm:
            issues.append(("frontmatter", p, "missing type"))
        if is_template_path(p, wiki):
            continue
        if len(body.strip()) < 100 and p.name not in {"log.md", "QUESTIONS.md"}:
            issues.append(("stub", p, "body shorter than 100 chars"))
        for link in RE_WIKILINK.findall(wikilink_scan_body(fm, body)):
            if link not in slugs:
                issues.append(("broken-wikilink", p, f"missing target [[{link}]]"))
        if fm.get("type") == "source":
            for key in ["source_url", "raw_path", "raw_sha256", "platform", "collected_at"]:
                if not fm.get(key):
                    issues.append(("source-schema", p, f"missing {key}"))
            raw_path = fm.get("raw_path")
            if raw_path and not Path(raw_path).exists():
                # Allow relative to root.
                if not (root / raw_path).exists():
                    issues.append(("raw-path", p, f"raw_path not found: {raw_path}"))
    return files, issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="knowledge-base")
    args = ap.parse_args()
    root = Path(args.root)
    outputs = root / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)
    files, issues = collect_issues(root)

    report = ["---", "type: lint-report", "graph-excluded: true", "---", "# Wiki Lint Report", "", f"Generated: {datetime.now(timezone.utc).isoformat()}", "", f"Files checked: {len(files)}", f"Issues: {len(issues)}", "", "## Issues", ""]
    if not issues:
        report.append("No issues found.")
    else:
        for kind, p, msg in issues:
            report.append(f"- **{kind}** `{p}`: {msg}")
    out = outputs / f"lint-{datetime.now().strftime('%Y-%m-%d')}.md"
    out.write_text("\n".join(report), encoding="utf-8")
    append_log(root, "completed", f"output={out.as_posix()} issues={len(issues)}")
    print(f"Wrote {out}. Issues: {len(issues)}")

if __name__ == "__main__":
    main()
