# Audio
<!-- agent-hint
covers: how to record a live stream, and what the archive calls can do
source: pyliveatc/archive.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: connection.md
-->

## Record a live stream

`stream_live(mount_id, dest_path, seconds=30)` writes the stream of one feed to a file and returns the number of bytes. It stops after the first block of data that arrives after `seconds`. An answer that is not audio raises `UnexpectedPageError`. An HTTP status of 400 or higher raises `TransportError` with `curl-cffi`, and `requests.HTTPError` without it or with an [anonymous](connection.md#anonymous-mode) transport. A bot challenge with such a status raises `TransportError` in each case. A failed recording leaves an older file at `dest_path` as it was.

With `curl-cffi` installed, the call uses its own session, and takes only the time limit from the `transport` argument. An anonymous transport is used as it is.

```bash
python -c "import pyliveatc; pyliveatc.stream_live('kjfk_twr', 'tower.mp3', seconds=30)"
```

## Archive

The site gives an archive file only through the form on its archive page. The form needs a Cloudflare Turnstile token, which a person gets in a browser. pyliveatc sends the form with your token. This route is not proven: no live reply of the form has been read.

`request_archive_file(mount_id, date, time_z, turnstile_token)` returns an `ArchiveFile` with the signed address. `date` is `YYYYMMDD` and `time_z` is `HHMMZ`, both in UTC. `time_z` is one of `pyliveatc.ARCHIVE_TIME_SLOTS`. Each token serves one request. A reply without a signed address raises `UnexpectedPageError`.

The next commands ask you for a token and reach the live site.

```py
from pyliveatc import download_archive_file, request_archive_file

token = input("cf-turnstile-response from a browser: ")
file = request_archive_file("kjfk_app", "20260609", "1200Z", token)
print(download_archive_file(file, "./audio"))
```

`download_range(mount_id, date, hours, dest_dir, get_token=...)` gets the two half hours of each hour. It calls `get_token` once for each half hour, so each call needs a new token. Without `get_token` it raises `UnexpectedPageError` and sends no request. It skips a file that answers 404.

| Call | What it does |
| :--- | :--- |
| `list_archive_facilities()` | The facilities of the archive form, as `display_name` and `facility_key`. The key is not a mount identifier |
| `fetch_archive_listing(mount_id)` | The files that the page of the feed lists. The current page lists none, so it raises `UnexpectedPageError` |
| `download_archive_file(archive_file, dest_dir)` | Writes one `ArchiveFile` to disk, only when the answer is audio. A signed address never goes to the Internet Archive |
| `build_archive_url(mount_id, date, time_z)` | The unsigned address of one half hour, for reference only. The server rejects it, so `download_archive_file` raises `UnexpectedPageError` |
| `parse_archive_html(html, mount_id)` | The files that a page you have lists |

```python
import pyliveatc

print(pyliveatc.build_archive_url("kxxx_twr", "20000101", "1200"))
page = "<a href='https://archive.liveatc.net/kxxx/kxxx_twr-20000101-1200Z.mp3?md5=x'>file</a>"
for file in pyliveatc.parse_archive_html(page, "kxxx_twr"):
    print(file.date, file.time, file.filename)
```

```text
https://archive.liveatc.net/kxxx_twr/kxxx_twr-20000101-1200Z.mp3
20000101 1200Z kxxx_twr-20000101-1200Z.mp3
```

An `ArchiveFile` has `mount_id`, `filename`, `date`, `time` and `url`.

---
[← Find feeds](client.md) · [Home](index.md) · [Next →](connection.md)
