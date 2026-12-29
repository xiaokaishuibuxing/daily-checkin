#!/usr/bin/env python3
"""Daily check-in framework (15 modules).

Tokens come only from environment variables (GitHub Secrets).
A module without its secret is skipped, never an error.
Interfaces are non-public client endpoints reported by open-source
projects; each module is marked in README as verified / pending-token /
pending-interface. No endpoint here was tested with a real account yet.
"""
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "daily-checkin/2.0"


def env(name):
    return os.environ.get(name, "").strip()


def http(method, url, headers=None, body=None, timeout=30):
    """Return (status, text). body: dict -> JSON, bytes/str -> raw."""
    h = {"User-Agent": UA}
    data = None
    if body is not None:
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        elif isinstance(body, str):
            data = body.encode()
        else:
            data = body
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")[:50000]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:50000]
    except Exception as e:  # network etc.
        return 0, str(e)


def as_json(text):
    try:
        return json.loads(text)
    except Exception:
        return None


def brief(text):
    """Safe one-line summary of an API response for public Actions logs.

    Keeps only status/code/message-style fields, redacts token-like
    strings, emails and long digit runs, and truncates. Never returns
    the raw response body.
    """
    data = as_json(text)
    parts = []
    if isinstance(data, dict):
        for key in ("code", "status", "error_code", "message", "msg", "error"):
            val = data.get(key)
            if isinstance(val, (str, int)) and str(val).strip():
                parts.append(f"{key}={val}")
        if not parts:
            parts.append("keys=" + ",".join(sorted(data.keys())[:8]))
    elif isinstance(data, list):
        parts.append(f"list[{len(data)}]")
    else:
        parts.append(f"non-json {len(text or '')}B")
    out = " ".join(parts)
    out = re.sub(r"[A-Za-z0-9_\-\.]{24,}", "[redacted]", out)
    out = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", out)
    out = re.sub(r"\d{7,}", "[num]", out)
    return out[:120]

ALREADY = ("already", "已签", "已经签", "重复签", "已领取", "already claimed", "already checked")

def ok_code(code, text=""):
    # 2026-12-28 修复误报：400/409 不再无条件算成功，只有响应明说已签/已领取才算 ok，
    # 其余 400/409（参数错、令牌失效等）记 fail，避免假成功掩盖真失败。
    if code in (200, 201):
        return True
    if code in (400, 409):
        t = (text or "").lower()
        return any(k in t for k in ALREADY)
    return False


def generic(name, url_env, token_env, cookie=False):
    """Configurable placeholder: POST a user-supplied URL with a token."""
    url, token = env(url_env), env(token_env)
    if not token:
        return "skip", f"no {token_env} secret"
    if not url:
        return "skip", f"interface unconfirmed; set {url_env} to enable"
    headers = {"Cookie": token} if cookie else {"Authorization": f"Bearer {token}"}
    code, text = http("POST", url, headers, {})
    return ("ok" if ok_code(code, text) else "fail"), f"HTTP {code}: {brief(text)}"


# --- Modules with a reported real interface (pending token verification) ---

def workbuddy():
    token = env("WORKBUDDY_TOKEN")
    if not token:
        return "skip", "no WORKBUDDY_TOKEN secret"
    base = env("WORKBUDDY_BASE") or "https://copilot.tencent.com"
    h = {"Authorization": f"Bearer {token}"}
    code, text = http("POST", f"{base}/v2/billing/meter/checkin-activity-status", h, {})
    print(f"  status HTTP {code}: {brief(text)}")
    code, text = http("POST", f"{base}/v2/billing/meter/daily-checkin", h, {})
    return ("ok" if ok_code(code, text) else "fail"), f"HTTP {code}: {brief(text)}"


