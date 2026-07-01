from app.ingest.file_classifier import FileClassifier
from app.models.item import MediaType, Platform


def test_file_classifier_detects_pdf_by_magic_bytes(tmp_path):
    path = tmp_path / "upload.bin"
    path.write_bytes(b"%PDF-1.7\nbody")

    result = FileClassifier().classify_path(path)

    assert result.platform == Platform.pdf
    assert result.media_type == MediaType.pdf
    assert result.mime_type == "application/pdf"
    assert result.extension == ".pdf"


def test_file_classifier_detects_docx_by_extension(tmp_path):
    path = tmp_path / "notes.docx"
    path.write_bytes(b"PK\x03\x04")

    result = FileClassifier().classify_path(path)

    assert result.platform == Platform.document
    assert result.media_type == MediaType.document
    assert result.mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert result.extension == ".docx"


def test_file_classifier_marks_unknown_as_document(tmp_path):
    path = tmp_path / "archive.unknown"
    path.write_bytes(b"data")

    result = FileClassifier().classify_path(path)

    assert result.platform == Platform.document
    assert result.media_type == MediaType.document
    assert result.mime_type == "application/octet-stream"
    assert result.extension == ".unknown"
