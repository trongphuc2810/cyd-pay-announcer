# CYD Pay Announcer — loa đọc thông báo chuyển khoản

Khi có tiền vào tài khoản, **SePay** bắn webhook → một server Python nhỏ sinh câu đọc tiếng Việt (TTS) → board **CYD (ESP32-2432S028R)** trong nhà tự lấy file MP3 về, phát ra loa **MAX98357A** và hiện số tiền + nội dung ở đáy màn hình.

Repo này gồm 2 phần độc lập:

| Thư mục | Nội dung |
|---|---|
| `server/` | Nhận webhook SePay (xác thực HMAC / API Key), hàng đợi SQLite, worker TTS (ElevenLabs → fallback edge-tts), API long-poll cho board |
| `firmware/cyd-pay-client/` | Sketch Arduino cho CYD: long-poll server, phát MP3 qua I2S, vẽ banner |

![preview](docs/preview.png)

*(Ảnh trên là mockup 240×320 dựng đúng theo hằng số bố cục/màu trong `config.h`, không phải ảnh chụp panel.)*

> **Khoá và tài khoản là của bạn.** Repo không chứa bất kỳ token, hook URL hay API key nào. Bạn tự tạo webhook trên SePay và tự điền vào `server/.env` — xem [docs/SEPAY-SETUP.md](docs/SEPAY-SETUP.md).

---

## 1. Kiến trúc

```
Ngân hàng / MoMo
      │  (tiền vào)
      ▼
   SePay  ──webhook POST──►  server công khai (hook_app.py, cổng 9151)
                                   │  xác thực + chống trùng
                                   ▼
                             SQLite pay.db
                                   │
                        worker TTS (server.py, cổng 9150)
                                   │  → ann/<id>.mp3
                                   ▼
   CYD ──long-poll GET /api/pay/wait?timeout=20──►  trả item ngay khi có
      └─ GET /ann/<id>.mp3 → phát loa → POST /api/pay/ack
```

- CYD và server chỉ cần **chung một mạng LAN** (HTTP, không HTTPS: TLS trên ESP32 tốn 30–40 KB heap và làm vỡ đường phát nhạc).
- Webhook từ Internet vào server bằng **Tailscale Funnel / Cloudflare Tunnel / ngrok / VPS** — phần này tuỳ hạ tầng của bạn, xem mục 6.

## 2. Bạn cần gì

