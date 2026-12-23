// ============================================================================
//  config.h - MOI THU CAN SUA NAM O DAY
//  Board: ESP32-2432S028R "CYD" (ST7789V 240x320) + loa MAX98357A
// ============================================================================
#pragma once

// ---------------------------------------------------------------- 1. WiFi ---
#define WIFI_SSID   "TEN_WIFI_CUA_BAN"
#define WIFI_PASS   "MAT_KHAU_WIFI"

// -------------------------------------------------------------- 2. Server ---
// IP may chay thu muc server/ (cung LAN voi CYD). KHONG dung https tren ESP32:
// TLS ton 30-40 KB heap va lam vo duong phat nhac.
#define SRV_HOST "192.168.1.10"
#define SRV_PORT 9150
#define POLL_TIMEOUT_MS 26000     // long-poll 20 s + du phong

// ------------------------------------------------- 3. Mau (man hinh / banner) ---
// rgb565: 5 bit do | 6 bit xanh la | 5 bit xanh duong  (moi kenh 0-255)
#define RGB565(r, g, b) ((uint16_t)((((r) & 0xF8) << 8) | (((g) & 0xFC) << 3) | ((b) >> 3)))

#define COL_BG       RGB565(0, 0, 0)          // nen banner
#define COL_AMOUNT   RGB565(126, 231, 135)    // so tien (xanh la)
#define COL_DISP     RGB565(245, 243, 239)    // 2 dong noi dung (trang nga)
#define COL_SHADOW   RGB565(10, 6, 12)        // bong do 1 px
#define COL_TITLE    RGB565(120, 190, 255)    // tieu de man cho
#define COL_DIM      RGB565(90, 90, 100)      // chu mo (IP, trang thai)

// ------------------------------------------------------ 4. Bo cuc banner ---
#define SCR_W 240
#define SCR_H 320
#define BANNER_Y      196                     // dinh khoi thong bao
#define BANNER_H      48
#define AMT_X         10
#define AMT_Y         198
#define AMT_SIZE      2                       // 12 px/ky tu
#define LINE1_Y       218
#define LINE2_Y       230
#define LINE_SIZE     1                       // 6 px/ky tu
#define LINE_CHARS    16                      // toi da moi dong
#define BANNER_MS     9000                    // hien bao lau

// --------------------------------------------- 5. Man hinh (ST7789V CYD) ---
#define DISP_ROTATION 0     // 0 = dung chieu; doi 0 <-> 2 neu bi nguoc
#define DISP_INVERT   false // dao mau toan man (mot so panel can true)
#define TFT_BL_PIN    21    // den nen

// ------------------------------------------------------ 6. Loa MAX98357A ---
#define I2S_BCLK 22         // BCLK  -> LRC/BCLK cua MAX98357A
#define I2S_LRC  27         // LRCLK
#define I2S_DIN  17         // DIN   (tren CYD GPIO17 con la LED xanh - dung lai LED!)
#define SPK_GAIN 0.35f      // 0.0 - 1.0 ; MAX98357A khong co volume, day la gain so
#define PLAY_MAX_MS 45000   // cat bai neu dai hon (tran an toan)

// ------------------------------------------------------------- 7. Khac ------
#define DEV_NAME "CYD-Pay-Announcer"   // ten hien tren man cho (hostname)
