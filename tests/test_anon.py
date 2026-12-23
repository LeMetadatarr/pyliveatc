"""With the anon setting on, a request goes through the rotating session or it raises."""
import sys
import types

import pytest
import requests

from pyliveatc.archive import stream_live
from pyliveatc.transport import Transport, TransportError, set_delay


@pytest.fixture
def direct(monkeypatch):
    """Record each request that would leave this machine without a proxy."""
    sent = []

    def send(*args, **kwargs):
        sent.append(args)
        raise RuntimeError("direct request")

    class CurlSession:
        __init__ = lambda self, **kwargs: None
        __enter__ = lambda self: self
        __exit__ = lambda self, *args: None
        get = send

    curl = types.ModuleType("curl_cffi.requests")
    curl.Session = CurlSession
    monkeypatch.setitem(sys.modules, "curl_cffi.requests", curl)
    monkeypatch.setattr(requests.Session, "request", send)
    monkeypatch.delenv("PYLIVEATC_ANON", raising=False)
    set_delay(0)
    return sent


def _anon_requests(monkeypatch, on_build=None):
    proxied = []

    class RotatingProxySession:
        def __init__(self, **kwargs):
            if on_build:
                raise on_build

        def get(self, url, **kwargs):
            proxied.append(url)
            raise ConnectionError("no proxy left")

    module = types.ModuleType("anon_requests")
    module.RotatingProxySession = RotatingProxySession
    module.ProxyType = types.SimpleNamespace(SOCKS5="socks5")
    monkeypatch.setitem(sys.modules, "anon_requests", module)
    return proxied


CALLS = {
    "get": lambda t, tmp: t.get("/search/"),
    "post": lambda t, tmp: t.post("/archive-response.php", {}),
    "stream_bytes": lambda t, tmp: t.stream_bytes("https://d.liveatc.net/x"),
    "stream_live": lambda t, tmp: stream_live("x", str(tmp / "x.mp3"), seconds=1, transport=t),
}


@pytest.mark.parametrize("call", CALLS.values(), ids=CALLS)
@pytest.mark.parametrize("by_env", [True, False], ids=["env", "argument"])
def test_without_the_package_nothing_is_sent(direct, monkeypatch, tmp_path, call, by_env):
    monkeypatch.setitem(sys.modules, "anon_requests", None)
    if by_env:
        monkeypatch.setenv("PYLIVEATC_ANON", "1")
    with pytest.raises(ImportError, match=r"anon_requests.*pyliveatc\[anon\]"):
        call(Transport(mode="requests", anon=not by_env), tmp_path)
    assert direct == []


@pytest.mark.parametrize("name", ["get", "stream_bytes", "stream_live"])
def test_no_proxy_left_raises(direct, monkeypatch, tmp_path, name):
    proxied = _anon_requests(monkeypatch)
    with pytest.raises(TransportError, match="no proxy left"):
        CALLS[name](Transport(mode="requests", anon=True), tmp_path)
    assert len(proxied) == 1 and direct == []


def test_no_proxy_at_the_start_raises(direct, monkeypatch, tmp_path):
    _anon_requests(monkeypatch, on_build=LookupError("none found"))
    with pytest.raises(LookupError):
        CALLS["get"](Transport(mode="requests", anon=True), tmp_path)
    assert direct == []


@pytest.mark.parametrize("mode", ["flaresolverr", "wayback"])
def test_a_mode_that_connects_directly_raises(direct, monkeypatch, tmp_path, mode):
    _anon_requests(monkeypatch)
    with pytest.raises(ValueError, match=mode):
        CALLS["get"](Transport(mode=mode, anon=True), tmp_path)
    assert direct == []
