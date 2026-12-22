# Connection
<!-- agent-hint
covers: the request delay, the transport modes, time limits and environment variables
source: pyliveatc/transport.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: cli.md
-->

## Delay

The default time between requests is 1.5 seconds. `set_delay(seconds)` or `PYLIVEATC_DELAY` changes it. pyliveatc does not retry.

## Modes

```python
import pyliveatc

transport = pyliveatc.Transport(mode="requests")
print(pyliveatc.search("kxxx", transport=transport)[0].mount_id)
transport.close()
```

```text
kxxx_twr
```

The output comes from a [synthetic page](fixtures/README.md).

The site answers many programs with a bot challenge. The session is an `unblock_requests.CloudflareSession`.

| Mode | Behaviour |
| :--- | :--- |
| `curl_cffi` (default) | Imitates the TLS of a browser when `curl-cffi` is installed, and uses plain `requests` without it |
| `requests` | Plain `requests` |
| `flaresolverr` | Sends the request through a FlareSolverr server, which runs a browser |
| `wayback` | Reads the latest copy in the Internet Archive. With no copy it raises `TransportError` |

Install `curl-cffi` with the `stealth` extra:

```bash
uv pip install --prerelease=allow ".[stealth]"
```

| Variable | Meaning |
| :--- | :--- |
| `PYLIVEATC_MODE` | The mode |
| `PYLIVEATC_FLARESOLVERR` | Address of the FlareSolverr server, `http://localhost:8191` by default |
| `PYLIVEATC_DELAY` | Seconds between requests |
| `PYLIVEATC_ANON` | A value turns on rotating proxies. It needs the `anon` extra, and does nothing without it |

`Transport(mode=..., anon=..., flaresolverr_url=...)` sets the same values in code.

## Time limits

With `curl-cffi` installed, curl stops a request after 30 seconds. Without it, a request has no time limit ([issue 17](https://github.com/LeMetadatarr/pyliveatc/issues/17)). The FlareSolverr server gets 120 seconds.

---
[← Audio](audio.md) · [Home](index.md) · [Next →](cli.md)
