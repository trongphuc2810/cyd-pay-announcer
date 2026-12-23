"""API noi bo (LAN/tailnet) cho CYD + web xem lich su + worker TTS."""
import asyncio, json, os, secrets, sys, time

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import db, say, tts  # noqa: E402

CFG = json.load(open(os.path.join(BASE, "config.json")))
app = FastAPI(title="pay-announce", docs_url=None, redoc_url=None, openapi_url=None)


def log(*a):
    print("[pay]", *a, flush=True)


async def tts_worker():
    """Quet tx chua co mp3 -> sinh TTS (ElevenLabs -> edge fallback)."""
    while True:
        try:
            for row in db.need_tts(3):
                out = os.path.join(db.ANN, "%s.mp3" % row["id"])
                t0 = time.time()
                ok = await tts.synth(row["text"], out)
                if ok:
                    db.set_ready(row["id"], "ann/%s.mp3" % row["id"])
                    log("tts ok id=%s %.2fs %s" % (row["id"], time.time() - t0, row["text"]))
                else:
                    db.set_ready(row["id"], "")     # danh dau that bai, khong thu lai vo han
                    log("tts THAT BAI id=%s" % row["id"])
        except Exception as e:
            log("worker loi", type(e).__name__, str(e)[:120])
        await asyncio.sleep(0.4)


@app.on_event("startup")
async def _startup():
    db.init()
    asyncio.create_task(tts_worker())
    log("startup port", CFG["port_private"])


@app.post("/api/pay/say")
async def pay_say(req: Request):
    """Gui mot cau bat ky ra CYD (loa + banner): {"text":"...", "disp":"...", "amount":0}."""
    try:
        body = await req.json()
    except Exception:
        body = {}
    text = (body.get("text") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="thieu text")
    disp = (body.get("disp") or say.ascii_fold(text)).strip().upper()[:60]
    tx_id = -int(time.time() * 1000)          # id AM: khong dung id giao dich that
    db.insert_tx(tx_id, int(body.get("amount") or 0), "say", disp, "", "", text, disp2=disp)
    log("say id=%s disp=%s text=%s" % (tx_id, disp, text))
    return {"ok": True, "id": tx_id, "disp": disp, "text": text}


@app.get("/api/pay/next")
async def pay_next(since: int = 0):
    items = db.pending()
    return {"items": items, "now": int(time.time())}


@app.get("/api/pay/wait")
async def pay_wait(since: int = 0, timeout: int = 25):
    """Long-poll: tra ngay khi co thong bao moi, toi da `timeout` giay."""
    t_end = time.time() + max(1, min(30, timeout))
    while True:
        items = db.pending()
        if items:
            return {"items": items, "now": int(time.time())}
        if time.time() >= t_end:
            return {"items": [], "now": int(time.time())}
        await asyncio.sleep(0.25)


@app.post("/api/pay/ack")
async def pay_ack(request: Request):
    try:
        body = await request.json()
        db.mark_played(int(body["id"]))
    except Exception as e:
        raise HTTPException(400, "bad id: %s" % e)
    return {"ok": True}


@app.post("/api/pay/test")
async def pay_test(request: Request):
    body = await request.json()
    amount = int(body.get("amount", 10000))
    content = body.get("content", "")
    descr = body.get("description", content)
    sender = say.sender_from(descr) or say.sender_from(content)
    tx_id = -int(time.time() * 1000)
    text = say.build_text(amount, descr, content, gateway=body.get("gateway", "TEST"), tx_id=tx_id)
    db.insert_tx(tx_id, amount, body.get("gateway", "TEST"), content, descr, sender, text, ts=int(time.time()))
    # cho worker sinh mp3 (toi da 12 s) de tra ve ngay cho CYD
    for _ in range(48):
        for it in db.pending():
            if it["id"] == tx_id:
                return {"item": it, "text": text}
        await asyncio.sleep(0.25)
    return JSONResponse({"item": None, "text": text, "error": "tts timeout"}, status_code=504)


@app.get("/api/pay/history")
async def pay_history(limit: int = 20):
    return {"items": db.history(limit)}


@app.get("/ann/{name}")
async def ann_file(name: str):
    p = os.path.join(db.ANN, os.path.basename(name))
    if not os.path.exists(p):
        raise HTTPException(404)
    return FileResponse(p, media_type="audio/mpeg")


@app.get("/", response_class=HTMLResponse)
async def index():
    p = os.path.join(BASE, "web", "index.html")
    return HTMLResponse(open(p, encoding="utf-8").read())