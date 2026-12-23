"""Tách tên người gửi từ nội dung chuyển khoản + ghép câu thông báo."""
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vnmoney import amount_to_words

PHRASES = [
    "chuyen tien", "chuyen khoan", "thanh toan", "noi dung", "ma giao dich", "ma gd",
    "giao dich", "chuyen den", "tien vao", "nhan tien", "ck", "qr", "napas", "vietqr",
    "mbbank", "vietcombank", "techcombank", "vib", "acb", "tpbank", "sepay", "bank",
    "bankapinotify", "apinotify", "momo", "zalo", "chuyen tien qua", "test webhook delivery",
    "mbvcb", "ibvc", "vietinbank", "bidv", "agribank", "sacombank", "hdbank", "ocb", "msb", "shb",
    "lpbank", "eximbank", "vpbank", "cake", "timo", "vnpay",
]
WORD_STOP = {"ck", "gd", "qr", "mb", "vcb", "tcb", "bidv", "ib", "sms", "ref"}


def _is_code(tok):
    t = re.sub(r"[^A-Za-z0-9]", "", tok)
    if len(t) < 4:
        return False
    has_d = any(c.isdigit() for c in t)
    has_a = any(c.isalpha() for c in t)
    if has_d and has_a:
        return True
    if t.isdigit() and len(t) >= 4:
        return True
    if t.isupper() and len(t) >= 8:
        return True
    return False


def sender_from(text, max_words=4):
    """Lấy phần giống tên người gửi; trả '' nếu không tách được."""
    if not text:
        return ""
    t = text
    for p in sorted(PHRASES, key=len, reverse=True):
        t = re.sub(r"(?i)(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])", " ", t)
    t = re.sub(r"(?i)\bqua\s+[A-Za-z0-9]+", " ", t)      # "qua MoMo", "qua Zalo"
    out = []
    for raw in t.split():
        for tok in re.split(r"[^A-Za-z0-9]+", raw):
            # tach truoc roi moi xet: "162514351872-LE" -> so (bo) + "LE" (giu)
            if not tok or tok.lower() in WORD_STOP or any(c.isdigit() for c in tok):
                continue
            if _is_code(tok) or (tok.isalpha() and tok.isupper() and len(tok) >= 8):
                continue
            out.append(tok.upper())
    return " ".join(out[:max_words])


# ---- nhan dien nguon tien (vi dien tu / ngan hang) de doc "qua ..." ----
WALLETS = [("momo", "MoMo"), ("zalopay", "ZaloPay"), ("vnpay", "VNPay"),
           ("shopeepay", "ShopeePay"), ("viettelpay", "Viettel Money"), ("cake", "Cake")]
BANKS = [("mbbank", "MB Bank"), ("mb bank", "MB Bank"), ("vietcombank", "Vietcombank"),
         ("techcombank", "Techcombank"), ("vietinbank", "VietinBank"), ("bidv", "BIDV"),
         ("agribank", "Agribank"), ("sacombank", "Sacombank"), ("tpbank", "TPBank"),
         ("vpbank", "VPBank"), ("hdbank", "HDBank"), ("acb", "ACB"), ("sepay", "SePay")]


def detect_channel(gateway="", description="", content=""):
    """Trả tên kênh để đọc: ví điện tử ưu tiên hơn ngân hàng (vd 'MoMo' thay vì 'MB Bank')."""
    hay = ("%s %s %s" % (gateway, description, content)).lower()
    for key, name in WALLETS:
        if key in hay:
            return name
    for key, name in BANKS:
        if key in hay:
            return name
    return gateway.strip() if gateway else ""


# Cau doc: SUA O DAY neu muon doi cach xung ho / mau cau.
# {amt} = so tien bang chu, {who} = ten nguoi gui, {ch} = kenh (MoMo/MB Bank/...)
T_WHO_CH = [
    "Đã nhận {amt} đồng từ {who}, qua {ch}.",
    "{who} vừa chuyển {amt} đồng qua {ch}.",
    "Có {amt} đồng từ {who} vừa vào tài khoản qua {ch}.",
    "Vừa nhận {amt} đồng từ {who}, qua {ch}.",
]
T_WHO = ["Đã nhận {amt} đồng từ {who}.", "{who} vừa chuyển {amt} đồng."]
T_CH = ["Đã nhận {amt} đồng qua {ch}.", "Có {amt} đồng vừa vào tài khoản qua {ch}."]
T_ONLY = ["Đã nhận {amt} đồng.", "Có {amt} đồng vừa vào tài khoản."]


def build_text(amount, description="", content="", gateway="", tx_id=None, pick=0):
    """Cau doc thong bao. pick=0 (mac dinh) = luon dung mau dau tien."""
    words = amount_to_words(int(amount))
    who = sender_from(description) or sender_from(content)
    ch = detect_channel(gateway, description, content)
    if ch.lower() in ("sepay", "test"):
        ch = ""
    if who and ch:
        pool = T_WHO_CH
    elif who:
        pool = T_WHO
    elif ch:
        pool = T_CH
    else:
        pool = T_ONLY
    return pool[pick % len(pool)].format(amt=words, who=who, ch=ch)


def ascii_fold(t):
    """Bo dau tieng Viet -> ASCII (font pixel 5x7 khong ve duoc dau)."""
    import unicodedata
    t = t.replace("\u0111", "d").replace("\u0110", "D")
    t = unicodedata.normalize("NFD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return t.replace("\u0301", "")


def display_text(sender="", content="", descr="", max_len=60):
    """Chuoi hien tren man CYD: TEN NGUOI GUI + noi dung, ASCII hoa, gon."""
    src = content or descr
    words = []
    for raw in src.split():
        for tok in re.split(r"[^A-Za-z0-9]+", ascii_fold(raw)):
            if not tok or any(c.isdigit() for c in tok) or tok.lower() in WORD_STOP:
                continue
            if tok.isalpha() and tok.isupper() and len(tok) >= 8:
                continue
            w = tok.upper()
            if words and words[-1] == w:
                continue
            if len(words) >= 2 and "%s %s" % (words[-2], words[-1]) == "%s %s" % (words[-1], w):
                continue
            words.append(w)
    # bo cum 2 tu trung + bo tu da xuat hien (vd "CHUYEN TIEN ... CHUYEN TIEN", "MOMO MOMO")
    seen, keep = set(), []
    i = 0
    while i < len(words):
        if i + 1 < len(words):
            bg = words[i] + " " + words[i + 1]
            if bg in seen:
                i += 2
                continue
            seen.add(bg)
        w = words[i]
        if w in keep and len(keep) >= 3:
            i += 1
            continue
        keep.append(w)
        i += 1
    s = " ".join(keep)
    snd = ascii_fold(sender).strip().upper()
    if snd and not s.startswith(snd):
        s = (snd + " " + s).strip()
    return " ".join(s.split())[:max_len]
