"""Tiny helper for the BubuBook end-to-end run against the scratch instance."""
import json
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8799/api"
RESULTS = []


def call(method, path, body=None, raw=False):
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            payload = r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        payload = e.read()
        status = e.code
    if raw:
        return status, payload
    try:
        return status, json.loads(payload) if payload else None
    except ValueError:
        return status, payload.decode("utf-8", "replace")


def show(label, status, body, n=350):
    text = json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body
    print(f"  [{label}] {status} {text[:n]}")


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  -- {detail}" if detail else ""))


def summary():
    bad = [r for r in RESULTS if not r[1]]
    print(f"\n== {len(RESULTS) - len(bad)} passed, {len(bad)} failed")
    for name, _, detail in bad:
        print("   FAILED:", name, "--", detail)