def qoder():
    token = env("QODER_TOKEN")
    if not token:
        return "skip", "no QODER_TOKEN secret"
    base = env("QODER_BASE") or "https://openapi.qoder.com.cn"
    if token.startswith("pt-"):  # PAT must be exchanged for a job token first
        code, text = http("POST", f"{base}/api/v1/jobToken/exchange", {}, {"personal_token": token})
        if code != 200:
            return "fail", f"PAT exchange HTTP {code}: {brief(text)}"
        doc = as_json(text) or {}
        def find(d, keys):
            if isinstance(d, dict):
                for k, v in d.items():
                    if k in keys and isinstance(v, str) and v:
                        return v
                for v in d.values():
                    r = find(v, keys)
                    if r:
                        return r
            return None
        token = find(doc, {"job_token", "jobToken", "access_token", "accessToken", "token"})
        if not token:
            return "fail", f"PAT exchange ok but no job token in response keys: {list(doc)[:10]}"
    h = {"Authorization": f"Bearer {token}", "Cosy-ClientType": "10"}
    code, text = http("GET", f"{base}/sash/api/v1/me/campaigns?forceRefresh=true", h)
    if code != 200:
        return "fail", f"campaigns HTTP {code}: {brief(text)}"
    doc = as_json(text) or {}
    items = doc.get("campaigns") or doc.get("data", doc) if isinstance(doc, dict) else doc
    if isinstance(items, dict):
        items = items.get("campaigns", [])
    if not isinstance(items, list):
        return "fail", "unexpected campaigns response"
    daily = []
    for it in items:
        if not isinstance(it, dict):
            continue
        blob = json.dumps(it, ensure_ascii=False).lower()
        if "100" in blob and ("credit" in blob or "credits" in blob):
            daily.append(it)
    if not daily:
        names = [str(it.get("title") or it.get("name") or it.get("campaignId") or "?")[:40] for it in items if isinstance(it, dict)]
        return "skip", f"no daily-100 campaign; {len(items)} campaigns: {names[:8]}"
    results = []
    for it in daily:
        cid = it.get("campaignId") or it.get("campaign_id") or it.get("id")
        state = str(it.get("claimStatus") or it.get("claim_status") or "").upper()
        if state == "CLAIMED":
            results.append("already claimed")
            continue
        if not cid:
            results.append("campaign without id")
            continue
        c, t = http("POST", f"{base}/sash/api/v1/me/campaigns/{cid}/claim", h, b"")
        results.append(f"claim HTTP {c}: {brief(t)}")
        if not ok_code(c, t):
            return "fail", "; ".join(results)
    return "ok", "; ".join(results)


def trae():
    token, device = env("TRAE_TOKEN"), env("TRAE_DEVICE_ID")
    if not token:
        return "skip", "no TRAE_TOKEN secret"
    if not device:
        return "skip", "no TRAE_DEVICE_ID secret (check-in is per-device)"
    h = {"Authorization": f"Cloud-IDE-JWT {token}", "X-User-Region": "CN",
         "x-device-id": device}
    base = "https://api.trae.cn/trae/api/v2/ug/checkin_credits/"
    body = {"req_source": int(env("TRAE_REQ_SOURCE") or 1)}
    code, text = http("POST", base + "status", h, body)
    print(f"  status HTTP {code}: {brief(text)}")
    doc = as_json(text) or {}
    data = doc.get("data") or doc.get("Result") or doc
    if isinstance(data, dict) and data.get("checked_in") is True:
        return "ok", "already checked in"
    code, text = http("POST", base + "claim", h, body)
    return ("ok" if ok_code(code, text) else "fail"), f"claim HTTP {code}: {brief(text)}"


