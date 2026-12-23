"""The signature of a download address stays out of error texts and log lines. No request leaves this machine."""
import logging
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests
from requests.adapters import HTTPAdapter

from pyliveatc import archive, transport
from pyliveatc.models import ArchiveFile

SIGNATURE = "d41d8cd98f00b204"
QUERY = f"md5={SIGNATURE}&expires=1780000000"
SECRETS = (SIGNATURE, "1780000000")


@pytest.fixture
def server():
    """``/ok`` gives audio, ``/moved`` redirects to a signed address, all else is a 403."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.partition("?")[0]
            self.send_response({"/ok.mp3": 200, "/page.mp3": 200, "/moved": 302}.get(name, 403))
            if name == "/moved":
                self.send_header("Location", "/other.m4a?" + QUERY)
            body = b"\xff\xfb\x90\x00" * 20 if name == "/ok.mp3" else b"<html>Link Required</html>"
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}"
    http.shutdown()
    http.server_close()


@pytest.fixture
def plain(monkeypatch, caplog):
    monkeypatch.setattr(transport, "_min_delay", 0)
    caplog.set_level(logging.DEBUG)
    t = transport.Transport(mode="requests")
    t._session = requests.Session()
    t._session.trust_env = False
    return t


def item(url):
    return ArchiveFile(mount_id="k", filename="k.mp3", date="d", time="t", url=url)


def assert_hidden(exc, caplog):
    text = "".join(traceback.format_exception(exc)) + repr(exc) + caplog.text
    chain = exc
    while chain:
        text += repr(chain) + str(chain)
        chain = chain.__cause__ or chain.__context__
    for secret in SECRETS:
        assert secret not in text


def test_a_refused_connection_does_not_show_the_signature(plain, server, tmp_path, caplog):
    plain.session.mount("http://", HTTPAdapter(max_retries=1))  # a retry has its own log lines
    url = f"http://127.0.0.1:1/kjfk/x.mp3?{QUERY}"
    with pytest.raises(transport.TransportError) as raised:
        archive.download_archive_file(item(url), str(tmp_path), transport=plain)
    assert_hidden(raised.value, caplog)
    assert str(raised.value).startswith("http://127.0.0.1:1/kjfk/x.mp3?***: ")
    assert "Retrying" in caplog.text and "/kjfk/x.mp3?***" in caplog.text
    cause = raised.value.__cause__
    assert isinstance(cause, requests.ConnectionError)
    assert cause.request.url == url, "the real address stays in the attribute"
    assert "Connection refused" in str(cause.args[0].reason)


@pytest.mark.parametrize("call", ["download_archive_file", "get_bytes", "stream_bytes"])
@pytest.mark.parametrize("path", [f"/gone.mp3?{QUERY}", "/moved"], ids=["direct", "redirect"])
def test_an_http_error_does_not_show_the_signature(plain, server, tmp_path, caplog, monkeypatch, call, path):
    monkeypatch.setitem(sys.modules, "curl_cffi.requests", None)
    with pytest.raises(requests.HTTPError, match="403 Client Error") as raised:
        if call == "download_archive_file":
            archive.download_archive_file(item(server + path), str(tmp_path), transport=plain)
        else:
            getattr(plain, call)(server + path)
    assert_hidden(raised.value, caplog)
    assert raised.value.response.status_code == 403
    assert raised.value.response.url.endswith(QUERY), "the real address stays in the attribute"


def test_a_page_in_place_of_the_audio_does_not_show_the_signature(plain, server, tmp_path, caplog):
    with pytest.raises(transport.UnexpectedPageError, match=r"no audio at .*/page\.mp3\?\*\*\* ") as raised:
        archive.download_archive_file(item(f"{server}/page.mp3?{QUERY}"), str(tmp_path), transport=plain)
    assert_hidden(raised.value, caplog)


def test_a_form_reply_with_new_markup_does_not_show_the_signature():
    class Form:
        def get_text(self, *args, **kwargs):
            return ('<title>LiveATC.net</title><select name="facility">'
                    '<option value="K" selected>K</option></select>')

        def post(self, *args, **kwargs):
            reply = requests.Response()
            reply.status_code = 200
            reply._content = f"<a href='https://archive.liveatc.net/k/x.mp3?{QUERY}'>file</a>".encode()
            return reply

    with pytest.raises(transport.UnexpectedPageError, match="no file URL for k") as raised:
        archive.request_archive_file("k", "20260609", "1200Z", "token", transport=Form())
    assert not any(secret in str(raised.value) for secret in SECRETS)


def test_a_download_leaves_no_signature_in_the_log(plain, server, tmp_path, caplog):
    path = archive.download_archive_file(item(f"{server}/ok.mp3?{QUERY}"), str(tmp_path), transport=plain)
    assert path.stat().st_size == 80
    assert '"GET /ok.mp3?*** HTTP/1.1" 200' in caplog.text
    assert not any(secret in caplog.text for secret in SECRETS)


def test_the_log_lines_of_other_code_stay(plain, server, tmp_path, caplog):
    archive.download_archive_file(item(f"{server}/ok.mp3?{QUERY}"), str(tmp_path), transport=plain)
    plain.session.get(f"{server}/ok.mp3?mine=1")
    assert "/ok.mp3?mine=1" in caplog.text


def test_an_address_without_a_signature_stays_in_the_text(plain):
    with pytest.raises(transport.TransportError, match=r"/archive\.php\?m=kjfk_gnd"):
        plain.get("http://127.0.0.1:1/archive.php", params={"m": "kjfk_gnd"})


def test_a_chain_of_errors_with_a_loop_ends():
    error = ValueError("https://archive.liveatc.net/x.mp3?" + QUERY)
    error.__cause__ = OSError("/x.mp3?" + QUERY)
    error.__cause__.__cause__ = error
    with pytest.raises(transport.TransportError) as raised:
        with transport.network("https://archive.liveatc.net/x.mp3?" + QUERY):
            raise error
    assert SIGNATURE not in str(raised.value) + str(error.__cause__)
