"""A server error or an odd page raises; it never becomes an empty result. No network."""
import json
import pathlib
import sys
import types

import pytest
import requests

from pyliveatc import archive, dataset, scraper, transport
from pyliveatc.__main__ import main
from pyliveatc.models import ArchiveFile

CHALLENGE = "<html><head><title>Just a moment...</title></head><body></body></html>"
MP3 = b"\xff\xfb\x90\x00" + bytes(400)


def _response(status=200, body=b"", content_type="text/html"):
    r = requests.Response()
    r.status_code, r._content, r.url = status, body, "https://www.liveatc.net/x"
    r._content_consumed = True
    r.headers["Content-Type"] = content_type
    r.encoding = "utf-8"
    return r


class Session:
    """Answers each URL with ``reply(url, params)``."""

    def __init__(self, reply):
        self.reply, self.headers = reply, {}

    def get(self, url, params=None, **kwargs):
        return self.reply(url, params)


def _transport(reply):
    transport.set_delay(0)
    t = transport.Transport()
    t._session = Session(reply)
    return t


def _status(code):
    return _transport(lambda url, params: _response(code))


def _page(text):
    return _transport(lambda url, params: _response(body=text.encode()))


CALLS = {
    "search": lambda t: scraper.search("KJFK", transport=t),
    "feedindex": lambda t: scraper.fetch_feedindex("all", transport=t),
    "topfeeds": lambda t: scraper.fetch_topfeeds(transport=t),
    "iter_all_feeds": lambda t: list(scraper.iter_all_feeds(transport=t)),
    "stream_url": lambda t: scraper.get_stream_url("kjfk_gnd", transport=t),
    "listing": lambda t: archive.fetch_archive_listing("kjfk_gnd", transport=t),
    "facilities": lambda t: archive.list_archive_facilities(transport=t),
}


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("code", [403, 503])
def test_an_http_error_raises(call, code):
    with pytest.raises(requests.HTTPError):
        CALLS[call](_status(code))


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize("page", [CHALLENGE, ""], ids=["challenge", "empty"])
def test_a_page_that_is_not_liveatc_raises(call, page):
    with pytest.raises(transport.UnexpectedPageError):
        CALLS[call](_page(page))


@pytest.mark.parametrize("call", ["feedindex", "topfeeds"])
def test_a_list_that_is_never_empty_raises_when_nothing_is_read(call):
    with pytest.raises(transport.UnexpectedPageError):
        CALLS[call](_page("<title>Feeds | LiveATC.net</title><div>new markup</div>"))


STATION = ('<title>Airport Detail: KXYZ | LiveATC.net</title>'
           '<table class="body"><tr><td><strong>ICAO: </strong>KXYZ</td></tr></table>')


def test_a_station_with_no_feed_is_empty():
    assert CALLS["search"](_page(STATION)) == []


@pytest.mark.parametrize("page", [
    "<title>Access denied | www.liveatc.net used Cloudflare to restrict access</title>",
    "<title>Airport Detail: KJFK | LiveATC.net</title>",
    STATION + '<table class="freqTable"></table><a href="/new-archive/kxyz">a</a>',
    STATION + '<tr><td><strong>Feed Status:</strong> UP</td></tr>',
], ids=["refused", "title-only", "changed-links", "feed-status"])
def test_a_search_page_without_a_read_feed_raises(page):
    with pytest.raises(transport.UnexpectedPageError):
        CALLS["search"](_page(page))


def test_the_real_search_page_with_changed_links_raises(search_kjfk_live_html):
    page = search_kjfk_live_html.replace("/archive.php?m=", "/listen/")
    with pytest.raises(transport.UnexpectedPageError):
        CALLS["search"](_page(page))


@pytest.mark.parametrize("code", [403, 503])
def test_a_failed_export_writes_no_combined_file_and_no_manifest(tmp_path, code):
    (tmp_path / "manifest.json").write_text("{}")
    with pytest.raises(requests.HTTPError):
        dataset.export_all(str(tmp_path), feed_types=["hf"], transport=_status(code))
    assert list(tmp_path.iterdir()) == []


