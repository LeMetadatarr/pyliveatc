---
name: pyliveatc
description: Find air traffic control radio feeds and frequencies on LiveATC.net, record a live stream and ask for archive audio with a browser token.
---
# pyliveatc

## Install

Install from a clone, with Python 3.11 or later. The project `pyliveatc` on PyPI is a package of another author.

```bash
git clone https://github.com/LeMetadatarr/pyliveatc
cd pyliveatc
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow .
```

## Calls

| Question | Call |
| :--- | :--- |
| Feeds and frequencies of an airport | `search(code)` |
| The most popular feeds | `fetch_topfeeds()` |
| Feeds of a region or class | `fetch_feedindex(feed_type)` |
| Record the radio | `stream_live(mount_id, path, seconds)` |
| Get an archive file | `request_archive_file(mount_id, date, time_z, turnstile_token)` |

The pages [Find feeds](docs/client.md) and [Audio](docs/audio.md) give the fields and the errors. An archive file needs a token that a person gets from a form in a browser. Do not promise an old recording: no live reply of that form has been read.

## Report the results

- Name LiveATC.net as the source.
- `up` is the state of the feed when the page was read.
- An error means that the page was not read. `NoFeedsFound` does not prove that an airport has no feed.
