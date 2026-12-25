import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import jt_video  # noqa: E402

ARTICLE = {
    "title": "Neige en Ariège",
    "summary": "Les routes de montagne sont enneigées. Les équipements sont obligatoires.",
    "source_url": "https://www.actutv09.fr/exemple/",
    "category": "Ariège",
}


def test_plan_shadow_sans_publication():
    plan = jt_video.run(ARTICLE, execute=False)
    assert plan["mode"] == "shadow"
    assert plan["publish"] is False
    assert plan["executed"] is False
    assert plan["model"] == "agnes-video-2.5-flash"
    assert plan["size"] == "720P"
    assert 1 <= len(plan["clips"]) <= jt_video.MAX_CLIPS
    assert all(c["seconds"] == "8" for c in plan["clips"])
    assert "intelligence artificielle" in plan["disclosure"]


def test_article_incomplet_refuse():
    with pytest.raises(ValueError):
        jt_video.build_plan({"title": "x"})


def test_execute_sans_cle_refuse(monkeypatch):
    monkeypatch.delenv("AGNES_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        jt_video.run(ARTICLE, execute=True)


class FakeResp:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


class FakeSession:
    def __init__(self):
        self.posts = []
        self.gets = 0

    def post(self, url, headers=None, json=None, timeout=None):
        self.posts.append((url, json))
        assert json["size"] == "720P" and json["n"] == 1
        return FakeResp({"video_id": f"v{len(self.posts)}"})

    def get(self, url, headers=None, params=None, timeout=None):
        self.gets += 1
        assert params["model_name"] == "agnes-video-2.5-flash"
        return FakeResp({"status": "completed",
                         "url": f"https://cdn.example/{params['video_id']}.mp4"})


def test_execute_mock_agnes(monkeypatch):
    monkeypatch.setenv("AGNES_API_KEY", "test-key")
    session = FakeSession()
    plan = jt_video.run(ARTICLE, execute=True, session=session)
    assert plan["executed"] is True
    assert plan["publish"] is False
    assert len(plan["results"]) == len(plan["clips"]) == len(session.posts)
    assert all(r["url"].endswith(".mp4") for r in plan["results"])


def test_clip_echoue_fail_closed(monkeypatch):
    monkeypatch.setenv("AGNES_API_KEY", "test-key")

    class FailSession(FakeSession):
        def get(self, url, headers=None, params=None, timeout=None):
            return FakeResp({"status": "failed"})

    with pytest.raises(RuntimeError):
        jt_video.run(ARTICLE, execute=True, session=FailSession())


def test_main_sans_article_utilise_test(tmp_path):
    out = tmp_path / "journal.json"
    assert jt_video.main(["--out", str(out)]) == 0
    import json
    journal = json.loads(out.read_text(encoding="utf-8"))
    assert journal["article_source"] == "test"
    assert journal["publish"] is False
    assert journal["executed"] is False
    assert len(journal["clips"]) == 2


def test_main_execute_sans_cle_fail_closed(tmp_path, monkeypatch):
    monkeypatch.delenv("AGNES_API_KEY", raising=False)
    out = tmp_path / "journal.json"
    assert jt_video.main(["--execute", "--out", str(out)]) == 2
    import json
    journal = json.loads(out.read_text(encoding="utf-8"))
    assert journal["article_source"] == "test"
    assert "AGNES_API_KEY" in journal["error"]