def codearts():
    ak, sk = env("CODEARTS_AK"), env("CODEARTS_SK")
    if not ak or not sk:
        return "skip", "no CODEARTS_AK/CODEARTS_SK secrets"
    host = env("CODEARTS_HOST") or "snap-access.cn-north-4.myhuaweicloud.com"
    prefix = (env("CODEARTS_PATH_PREFIX") or "/v1").rstrip("/")

    def signed(method, path, query=None, payload=None):
        # Huawei Cloud SDK-HMAC-SHA256 signing (documented scheme).
        query = query or {}
        cq = urllib.parse.urlencode(sorted(query.items()),
                                     quote_via=urllib.parse.quote, safe="-_.~")
        body = (json.dumps(payload, separators=(",", ":")).encode()
                if payload is not None else b"")
        date = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        headers = {"host": host, "content-type": "application/json",
                   "x-sdk-date": date, "agent-type": "PromptCenter"}
        if env("CODEARTS_SECURITY_TOKEN"):
            headers["x-security-token"] = env("CODEARTS_SECURITY_TOKEN")
        names = ";".join(sorted(headers))
        canon_headers = "".join(f"{k}:{headers[k].strip()}\n" for k in sorted(headers))
        uri = urllib.parse.quote(path, safe="/-_.~")
        if not uri.endswith("/"):
            uri += "/"
        canonical = "\n".join((method, uri, cq, canon_headers, names,
                               hashlib.sha256(body).hexdigest()))
        to_sign = "\n".join(("SDK-HMAC-SHA256", date,
                             hashlib.sha256(canonical.encode()).hexdigest()))
        sig = hmac.new(sk.encode(), to_sign.encode(), hashlib.sha256).hexdigest()
        headers["Authorization"] = (
            f"SDK-HMAC-SHA256 Access={ak}, SignedHeaders={names}, Signature={sig}")
        url = f"https://{host}{path}" + (f"?{cq}" if cq else "")
        send_headers = {k: v for k, v in headers.items() if k != "host"}
        return http(method, url, send_headers, body if method != "GET" else None)

    code, text = signed("GET", f"{prefix}/ops/delivery", {"channel": "IDE"})
    if code != 200:
        return "fail", f"delivery HTTP {code}: {brief(text)}"
    doc = as_json(text) or {}
    data = doc.get("data", doc)
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return "fail", "unexpected delivery response"
    cand = [i for i in items if isinstance(i, dict) and (
        i.get("type") == "USER_LOGIN"
        or (i.get("extra") or {}).get("triggerEvent") == "user.login")]
    if len(cand) != 1:
        return "skip", f"daily campaign not uniquely found ({len(cand)})"
    item, cid = cand[0], cand[0].get("campaignId")
    if item.get("status") == "CONFIRMED":
        return "ok", "already checked in"
    if item.get("status") == "ELIGIBLE" and item.get("claimable") is True:
        code, text = signed("POST", f"{prefix}/ops/claim", payload={
            "campaignId": cid, "channel": "IDE",
            "idempotentKey": f"claim_{cid}_{int(time.time() * 1000)}"})
        print(f"  claim HTTP {code}: {brief(text)}")
        if code != 200:
            return "fail", f"claim HTTP {code}"
    code, text = signed("POST", f"{prefix}/ops/confirm", payload={"campaignId": cid})
    return ("ok" if code == 200 else "fail"), f"confirm HTTP {code}: {brief(text)}"


def wps_lingxi():
    cookie = env("WPS_LINGXI_COOKIE")
    if not cookie:
        return "skip", "no WPS_LINGXI_COOKIE secret (wps_sid)"
    h = {"Cookie": cookie if "=" in cookie else f"wps_sid={cookie}"}
    code, text = http("POST",
                      "https://lingxi.wps.cn/api/public/v1/tasks/daily_check_in/claim",
                      h, {})
    return ("ok" if ok_code(code, text) else "fail"), f"HTTP {code}: {brief(text)}"


def dumate():
    cookie = env("DUMATE_COOKIE")
    if not cookie:
        return "skip", "no DUMATE_COOKIE secret"
    m = re.search(r"bce-user-info=([^;]+)", cookie)
    csrf = urllib.parse.unquote(m.group(1)).strip('"') if m else ""
    h = {"Cookie": cookie, "csrftoken": csrf}
    base = "https://console.bce.baidu.com/api/dumate/points"
    code, text = http("GET", f"{base}/loginBonusInfo", h)
    print(f"  info HTTP {code}: {brief(text)}")
    code, text = http("POST", f"{base}/loginBonus", h, {})
    return ("ok" if ok_code(code, text) else "fail"), f"HTTP {code}: {brief(text)}"


