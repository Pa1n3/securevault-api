"""Note ownership. Reaching another user's note by its id is an IDOR attack."""
import pytest


@pytest.fixture
def alices_note(client, alice):
    response = client.post("/notes/", headers=alice, json={"title": "Secret", "content": "alice only"})
    assert response.status_code == 200
    return response.json()["id"]


def assert_note_unchanged(client, headers, note_id):
    note = client.get(f"/notes/{note_id}", headers=headers).json()
    assert (note["title"], note["content"]) == ("Secret", "alice only")


def test_owner_can_read_update_and_delete(client, alice, alices_note):
    url = f"/notes/{alices_note}"
    assert_note_unchanged(client, alice, alices_note)

    changes = {"title": "New", "content": "new text", "is_private": False}
    assert client.put(url, headers=alice, json=changes).status_code == 200
    assert client.get(url, headers=alice).json()["title"] == "New"

    assert client.delete(url, headers=alice).status_code == 200
    assert client.get(url, headers=alice).status_code == 404


@pytest.mark.parametrize("change", [{"title": "New"}, {"content": "new text"}, {"is_private": False}])
def test_updating_one_field_keeps_the_others(client, alice, alices_note, change):
    url = f"/notes/{alices_note}"
    before = client.get(url, headers=alice).json()

    assert client.put(url, headers=alice, json=change).status_code == 200
    assert client.get(url, headers=alice).json() == {**before, **change}


def test_other_user_cannot_read_note(client, bob, alices_note):
    response = client.get(f"/notes/{alices_note}", headers=bob)

    # 404 rather than 403, so bob does not even learn that the note exists.
    assert response.status_code == 404
    assert "alice only" not in response.text


def test_other_user_cannot_update_note(client, alice, bob, alices_note):
    changes = {"title": "Hacked", "content": "hacked", "is_private": False}

    assert client.put(f"/notes/{alices_note}", headers=bob, json=changes).status_code == 404
    assert_note_unchanged(client, alice, alices_note)


def test_other_user_cannot_delete_note(client, alice, bob, alices_note):
    assert client.delete(f"/notes/{alices_note}", headers=bob).status_code == 404
    assert_note_unchanged(client, alice, alices_note)


def test_deleting_a_missing_note_returns_404(client, alice):
    assert client.delete("/notes/999", headers=alice).status_code == 404


def test_title_length_limit(client, alice, alices_note):
    note = {"title": "t" * 200, "content": "text"}
    assert client.post("/notes/", headers=alice, json=note).status_code == 200

    too_long = {"title": "t" * 201, "content": "text"}
    assert client.post("/notes/", headers=alice, json=too_long).status_code == 422
    assert client.put(f"/notes/{alices_note}", headers=alice, json=too_long).status_code == 422


def test_list_only_shows_own_notes(client, alice, bob, alices_note):
    assert len(client.get("/notes/", headers=alice).json()) == 1
    assert client.get("/notes/", headers=bob).json() == []


def test_sql_in_a_note_is_stored_as_text(client, alice):
    payload = "'); DROP TABLE notes; --"
    note_id = client.post("/notes/", headers=alice, json={"title": payload, "content": payload}).json()["id"]

    assert client.get(f"/notes/{note_id}", headers=alice).json()["title"] == payload
