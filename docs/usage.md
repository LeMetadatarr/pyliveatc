# Usage

## Install

```bash
pip install pyliveatc
pip install "pyliveatc[stealth]"   # add curl-cffi TLS impersonation (recommended)
pip install "pyliveatc[anon]"      # add IP rotation
```

## Search by airport

```python
from pyliveatc import search

feeds = search("KJFK")
for feed in feeds:
    print(feed.title, feed.stream_url, "UP" if feed.up else "DOWN")
    for freq in feed.frequencies:
        print(f"  {freq.title}: {freq.frequency}")
```

A search that reads no feed raises `NoFeedsFound`, unless the page is a station
without feeds: no feed matches, the site blocked the request, or the page layout
changed.

## Top feeds

```python
from pyliveatc import fetch_topfeeds

for tf in fetch_topfeeds():
    print(f"#{tf.rank} {tf.title}: {tf.listener_count} listeners")
```

## Browse by category

```python
from pyliveatc import fetch_feedindex, FEED_TYPES

print(FEED_TYPES)
# ['all', 'class-b', 'class-d', 'us-artcc', 'international-eu', ...]

feeds = fetch_feedindex("international-eu")
for f in feeds:
    print(f.icao, f.title)
```

## Archive listing

```python
from pyliveatc import fetch_archive_listing

files = fetch_archive_listing("kjfk_app")
for af in files[:5]:
    print(af.filename, af.url)
```

A page that lists no file raises `UnexpectedPageError`. The page of the current
site has only a form.

## Resolve the live stream URL

```python
from pyliveatc import get_stream_url

url = get_stream_url("kjfk_gnd", icao="kjfk")
# "https://s1-bos.liveatc.net/kjfk_gnd", or None if the player page holds no
# stream URL. A failed request or a page that is not LiveATC's raises.
```

## List archived facilities

```python
from pyliveatc import list_archive_facilities

for facility in list_archive_facilities()[:5]:
    print(facility["display_name"], facility["facility_key"])
```

## Download archive audio

The site gives an archive file only through the form on its archive page, which
needs a Cloudflare Turnstile token from a browser. The reply of that form is not
proven: no live reply has been read.

`request_archive_file(mount_id, date, time_z, turnstile_token)` sends the form
and returns an `ArchiveFile` with the signed URL. `date` is `YYYYMMDD` and
`time_z` is `HHMMZ`, both in UTC. Each token serves one request. A reply without
a signed URL raises `UnexpectedPageError`.

```python
from pyliveatc import download_archive_file, request_archive_file

token = input("cf-turnstile-response from a browser: ")
file = request_archive_file("kjfk_app", "20260609", "1200Z", token)
print(download_archive_file(file, "./audio"))
```

`download_range` gets the two half hours of each hour. It calls `get_token` once
for each half hour, and it raises `UnexpectedPageError` without `get_token`. It
skips a file that the server does not have (HTTP 404).

```python
from pyliveatc import download_range

paths = download_range(
    mount_id="kjfk_app",
    date="20260609",
    hours=[12, 13],
    dest_dir="./audio",
    get_token=lambda: input("new cf-turnstile-response: "),
)
```

## Custom transport

```python
from pyliveatc import Transport, search

t = Transport(mode="curl_cffi", anon=True)
feeds = search("EGLL", transport=t)
t.close()
```

With `anon=True` or `PYLIVEATC_ANON`, a request goes through a proxy or it
raises. It never goes direct. A missing `anon` extra raises `ImportError`. The
modes `flaresolverr` and `wayback` raise `ValueError`.

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `PYLIVEATC_MODE` | `curl_cffi` | Transport mode: `curl_cffi`, `requests`, `flaresolverr`, `wayback` |
| `PYLIVEATC_ANON` | unset | Set to `1` to send each request through a proxy |
| `PYLIVEATC_DELAY` | `1.5` | Seconds between requests |
| `PYLIVEATC_FLARESOLVERR` | `http://localhost:8191` | FlareSolverr URL (without trailing `/v1`) |

---
[← API](api.md) · [Home](README.md) · [Architecture →](architecture.md)