def astudio():
    raw = env("ASTUDIO_CREDENTIALS")  # "accountId,token,ssoSessionId"
    if not raw:
        return "skip", "no ASTUDIO_CREDENTIALS secret (accountId,token,ssoSessionId)"
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 3:
        return "fail", "ASTUDIO_CREDENTIALS must be accountId,token,ssoSessionId"
    account_id, token, sso = parts
    cookie = f"ssoSessionId={sso}; account_id={account_id}; token={token}"
    h = {"Cookie": cookie, "clientType": "desktop",
         "studioVersion": env("ASTUDIO_VERSION") or "1.0.0"}
    base = "https://agent.xfyun.cn/xingchen-studio"
    code, text = http("GET", f"{base}/client-popups/pending", h)
    if code != 200:
        return "fail", f"pending HTTP {code}: {brief(text)}"
    doc = as_json(text) or {}
    items = doc.get("data", doc) if isinstance(doc, dict) else doc
    if isinstance(items, dict):
        items = items.get("list") or items.get("items") or []
    if not isinstance(items, list) or not items:
        return "skip", "no pending daily-points popup"
    done = []
    for it in items:
        if not isinstance(it, dict):
            continue
        pid = it.get("popupId") or it.get("id")
        key = it.get("instanceKey") or it.get("instance_key")
        if not pid:
            continue
        c, t = http("POST", f"{base}/client-popups/complete", h,
                    {"popupId": pid, "instanceKey": key})
        done.append(f"complete HTTP {c}")
    return ("ok" if done else "skip"), "; ".join(done) or "no completable popup"


def _doubao_post(path, headers, body):
    code, text = http("POST", "https://www.doubao.com" + path, headers, body)
    data = as_json(text)
    return code, data if isinstance(data, dict) else {}, text


def _doubao_daily_tasks(payload, group):
    """Collect tasks carrying a daily_checkin state, wherever nested."""
    found = []

    def walk(node, cur_group, depth=0):
        if depth > 8 or not isinstance(node, dict):
            return
        cur_group = node.get("campaign_group_code") or node.get("campaign_code") or cur_group
        for key in ("tasks", "campaigns", "milestones"):
            rows = node.get(key)
            if not isinstance(rows, list):
                continue
            for row in rows:
                if not isinstance(row, dict):
                    continue
                info = row.get("daily_checkin")
                if not isinstance(info, dict) or not isinstance(info.get("checked_in_today"), bool):
                    continue
                item = row.get("campaign_code") or row.get("task_code") or row.get("code") or ""
                reward = info.get("reward") if isinstance(info.get("reward"), dict) else {}
                found.append({
                    "item": item,
                    "group": row.get("campaign_group_code") or cur_group,
                    "checked": info["checked_in_today"],
                    "points": reward.get("reward_amount"),
                    "streak": info.get("continuous_days"),
                })
        for key in ("campaign_group",):
            if isinstance(node.get(key), dict):
                walk(node[key], cur_group, depth + 1)
        groups = node.get("campaign_groups")
        if isinstance(groups, list):
            for child in groups:
                walk(child, cur_group, depth + 1)

    root = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    walk(root, group)
    # de-duplicate by group+item
    seen, out = set(), []
    for t in found:
        k = (t["group"], t["item"])
        if k not in seen:
            seen.add(k)
            out.append(t)
    return out


