# SePay — tự cấu hình webhook (không dùng khoá của ai khác)

Repo này **không kèm khoá, không kèm URL**. Mỗi người tự tạo webhook trên tài khoản SePay của mình rồi điền vào `server/.env`. Làm đúng thứ tự dưới đây.

---

## 0. Bạn cần có

| Thứ | Lấy ở đâu |
|---|---|
| Tài khoản SePay | [my.sepay.vn](https://my.sepay.vn) — liên kết với tài khoản ngân hàng của bạn |
| Một URL công khai trỏ về máy chạy `server/` | mục 1 |
| `hook_token` | tự sinh: `python3 -c "import secrets; print(secrets.token_hex(16))"` → dán vào `server/config.json` |
| Khoá webhook (`SECRET` hoặc `APIKEY`) | lấy **một lần duy nhất** ở bước tạo webhook (mục 2) |

Những gì **của bạn** và không bao giờ commit: `server/.env`, `server/config.json`, `server/pay.db`, `server/ann/`.

## 1. Đưa `hook_app` (cổng 9151) ra Internet

`hook_app` bind `127.0.0.1:9151` — không expose trực tiếp. Chọn một cách:

| Cách | Lệnh / ghi chú |
|---|---|
| **Tailscale Funnel** | `sudo tailscale serve --bg --https=443 --set-path=/pay http://127.0.0.1:9151` rồi bật Funnel cho 443 (localapi `serve-config`, `AllowFunnel[host:443]=true`). URL: `https://<machine>.<tailnet>.ts.net/pay/hook-<token>`. Funnel **cắt tiền tố `/pay`** → `hook_app` đã khai báo cả `/hook-{token}` lẫn `/pay/hook-{token}` |
| **Cloudflare Tunnel** | `cloudflared tunnel --url http://127.0.0.1:9151` (thử nhanh) hoặc named tunnel + `cloudflared service install` |
| **ngrok** | `ngrok http 9151 --domain <ten-cua-ban>.ngrok-free.app` |
| **VPS có domain** | nginx/caddy `location /pay/ { proxy_pass http://127.0.0.1:9151/; }` + TLS Let's Encrypt |

Kiểm tra đường vào **trước khi** tạo webhook:

```bash
curl -i -XPOST "https://<url-cua-ban>/pay/hook-<token>" \
  -H 'Content-Type: application/json' -d '{"transferType":"out"}'
# mong đợi: HTTP 401 + {"success":false,"message":"unauthorized"}  → đường thông, chỉ thiếu chữ ký
```

- Ra `403` mà **log server trống** ⇒ chặn ở tầng trước app (ingress/WAF) — không phải lỗi khoá. Đổi cổng/path, đừng sửa auth.
- Ra `404` ⇒ đúng app nhưng sai `hook_token` (lệch 1 ký tự là 404). So lại bằng code, đừng nhìn bằng mắt.
- Ra `000`/timeout ⇒ tunnel chưa chạy hoặc firewall.

## 2. Tạo webhook trên SePay

1. `my.sepay.vn` → **Webhooks** → **Thêm webhook**
2. Sự kiện: **Có tiền vào** (chỉ giao dịch `in`)
3. URL: `https://<url-cua-ban>/pay/hook-<hook_token>` (dán đúng token trong `config.json`)
4. Định dạng: **JSON**
5. Bảo mật: chọn **một trong hai** — server nhận cả hai:
   - **HMAC-SHA256** → SePay hiện `secret` **duy nhất một lần** ⇒ lưu ngay vào `.env` (`SEPAY_WEBHOOK_SECRET;`), mất là phải tạo lại.
   - **API Key** → `Authorization: Apikey <key>` (lưu ý: `Apikey`, không phải `Bearer` của REST API) ⇒ lưu vào `SEPAY_WEBHOOK_APIKEY`.

```bash
# server/.env
SEPAY_WEBHOOK_SECRET=<secret vua hien>
SEPAY_WEBHOOK_APIKEY=<api key, neu ban chon cach nay>
ELEVENLABS_API_KEY=<tuy chon>
```

> `.env` được đọc **lúc import module** ⇒ sửa xong phải `systemctl --user restart pay-hook` (và `pay-announce` nếu sửa config).

## 3. Hợp đồng phản hồi — đọc kỹ chỗ này

| Điều | Chi tiết |
|---|---|
| Thành công | HTTP **200** (hoặc 201) **và** body `{"success": true}` |
| Timeout phía SePay | 30 s |
| Retry | Chỉ khi không kết nối được / timeout, hoặc khi bạn tự bật "gửi lại khi status ngoài 200–299". Body sai ⇒ tính là thất bại và **không retry** |
| Hệ quả cho code | `hook_app` trả `{"success":true}` **ngay sau khi INSERT**; TTS chạy async ở worker của `server.py` |
| Chống trùng | `id` giao dịch là `UNIQUE`, `INSERT OR IGNORE`. `id = 0` (nút "Gửi thử", payload thiếu id) được băm thành id âm từ `referenceCode\|transactionDate\|transferAmount\|content[:40]` — vẫn idempotent khi retry |

## 4. Kiểm thử xác thực — 7 ca, chạy 1 lệnh

```bash
cd server
BASE=http://127.0.0.1:9151 \
TOKEN=$(python3 -c "import json;print(json.load(open('config.json'))['hook_token'])") \
SECRET=$(grep -E '^SEPAY_WEBHOOK_SECRET=' .env | cut -d= -f2-) \
APIKEY=$(grep -E '^SEPAY_WEBHOOK_APIKEY=' .env | cut -d= -f2-) \
bash tools/selftest_auth.sh
```

Kết quả đúng:

```
  OK   hmac dung                    (200)
  OK   hmac sai                     (401)
  OK   hmac qua cu (replay)         (401)
  OK   api key dung                 (200)
  OK   api key sai                  (401)
  OK   khong header                 (401)
  OK   token sai                    (404)
pass=7 fail=0
```

Sau đó bấm **Gửi thử** trên trang webhook của SePay và xem `journalctl --user -u pay-hook -f`:

```
[req] POST /pay/hook-*** ip=… ua=… -> 200
[hook] tx id=… amount=… new=True auth=hmac text=Đã nhận …
```

Nếu `auth=apikey` thì SePay của bạn đang dùng API Key; `auth=none` **chỉ xảy ra khi bạn để trống cả hai khoá** (dùng để test, không dùng thật).

## 5. IP nguồn của SePay (allowlist — lớp phụ)

`hook_app` giữ danh sách IP tham chiếu trong biến `ALLOW_IPS`:

```
172.236.138.20  172.233.83.68  171.244.35.2   151.158.108.68  151.158.109.79
103.255.238.139 45.57.137.67
2400:8905::2000:8cff:fe98:45cd   2600:3c15::2000:8aff:fedd:874b
```

Quy tắc đã chọn: **đã xác thực được chữ ký/khoá thì nhận, kể cả IP lạ** (SePay đổi dải IP sẽ làm mất thông báo nếu hard-fail); không xác thực được thì 401. IP thật đọc từ `X-Forwarded-For` (tunnel ghi đè header này nên không giả được).

## 6. Payload SePay gửi — trường nào được dùng

| Trường | Dùng để |
|---|---|
| `id` | dedupe (`UNIQUE`); có thể = 0 ⇒ băm |
| `transferType` | chỉ nhận `in`; `out` trả 200 luôn (không đọc loa) |
| `transferAmount` | số tiền; dưới `amount_min` (mặc định 1000) thì bỏ qua |
| `gateway` | tên ngân hàng/ví → câu đọc "qua …" |
| `description` | **tên người gửi thường nằm ở đây** |
| `content` | nội dung chuyển khoản (thường là mã GD + tên) |
| `referenceCode`, `transactionDate` | dùng khi `id = 0` để băm khoá chống trùng |

`say.sender_from()` bỏ mã giao dịch, tiền tố gateway (`BankAPINotify`, `MBVCB`, `apinotify`…) và cụm `chuyen tien / chuyen khoan / qua <ví>`; phần còn lại (tối đa 4 từ) được đọc là tên. Muốn đổi cách xử lý: sửa `server/say.py` rồi chạy lại `python3 -m unittest discover -s tests`.

## 7. QR tĩnh NAPAS không bắn webhook

Nếu bạn dùng QR tĩnh, tiền vào **không có webhook**. Cần poller đối soát:

```
GET https://userapi.sepay.vn/v2/transactions?since_id=<id cuoi>&transaction_date_sort=asc&per_page=100
Authorization: Bearer <token>       # my.sepay.vn → Cấu hình Công ty → API Access
```

Đọc hết các trang, lưu `id` cuối làm cursor, chạy 60–120 s/lần, đẩy qua `POST http://127.0.0.1:9150/api/pay/test` (hoặc INSERT thẳng vào `pay.db`). Repo chưa kèm poller này.

## 8. Checklist trước khi tin là xong

- [ ] `curl -i` vào URL công khai → 401 (không phải 403/404/000)
- [ ] `bash tools/selftest_auth.sh` → `pass=7 fail=0`
- [ ] "Gửi thử" trên SePay → log có `-> 200` và `auth=hmac|apikey`
- [ ] `curl -s http://127.0.0.1:9150/api/pay/history?limit=3` → item mới có `played:1`
- [ ] CYD đọc + hiện banner đúng số tiền
- [ ] Chuyển thật 10.000đ → nghe loa trong ~1,5–2 s
