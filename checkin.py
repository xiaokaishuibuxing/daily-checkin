#!/usr/bin/env python3
"""Daily check-in for WorkBuddy / Qoder CN. Tokens come from env (GitHub Secrets)."""
import os, sys, json, urllib.request, urllib.error

def post(url, token, body=None):
    req = urllib.request.Request(url, data=json.dumps(body or {}).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "daily-checkin/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode()[:500]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:500]
    except Exception as e:
        return 0, str(e)

def workbuddy():
    token = os.environ.get("WORKBUDDY_TOKEN", "").strip()
    if not token:
        print("WorkBuddy: skipped (no WORKBUDDY_TOKEN secret)"); return True
    base = os.environ.get("WORKBUDDY_BASE", "https://www.workbuddy.cn").rstrip("/")
    code, text = post(f"{base}/v2/billing/meter/checkin-activity-status", token)
    print(f"WorkBuddy status {code}: {text}")
    code, text = post(f"{base}/v2/billing/meter/daily-checkin", token)
    print(f"WorkBuddy checkin {code}: {text}")
    return code in (200, 201, 400, 409)  # already-checked-in is not a failure

def qoder():
    token = os.environ.get("QODER_TOKEN", "").strip()
    if not token:
        print("Qoder: skipped (no QODER_TOKEN secret)"); return True
    # Endpoint is configurable because Qoder's claim API is not public/stable.
    url = os.environ.get("QODER_CHECKIN_URL", "").strip()
    if not url:
        print("Qoder: skipped (set QODER_CHECKIN_URL secret to the claim endpoint)"); return True
    code, text = post(url, token)
    print(f"Qoder checkin {code}: {text}")
    return code in (200, 201, 400, 409)

if __name__ == "__main__":
    ok = workbuddy() & qoder()
    sys.exit(0 if ok else 1)