def doubao():
    """豆包工作每日签到: read state first, claim once, then re-read to confirm.

    Never blind-POSTs the claim: an unconfirmed claim can consume the day's
    quota on some accounts, so we only claim when the activity detail shows
    a unique daily_checkin task that is not yet checked in today.
    """
    cookie = env("DOUBAO_COOKIE")
    if not cookie:
        return "skip", "no DOUBAO_COOKIE secret"
    if "sessionid" not in cookie:
        return "fail", "DOUBAO_COOKIE missing sessionid/sessionid_ss"
    h = {
        "Cookie": cookie,
        "Referer": "https://www.doubao.com/pc/agent-explore",
        "Origin": "https://www.doubao.com",
        # Activity page checks for the desktop-client UA marker.
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/147.0.0.0 Safari/537.36 SamanthaDoubao/2.33.5"),
        "Agw-Js-Conv": "str",
    }

    def detail(group):
        path = ("/alice/ug/campaign/v3/detail/" if group == "pc_incentive_task_mvp_v3"
                else "/alice/ug/campaign/list/")
        return _doubao_post(path, h, {"campaign_group_code": group})

    code, launch, text = _doubao_post("/alice/user/launch", h, {})
    if code != 200:
        return "fail", f"launch HTTP {code}: {brief(text)}"
    data = launch.get("data") if isinstance(launch.get("data"), dict) else {}
    info = data.get("ug_campaign_info") if isinstance(data.get("ug_campaign_info"), dict) else {}
    group = info.get("campaign_group_code") or ""
    if not group:
        return "skip", "no active 豆包工作 check-in campaign for this account"

    code, payload, text = detail(group)
    if code != 200:
        return "fail", f"detail HTTP {code}: {brief(text)}"
    tasks = _doubao_daily_tasks(payload, group)
    if not tasks:
        return "skip", "campaign has no daily_checkin task today"
    if len(tasks) > 1:
        return "fail", f"{len(tasks)} daily_checkin tasks; not claiming (ambiguous)"
    task = tasks[0]
    if task["checked"]:
        return "ok", f"already checked in today (streak={task['streak']})"

    # Build AgwCommonParam the way the official activity page does:
    # plain JSON from cookie device fields, sent as a JSON string.
    jar = {}
    for part in cookie.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            jar[k.strip()] = v.strip()
    device_id = jar.get("device_id") or jar.get("s_v_web_id") or ""
    web_id = jar.get("s_v_web_id") or jar.get("web_id") or device_id
    agw = {
        "version_code": "0", "language": "zh", "device_platform": "web",
        "doubao_device_platform": "web", "os": "windows",
        "aid": 497858, "real_aid": 497858, "pkg_type": "web",
        "device_id": device_id, "pc_version": "2.33.5",
        "doubao_pc_version": "2.33.5", "web_id": web_id,
        "tea_uuid": web_id, "region": "cn", "sys_region": "cn",
        "samantha_web": 1, "web_platform": "web", "use-olympus-account": 1,
    }
    agw = {k: v for k, v in agw.items() if v not in ("", None)}
    claim_body = {"scene": task["group"],
                  "AgwCommonParam": json.dumps(agw, ensure_ascii=False,
                                                separators=(",", ":"))}
    code, receipt, text = _doubao_post(
        "/alice/ug/campaign/landing/checkin", h, claim_body)
    rdata = receipt.get("data") if isinstance(receipt.get("data"), dict) else {}
    biz = rdata.get("biz_error") if isinstance(rdata.get("biz_error"), dict) else {}
    biz_code = biz.get("code")
    if biz_code == 710010702 or receipt.get("code") == 710010702:
        return "fail", ("needs official activity-page SDK params (710010702); "
                        "claim once in 豆包电脑版 today, not retrying")
    if code != 200:
        return "fail", f"claim HTTP {code}: {brief(text)}"

    # Confirm by re-reading activity detail; receipt alone is not proof.
    for delay in (0, 2, 4):
        if delay:
            time.sleep(delay)
        c2, payload2, _ = detail(group)
        if c2 != 200:
            continue
        tasks2 = _doubao_daily_tasks(payload2, group)
        if len(tasks2) == 1 and tasks2[0]["checked"]:
            pts = tasks2[0]["points"] or task["points"]
            return "ok", f"checked in, +{pts} points (streak={tasks2[0]['streak']})"
    if rdata.get("checked_in") is True:
        return "ok", "claim accepted (checked_in=true); detail not yet updated"
    return "fail", f"claim unconfirmed: {brief(text)}"


def jimeng():
    # Seedance has no own check-in; this claims Jimeng daily credits,
    # which expire the same day. Bare sessionid may be rejected (signing).
    sid = env("JIMENG_SESSIONID")
    if not sid:
        return "skip", "no JIMENG_SESSIONID secret"
    cookie = sid if "=" in sid else f"sessionid={sid}"
    h = {"Cookie": cookie, "Referer": "https://jimeng.jianying.com/",
         "Origin": "https://jimeng.jianying.com"}
    code, text = http(
        "POST", "https://jimeng.jianying.com/commerce/v1/benefits/credit_receive",
        h, {"time_zone": "Asia/Shanghai"})
    return ("ok" if ok_code(code, text) else "fail"), f"HTTP {code}: {brief(text)}"


def teleagent():
    token = env("TELEAGENT_OPERATION_TOKEN")
    if not token:
        return "skip", "no TELEAGENT_OPERATION_TOKEN secret (~7-day validity)"
    h = {"Cookie": token if "=" in token else f"operationToken={token}"}
    base = ("https://agent.teleai.com.cn/meter/super-agent/user/portal"
            "/companyStore")
    code, text = http("GET", f"{base}/v3/checkDayTask?theme=light", h)
    if code != 200:
        return "fail", f"checkDayTask HTTP {code}: {brief(text)}"
    m = re.search(r'"jump_?url"\s*:\s*"([^"]+)"', text)
    if not m:
        return "skip", "no claim jump_url in response (already claimed?)"
    url = m.group(1).replace("\\/", "/")
    if not url.startswith("http"):
        url = urllib.parse.urljoin("https://agent.teleai.com.cn", url)
    code, text = http("GET", url, h)
    return ("ok" if ok_code(code, text) else "fail"), f"claim HTTP {code}: {brief(text)}"


