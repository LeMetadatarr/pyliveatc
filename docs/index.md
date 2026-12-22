# pyliveatc documentation
<!-- agent-hint
covers: the reading order of the docs and one line for each page
source: docs/
generated: no
verify: diff <(ls docs/*.md | grep -v index.md | xargs -n1 basename | sort) <(grep -o '([a-z0-9-]*\.md)' docs/index.md | tr -d '()' | sort -u)
see: ../README.md
-->

pyliveatc reads the feed pages of LiveATC.net and returns Python objects. To install it, see the [quickstart](../README.md#quickstart).

## Pages

| Page | What you get there |
| :--- | :--- |
| [Find feeds](client.md) | Calls, fields, errors |
| [Audio](audio.md) | Live recording and the limits of the archive |
| [Connection](connection.md) | Delay, modes, time limits |
| [Command line](cli.md) | The commands |
| [Datasets](dataset.md) | The JSONL export |
