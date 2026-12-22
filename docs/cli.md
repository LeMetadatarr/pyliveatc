# Command line
<!-- agent-hint
covers: the commands of python -m pyliveatc
source: pyliveatc/__main__.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: dataset.md
-->

```bash
python -m pyliveatc search KJFK
python -m pyliveatc topfeeds
python -m pyliveatc feedindex --type international-eu
python -m pyliveatc dataset --out ./data --types class-b
```

| Command | Result |
| :--- | :--- |
| `search <code>` | The feeds of an airport, with mount, stream address and frequencies |
| `topfeeds` | The feeds with the most listeners |
| `feedindex [--type TYPE]` | The feeds of one category, `all` by default |
| `dataset [--out DIR] [--types TYPE ...]` | The [export](dataset.md). `DIR` is `./liveatc_data` by default |
| `archive <mount_id>` | The files that the archive page lists. It fails on the current site ([issue 16](https://github.com/LeMetadatarr/pyliveatc/issues/16)) |
| `download <mount_id> --date YYYYMMDD [--hours H ...] [--dest DIR]` | The [archive download](audio.md#archive). Hours are UTC, `0` by default, and `DIR` is `./atc_audio` |

A request or page error prints `error:` and the cause, and the exit code is 1.

---
[← Connection](connection.md) · [Home](index.md) · [Next →](dataset.md)
