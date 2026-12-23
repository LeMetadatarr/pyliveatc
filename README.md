# pyliveatc
<!-- agent-hint
covers: what pyliveatc is, how to install it and one first request
source: pyliveatc/__init__.py, pyliveatc/scraper.py, pyliveatc/transport.py, pyproject.toml
generated: no
verify: python ../.github/scripts/check_examples.py
see: docs/index.md
-->

pyliveatc is a Python client for [LiveATC.net](https://www.liveatc.net), which streams air traffic control radio. It searches feeds by airport code, lists feeds by category and by listener count, records a live stream and writes the feed catalogue to JSONL files. It can ask for archive files through the form of the site. It needs no API key.

An archive file needs a token that a person gets from a form in a browser, and this route is not proven against the live site. See [Audio](docs/audio.md#archive). The library does not transcribe or play audio.

You are responsible for the terms of [LiveATC.net](https://www.liveatc.net).

## Install

You need Python 3.11 or later. Install from a clone. The project `pyliveatc` on PyPI is a package of another author, so `pip install pyliveatc` does not install this library.

```bash
git clone https://github.com/LeMetadatarr/pyliveatc
cd pyliveatc
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow .
```

## Quickstart

The output comes from [synthetic pages](docs/fixtures/README.md).

```python
import pyliveatc

for feed in pyliveatc.search("kxxx"):
    print(feed.title, feed.mount_id, "up" if feed.up else "down")
```

```text
KXXX Example Tower kxxx_twr up
KXXX Example Ground kxxx_gnd down
```

## Documentation

| Page | What you get there |
| :--- | :--- |
| [Documentation index](docs/index.md) | The reading order |
| [Find feeds](docs/client.md) | Calls, fields, errors |
| [Audio](docs/audio.md) | Live recording and the archive |
| [Connection](docs/connection.md) | Delay, modes, time limits |
| [Command line](docs/cli.md) | The commands |
| [Datasets](docs/dataset.md) | The JSONL export |

The scripts in [examples/](examples/) reach the live site.

## License

The code is Apache-2.0.
