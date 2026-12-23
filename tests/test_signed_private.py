"""A signed download address never goes to the web archive. No network."""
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
        up, status, page = True, 200, b"<html>archived</html>"
        asked, archived, proxied, opened = [], [], [], []

    Net.asked, Net.archived, Net.proxied, Net.opened = [], [], [], []

    def live(self, method, url, **kwargs):
        Net.asked.append((url, self.headers.get("X-Mine"), self.cookies.get("mine")))
        if not Net.up:
            raise requests.ConnectionError("refused")
        return reply(MP3, Net.status)

    def curl(self, method, url, **kwargs):
        if self._curl is None:
            self._curl = requests.Session()
            Net.opened.append(self._curl)
        return live(self, method, url)

    def wayback(self, url, *args, **kwargs):
        Net.archived.append(url)
        return reply(Net.page)

    def proxies(self, method, url, **kwargs):
        Net.proxied.append(url)
        return reply(MP3)

    monkeypatch.setattr(requests.Session, "request", live)
    monkeypatch.setattr(unblock_requests.CloudflareSession, "_via_curl", curl)
    monkeypatch.setattr(unblock_requests.CloudflareSession, "_via_proxies", proxies)
    monkeypatch.setattr(unblock_requests.CloudflareSession, "_via_wayback", wayback)
    monkeypatch.setitem(sys.modules, "curl_cffi.requests", None)
    monkeypatch.setenv("UNBLOCK_REQUESTS_WAYBACK_FALLBACK", "1")
    monkeypatch.delenv("UNBLOCK_REQUESTS_PROXY_ON_429", raising=False)
    monkeypatch.delenv("PYLIVEATC_ANON", raising=False)
    monkeypatch.setattr(transport, "_min_delay", 0)
    return Net


@pytest.fixture
def old(net, monkeypatch):
    """A release before 0.4.4a1: no ``private`` argument, and any failure goes to the archive."""
    class Session(requests.Session):
        def __init__(self, *, mode=None):
            super().__init__()
            self.cf_mode, self.wayback_fallback = mode, None

        def _resolved_mode(self):
            return self.cf_mode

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


@pytest.mark.parametrize("release", ["net", "old"])
def test_a_download_uses_the_headers_and_cookies_of_the_session(request, release):
    net = request.getfixturevalue(release)
    t = transport.Transport(mode="requests")
    t.get(SIGNED)
    t.session.headers = {"X-Mine": "yes"}
    t.session.cookies.set("mine", "1")
    t.get(SIGNED)
    assert net.asked == [(SIGNED, None, None), (SIGNED, "yes", "1")]


@pytest.mark.parametrize("fallback", ["", "1"], ids=["archive-off", "archive-on"])
@pytest.mark.parametrize("mode", ["requests", "curl_cffi"])
@pytest.mark.parametrize("call", CALLS.values(), ids=CALLS)
def test_a_rate_limited_download_goes_through_a_proxy(net, monkeypatch, call, mode, fallback):
    """The user switched ``PROXY_ON_429`` on."""
    monkeypatch.setenv("UNBLOCK_REQUESTS_PROXY_ON_429", "1")
    monkeypatch.setenv("UNBLOCK_REQUESTS_WAYBACK_FALLBACK", fallback)
    net.status = 429
    assert call(transport.Transport(mode=mode)) == MP3
    assert net.proxied == [SIGNED] and net.archived == []


def test_all_downloads_share_the_curl_session(net):
    t = transport.Transport(mode="curl_cffi")
    for call in CALLS.values():
        call(t)
    t.get("/search/")
    assert len(net.opened) == 1 and t.session._curl is net.opened[0]


def test_a_signature_in_params_does_not_reach_the_archive(net):
    net.up = False
    url, _, query = SIGNED.partition("?")
    params = dict(p.split("=") for p in query.split("&"))
    t = transport.Transport(mode="requests")
    for call in (t.get, t.get_bytes, t.stream_bytes):
        with pytest.raises(transport.TransportError):
            call(url, params=params)
    assert net.archived == []


def test_an_archived_text_with_an_id3_tag_leaves_no_file(net, tmp_path):
    """The archive answers with text in UTF-8, which breaks the frames but keeps the tag."""
    net.up, net.page = False, (b"ID3\x03\x00" + MP3).decode("utf-8", "replace").encode()
    assert archive._is_audio(net.page, "")
    item = ArchiveFile(mount_id="k", filename="x.mp3", date="d", time="t", url=SIGNED)
    with pytest.raises(transport.TransportError, match="refused"):
        archive.download_archive_file(item, str(tmp_path), transport=transport.Transport(mode="requests"))
    assert list(tmp_path.iterdir()) == []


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


def test_an_archived_text_without_a_tag_is_not_audio():
    """The first byte of an MP3 frame cannot occur in UTF-8."""
    archived = MP3.decode("utf-8", "replace").encode("utf-8")
    assert not archive._is_audio(archived, "")
