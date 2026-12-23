"""A signed download address never goes to the web archive. No network."""
import logging
import os
import sys

import pytest
import requests
import unblock_requests

from pyliveatc import archive, transport
from pyliveatc.models import ArchiveFile

SIGNED = "https://archive.liveatc.net/k/x.mp3?md5=d41d8cd98f00b204&expires=1780000000"
MP3 = b"\xff\xfb\x90\x00" * 20


def reply(body, status=200):
    r = requests.Response()
    r.status_code, r._content, r._content_consumed, r.url = status, body, True, SIGNED
    return r


@pytest.fixture
def net(monkeypatch):
    """The installed release with the archive fallback on. ``archived`` lists what the archive gets."""
    class Net:
        up, asked, archived = True, [], []

    Net.asked, Net.archived = [], []

    def live(self, method, url, **kwargs):
        Net.asked.append((url, self.headers.get("X-Mine"), self.cookies.get("mine")))
        if not Net.up:
            raise requests.ConnectionError("refused")
        return reply(MP3)

    def wayback(self, url, *args, **kwargs):
        Net.archived.append(url)
        return reply(b"<html>archived</html>")

    monkeypatch.setattr(requests.Session, "request", live)
    monkeypatch.setattr(unblock_requests.CloudflareSession, "_via_curl", live)
    monkeypatch.setattr(unblock_requests.CloudflareSession, "_via_wayback", wayback)
    monkeypatch.setitem(sys.modules, "curl_cffi.requests", None)
    monkeypatch.setenv("UNBLOCK_REQUESTS_WAYBACK_FALLBACK", "1")
    monkeypatch.delenv("PYLIVEATC_ANON", raising=False)
    monkeypatch.setattr(transport, "_min_delay", 0)
    if hasattr(transport, "_warn_no_private"):
        transport._warn_no_private.cache_clear()
    return Net


@pytest.fixture
def old(net, monkeypatch):
    """A release before 0.4.4a1: no ``private`` argument, and any failure goes to the archive."""
    class Session(requests.Session):
        def __init__(self, *, mode=None):
            super().__init__()
            self.cf_mode, self.wayback_fallback = mode, None

        def _do_wayback_fallback(self):
            if self.wayback_fallback is not None:
                return self.wayback_fallback
            return bool(os.environ.get("UNBLOCK_REQUESTS_WAYBACK_FALLBACK"))

        def request(self, method, url, params=None, timeout=None, allow_redirects=True, stream=None):
            if self.cf_mode != "wayback":
                try:
                    return requests.Session.request(self, method, url)
                except Exception:
                    if not self._do_wayback_fallback():
                        raise
            net.archived.append(url)
            return reply(b"<html>archived</html>")

    monkeypatch.setattr(unblock_requests, "CloudflareSession", Session)
    return net


CALLS = {
    "get": lambda t: t.get(SIGNED).content,
    "get_bytes": lambda t: t.get_bytes(SIGNED),
    "stream_bytes": lambda t: t.stream_bytes(SIGNED, nbytes=len(MP3)),
}


@pytest.mark.parametrize("call", CALLS.values(), ids=CALLS)
@pytest.mark.parametrize("release", ["net", "old"])
def test_a_failed_download_does_not_reach_the_archive(request, release, call):
    net = request.getfixturevalue(release)
    t = transport.Transport(mode="requests")
    assert call(t) == MP3
    net.up = False
    with pytest.raises(transport.TransportError, match="refused"):
        call(t)
    assert net.archived == []


@pytest.mark.parametrize("release", ["net", "old"])
def test_a_page_keeps_the_archive_fallback(request, release):
    net = request.getfixturevalue(release)
    net.up = False
    t = transport.Transport(mode="requests")
    with pytest.raises(transport.TransportError):
        t.get(SIGNED)
    assert t.get("/search/").content == b"<html>archived</html>"
    assert net.archived == ["https://www.liveatc.net/search/"]


@pytest.mark.parametrize("release", ["net", "old"])
def test_the_archive_mode_refuses_a_signed_address(request, release, tmp_path):
    net = request.getfixturevalue(release)
    item = ArchiveFile(mount_id="k", filename="x.mp3", date="d", time="t", url=SIGNED)
    with pytest.raises(transport.TransportError, match="not sent to the Wayback Machine"):
        archive.download_archive_file(item, str(tmp_path), transport=transport.Transport(mode="wayback"))
    assert net.archived == net.asked == [] and list(tmp_path.iterdir()) == []


def test_an_old_release_keeps_the_session_and_gives_one_warning(old, caplog):
    t = transport.Transport(mode="requests")
    t.session.headers["X-Mine"] = "yes"
    t.session.cookies.set("mine", "1")
    with caplog.at_level(logging.WARNING):
        t.get(SIGNED)
        t.get(SIGNED)
    assert old.asked == [(SIGNED, "yes", "1")] * 2
    assert len(caplog.records) == 1 and "unblock_requests>=0.4.6a1" in caplog.text


class Rotating:
    """``RotatingProxySession``: it passes each argument on to ``session``."""

    def __init__(self, session):
        self.session = session

    def get(self, *args, **kwargs):
        return self.session.get(*args, **kwargs)


@pytest.mark.parametrize("release", ["net", "old"])
def test_the_anonymous_session_does_not_reach_the_archive(request, release):
    net = request.getfixturevalue(release)
    net.up = False
    t = transport.Transport(mode="requests", anon=True)
    t._session = Rotating(unblock_requests.CloudflareSession(mode="requests"))
    with pytest.raises(transport.TransportError):
        t.get(SIGNED)
    assert net.archived == []


def test_the_anonymous_download_of_an_old_release_works_with_the_fallback_off(old, monkeypatch):
    monkeypatch.delenv("UNBLOCK_REQUESTS_WAYBACK_FALLBACK")
    t = transport.Transport(mode="requests", anon=True)
    t._session = Rotating(unblock_requests.CloudflareSession(mode="requests"))
    assert t.get(SIGNED).content == MP3


def test_a_caller_can_give_private_too(net):
    assert transport.Transport(mode="requests").get(SIGNED, private=True).content == MP3


def test_another_session_gets_no_new_argument(net):
    t = transport.Transport(mode="requests")
    t._session = requests.Session()
    assert t.get(SIGNED).content == MP3


def test_the_archive_cannot_give_audio():
    """It answers with text in UTF-8, where the first byte of an MP3 frame cannot occur."""
    archived = MP3.decode("utf-8", "replace").encode("utf-8")
    assert not archive._is_audio(archived, "")
