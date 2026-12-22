# Audio
<!-- agent-hint
covers: how to record a live stream, and what the archive calls can do
source: pyliveatc/archive.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: connection.md
-->

## Record a live stream

`stream_live(mount_id, dest_path, seconds=30)` writes the stream of one feed to a file and returns the number of bytes. It stops after the first block of data that arrives after `seconds`. An answer that is not audio raises `UnexpectedPageError`. A failed recording leaves an older file at `dest_path` as it was.

With `curl-cffi` installed, the call uses its own session, and it ignores the `transport` argument.

```bash
python -c "import pyliveatc; pyliveatc.stream_live('kjfk_twr', 'tower.mp3', seconds=30)"
```

## Archive

The site serves archive files at signed addresses that a form with a bot check gives out. pyliveatc does not fill in that form ([issue 16](https://github.com/LeMetadatarr/pyliveatc/issues/16)).

| Call | What it does |
| :--- | :--- |
| `list_archive_facilities()` | The facilities of the archive form, as `display_name` and `facility_key`. The key is not a mount identifier |
| `fetch_archive_listing(mount_id)` | The files that the page of the feed lists. The current page lists none, so it raises `UnexpectedPageError` |
| `download_range(mount_id, date, hours, dest_dir)` | Asks for unsigned addresses, two for each hour. It skips an address that answers 404. An answer that is not audio raises `UnexpectedPageError` |
| `download_archive_file(archive_file, dest_dir)` | Writes one `ArchiveFile` to disk, only when the answer is audio |
| `build_archive_url(mount_id, date, time_z)` | The unsigned address of one half hour |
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
