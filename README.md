# httpstat

**Lightweight HTTP benchmarking CLI (like wrk lite).** Single-file Python, zero dependencies.

## Install

```bash
curl -O https://raw.githubusercontent.com/milishiajay/httpstat/main/httpstat.py
chmod +x httpstat.py
sudo mv httpstat.py /usr/local/bin/httpstat
```

Or clone and run directly:

```bash
git clone https://github.com/milishiajay/httpstat.git
cd httpstat
python3 httpstat.py https://example.com
```

## Usage

```bash
httpstat https://example.com                    # Quick 10 requests
httpstat https://example.com -n 100 -c 10       # 100 requests, 10 concurrent
httpstat https://example.com -n 200 -c 20 -d 5  # 200 req, 20 concurrent, 5s max
httpstat https://api.example.com -H 'Auth: Bearer tok' --json  # Custom headers, JSON output
httpstat --version                              # Show version
httpstat --help                                 # Full help
```

Output includes: request rate, throughput, latency (avg/min/max/P50/P90/P99), and status code distribution.

## Pro Upgrade — $3-5 one-time

Unlock multi-endpoint benchmarking, CSV/JSON export with percentile breakdowns, latency heatmaps & ASCII histograms, POST/PUT/PATCH request body support, ramp-up patterns, sustained load testing, and TLS handshake timing breakdown.

Send $3-5 to one of these addresses, then email the transaction hash to `pro@httpstat.dev`:

- **ETH / Arbitrum:** `0xCCB45f967133BfA2a15300dFB9f11b838c717Aa7`
- **SOL:** `5au1npXjnAJzAaUZPJjocmguvKfeQAqZDcj1L2uW8b1a`

Include your wallet address for license key generation.

Run `httpstat --pro` anytime to see these addresses.

## Requirements

- Python 3.8+
- No pip dependencies (stdlib only)
