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
    def __init__(self, data, status_code=200, headers=None):
        self._data = data
        self.status_code = status_code
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise jt_video.requests.HTTPError(f"{self.status_code}")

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


def test_retry_503_puis_succes(monkeypatch):
    monkeypatch.setenv("AGNES_API_KEY", "test-key")
    waits = []

    class FlakySession(FakeSession):
        def post(self, url, headers=None, json=None, timeout=None):
            self.posts.append((url, json))
            if len(self.posts) <= 2:
                return FakeResp({}, status_code=503)
            return FakeResp({"video_id": "v-ok"})

    session = FlakySession()
    clip = jt_video.build_plan(ARTICLE)["clips"][0]
    assert jt_video.create_clip(session, "k", clip, sleep=waits.append) == "v-ok"
    assert waits == [10, 20]


def test_retry_503_persistant_fail_closed():
    waits = []

    class DownSession(FakeSession):
        def post(self, url, headers=None, json=None, timeout=None):
            self.posts.append((url, json))
            return FakeResp({}, status_code=503, headers={"Retry-After": "7"})

    session = DownSession()
    clip = jt_video.build_plan(ARTICLE)["clips"][0]
    with pytest.raises(jt_video.requests.HTTPError):
        jt_video.create_clip(session, "k", clip, sleep=waits.append)
    assert len(session.posts) == jt_video.MAX_ATTEMPTS
    assert waits == [7] * (jt_video.MAX_ATTEMPTS - 1)


def test_pas_de_retry_sur_4xx():
    class BadSession(FakeSession):
        def post(self, url, headers=None, json=None, timeout=None):
            self.posts.append((url, json))
            return FakeResp({}, status_code=401)

    session = BadSession()
    clip = jt_video.build_plan(ARTICLE)["clips"][0]
    with pytest.raises(jt_video.requests.HTTPError):
        jt_video.create_clip(session, "k", clip, sleep=lambda s: None)
    assert len(session.posts) == 1
