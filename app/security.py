import re
import time
import base64
import aiohttp
from collections import defaultdict, deque
from urllib.parse import urlparse
from .config import settings

URL_RE = re.compile(r"https?://[^\\s<>]+|(?:t\\.me|www\\.)/[^\\s<>]+", re.I)
BASE58_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")
times = defaultdict(deque)
repeats = defaultdict(deque)
joins = defaultdict(deque)
lockdowns = {}

def is_admin(uid):
    return uid in settings.admins

def urls_in(text):
    return URL_RE.findall(text or "")

def host_allowed(url):
    p = urlparse(url if "://" in url else "https://" + url)
    host = (p.hostname or "").lower().removeprefix("www.")
    return any(host == d or host.endswith("." + d) for d in settings.domains)

def check_rate(uid, text):
    now = time.monotonic()
    q = times[uid]
    while q and now - q[0] > 10:
        q.popleft()
    q.append(now)
    if len(q) > settings.max_messages_per_10s:
        return False, "flood"
    normalized = " ".join((text or "").lower().split())
    r = repeats[uid]
    while r and now - r[0][0] > 45:
        r.popleft()
    if normalized and any(x == normalized for _, x in r):
        return False, "repeat"
    r.append((now, normalized))
    return True, ""

def register_join(cid):
    now = time.monotonic()
    q = joins[cid]
    while q and now - q[0] > settings.raid_window_seconds:
        q.popleft()
    q.append(now)
    return len(q) >= settings.raid_join_threshold

def set_lockdown(cid, seconds):
    lockdowns[cid] = time.monotonic() + seconds

def lockdown_active(cid):
    return time.monotonic() < lockdowns.get(cid, 0)

async def verify_solana_mint(address):
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as s:
            async with s.post(settings.solana_rpc_url, json={
                "jsonrpc": "2.0", "id": 1, "method": "getAccountInfo",
                "params": [address, {"encoding": "base64"}]
            }) as r:
                data = await r.json()
        value = data.get("result", {}).get("value")
        if not value:
            return {"ok": False, "error": "Account not found"}
        raw = base64.b64decode(value["data"][0])
        if len(raw) < 82:
            return {"ok": False, "error": "Not standard SPL mint layout"}
        return {
            "ok": True, "owner": value.get("owner"),
            "supply_raw": int.from_bytes(raw[36:44], "little"),
            "decimals": raw[44], "initialized": raw[45] == 1,
            "mint_authority_present": bool(int.from_bytes(raw[:4], "little")),
            "freeze_authority_present": bool(int.from_bytes(raw[46:50], "little"))
        }
    except Exception as e:
        return {"ok": False, "error": type(e).__name__}