def xiaohuanxiong():
    # Since 2026-12-09 claiming needs in-client verification; heartbeat
    # alone may no longer grant points. Kept as best-effort + balance log.
    token = env("XIAOHUANXIONG_TOKEN")
    if not token:
        return "skip", "no XIAOHUANXIONG_TOKEN secret (xhx_token)"
    h = {"Cookie": token if "=" in token else f"xhx_token={token}"}
    code, text = http("POST",
                      "https://xiaohuanxiong.com/api/web/auth/v1/devices_current_heartbeat",
                      h, {})
    print(f"  heartbeat HTTP {code}: {brief(text)}")
    code2, text2 = http("GET", "https://xiaohuanxiong.com/api/web/points/v1/balance", h)
    status = "ok" if ok_code(code, text) else "fail"
    return status, (f"heartbeat HTTP {code}, balance HTTP {code2}: {brief(text2)} "
                    "(claim may need manual verification in client)")


# --- Placeholders: interface unconfirmed / not cloud-suitable ---

def minimax_code():
    # Reported sign-in API needs a client signature salt; not reproduced.
    return generic("MiniMax Code", "MINIMAX_CHECKIN_URL", "MINIMAX_TOKEN")


def officeace():
    # Rotating one-time refresh token + V11 signing: not cloud-suitable.
    return generic("OfficeAce", "OFFICEACE_CHECKIN_URL", "OFFICEACE_TOKEN")


def epic():
    # Weekly free games, not check-in points. Auto-claim needs browser
    # automation + captcha handling and risks the account; manual only.
    if env("EPIC_CHECKIN_URL") and env("EPIC_TOKEN"):
        return generic("Epic", "EPIC_CHECKIN_URL", "EPIC_TOKEN")
    return "skip", "manual only: claim weekly free game at store.epicgames.com"


def kling():
    # Daily inspiration is granted on first login; no known claim endpoint.
    if env("KLING_CHECKIN_URL") and env("KLING_COOKIE"):
        return generic("Kling", "KLING_CHECKIN_URL", "KLING_COOKIE", cookie=True)
    return "skip", "no known claim interface; open Kling app/web daily to grant"


MODULES = [
    ("WorkBuddy", workbuddy),
    ("Qoder", qoder),
    ("Trae", trae),
    ("华为 CodeArts 码道", codearts),
    ("WPS 灵犀", wps_lingxi),
    ("百度 DuMate", dumate),
    ("星火 AStudio", astudio),
    ("豆包工作", doubao),
    ("天翼 TeleAgent", teleagent),
    ("商汤小浣熊", xiaohuanxiong),
    ("即梦/Seedance", jimeng),
    ("MiniMax Code", minimax_code),
    ("OfficeAce", officeace),
    ("Epic 免费游戏", epic),
    ("可灵 Kling", kling),
]


def bark_alert(failures):
    key = env("BARK_KEY")
    if not key or not failures:
        return
    import urllib.parse
    title = urllib.parse.quote("签到失败提醒")
    body = urllib.parse.quote("；".join(failures)[:500])
    try:
        http("GET", f"https://api.day.app/{key}/{title}/{body}?group=daily-checkin")
        print("[bark] failure alert sent")
    except Exception as e:
        print(f"[bark] alert failed: {e}")


def main():
    counts = {"ok": 0, "skip": 0, "fail": 0}
    failures = []
    for name, fn in MODULES:
        try:
            status, msg = fn()
        except Exception as e:  # one module must not break the rest
            status, msg = "fail", f"exception: {e}"
        counts[status] = counts.get(status, 0) + 1
        if status == "fail":
            failures.append(f"{name}: {msg[:120]}")
        print(f"[{status}] {name}: {msg}")
    print(f"Summary: ok={counts['ok']} skip={counts['skip']} fail={counts['fail']} "
          f"total={len(MODULES)}")
    bark_alert(failures)
    return 1 if counts["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
