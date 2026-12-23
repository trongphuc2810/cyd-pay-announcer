# Xử lý sự cố

Tra theo triệu chứng. Cột "xem ở đâu" là chỗ lấy log/thông tin thật, đừng đoán.

## Webhook từ SePay

| Triệu chứng | Nguyên nhân thường gặp | Sửa |
|---|---|---|
| SePay báo `403`, log server **trống** | Chặn ở ingress/WAF/port lạ, chưa tới app | Đổi đường vào (path trên cổng 443, tunnel khác). Đừng sửa auth |
| SePay báo `404` | Sai `hook_token` trong URL | So token bằng code: `python3 -c "import json;print(json.load(open('config.json'))['hook_token'])"` |
| `401 unauthorized` | Thiếu header, hoặc khoá trong `.env` khác khoá trên my.sepay.vn | Chạy `tools/selftest_auth.sh`; sửa `.env` rồi **restart** `pay-hook` |
| `401 stale` | `X-SePay-Timestamp` lệch > 300 s | Đồng hồ máy chủ sai ⇒ bật NTP (`timedatectl set-ntp true`) |
| `401 bad signature` | Ký trên body đã parse/serialize lại | Phải ký trên **raw body**; đừng "chuẩn hoá" JSON |
| `429 slow down` | > 30 request/phút/IP | Chỉnh `RATE_PER_MIN` trong `hook_app.py` nếu bạn có nhiều giao dịch thật |
| Trả 200 nhưng SePay ghi thất bại | Body không phải `{"success": true}` | Đừng đổi hàm `reply()` — SePay chỉ chấp nhận đúng body này |
| Đổi `.env` mà không có tác dụng | `SECRET/APIKEY` đọc lúc import module | `systemctl --user restart pay-hook` |

## TTS / server

| Triệu chứng | Nguyên nhân | Sửa |
|---|---|---|
| Lịch sử có item nhưng `mp3` rỗng, `ready:1` | Worker đánh dấu thất bại (ElevenLabs hết hạn mức + edge-tts lỗi mạng) | `journalctl --user -u pay-announce -f` tìm `[tts]`; kiểm tra `edge-tts` cài trong venv |
| `sqlite3.OperationalError: unable to open database file` | Rò file descriptor do `with sqlite3.connect()` không tự close | Dùng `db.db()` (context manager có `finally: close`) — đã có sẵn, đừng tự mở connection mới |
| `ann/` phình to | `ann_keep_days` chưa có code dọn | `find ann -name '*.mp3' -mtime +7 -delete` (hoặc cron) |
| Câu đọc sai tên | Nội dung chuyển khoản lạ (mã lạ, tên viết thường) | Thêm tiền tố vào `PHRASES` trong `say.py`, chạy lại unit test |

## Board CYD

| Triệu chứng | Nguyên nhân | Sửa |
|---|---|---|
| Màn trắng, không có gì | Sai `User_Setup` của TFT_eSPI / nạp thiếu partition | Xem README §5.2; nạp đủ 4 vùng (mục 5.3) |
| Chữ vàng ra xanh dương, nền vẫn đen | Đảo kênh R/B | `#define TFT_RGB_ORDER TFT_BGR` trong `Setup200_CYD_ESP32_2432S028R.h` |
| Cả màn bị âm bản (nền trắng) | Panel cần invert | `#define DISP_INVERT true` |
| Màn nguộc/hiển thị sai chiều | `DISP_ROTATION` sai với panel của bạn | đổi `0` ↔ `2` |
| Không có thông báo nào | Board không vào được WiFi / sai IP server | Serial 115200: dòng `IP: …`; `ping` từ server tới board; kiểm tra firewall cổng 9150 chỉ mở cho dải LAN |
| Có tiếng nhưng **rè/ngắt** | Nguồn 5V yếu khi loa ăn dòng đỉnh | Nguồn ≥ 1A, dây ngắn; hạ `SPK_GAIN` |
| **Không có âm thanh**, log báo `khong mo duoc mp3` | Server không trả file / sai `SRV_HOST` | `curl -I http://<server>:9150/ann/<id>.mp3` |
| Board **reset liên tục** mỗi lần có thông báo | Gọi vẽ TFT từ task nền, hoặc busy-spin I2S không có `vTaskDelay(1)` | Giữ nguyên kiến trúc: task chỉ set biến, `loop()` vẽ; `vTaskDelay(1)` sau mỗi `gen->loop()` |
| Reset ngẫu nhiên, màn nháy | Brownout do loa + WiFi cùng lúc | Tụ 470–1000 µF sát chân 5V của module loa |
| Banner chữ bị cắt dòng | `LINE_CHARS`/`LINE_SIZE` không khớp font | Font size 1 = 6 px/ký tự ⇒ 240 px chứa tối đa ~38 ký tự; 2 dòng × `LINE_CHARS` là giới hạn mềm |
| Banner còn nguyên sau 20 s | Vòng `loop()` bị chặn | Không gọi HTTP/`delay()` dài trong `loop()`; long-poll nằm ở task riêng |
| Số tiền hiện `+0` | Đó là thông báo không phải tiền (`POST /api/pay/say`) | Firmware đã bỏ dòng tiền khi `amount == 0`; nếu vẫn thấy `+0`, bạn đang chạy bản cũ |

## Thêm chuông "ting" trước câu đọc (tuỳ chọn)

Firmware trong repo chỉ phát file server gửi. Muốn có chuông báo trước:

1. Tạo file chuông **mono 44,1 kHz** (cùng sample-rate với giọng đọc, nếu không loa "bụp"):
   `ffmpeg -i ting.wav -ac 1 -ar 44100 -c:a libmp3lame -b:a 48k ting.mp3` (~4 KB cho 0,65 s)
2. `xxd -i ting.mp3 > ting_pcm.h` → được `unsigned char ting_mp3[]` + `ting_mp3_len`
3. Trong task, phát chuông bằng chính `out` đang có, **rồi mới** stream MP3:

```cpp
AudioFileSourcePROGMEM src(ting_mp3, ting_mp3_len);
AudioGeneratorMP3 g;
if (g.begin(&src, out)) {
  unsigned long t0 = millis();
  while (g.isRunning() && millis() - t0 < 3000) { if (!g.loop()) break; vTaskDelay(1); }
  g.stop();
}
```

Không tạo `AudioOutputI2S` mới cho chuông — dùng lại kênh đã mở lúc boot.
