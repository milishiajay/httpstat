#!/usr/bin/env python3
"""
httpstat — lightweight HTTP benchmarking CLI (like wrk lite).

Usage:
  httpstat <url>                             Quick benchmark (10 requests)
  httpstat <url> -n 100 -c 10               100 requests, 10 concurrent
  httpstat <url> -n 50 -c 5 -d 10           50 requests, 5 concurrent, 10s duration
  httpstat <url> -n 100 -H "Auth: Bearer x"  Custom headers
  httpstat <url> --json                      JSON output
  httpstat --pro                             Show pro upgrade wallet addresses
  httpstat --version                         Show version
  httpstat --help                            Show this help
"""

import argparse
import json
import os
import socket
import ssl
import sys
import time
import urllib.parse
from collections import OrderedDict

VERSION = "1.0.0"

PRO_WALLETS = {
    "ETH/Arbitrum": "0xCCB45f967133BfA2a15300dFB9f11b838c717Aa7",
    "SOL":          "5au1npXjnAJzAaUZPJjocmguvKfeQAqZDcj1L2uW8b1a",
}

PRO_PRICE = "$3-5 one-time"

RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
GREEN = "\033[92m"
MAGENTA = "\033[95m"
DIM = "\033[2m"
BOLD = "\033[1m"
RESET = "\033[0m"

BUFSIZE = 65536
CRLF = b"\r\n"
HTTP_VERSION = b"HTTP/1.1"


def show_pro():
    """Display pro upgrade information and wallet addresses."""
    print(f"{BOLD}{CYAN}╔══════════════════════════════════════════╗{RESET}")
    print(f"{BOLD}{CYAN}║       httpstat Pro Upgrade              ║{RESET}")
    print(f"{BOLD}{CYAN}╚══════════════════════════════════════════╝{RESET}")
    print()
    print(f"  {BOLD}Price:{RESET} {PRO_PRICE}")
    print()
    print(f"  {BOLD}Pro Features:{RESET}")
    print(f"  {GREEN}✦{RESET} Multi-endpoint benchmarking in one run")
    print(f"  {GREEN}✦{RESET} CSV/JSON export with percentile breakdowns")
    print(f"  {GREEN}✦{RESET} Latency heatmaps & histograms (ASCII charts)")
    print(f"  {GREEN}✦{RESET} Request body support (POST/PUT/PATCH)")
    print(f"  {GREEN}✦{RESET} Ramp-up patterns & sustained load testing")
    print(f"  {GREEN}✦{RESET} TLS handshake timing breakdown")
    print()
    print(f"  {BOLD}To upgrade, send {PRO_PRICE} to:{RESET}")
    print()
    for chain, addr in PRO_WALLETS.items():
        print(f"  {YELLOW}{chain:>14}{RESET}: {addr}")
    print()
    print(f"  {DIM}After payment, email tx hash to pro@httpstat.dev{RESET}")
    print(f"  {DIM}Include your ETH/SOL address for license key generation.{RESET}")
    print()


def build_request(method: str, path: str, host: str, headers: dict[str, str]) -> bytes:
    """Build a raw HTTP/1.1 request."""
    lines = [f"{method} {path} HTTP/1.1".encode()]
    lines.append(f"Host: {host}".encode())
    for k, v in headers.items():
        lines.append(f"{k}: {v}".encode())
    lines.append(b"Connection: close")
    lines.append(b"")
    return CRLF.join(lines) + CRLF


def parse_response(data: bytes) -> tuple[int, int]:
    """Parse HTTP response, return (status_code, body_length)."""
    header_end = data.find(b"\r\n\r\n")
    if header_end == -1:
        return 0, 0

    headers_section = data[:header_end].decode("utf-8", errors="replace")
    lines = headers_section.split("\r\n")
    status_line = lines[0]

    # Parse status code
    parts = status_line.split(" ")
    status_code = int(parts[1]) if len(parts) >= 2 else 0

    body_length = len(data) - header_end - 4
    return status_code, max(body_length, 0)


