#!/usr/bin/env python3
"""watchdog - Monitor URLs and commands, alert on changes.

One file. Zero deps. Watch anything.

Usage:
  watchdog.py url https://example.com         → alert on content change
  watchdog.py cmd "df -h /"                   → alert on output change
  watchdog.py url https://api.com/status -i 30  → check every 30s
  watchdog.py url https://site.com --contains "in stock"  → alert when text appears
  watchdog.py url https://site.com --not-contains "error" → alert when text appears
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request


STATE_DIR = os.path.expanduser("~/.cache/watchdog")


def state_path(key: str) -> str:
    os.makedirs(STATE_DIR, exist_ok=True)
    h = hashlib.md5(key.encode()).hexdigest()[:12]
    return os.path.join(STATE_DIR, f"{h}.json")


def load_state(key: str) -> dict:
    try:
        with open(state_path(key)) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(key: str, data: dict):
    with open(state_path(key), "w") as f:
        json.dump(data, f)


def fetch_url(url: str) -> str:
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.read().decode(errors="replace")


def fetch_cmd(cmd: str) -> str:
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
    return r.stdout


def check_once(key: str, content: str, contains: str = None, not_contains: str = None) -> tuple[bool, str]:
    state = load_state(key)
    content_hash = hashlib.sha256(content.encode()).hexdigest()

    if contains:
        found = contains.lower() in content.lower()
        was_found = state.get("contains_found", False)
        save_state(key, {"hash": content_hash, "contains_found": found, "time": time.time()})
        if found and not was_found:
            return True, f"✅ '{contains}' now found!"
        if not found:
            return False, f"⏳ '{contains}' not found yet"
        return False, "No change"

    if not_contains:
        found = not_contains.lower() in content.lower()
        was_found = state.get("not_contains_found", True)
        save_state(key, {"hash": content_hash, "not_contains_found": found, "time": time.time()})
        if found and not was_found:
            return True, f"⚠️ '{not_contains}' appeared!"
        return False, "No change"

    prev_hash = state.get("hash")
    save_state(key, {"hash": content_hash, "time": time.time()})
    if prev_hash is None:
        return False, "Initial snapshot saved"
    if content_hash != prev_hash:
        return True, "🔔 Content changed!"
    return False, "No change"


def main():
    p = argparse.ArgumentParser(description="Monitor URLs and commands for changes")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("url")
    s.add_argument("url")
    s.add_argument("-i", "--interval", type=int, help="Poll interval in seconds (0=once)")
    s.add_argument("--contains", help="Alert when text appears")
    s.add_argument("--not-contains", help="Alert when text appears")

    s = sub.add_parser("cmd")
    s.add_argument("command")
    s.add_argument("-i", "--interval", type=int)

    args = p.parse_args()
    if not args.cmd:
        p.print_help()
        return 1

    interval = getattr(args, "interval", None) or 0
    contains = getattr(args, "contains", None)
    not_contains = getattr(args, "not_contains", None)

    while True:
        try:
            if args.cmd == "url":
                content = fetch_url(args.url)
                key = args.url
            else:
                content = fetch_cmd(args.command)
                key = args.command

            changed, msg = check_once(key, content, contains, not_contains)
            ts = time.strftime("%H:%M:%S")
            print(f"  [{ts}] {msg}")

            if changed and not interval:
                return 0
        except Exception as e:
            print(f"  ❌ Error: {e}", file=sys.stderr)

        if not interval:
            return 0
        time.sleep(interval)


if __name__ == "__main__":
    sys.exit(main())
