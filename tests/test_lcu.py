from pathlib import Path

import requests

from lolhelper.champselect.lcu import LcuClient, LcuWorker, parse_lockfile


class Resp:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body
        self.headers = {"content-type": "application/json"}
        self.content = b"x" if body is not None else b""

    def json(self):
        return self._body


class FakeSession:
    """Answers per port; ports in `refuse` raise ConnectionError."""

    def __init__(self, answers, refuse=()):
        self.answers, self.refuse, self.calls, self.auth, self.verify = answers, set(refuse), [], None, True

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        port = int(url.split(":")[2].split("/")[0])
        if port in self.refuse:
            raise requests.ConnectionError()
        return self.answers.get((method, url.split(str(port), 1)[1]), Resp(404, {}))


def lockfiles(tmp_path, *contents):
    paths = []
    for i, c in enumerate(contents):
        p = tmp_path / f"lockfile{i}"
        p.write_text(c, encoding="utf-8")
        paths.append(p)
    it = iter(paths)
    last = {"p": None}

    def locate():
        last["p"] = next(it, last["p"])
        return last["p"]

    return locate


def test_parse_lockfile():
    lf = parse_lockfile("LeagueClient:123:54321:pw:https")
    assert (lf.port, lf.password, lf.protocol) == (54321, "pw", "https")
    assert parse_lockfile("garbage") is None


def test_unreachable_returns_zero(tmp_path):
    c = LcuClient(locate=lambda: None)
    assert c.get("/lol-gameflow/v1/gameflow-phase") == (0, None)


def test_basic_auth_and_no_verify(tmp_path):
    s = FakeSession({("GET", "/lol-gameflow/v1/gameflow-phase"): Resp(200, "ChampSelect")})
    c = LcuClient(locate=lockfiles(tmp_path, "LeagueClient:1:5000:secret:https"), session_factory=lambda: s)
    assert c.get("/lol-gameflow/v1/gameflow-phase") == (200, "ChampSelect")
    method, url, kw = s.calls[0]
    assert url == "https://127.0.0.1:5000/lol-gameflow/v1/gameflow-phase"
    assert kw["auth"] == ("riot", "secret") and kw["verify"] is False and kw["timeout"] == 2


def test_rereads_lockfile_after_failure(tmp_path):
    s = FakeSession({("GET", "/x"): Resp(200, {"ok": 1})}, refuse={5000})
    c = LcuClient(
        locate=lockfiles(tmp_path, "LeagueClient:1:5000:a:https", "LeagueClient:1:6000:b:https"),
        session_factory=lambda: s,
    )
    assert c.get("/x") == (200, {"ok": 1})
    assert [u.split("/")[2] for _, u, _ in s.calls] == ["127.0.0.1:5000", "127.0.0.1:6000"]


def test_json_body_sent_for_writes(tmp_path):
    s = FakeSession({("PUT", "/p"): Resp(201, {"id": 7})})
    c = LcuClient(locate=lockfiles(tmp_path, "LeagueClient:1:5000:a:https"), session_factory=lambda: s)
    assert c.put("/p", {"a": 1}) == (201, {"id": 7})
    assert s.calls[0][2]["json"] == {"a": 1}


class FakeClient:
    def __init__(self, phase, session=None):
        self.phase, self.session = phase, session

    def get(self, path):
        if path.endswith("gameflow-phase"):
            return (200, self.phase)
        return (200, self.session) if self.session is not None else (404, None)


def test_worker_emits_only_on_change(qtbot):
    client = FakeClient("Lobby")
    w = LcuWorker(client)
    seen = []
    w.changed.connect(lambda phase, sess: seen.append((phase, sess)))
    w.step()
    w.step()
    client.phase, client.session = "ChampSelect", {"localPlayerCellId": 0}
    w.step()
    w.step()
    assert seen == [("Lobby", None), ("ChampSelect", {"localPlayerCellId": 0})]


def test_worker_reports_client_gone(qtbot):
    client = FakeClient("ChampSelect", {"a": 1})
    w = LcuWorker(client)
    seen = []
    w.changed.connect(lambda phase, sess: seen.append((phase, sess)))
    w.step()
    client.get = lambda path: (0, None)
    w.step()
    assert seen[-1] == ("None", None)


def test_worker_attaches_the_map_of_the_lobby(qtbot):
    class Client(FakeClient):
        def get(self, path):
            if path.endswith("gameflow/v1/session"):
                return (200, {"gameData": {"queue": {"mapId": 12}}})
            return super().get(path)

    w = LcuWorker(Client("ChampSelect", {"localPlayerCellId": 0}))
    seen = []
    w.changed.connect(lambda phase, sess: seen.append(sess))
    w.step()
    assert seen[-1]["_mapId"] == 12


def test_configured_folder_is_checked_before_any_process_scan(tmp_path, monkeypatch):
    import psutil

    (tmp_path / "lockfile").write_text("LeagueClient:1:5000:a:https", encoding="utf-8")
    monkeypatch.setattr(psutil, "process_iter", lambda *a, **k: (_ for _ in ()).throw(AssertionError("scanned")))
    from lolhelper.champselect.lcu import find_lockfile

    assert find_lockfile(str(tmp_path)) == tmp_path / "lockfile"
