# pyliveatc

Python client for LiveATC.net feed pages and streams.

## Map

| Path | Holds |
| :--- | :--- |
| `pyliveatc/transport.py` | `Transport`, delay, errors, page check |
| `pyliveatc/scraper.py` | Feed pages |
| `pyliveatc/archive.py` | Archive page, downloads, live recording |
| `pyliveatc/models.py` | `Feed`, `TopFeed`, `Frequency`, `ArchiveFile` |
| `pyliveatc/dataset.py` | JSONL export |
| `tests/` | Offline tests on saved pages, and tests marked `live` |
| `docs/fixtures/` | Synthetic pages for the examples of the docs |

## Commands

```bash
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow -e ".[test]"
unshare -rn pytest -q -m "not live"
git clone https://github.com/LeMetadatarr/.github ../.github  # once
python ../.github/scripts/check_examples.py
```

CI checks the examples with `.github/workflows/docs.yml`, which calls the checker of [LeMetadatarr/.github](https://github.com/LeMetadatarr/.github).

## Rules

- A plain `pytest` leaves out the tests that reach the live site. `pytest -m live` runs them.
- A page that fails raises. Do not turn an error into an empty result.
- A change of a model field changes the tables in `docs/`.
- Never edit `pyliveatc/version.py` or `CHANGELOG.md`. The release workflows write them.