| Thứ | Ghi chú |
|---|---|
| Board CYD `ESP32-2432S028R` | ESP32-WROOM, không PSRAM, màn ST7789V 240×320, có khe SD + touch XPT2046 |
| Module loa `MAX98357A` (I2S 3W) | + loa 4Ω/8Ω 3W |
| Nguồn 5V ≥ 1A | Loa 3W ăn dòng đỉnh lớn; nguồn yếu → board tự reset khi phát |
| Một máy chạy 24/7 (PC, Pi, NAS…) | Chạy `server/` |
| Tài khoản SePay + tài khoản ngân hàng đã liên kết | Tạo webhook ở [my.sepay.vn](https://my.sepay.vn) |
| (Tuỳ chọn) ElevenLabs API key | Không có vẫn chạy: tự fallback `edge-tts` giọng `vi-VN-HoaiMyNeural` |

## 3. Đấu dây

Màn hình, touch, khe SD của CYD là **chân cố định trên board** — chỉ cần khai báo trong TFT_eSPI (mục 4.3). Phần bạn đấu thêm là loa I2S:

| MAX98357A | CYD | Ghi chú |
|---|---|---|
| `VIN` | `5V` | module có LDO; loa 3W nên lấy 5V chứ không lấy 3V3 |
| `GND` | `GND` | |
| `LRC` (LRCLK/WS) | `GPIO27` | |
| `BCLK` | `GPIO22` | |
| `DIN` | `GPIO17` | ⚠️ GPIO17 **còn là LED xanh dương** trên CYD — đừng bật LED đó khi audio đang chạy, xung I2S sẽ làm nó nháy loạn và méo âm |
| `GAIN` | để trôi / GND / VIN | chọn gain phần cứng 3/6/9/12/15 dB; mức âm lượng thật do `SPK_GAIN` trong firmware quyết định |
| `SD` | để trôi | mặc định = bật (không shutdown) |
| `OUT+ / OUT−` | loa | loa BTL, **không nối OUT− xuống GND** |

## 4. Cấu hình firmware — `firmware/cyd-pay-client/config.h`

Mọi thứ cần sửa nằm trong **một file**. Sau khi sửa: nạp lại (mục 5).

### 4.1 WiFi + server

```c
#define WIFI_SSID   "TEN_WIFI_CUA_BAN"
#define WIFI_PASS   "MAT_KHAU_WIFI"
#define SRV_HOST    "192.168.1.10"     // IP máy chạy server/
#define SRV_PORT    9150               // cổng "nội bộ" của server (không phải 9151)
```

Nên đặt **DHCP reservation** cho cả board và server trong router để IP không đổi.

### 4.2 Màu sắc

Màn hình là **RGB565**: mỗi pixel 16 bit = 5 bit đỏ | 6 bit xanh lá | 5 bit xanh dương. Firmware dùng macro để bạn khỏi tính tay:

```c
#define RGB565(r, g, b) ((uint16_t)((((r) & 0xF8) << 8) | (((g) & 0xFC) << 3) | ((b) >> 3)))

#define COL_BG       RGB565(0, 0, 0)          // 0x0000  nền
#define COL_AMOUNT   RGB565(126, 231, 135)    // 0x7F30  số tiền
#define COL_DISP     RGB565(245, 243, 239)    // 0xF79D  2 dòng nội dung
#define COL_SHADOW   RGB565(10, 6, 12)        // 0x0821  bóng đổ 1 px
#define COL_TITLE    RGB565(120, 190, 255)    // 0x7DFF  tiêu đề màn chờ
#define COL_DIM      RGB565(90, 90, 100)      // 0x5ACC  chữ mờ (IP, trạng thái)
```

Đổi màu = đổi 3 số `r, g, b` (0–255). Ví dụ số tiền màu vàng: `COL_AMOUNT RGB565(255, 214, 92)`.

Ba bẫy màu hay gặp, xử lý theo đúng thứ tự này:

| Hiện tượng | Nguyên nhân | Sửa |
|---|---|---|
| Chữ vàng hiện **xanh dương**, nền đen vẫn đen | Đảo **thứ tự kênh R/B** của panel (không phải đảo màu) | Trong file setup TFT_eSPI: `#define TFT_RGB_ORDER TFT_BGR` (CYD ST7789V) hoặc `TFT_RGB` nếu panel bạn ngược lại |
| Cả màn **trắng đen ngược** (nền đen thành trắng) | Panel cần đảo cực | `#define DISP_INVERT true` trong `config.h` |
| Màu đúng nhưng **lệch 1 sắc** (xám thành xanh nhạt) | Bạn tính tay rgb565 sai | Dùng `RGB565()` như trên, đừng viết hex tay |

### 4.3 Bố cục banner

```c
#define BANNER_Y   196   // đỉnh khối thông báo (0..320)
#define AMT_X      10    // lề trái
#define AMT_Y      198
#define AMT_SIZE   2     // 12 px/ký tự
#define LINE1_Y    218
#define LINE2_Y    230
#define LINE_SIZE  1     // 6 px/ký tự
#define LINE_CHARS 16    // số ký tự tối đa mỗi dòng
#define BANNER_MS  9000  // hiện bao lâu
```

- Font pixel của TFT_eSPI **không có dấu tiếng Việt** → server gửi trường `disp` đã bỏ dấu + viết hoa.
- Số tiền = `0` (thông báo không phải tiền, ví dụ câu nhắc việc qua `POST /api/pay/say`) thì firmware **không vẽ** dòng tiền.
- Tăng `BANNER_Y`/giảm `BANNER_H` nếu bạn muốn banner thấp/cao hơn; mọi hằng số ở đây đều được dùng cho cả vẽ lẫn xoá vùng.

### 4.4 Loa MAX98357A

```c
#define I2S_BCLK 22
#define I2S_LRC  27
#define I2S_DIN  17
#define SPK_GAIN 0.35f   // 0.0 - 1.0, gain số (MAX98357A không có volume điện tử)
```

Bốn điều bắt buộc, đã trả giá bằng máu:

1. **Mở đúng MỘT kênh I2S lúc boot** và dùng lại cho mọi thông báo. Tạo/huỷ `AudioOutputI2S` mỗi lần phát sẽ assert `i2s_alloc_dma_desc` → board reset.
2. **Mono**: `SetOutputModeMono(true)` để mix `(L+R)/2` ra cả hai kênh (module chỉ có 1 loa). Không mix thì loa chỉ nghe nửa tín hiệu.
3. **`vTaskDelay(1)` sau mỗi `gen->loop()`** — `AudioOutputI2S` (core 3.x) ghi I2S với timeout 0, DMA đầy là busy-spin, bỏ đói IDLE0 → `task_wdt` → reboot loop.
4. **Không gọi hàm vẽ TFT từ task nền** — TFT_eSPI + buffer SPI không an toàn đa task. Task chỉ set biến, `loop()` (core 1) vẽ.

Âm lượng: `SPK_GAIN` là gain số duy nhất trên board; tăng gain phần cứng bằng chân `GAIN` của module nếu vẫn nhỏ. Đo thực: câu 3 giây phát hết ~2,9 s, heap tụt ~30–50 KB trong lúc phát rồi hồi lại.

## 5. Nạp firmware

### 5.1 Chuẩn bị Arduino

| Thành phần | Phiên bản đã kiểm chứng |
|---|---|
| Arduino-ESP32 core | **3.3.0** (`arduino-cli core install esp32:esp32@3.3.0`) |
| TFT_eSPI | 2.5.43 |
| ESP8266Audio | 2.4.1 |
| ArduinoJson | 7.x |

```
arduino-cli lib install "TFT_eSPI" "ESP8266Audio" "ArduinoJson"
```

### 5.2 Cấu hình TFT_eSPI cho CYD

Bản cài thư viện **không tự biết panel của bạn**. Sửa trong thư viện, không phải trong sketch:

1. `Arduino/libraries/TFT_eSPI/User_Setup_Select.h`: comment dòng `#include <User_Setup.h>`, mở dòng
   `#include <User_Setups/Setup200_CYD_ESP32_2432S028R.h>`
2. Trong `Setup200_CYD_ESP32_2432S028R.h`, kiểm tra có `#define TFT_RGB_ORDER TFT_BGR`
   và **không** hard-code `TFT_INVERSION_ON` (invert do firmware quyết định bằng `DISP_INVERT`).

Chân trên board đã được Setup200 khai báo: `MOSI 13, MISO 12, SCLK 14, CS 15, DC 2, BL 21`, touch XPT2046 `CS 33, CLK 25, MOSI 32, MISO 39, IRQ 36`, SD `CS 5, MOSI 23, MISO 19, SCLK 18`.

### 5.3 Build + nạp

```bash
# BẮT BUỘC dùng huge_app: bản default (1.31 MB) chỉ còn 5% trống
arduino-cli compile -b "esp32:esp32:esp32:PartitionScheme=huge_app" \
  --output-dir /tmp/cydpay firmware/cyd-pay-client
```

Kích thước thật của sketch này: **1.252.355 B = 39 % của 3 MB** (bản `default` là 95 %, thêm vài dòng là tràn).

```bash
# nạp (đổi cổng cho đúng)
esptool --chip esp32 -p /dev/ttyUSB0 -b 460800 \
  --before default_reset --after hard_reset write_flash \
  --flash_mode dio --flash_freq 40m --flash_size 4MB \
  0x1000  /tmp/cydpay/cyd-pay-client.ino.bootloader.bin \
  0x8000  /tmp/cydpay/cyd-pay-client.ino.partitions.bin \
  0xe000  $(ls ~/.arduino15/packages/esp32/hardware/esp32/*/tools/partitions/boot_app0.bin) \
  0x10000 /tmp/cydpay/cyd-pay-client.ino.bin
```

> Đổi bảng partition thì phải nạp **cả** `partitions.bin` và `boot_app0.bin`, không chỉ app.

Mở Serial 115200 để xem log: `[pay] id=… amount=… <câu đọc>` → `[pay] phat xong 2900ms heap=…`.

## 6. Cấu hình server

```bash
cd server
python3 -m venv venv && . venv/bin/activate
pip install -r requirements.txt

cp config.example.json config.json      # sinh hook_token rồi dán vào
python3 -c "import secrets; print(secrets.token_hex(16))"
cp secrets.env.example .env             # điền khoá SePay (mục docs/SEPAY-SETUP.md)

python -m uvicorn server:app      --host 0.0.0.0   --port 9150   # nội bộ: cho CYD + web
python -m uvicorn hook_app:app    --host 127.0.0.1 --port 9151   # công khai: chỉ 1 route webhook
```

`config.json`:

| Khoá | Ý nghĩa |
|---|---|
| `port_private` / `port_public` | 9150 (LAN) / 9151 (webhook, chỉ bind localhost) |
| `hook_token` | 32 ký tự hex, nằm trong URL webhook. Sai token → 404 |
| `tts` | `elevenlabs` (có key) hoặc `edge` |
| `voice_id` | voice ElevenLabs **của bạn** (để trống → dùng edge-tts) |
| `model` / `model_fallbacks` | model ElevenLabs + dự phòng |
| `edge_voice` | `vi-VN-HoaiMyNeural` |
| `amount_min` | bỏ qua giao dịch nhỏ hơn ngưỡng (đồng) |
| `ann_keep_days` | số ngày giữ file MP3 (dọn tay, xem troubleshooting) |

Chạy nền bằng systemd (2 unit: một cái cho 9150, một cái cho 9151 — unit công khai nên bật `ProtectSystem=strict`, `NoNewPrivileges=yes`):

```ini
# ~/.config/systemd/user/pay-announce.service
[Unit]
Description=Pay announcer (LAN API + TTS)
[Service]
WorkingDirectory=%h/cyd-pay-announcer/server
ExecStart=%h/cyd-pay-announcer/server/venv/bin/python -m uvicorn server:app --host 0.0.0.0 --port 9150
Restart=always
[Install]
WantedBy=default.target
```

`loginctl enable-linger $USER` để service sống sau khi logout; firewall chỉ mở 9150 cho dải LAN của bạn.

## 7. SePay — bạn tự cấu hình

Toàn bộ phần tạo webhook, chọn HMAC hay API Key, URL công khai, danh sách IP, cách chạy thử và 7 ca kiểm thử xác thực: **[docs/SEPAY-SETUP.md](docs/SEPAY-SETUP.md)**.

Điểm quan trọng nhất, đọc trước khi bắt đầu: SePay chỉ coi là gửi thành công khi server trả **HTTP 200 + body `{"success": true}`**, và **không retry** nếu body sai — nên server này chống trùng theo `id` giao dịch thay vì tin vào retry.

## 8. Kiểm thử nhanh (không cần chuyển tiền thật)

```bash
# 1) tạo thông báo giả, CYD phải ting + đọc trong ~1,5 s
curl -s -XPOST http://127.0.0.1:9150/api/pay/test -H 'Content-Type: application/json' \
     -d '{"amount":45000,"content":"NGUYEN VAN A chuyen tien qua MoMo"}'

# 2) gửi một câu bất kỳ (không phải tiền)
curl -s -XPOST http://127.0.0.1:9150/api/pay/say -H 'Content-Type: application/json' \
     -d '{"text":"Chào buổi sáng, hôm nay có 3 việc cần làm.","disp":"CHAO BUOI SANG"}'

# 3) xem hàng đợi + lịch sử
curl -s http://127.0.0.1:9150/api/pay/next
curl -s 'http://127.0.0.1:9150/api/pay/history?limit=5'

# 4) unit test phần tách tên / đọc số
cd server && python3 -m unittest discover -s tests
```

Mở `http://<ip-server>:9150/` để có web UI: gửi thử, xem lịch sử, nghe lại từng file MP3.

## 9. Xử lý sự cố

Bảng triệu chứng → nguyên nhân → cách sửa: **[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)** (webhook 401/403/404, TTS không sinh, board không đọc, banner sai chữ, board reboot loop, loa rè…).

## 10. Giới hạn đã biết

- **Không có ting nhúng flash**: mỗi thông báo chỉ phát file MP3 server gửi. Muốn thêm chuông báo trước thì nhúng một MP3 ngắn vào flash và phát trước khi stream (xem `docs/TROUBLESHOOTING.md` § chuông).
- QR tĩnh NAPAS **không** bắn webhook → cần poller đối soát qua REST API của SePay (chưa có trong repo này).
- Long-poll giữ kết nối tối đa 20 s/lần; mất WiFi thì task tự `WiFi.reconnect()` sau mỗi 3 s.

## License

MIT — xem [LICENSE](LICENSE).

Ý tưởng "loa báo tiền bằng board ESP32" không mới; phần giao thức webhook dựa trên tài liệu công khai của [SePay](https://docs.sepay.vn). Nếu bạn port từ repo khác, hãy ghi credit cho tác giả gốc.
