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
| `flaresolverr` | Sends the request through a FlareSolverr server, which runs a browser. The solver limit is 120 seconds |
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
| `PYLIVEATC_ANON` | A value turns on the [anonymous mode](#anonymous-mode) |

`Transport(mode=..., anon=..., flaresolverr_url=...)` sets the same values in code.

## Anonymous mode

`anon=True` or `PYLIVEATC_ANON` sends each request through a SOCKS5 proxy, the live recording included. It needs the `anon` extra:

```bash
uv pip install --prerelease=allow ".[anon]"
```

| Case | Result |
| :--- | :--- |
| The package of the extra is missing | `ImportError` before any request |
| Mode `flaresolverr` or `wayback` | `ValueError` |
| Built-in proxy lists | A request to LiveATC goes through a proxy or raises. It does not go direct |
| A custom SOCKS entry with only an `http` URL | On a redirect to `https`, the host name can still be looked up directly ([anon_requests issue 23](https://github.com/LeMetadatarr/anon_requests/issues/23)) |

## Time limits

A request has 10 seconds to connect and can have 60 seconds of silence. This is not a limit on a whole stream. `Transport(timeout=...)` changes it.

---
[← Audio](audio.md) · [Home](index.md) · [Next →](cli.md)
