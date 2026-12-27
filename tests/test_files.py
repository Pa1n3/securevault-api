"""File upload rules."""
import re

import pytest
from starlette.datastructures import UploadFile

from app.routers import files

FIVE_MB = 5 * 1024 * 1024


@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    """Send uploads to a temporary folder."""
    folder = tmp_path / "uploads"
    folder.mkdir()
    monkeypatch.setattr(files, "UPLOAD_DIR", str(folder))
    return folder


def upload(client, headers, name, content=b"hello"):
    return client.post("/files/upload", headers=headers, files={"file": (name, content)})


def test_upload_is_saved_under_a_random_name(client, alice, upload_dir):
    response = upload(client, alice, "report.txt")

    assert response.status_code == 200
    saved_as = response.json()["saved_as"]
    assert re.fullmatch(r"[0-9a-f]{32}\.txt", saved_as)
    assert (upload_dir / saved_as).read_bytes() == b"hello"


def test_upload_creates_the_folder_if_missing(client, alice, upload_dir):
    # A fresh clone has no uploads folder, because git ignores it.
    upload_dir.rmdir()

    assert upload(client, alice, "report.txt").status_code == 200
    assert len(list(upload_dir.iterdir())) == 1


@pytest.mark.parametrize("name", ["shell.php", "script.py", "photo.jpg.exe", "no_extension"])
def test_other_extensions_are_rejected(client, alice, upload_dir, name):
    assert upload(client, alice, name).status_code == 400
    assert list(upload_dir.iterdir()) == []


@pytest.mark.parametrize("name, content", [
    ("photo.jpg", b"\xff\xd8\xff\xe0 rest of the image"),
    ("photo.JPEG", b"\xff\xd8\xff\xe0 rest of the image"),
    ("image.png", b"\x89PNG\r\n\x1a\n rest of the image"),
    ("report.pdf", b"%PDF-1.7 rest of the document"),
    ("notes.txt", "გამარჯობა".encode("utf-8")),
])
def test_content_matching_the_extension_is_accepted(client, alice, name, content):
    assert upload(client, alice, name, content).status_code == 200


@pytest.mark.parametrize("name, content", [
    ("photo.jpg", b"<?php system($_GET['c']); ?>"),
    ("image.png", b"\xff\xd8\xff\xe0 this is a jpeg"),
    ("report.pdf", b"MZ\x90\x00 windows program"),
    ("notes.txt", b"MZ\x90\x00 windows program"),
    ("notes.txt", b"\x7fELF\x02\x01\x01\x00 linux program"),
    ("empty.png", b""),
])
def test_content_not_matching_the_extension_is_rejected(client, alice, upload_dir, name, content):
    assert upload(client, alice, name, content).status_code == 400
    assert list(upload_dir.iterdir()) == []


def test_only_the_allowed_size_is_read_into_memory(client, alice, monkeypatch):
    sizes_requested = []
    real_read = UploadFile.read

    async def recording_read(self, size=-1):
        sizes_requested.append(size)
        return await real_read(self, size)

    monkeypatch.setattr(UploadFile, "read", recording_read)
    upload(client, alice, "report.txt")

    assert sizes_requested == [FIVE_MB + 1]


def test_path_in_filename_cannot_escape_the_folder(client, alice, upload_dir):
    assert upload(client, alice, "../../escaped.txt").status_code == 200

    assert len(list(upload_dir.iterdir())) == 1
    assert list(upload_dir.parent.rglob("escaped.txt")) == []


@pytest.mark.parametrize("name", ["a" * 252 + ".txt", "a\x00b.txt"], ids=["too long", "null"])
def test_filename_the_database_cannot_store_is_rejected(client, alice, upload_dir, name):
    # Built by hand, because the test client would escape the null character.
    body = (
        b'--x\r\nContent-Disposition: form-data; name="file"; filename="' + name.encode()
        + b'"\r\n\r\nhello\r\n--x--\r\n'
    )
    headers = {**alice, "Content-Type": "multipart/form-data; boundary=x"}

    assert client.post("/files/upload", headers=headers, content=body).status_code == 400
    assert list(upload_dir.iterdir()) == []


def test_five_mb_is_allowed(client, alice):
    assert upload(client, alice, "big.txt", b"x" * FIVE_MB).status_code == 200


def test_over_five_mb_is_rejected(client, alice, upload_dir):
    assert upload(client, alice, "big.txt", b"x" * (FIVE_MB + 1)).status_code == 400
    assert list(upload_dir.iterdir()) == []


def test_upload_requires_login(client):
    assert upload(client, {}, "report.txt").status_code == 401


def test_list_only_shows_own_files(client, alice, bob):
    upload(client, alice, "alice.txt")

    assert [f["filename"] for f in client.get("/files/", headers=alice).json()] == ["alice.txt"]
    assert client.get("/files/", headers=bob).json() == []
