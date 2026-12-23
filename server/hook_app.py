"""App CONG KHAI (Funnel :10000 -> 127.0.0.1:9151): chi 1 route POST webhook SePay."""
import hashlib, hmac, json, os, sys, time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import db, env as envmod, say  # noqa: E402

CFG = json.load(open(os.path.join(BASE, "config.json")))
SECRET = envmod.env("SEPAY_WEBHOOK_SECRET")
APIKEY = envmod.env("SEPAY_WEBHOOK_APIKEY")
ALLOW_IPS = {
    "172.236.138.20", "172.233.83.68", "171.244.35.2", "151.158.108.68",
    "151.158.109.79", "103.255.238.139", "45.57.137.67",
    "2400:8905::2000:8cff:fe98:45cd", "2600:3c15::2000:8aff:fedd:874b",
}
MAX_BODY = 8192
RATE_PER_MIN = 30
_hits = {}

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

@app.middleware("http")
async def log_all(request: Request, call_next):
    """Ghi MOI request toi cong khai (che token) de chan doan khi ben thu 3 bao loi."""
    resp = await call_next(request)
    path = request.url.path
    if "hook-" in path:
        path = path.split("hook-")[0] + "hook-***"
    print("[req] %s %s ip=%s ua=%s -> %d" % (
        request.method, path, request.headers.get("x-forwarded-for", request.client.host if request.client else ""),
        request.headers.get("user-agent", "")[:40], resp.status_code), flush=True)
    return resp



def log(*a):
    print("[hook]", *a, flush=True)


def client_ip(req: Request) -> str:
    xff = req.headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[0].strip()
    return req.client.host if req.client else ""


def rate_ok(ip: str) -> bool:
    now = time.time()
    q = [t for t in _hits.get(ip, []) if now - t < 60]
    q.append(now)
    _hits[ip] = q
    return len(q) <= RATE_PER_MIN


def reply(ok: bool, msg: str = "", code: int = 200):
    return JSONResponse({"success": ok, **({"message": msg} if msg else {})}, status_code=code)


@app.post("/pay/hook-{token}")
@app.post("/hook-{token}")      # khi Funnel mount /pay -> 9151 thi tailscale cat mat tien to /pay
async def hook(token: str, request: Request):
    if not hmac.compare_digest(token, CFG["hook_token"]):
        return reply(False, "not found", 404)
    ip = client_ip(request)
    ip_ok = ip in ALLOW_IPS or ip in ("127.0.0.1", "::1")
    if not rate_ok(ip):
        return reply(False, "slow down", 429)

    raw = await request.body()
    if len(raw) > MAX_BODY:
        return PlainTextResponse("too large", status_code=413)

    # --- xac thuc: HMAC-SHA256 hoac API Key (SePay cho chon 1 trong 2 trong cau hinh webhook)
    sig = request.headers.get("x-sepay-signature", "")
    auth = request.headers.get("authorization", "")
    if sig and SECRET:
        try:
            ts = int(request.headers.get("x-sepay-timestamp", "0"))
        except ValueError:
            ts = 0
        if abs(time.time() - ts) > 300:
            return reply(False, "stale", 401)
        exp = "sha256=" + hmac.new(SECRET.encode(), ("%d." % ts).encode() + raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(exp, sig):
            return reply(False, "bad signature", 401)
        method = "hmac"
    elif auth.startswith("Apikey ") and APIKEY:
        if not hmac.compare_digest(APIKEY, auth[7:]):
            return reply(False, "unauthorized", 401)
        method = "apikey"
    elif not SECRET and not APIKEY:
        method = "none"
        log("CANH BAO: chua dat SEPAY_WEBHOOK_SECRET/APIKEY -> dang nhan khong xac thuc (chi dung khi test)")
    else:
        log("thieu header xac thuc (sig=%s auth=%s) ip=%s" % (bool(sig), bool(auth), ip))
        return reply(False, "unauthorized", 401)

    # Chan theo IP chi la lop phu: neu da xac thuc duoc (HMAC/API key) thi IP nao cung nhan,
    # vi SePay co the doi dai IP — tranh mat thong bao. Khong xac thuc duoc thi IP phai trong allowlist.
    if not ip_ok:
        if method == "none":
            log("IP la", ip, "-> 401 (khong xac thuc duoc)")
            return reply(False, "forbidden", 401)
        log("IP la", ip, "nhung auth=%s OK -> nhan" % method)

    try:
        p = json.loads(raw.decode("utf-8"))
    except Exception as e:
        return reply(False, "bad json: %s" % e, 400)

    if p.get("transferType") not in ("in", None):
        return reply(True)                     # tien ra: bo qua
    amount = int(p.get("transferAmount") or 0)
    if amount < int(CFG.get("amount_min", 1000)):
        return reply(True)                     # giao dich nho: bo qua
    tx_id = int(p.get("id") or 0)
    if tx_id == 0:
        # SePay test/đôi khi không gửi id -> băm referenceCode|date|amount để vẫn idempotent
        key = "%s|%s|%s|%s" % (p.get("referenceCode", ""), p.get("transactionDate", ""),
                               p.get("transferAmount", ""), (p.get("content") or "")[:40])
        tx_id = -int(hashlib.sha1(key.encode()).hexdigest()[:12], 16)   # số âm để không đụng id thật
    descr = p.get("description") or ""
    content = p.get("content") or ""
    sender = say.sender_from(descr) or say.sender_from(content)
    text = say.build_text(amount, descr, content, gateway=p.get("gateway", ""), tx_id=tx_id)
    new = db.insert_tx(tx_id, amount, p.get("gateway", ""), content, descr, sender, text)
    log("tx id=%s amount=%s new=%s auth=%s text=%s" % (tx_id, amount, new, method, text))
    return reply(True)


@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS"])
async def catch_all(path: str):
    return PlainTextResponse("not found", status_code=404)