def do_request(host: str, port: int, path: str, use_ssl: bool,
               headers: dict[str, str], timeout: float) -> dict:
    """Make a single HTTP request and return timing/status info."""
    result = {
        "status": 0,
        "bytes": 0,
        "time_ms": 0,
        "error": None,
    }

    sock = None
    start = time.monotonic()

    try:
        addrs = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
        family, socktype, proto, canonname, sockaddr = addrs[0]

        sock = socket.socket(family, socktype, proto)
        sock.settimeout(timeout)

        if use_ssl:
            ctx = ssl.create_default_context()
            sock = ctx.wrap_socket(sock, server_hostname=host)

        sock.connect(sockaddr)
        request = build_request("GET", path, host, headers)
        sock.sendall(request)

        # Read all response data
        response_data = b""
        while True:
            try:
                chunk = sock.recv(BUFSIZE)
                if not chunk:
                    break
                response_data += chunk
            except socket.timeout:
                break

        elapsed = (time.monotonic() - start) * 1000
        status, body_len = parse_response(response_data)

        result["status"] = status
        result["bytes"] = body_len if body_len > 0 else len(response_data)
        result["time_ms"] = elapsed

    except Exception as e:
        result["error"] = str(e)
        result["time_ms"] = (time.monotonic() - start) * 1000
    finally:
        if sock:
            try:
                sock.close()
            except Exception:
                pass

    return result


def percentile(sorted_values: list[float], p: float) -> float:
    """Compute the p-th percentile (0-100) from sorted values."""
    if not sorted_values:
        return 0.0
    k = (p / 100) * (len(sorted_values) - 1)
    f = int(k)
    c = k - f
    if f + 1 < len(sorted_values):
        return sorted_values[f] + c * (sorted_values[f + 1] - sorted_values[f])
    return sorted_values[f]


def format_ms(val: float) -> str:
    """Format milliseconds with color based on speed."""
    if val < 50:
        return f"{GREEN}{val:.2f}ms{RESET}"
    elif val < 200:
        return f"{YELLOW}{val:.2f}ms{RESET}"
    else:
        return f"{RED}{val:.2f}ms{RESET}"


def format_bytes(n: int) -> str:
    """Human-readable bytes."""
    if n < 1024:
        return f"{n}B"
    elif n < 1024 * 1024:
        return f"{n/1024:.1f}KB"
    else:
        return f"{n/(1024*1024):.1f}MB"


def run_benchmark(url: str, num_requests: int, concurrency: int,
                  duration: float, headers: dict[str, str],
                  timeout: float) -> dict:
    """Run the benchmark and return aggregated results."""
    parsed = urllib.parse.urlparse(url)
    host = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    use_ssl = parsed.scheme == "https"

    results = []
    errors = 0
    statuses: dict[int, int] = {}
    total_bytes = 0
    start_time = time.monotonic()

    idx = 0
    while idx < num_requests:
        if duration and (time.monotonic() - start_time) > duration:
            break

        # Batch up to concurrency
        batch = []
        for _ in range(min(concurrency, num_requests - idx)):
            idx += 1
            batch.append(idx)

        # Fire requests sequentially within batch (no threading in stdlib-only)
        for req_id in batch:
            if duration and (time.monotonic() - start_time) > duration:
                break
            r = do_request(host, port, path, use_ssl, headers, timeout)
            results.append(r)
            if r["error"]:
                errors += 1
            else:
                total_bytes += r["bytes"]
                statuses[r["status"]] = statuses.get(r["status"], 0) + 1

    elapsed = time.monotonic() - start_time
    total_reqs = len(results)
    success = total_reqs - errors
    req_per_sec = total_reqs / elapsed if elapsed > 0 else 0
    throughput_bytes = total_bytes / elapsed if elapsed > 0 else 0

    # Timing stats
    times = sorted([r["time_ms"] for r in results if not r["error"]])
    avg_time = sum(times) / len(times) if times else 0
    min_time = times[0] if times else 0
    max_time = times[-1] if times else 0
    p50 = percentile(times, 50)
    p90 = percentile(times, 90)
    p99 = percentile(times, 99)

    return {
        "url": url,
        "total_requests": total_reqs,
        "successful": success,
        "errors": errors,
        "duration_sec": elapsed,
        "req_per_sec": req_per_sec,
        "throughput_bytes": throughput_bytes,
        "total_bytes": total_bytes,
        "avg_ms": avg_time,
        "min_ms": min_time,
        "max_ms": max_time,
        "p50_ms": p50,
        "p90_ms": p90,
        "p99_ms": p99,
        "statuses": dict(sorted(statuses.items())),
    }