def test_a_failed_top_feeds_page_fails_the_export(tmp_path, search_kjfk_html):
    def reply(url, params):
        return _response(503) if "topfeeds" in url else _response(body=search_kjfk_html.encode())

    with pytest.raises(requests.HTTPError):
        dataset.export_all(str(tmp_path), feed_types=["hf"], transport=_transport(reply))
    assert not (tmp_path / "manifest.json").exists()


def _station(mount, table=""):
    return (f'<table class="body"><tr><td><strong>{mount}</strong></td></tr>'
            f'<tr><td><a href="/archive.php?m={mount}">a</a></td></tr></table>{table}')


def _freqs(frequency):
    return (f'<table class="freqTable"><tr><td>F</td><td>Hz</td></tr>'
            f'<tr><td>Tower</td><td>{frequency}</td></tr></table>')


@pytest.mark.parametrize("parse", [scraper.parse_search_html, scraper.parse_feedindex_html])
def test_a_station_without_a_table_takes_no_other_table(parse):
    spacer = '<table class="body"><tr><td>spacer</td></tr></table>'
    page = _station("aaaa_one") + spacer + _station("bbbb_two", _freqs("119.1")) + _station("cccc_three")
    assert [[f.frequency for f in feed.frequencies] for feed in parse(page)] == [[], ["119.1"], []]


FORM = (pathlib.Path(__file__).parent / "fixtures" / "archive_kjfk_gnd_live.html").read_text(encoding="utf-8")


class Archive(Session):
    """The saved archive page, a made-up reply to its form, and ``audio(url)``."""

    def __init__(self, audio, answer=None):
        super().__init__(lambda url, params: _response(body=FORM.encode()) if "archive.php" in url else audio(url))
        self.answer, self.posted = answer, []

    def post(self, url, data=None, **kwargs):
        self.posted.append((url, data, kwargs))
        link = f"https://archive.liveatc.net/kjfk/KJFK-{data['time']}.mp3?md5=a&amp;expires=1"
        return _response(body=(self.answer or f'<a href="{link}">mp3</a>').encode())


def _archive(audio, answer=None):
    t = _transport(None)
    t._session = Archive(audio, answer)
    return t


def _range(tmp_path, t):
    return archive.download_range("kjfk_gnd", "20260609", [12], str(tmp_path), transport=t,
                                  get_token=lambda: "token")


@pytest.mark.parametrize("code", [403, 503])
def test_a_refused_download_raises(tmp_path, code):
    with pytest.raises(requests.HTTPError):
        _range(tmp_path, _archive(lambda url: _response(code)))
    assert list(tmp_path.iterdir()) == []


def test_a_half_hour_that_is_not_there_is_skipped(tmp_path):
    def reply(url):
        return _response(404) if "1200Z" in url else _response(body=MP3, content_type="audio/mpeg")

    assert [p.name for p in _range(tmp_path, _archive(reply))] == ["KJFK-1230Z.mp3"]


@pytest.mark.parametrize("body, content_type", [
    (b"Link Required", "text/html"),
    (b"Link Required", "audio/mpeg"),
    (b'{"error":"Link Required"}', "application/json"),
    (bytes(100) + MP3, "text/plain"),
    (b"", "audio/mpeg"),
], ids=["page", "page-labelled-audio", "json", "noise-labelled-text", "empty"])
def test_a_download_that_is_not_audio_leaves_no_file(tmp_path, body, content_type):
    t = _archive(lambda url: _response(body=body, content_type=content_type))
    with pytest.raises(transport.UnexpectedPageError, match="no audio"):
        _range(tmp_path, t)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("data", [MP3, b"ID3\x04\x00" + bytes(20), bytes(100) + MP3],
                         ids=["frame", "id3", "cut-in-a-frame"])
def test_audio_is_saved(tmp_path, data):
    t = _transport(lambda url, params: _response(body=data, content_type="application/octet-stream"))
    item = ArchiveFile(mount_id="k", filename="k.mp3", date="d", time="t", url="https://archive.liveatc.net/k.mp3")
    assert archive.download_archive_file(item, str(tmp_path), transport=t).read_bytes() == data


