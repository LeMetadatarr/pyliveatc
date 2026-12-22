# Datasets
<!-- agent-hint
covers: the JSONL export of the feed catalogue
source: pyliveatc/dataset.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: client.md
-->

This page writes the feed catalogue to files. The example uses [synthetic pages](fixtures/README.md).

## Example

```python
import pyliveatc

counts = pyliveatc.export_all("data", feed_types=["hf"])
for name, rows in counts.items():
    print(name, rows)
```

```text
feeds_hf.jsonl 2
feeds_all.jsonl 2
topfeeds.jsonl 1
```

`export_all(out_dir, feed_types=None, transport=None, include_topfeeds=True)` reads each category, then the top feeds. It writes one file for each category, `feeds_all.jsonl` without repeats, `topfeeds.jsonl` and `manifest.json`.

A page that fails raises. The manifest is written last, so a folder with no `manifest.json` holds an incomplete export. A new run reads all pages again and replaces the files.

## Fields

| File | Fields of a row |
| :--- | :--- |
| `feeds_*.jsonl` | `mount_id`, `title`, `up`, `icao`, `stream_url`, `archive_url`, `frequencies` |
| `topfeeds.jsonl` | `rank`, `mount_id`, `title`, `listener_count`, `up`, `icao`, `stream_url`, `frequencies` |

`export_feeds_jsonl`, `export_topfeeds_jsonl` and `export_archives_jsonl` write objects that you have, and return the number of rows.

---
[← Command line](cli.md) · [Home](index.md)
