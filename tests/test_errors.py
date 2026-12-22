"""A server error or an odd page raises; it never becomes an empty result. No network."""
import json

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


def test_a_search_for_an_unknown_code_is_empty():
    assert CALLS["search"](_page("<title>Airport Detail: ZZZZ | LiveATC.net</title>")) == []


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


@pytest.mark.parametrize("code", [403, 503])
def test_a_refused_download_raises(tmp_path, code):
    with pytest.raises(requests.HTTPError):
        archive.download_range("kjfk_app", "20260609", [12], str(tmp_path), transport=_status(code))
    assert list(tmp_path.iterdir()) == []


def test_a_half_hour_that_is_not_there_is_skipped(tmp_path):
    def reply(url, params):
        return _response(404) if "1200Z" in url else _response(body=MP3, content_type="audio/mpeg")

    paths = archive.download_range("kjfk_app", "20260609", [12], str(tmp_path), transport=_transport(reply))
    assert [p.name for p in paths] == ["kjfk_app-20260609-1230Z.mp3"]


@pytest.mark.parametrize("body, content_type", [
    (b"Link Required", "text/html"),
    (b"Link Required", "audio/mpeg"),
    (MP3, "text/html"),
    (b"", "audio/mpeg"),
], ids=["page", "page-labelled-audio", "text-type", "empty"])
def test_a_download_that_is_not_audio_leaves_no_file(tmp_path, body, content_type):
    t = _transport(lambda url, params: _response(body=body, content_type=content_type))
    with pytest.raises(transport.UnexpectedPageError):
        archive.download_range("kjfk_app", "20260609", [12], str(tmp_path), transport=t)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("data", [MP3, b"ID3\x04\x00" + bytes(20), bytes(100) + MP3],
                         ids=["frame", "id3", "cut-in-a-frame"])
def test_audio_is_saved(tmp_path, data):
    t = _transport(lambda url, params: _response(body=data, content_type="application/octet-stream"))
    item = ArchiveFile(mount_id="k", filename="k.mp3", date="d", time="t", url="https://archive.liveatc.net/k.mp3")
    assert archive.download_archive_file(item, str(tmp_path), transport=t).read_bytes() == data


@pytest.mark.parametrize("body, content_type", [(b"<html>blocked</html>", "text/html"), (b"", "audio/mpeg")],
                         ids=["page", "nothing"])
def test_a_live_recording_that_is_not_audio_leaves_no_file(tmp_path, monkeypatch, body, content_type):
    monkeypatch.setitem(__import__("sys").modules, "curl_cffi.requests", None)
    t = _transport(lambda url, params: _response(body=body, content_type=content_type))
    with pytest.raises(transport.UnexpectedPageError):
        archive.stream_live("kjfk_gnd", str(tmp_path / "a.mp3"), seconds=1, transport=t)
    assert list(tmp_path.iterdir()) == []


def test_the_command_line_says_why_and_exits_with_1(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(transport, "_default_transport", _status(403))
    monkeypatch.setattr("sys.argv", ["pyliveatc", "download", "kjfk_app", "--date", "20260609",
                                     "--dest", str(tmp_path)])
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