@pytest.mark.parametrize("body, content_type", [
    (b"<html>blocked</html>", "text/html"), (b"", "audio/mpeg"),
    (b'{"error":"Link Required"}', "application/json"),
], ids=["page", "nothing", "json"])
def test_a_live_recording_that_is_not_audio_leaves_no_file(tmp_path, monkeypatch, body, content_type):
    monkeypatch.setitem(__import__("sys").modules, "curl_cffi.requests", None)
    t = _transport(lambda url, params: _response(body=body, content_type=content_type))
    with pytest.raises(transport.UnexpectedPageError):
        archive.stream_live("kjfk_gnd", str(tmp_path / "a.mp3"), seconds=1, transport=t)
    assert list(tmp_path.iterdir()) == []


def test_the_command_line_says_why_and_exits_with_1(monkeypatch, capsys):
    monkeypatch.setattr(transport, "_default_transport", _status(403))
    monkeypatch.setattr("sys.argv", ["pyliveatc", "archive", "kjfk_app"])
    with pytest.raises(SystemExit) as stop:
        main()
    assert stop.value.code == 1
    assert "403" in capsys.readouterr().err


def test_an_archive_page_that_lists_no_file_raises(archive_kjfk_gnd_live_html):
    with pytest.raises(transport.UnexpectedPageError):
        archive.fetch_archive_listing("kjfk_gnd", transport=_page(archive_kjfk_gnd_live_html))


def test_a_search_page_with_new_markup_is_not_an_empty_result():
    page = '<title>Airport Detail: KJFK | LiveATC.net</title><a href="/archive.php?m=kjfk_gnd">a</a>'
    with pytest.raises(transport.UnexpectedPageError):
        CALLS["search"](_page(page))


@pytest.mark.parametrize("data", [MP3, b"ID3\x04\x00" + bytes(20)], ids=["frame", "id3"])
def test_an_mp3_labelled_as_text_is_saved(tmp_path, data):
    t = _transport(lambda url, params: _response(body=data, content_type="text/plain"))
    item = ArchiveFile(mount_id="k", filename="k.mp3", date="d", time="t", url="https://archive.liveatc.net/k.mp3")
    assert archive.download_archive_file(item, str(tmp_path), transport=t).read_bytes() == data


class CurlError(Exception):
    """Like the error of curl_cffi: not a requests exception."""


def _refused(url, params):
    raise CurlError("(7) Failed to connect")


@pytest.mark.parametrize("call", CALLS)
def test_a_refused_connection_raises_the_library_error(call):
    with pytest.raises(transport.TransportError, match="Failed to connect"):
        CALLS[call](_transport(_refused))


class _Cut:
    headers = {"Content-Type": "audio/mpeg"}

    def raise_for_status(self):
        pass

    def close(self):
        pass

    def iter_content(self, chunk_size):
        yield MP3 * 20
        raise CurlError("(18) transfer closed")


def test_a_cut_recording_raises_and_keeps_the_old_file(tmp_path, monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "curl_cffi.requests", None)
    out = tmp_path / "a.mp3"
    out.write_bytes(b"old")
    t = _transport(lambda url, params: _Cut())
    with pytest.raises(transport.TransportError, match="transfer closed"):
        archive.stream_live("kjfk_gnd", str(out), seconds=5, transport=t)
    assert [p.name for p in tmp_path.iterdir()] == ["a.mp3"] and out.read_bytes() == b"old"


def test_the_command_line_reports_a_refused_connection(monkeypatch, capsys):
    monkeypatch.setattr(transport, "_default_transport", _transport(_refused))
    monkeypatch.setattr("sys.argv", ["pyliveatc", "search", "KJFK"])
    with pytest.raises(SystemExit) as stop:
        main()
    assert stop.value.code == 1
    assert "Failed to connect" in capsys.readouterr().err


def test_a_search_without_a_feed_raises_an_error_that_names_the_causes():
    import pyliveatc

    with pytest.raises(pyliveatc.NoFeedsFound) as raised:
        CALLS["search"](_page("<title>Airport Detail: KJFK | LiveATC.net</title>"))
    assert isinstance(raised.value, pyliveatc.UnexpectedPageError)
    for cause in ("no feed matches", "blocked the request", "page layout changed"):
        assert cause in str(raised.value)


