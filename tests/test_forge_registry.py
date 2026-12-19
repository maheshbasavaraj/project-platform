"""Game Forge: SQLite registry of truth, search/sort/pagination, delete flow."""

from __future__ import annotations

import os
import time

from test_forge_helpers import SAMPLE_HTML, ForgeEnv, forge, wait_job  # noqa: F401


def _names(body):
    return [g["name"] for g in body["games"]]


def test_registry_is_reconciled_with_disk(forge: ForgeEnv):
    with forge.client() as client:
        first = client.get("/api/games").json()
        assert first["total"] == 2
        assert sorted(_names(first)) == ["alpha", "beta"]

        # an orphan file is adopted by the registry
        (forge.games / "gamma.html").write_text(SAMPLE_HTML, encoding="utf-8")
        second = client.get("/api/games").json()
        assert second["total"] == 3
        assert "gamma" in _names(second)

        # a file removed behind the registry's back is dropped from the registry
        (forge.games / "beta.html").unlink()
        third = client.get("/api/games").json()
        assert third["total"] == 2
        assert "beta" not in _names(third)

        # every row points at a real file and has a sandboxed play URL
        for row in third["games"]:
            assert (forge.games / row["file"]).is_file()
            assert row["play_url"] == f"/play/{row['file']}"
    # the registry holds exactly the files on disk (MCP list_games agrees)
    patterns = sorted(p.name for p in forge.games.glob("*.html"))
    assert sorted(r["file"] for r in third["games"]) == patterns


def test_listing_supports_search_sort_and_pagination(forge: ForgeEnv):
    for index in range(5):
        path = forge.games / f"topic-{index}.html"
        path.write_text(SAMPLE_HTML, encoding="utf-8")
        os.utime(path, (time.time() + index, time.time() + index))
        forge.store.register_game(
            name=path.stem, html_path=str(path), bytes_size=10, topic=f"Math {index}"
        )
    with forge.client() as client:
        everything = client.get("/api/games").json()
        assert everything["total"] == 7

        page = client.get("/api/games", params={"limit": 3, "offset": 0}).json()
        assert page["total"] == 7 and page["limit"] == 3
        assert len(page["games"]) == 3
        page2 = client.get("/api/games", params={"limit": 3, "offset": 3}).json()
        assert len(page2["games"]) == 3
        assert not {g["id"] for g in page["games"]} & {g["id"] for g in page2["games"]}

        by_name = client.get("/api/games", params={"sort": "name", "limit": 100}).json()
        assert _names(by_name) == sorted(_names(by_name))

        found = client.get("/api/games", params={"q": "alpha"}).json()
        assert _names(found) == ["alpha"]

        by_topic = client.get("/api/games", params={"q": "math 4"}).json()
        assert _names(by_topic) == ["topic-4"]

        assert client.get("/api/games", params={"sort": "bogus"}).status_code == 422
        assert client.get("/api/games", params={"limit": 0}).status_code == 422


def test_delete_flow_removes_registry_row_and_file(forge: ForgeEnv):
    with forge.client() as client:
        games = client.get("/api/games").json()["games"]
        target = next(g for g in games if g["name"] == "alpha")
        path = forge.games / target["file"]
        assert path.is_file()

        response = client.delete(f"/api/games/{target['id']}")
        assert response.status_code == 200, response.text
        assert response.json()["deleted"] == target["id"]
        assert response.json()["removed_file"] is True

        assert not path.exists()
        assert target["id"] not in {g["id"] for g in client.get("/api/games").json()["games"]}
        assert client.get("/games/alpha.html").status_code == 404
        assert client.get("/play/alpha.html").status_code == 404
        assert client.delete(f"/api/games/{target['id']}").status_code == 404


def test_generated_game_is_listed_and_deletable(forge: ForgeEnv):
    with forge.client() as client:
        response = client.post(
            "/api/generate",
            json={"topic": "Roman numerals", "audience": "ages 9-10", "session_minutes": 5},
        )
        assert response.status_code == 200, response.text
        job = wait_job(client, response.json()["job_id"], {"done", "error"})
        assert job["status"] == "done", job

        listing = client.get("/api/games").json()
        created = next(g for g in listing["games"] if g["file"] == "roman-numerals.html")
        assert created["topic"] == "Roman numerals"
        assert (forge.games / created["file"]).is_file()

        deleted = client.delete(f"/api/games/{created['id']}")
        assert deleted.status_code == 200
        assert not (forge.games / created["file"]).exists()


def test_health_reports_registry_and_jobs(forge: ForgeEnv):
    with forge.client() as client:
        body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["games"] == 2
    assert isinstance(body["registry"], int)
    assert isinstance(body["jobs_active"], int)


def test_static_page_has_new_controls(forge: ForgeEnv):
    with forge.client() as client:
        page = client.get("/")
        js = client.get("/static/app.js")
    assert page.status_code == 200
    assert 'id="modelPicker"' in page.text
    assert 'id="ollamaBadge"' in page.text
    assert 'id="setupCard"' in page.text
    assert 'id="gameSearch"' in page.text
    assert 'id="gameSort"' in page.text
    assert 'id="promptEdit"' in page.text
    assert 'id="copyPrompt"' in page.text
    assert 'id="jobPanel"' in page.text
    assert 'id="cancelJob"' in page.text
    assert js.status_code == 200
    assert "/api/jobs/" in js.text
    assert "confirm(" in js.text