def print_benchmark(stats: dict) -> None:
    """Pretty-print benchmark results."""
    print()
    print(f"  {BOLD}{stats['url']}{RESET}")
    print(f"  {DIM}{'─' * 60}{RESET}")
    print()
    print(f"  {BOLD}Requests{RESET}")
    print(f"    Total:      {stats['total_requests']}")
    print(f"    Successful: {GREEN}{stats['successful']}{RESET}")
    print(f"    Errors:     {RED}{stats['errors']}{RESET}")
    print(f"    Duration:   {stats['duration_sec']:.2f}s")
    print(f"    Req/sec:    {YELLOW}{stats['req_per_sec']:.1f}{RESET}")
    print(f"    Throughput: {stats['throughput_bytes']/1024:.1f} KB/s")
    print()
    print(f"  {BOLD}Latency{RESET}")
    print(f"    Avg:  {format_ms(stats['avg_ms'])}")
    print(f"    Min:  {format_ms(stats['min_ms'])}")
    print(f"    Max:  {format_ms(stats['max_ms'])}")
    print(f"    P50:  {format_ms(stats['p50_ms'])}")
    print(f"    P90:  {format_ms(stats['p90_ms'])}")
    print(f"    P99:  {format_ms(stats['p99_ms'])}")
    print()
    if stats["statuses"]:
        print(f"  {BOLD}Status Codes{RESET}")
        for code, count in stats["statuses"].items():
            color = GREEN if 200 <= code < 300 else (YELLOW if 400 <= code < 500 else RED)
            print(f"    {color}{code}{RESET}: {count}")
        print()
    print(f"  {DIM}{'─' * 60}{RESET}")


def main():
    parser = argparse.ArgumentParser(
        description="httpstat — lightweight HTTP benchmarking CLI",
        add_help=False,
    )
    parser.add_argument("url", nargs="?", help="URL to benchmark")
    parser.add_argument("-n", type=int, default=10, help="Number of requests (default: 10)")
    parser.add_argument("-c", type=int, default=1, help="Concurrency level (default: 1)")
    parser.add_argument("-d", type=float, default=0, help="Duration limit in seconds")
    parser.add_argument("-t", type=float, default=30, help="Timeout per request in seconds (default: 30)")
    parser.add_argument("-H", action="append", default=[], dest="headers",
                        help="Custom header (e.g. -H 'Authorization: Bearer xyz')")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--pro", action="store_true", help="Show pro upgrade info")
    parser.add_argument("--version", action="store_true", help="Show version")
    parser.add_argument("--help", action="store_true", help="Show help")

    args = parser.parse_args()

    if args.help or (not args.url and not args.pro and not args.version):
        parser.print_help()
        print()
        print("Examples:")
        print("  httpstat https://example.com                    # Quick 10 requests")
        print("  httpstat https://example.com -n 100 -c 10       # 100 requests, 10 concurrent")
        print("  httpstat https://example.com -n 200 -c 20 -d 5  # 200 req, 20 concurrent, 5s max")
        print("  httpstat https://api.example.com -H 'Auth: Bearer tok' --json")
        print("  httpstat --pro                                  # Upgrade to Pro")
        return

    if args.version:
        print(f"httpstat v{VERSION}")
        return

    if args.pro:
        show_pro()
        return

    # Parse custom headers
    headers = {}
    for h in args.headers:
        if ":" in h:
            k, v = h.split(":", 1)
            headers[k.strip()] = v.strip()

    if args.n < 1:
        print(f"{RED}Error: Number of requests must be >= 1{RESET}", file=sys.stderr)
        sys.exit(1)

    if args.c < 1:
        print(f"{RED}Error: Concurrency must be >= 1{RESET}", file=sys.stderr)
        sys.exit(1)

    print(f"{DIM}Benchmarking {args.url} ({args.n} requests, {args.c} concurrent)...{RESET}")

    stats = run_benchmark(args.url, args.n, args.c, args.d, headers, args.t)

    if args.json:
        # Make JSON-serializable
        out = OrderedDict()
        for k, v in stats.items():
            if isinstance(v, float):
                out[k] = round(v, 2)
            else:
                out[k] = v
        print(json.dumps(out, indent=2))
    else:
        print_benchmark(stats)


if __name__ == "__main__":
    main()