def test_the_command_line_names_the_causes_without_a_traceback(monkeypatch, capsys):
    monkeypatch.setattr(transport, "_default_transport",
                        _page("<title>Airport Detail: ZZZZ | LiveATC.net</title>"))
    monkeypatch.setattr("sys.argv", ["pyliveatc", "search", "ZZZZ"])
    with pytest.raises(SystemExit) as stop:
        main()
    err = capsys.readouterr().err
    assert stop.value.code == 1
    assert err.startswith("error: ") and "no feed matches" in err and "Traceback" not in err


def test_the_form_gives_the_signed_file_of_the_selected_facility():
    t = _archive(None)
    got = archive.request_archive_file("kjfk_gnd", "20260609", "1200Z", "token", transport=t)
    [(url, data, kwargs)] = t._session.posted
    assert url == "https://www.liveatc.net/archive-response.php"
    assert data == {"date": "20260609", "requrl": "/archive.php?m=kjfk_gnd", "facility": "KJFK-Gnd",
                    "time": "1200Z", "cf-turnstile-response": "token"}
    assert got.url == "https://archive.liveatc.net/kjfk/KJFK-1200Z.mp3?md5=a&expires=1"
    assert got.filename == "KJFK-1200Z.mp3"


def test_the_form_reply_can_give_an_m4a():
    t = _archive(None, answer=r'<script>var AUDIO_URL = "\/archive-cache\/x.m4a?md5=a&expires=1";</script>')
    got = archive.request_archive_file("kjfk_gnd", "20260609", "1200Z", "token", transport=t)
    assert got.url == "https://www.liveatc.net/archive-cache/x.m4a?md5=a&expires=1"


@pytest.mark.parametrize("answer", ["<div>Verification failed</div>", " "], ids=["refusal", "blank"])
def test_a_form_reply_without_a_file_raises(answer):
    with pytest.raises(transport.UnexpectedPageError, match="no file URL"):
        archive.request_archive_file("kjfk_gnd", "20260609", "1200Z", "token", transport=_archive(None, answer))


def test_a_download_without_a_token_sends_no_request(tmp_path):
    t = _transport(_refused)
    with pytest.raises(transport.UnexpectedPageError, match="get_token"):
        archive.download_range("kjfk_gnd", "20260609", [12], str(tmp_path), transport=t)


class Recorder(Session):
    """Keeps the options of each request."""

    def __init__(self):
        super().__init__(lambda url, params: _response(body=MP3, content_type="audio/mpeg"))
        self.asked = []

    def get(self, url, params=None, **kwargs):
        self.asked.append(kwargs)
        return self.reply(url, params)

    post = get


@pytest.mark.parametrize("own, mine, expected", [(None, None, (10.0, 60.0)), (None, 5, 5), (7, 5, 7)],
                         ids=["default", "transport", "session"])
def test_each_request_has_a_time_limit(tmp_path, monkeypatch, own, mine, expected):
    monkeypatch.setitem(__import__("sys").modules, "curl_cffi.requests", None)
    transport.set_delay(0)
    t = transport.Transport(timeout=mine) if mine else transport.Transport()
    t._session = session = Recorder()
    if own:
        session.timeout = own
    t.get("/x")
    t.post("/x", {})
    t.get_bytes("https://x")
    t.stream_bytes("https://x", nbytes=10)
    archive.stream_live("kjfk_gnd", str(tmp_path / "a.mp3"), seconds=0, transport=t)
    assert [kwargs["timeout"] for kwargs in session.asked] == [expected] * 5


def test_a_curl_recording_has_the_time_limit(tmp_path, monkeypatch):
    session = Recorder()
    session.__dict__["timeout"] = 30  # the default of curl_cffi, not of the caller
    # curl-cffi is an optional extra, so the module is made here
    curl = types.SimpleNamespace(Session=lambda **kwargs: session)
    monkeypatch.setitem(sys.modules, "curl_cffi.requests", curl)
    archive.stream_live("kjfk_gnd", str(tmp_path / "a.mp3"), seconds=0,
                        transport=transport.Transport(timeout=5))
    assert session.asked[0]["timeout"] == 5
