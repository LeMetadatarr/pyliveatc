# Find feeds
<!-- agent-hint
covers: the calls that list feeds, their fields and their errors
source: pyliveatc/scraper.py, pyliveatc/models.py, pyliveatc/transport.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: audio.md
-->

This page finds feeds. The examples use [synthetic pages](fixtures/README.md).

## Example

```python
import pyliveatc

feed = pyliveatc.search("kxxx")[0]
print(feed.icao, [(f.title, f.frequency) for f in feed.frequencies])
print(feed.stream_url)

for top in pyliveatc.fetch_topfeeds():
    print(top.rank, top.title, top.listener_count)

print(len(pyliveatc.fetch_feedindex("hf")))
```

```text
KXXX [('Tower', '118.000')]
http://d.liveatc.net/kxxx_twr
1 KXXX Example Tower 250
2
```

## Calls

| Call | Returns |
| :--- | :--- |
| `search(icao)` | List of `Feed` for an airport or centre code |
| `fetch_feedindex(feed_type="all")` | List of `Feed` of one category |
| `iter_feedindex(feed_type="all")` | The same feeds, one at a time |
| `iter_all_feeds()` | Each feed of all categories one time. It reads eight pages |
| `fetch_topfeeds()` | List of `TopFeed`, in rank order |
| `get_stream_url(mount_id, icao="")` | The stream address on the player page, or `None` when the page holds none |

The categories are in `FEED_TYPES`: `all`, `class-b`, `class-d`, `us-artcc`, `international-eu`, `international-as`, `hf` and `canada`. A mount identifier, such as `kxxx_twr`, names one feed.

`parse_search_html`, `parse_feedindex_html` and `parse_topfeeds_html` read a page that you have.

## Fields

| Object | Fields and properties |
| :--- | :--- |
| `Feed` | `mount_id`, `title`, `up`, `frequencies`, `icao`, `stream_url`, `archive_url`, `to_dict()` |
| `TopFeed` | `rank`, `mount_id`, `title`, `listener_count`, `up`, `frequencies`, `icao`, `stream_url`, `archive_url`, `to_feed()`, `to_dict()` |
| `Frequency` | `title`, `frequency` |

`icao` is the first four letters of `mount_id`, or empty. `stream_url` is built from `mount_id`. A `TopFeed` has no frequencies, and its `up` is `True` when the page shows no state.

## No match and errors

`search` returns an empty list only for a station page that has no feed. When the page gives no feed and is not such a page, it raises `NoFeedsFound`. The cause can be no match, a block or a changed layout.

```python
import pyliveatc
import requests

try:
    pyliveatc.search("knone")
except pyliveatc.NoFeedsFound:
    print("no feed read")

try:
    pyliveatc.search("kdown")
except requests.HTTPError as error:
    print(error.response.status_code)
```

```text
no feed read
500
```

| Error | Cause |
| :--- | :--- |
| `requests.HTTPError` | HTTP status 400 or higher |
| `TransportError` | No answer: a network failure, a time out or a bot challenge |
| `UnexpectedPageError` | The page is not a LiveATC page, or a list page gave no feed |
| `NoFeedsFound` | A search read no feed. It is a subclass of `UnexpectedPageError` |

`TransportError` and `UnexpectedPageError` are subclasses of `RuntimeError`.

The text of an error and the log lines of a request show `?***` in place of the signature of a download address. The real address is in `error.response.url`, or in `error.__cause__.request.url` for a `TransportError` of `requests`.

---
[Home](index.md) · [Next →](audio.md)
