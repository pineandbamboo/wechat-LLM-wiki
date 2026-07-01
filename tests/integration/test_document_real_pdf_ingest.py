from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


def _write_minimal_pdf(path: Path) -> None:
    stream = (
        b"BT /F1 24 Tf 72 720 Td (P1.3 Real PDF Integration Test) Tj "
        b"0 -36 Td (MarkItDown extracted this text.) Tj ET"
    )
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"5 0 obj\n<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream\nendobj\n",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode())
    path.write_bytes(pdf)


def test_real_pdf_ingest_via_fastapi(isolated_app, tmp_path):
    pdf_path = tmp_path / "real.pdf"
    _write_minimal_pdf(pdf_path)

    with TestClient(app) as client:
        response = client.post(
            "/ingest",
            json={
                "payload_path": pdf_path.as_posix(),
                "note": "real pdf integration",
                "tags": ["pdf", "integration"],
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "synced"
    assert payload["platform"] == "pdf"
    assert payload["media_type"] == "pdf"
    assert payload["weknora_sync_status"] == "skipped"

    source_text = Path(payload["source_page_path"]).read_text(encoding="utf-8")
    assert "P1.3 Real PDF Integration Test" in source_text
    assert "MarkItDown extracted this text." in source_text
