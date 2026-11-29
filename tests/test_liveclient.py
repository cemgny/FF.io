import requests

from lolhelper.liveclient import LiveClientSource, Recorder, ReplaySource


class FakeResp:
    def __init__(self, status, payload):
        self.status_code, self._p = status, payload

    def json(self):
        if isinstance(self._p, Exception):
            raise self._p
        return self._p


class FakeSession:
    def __init__(self, result):
        self.result, self.calls = result, []

    def get(self, url, **kw):
        self.calls.append(kw)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_fetch_ok_uses_no_verify_and_timeout():
    s = FakeSession(FakeResp(200, {"a": 1}))
    assert LiveClientSource(session=s).fetch() == {"a": 1}
    assert s.calls[0]["verify"] is False and s.calls[0]["timeout"] == 0.5


def test_fetch_connection_error_returns_none():
    assert LiveClientSource(session=FakeSession(requests.ConnectionError())).fetch() is None


def test_fetch_404_and_bad_json_return_none():
    assert LiveClientSource(session=FakeSession(FakeResp(404, {}))).fetch() is None
    assert LiveClientSource(session=FakeSession(FakeResp(200, ValueError()))).fetch() is None


def test_fetch_timeout_returns_none():
    assert LiveClientSource(session=FakeSession(requests.Timeout())).fetch() is None


def test_record_then_replay(tmp_path):
    p = tmp_path / "r.jsonl"
    rec = Recorder(p)
    rec.write({"x": 1}, 0.0)
    rec.write(None, 0.5)
    rec.write({"x": 2}, 1.0)
    src = ReplaySource(p)
    assert [src.fetch(), src.fetch(), src.fetch(), src.fetch()] == [{"x": 1}, None, {"x": 2}, None]
