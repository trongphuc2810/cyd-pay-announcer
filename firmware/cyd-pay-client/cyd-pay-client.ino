// ============================================================================
//  CYD Pay Announcer - client
//  CYD (ESP32-2432S028R, ST7789V 240x320) + loa I2S MAX98357A
//
//  Vong lap: long-poll server -> ting/bao -> phat MP3 -> ack -> ve banner.
//  Sua tat ca thong so trong config.h (WiFi, IP server, mau, gain, bo cuc).
//
//  Thu vien: TFT_eSPI, ESP8266Audio, ArduinoJson
//  Board:    esp32:esp32:esp32 (Arduino-ESP32 core 3.x)
// ============================================================================
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <TFT_eSPI.h>
#include <ESP8266Audio.h>
#include "config.h"

TFT_eSPI tft = TFT_eSPI();
AudioOutputI2S *out = nullptr;

// --- trang thai banner: task mang ghi, loopTask (core 1) ve -------------------
static portMUX_TYPE g_mux = portMUX_INITIALIZER_UNLOCKED;
static char g_amtBuf[20], g_l1Buf[24], g_l2Buf[24];
static volatile bool g_dirty = false;
static volatile unsigned long g_until = 0;
static bool bannerOn = false;

struct Pending {
  long long id;
  long long amount;
  String text;
  String disp;
  String url;
};

// ------------------------------------------------------------------ tien ich --
static String money(long long v) {                 // 45000 -> "45.000"
  String s = String(v < 0 ? -v : v);
  String o;
  int n = s.length();
  for (int i = 0; i < n; i++) {
    if (i && (n - i) % 3 == 0) o += '.';
    o += s[i];
  }
  return o;
}

// Tach chuoi hien thanh 2 dong, toi da LINE_CHARS ky tu/dong, cat theo tu.
static void wrap2(const String &s, String &l1, String &l2) {
  l1 = ""; l2 = "";
  int i = 0, n = s.length();
  while (i < n) {
    while (i < n && s[i] == ' ') i++;
    int j = i;
    while (j < n && s[j] != ' ') j++;
    String w = s.substring(i, j);
    i = j;
    if (!w.length()) continue;
    bool fits1 = (l1.length() + (l1.length() ? 1 : 0) + w.length()) <= LINE_CHARS;
    if (fits1) {
      if (l1.length()) l1 += ' ';
      l1 += w;
    } else if ((l2.length() + (l2.length() ? 1 : 0) + w.length()) <= LINE_CHARS) {
      if (l2.length()) l2 += ' ';
      l2 += w;
    } else {
      break;                                   // het cho: bo phan du
    }
  }
}

// ------------------------------------------------------------------ hien thi --
static void drawIdle(const char *state) {
  tft.fillScreen(COL_BG);
  tft.setTextDatum(TL_DATUM);
  tft.setTextSize(2);
  tft.setTextColor(COL_TITLE, COL_BG);
  tft.drawString("PAY ANNOUNCER", 10, 12, 2);
  tft.drawFastHLine(10, 38, SCR_W - 20, COL_DIM);

  tft.setTextSize(1);
  tft.setTextColor(COL_DISP, COL_BG);
  tft.drawString(DEV_NAME, 10, 52, 1);
  tft.setTextColor(COL_DIM, COL_BG);
  tft.drawString(String("WiFi: ") + WIFI_SSID, 10, 68, 1);
  tft.drawString(String("Server: ") + SRV_HOST + ":" + SRV_PORT, 10, 80, 1);
  tft.drawString(WiFi.status() == WL_CONNECTED ? String("IP: ") + WiFi.localIP().toString()
                                               : String("IP: chua co"), 10, 92, 1);
  tft.drawString(state, 10, 116, 1);
}

static void drawBanner(const char *amt, const char *l1, const char *l2) {
  tft.fillRect(0, BANNER_Y, SCR_W, BANNER_H, COL_BG);
  tft.setTextDatum(TL_DATUM);

  if (amt && *amt) {
    tft.setTextSize(AMT_SIZE);
    tft.setTextColor(COL_SHADOW, COL_BG);
    tft.drawString(amt, AMT_X + 1, AMT_Y + 1, AMT_SIZE);   // bong do 1 px
    tft.setTextColor(COL_AMOUNT, COL_BG);
    tft.drawString(amt, AMT_X, AMT_Y, AMT_SIZE);
  }
  tft.setTextSize(LINE_SIZE);
  const char *lines[2] = {l1, l2};
  for (int i = 0; i < 2; i++) {
    if (!lines[i] || !*lines[i]) continue;
    int y = (i == 0) ? LINE1_Y : LINE2_Y;
    tft.setTextColor(COL_SHADOW, COL_BG);
    tft.drawString(lines[i], AMT_X + 1, y + 1, LINE_SIZE);
    tft.setTextColor(COL_DISP, COL_BG);
    tft.drawString(lines[i], AMT_X, y, LINE_SIZE);
  }
}

// Task mang chi SET bien + ve banner qua loopTask (TFT_eSPI khong an toan da task).
static void bannerPush(long long amount, const String &disp) {
  String amt = (amount > 0) ? String("+") + money(amount) : String("");
  String l1, l2;
  wrap2(disp, l1, l2);
  portENTER_CRITICAL(&g_mux);
  strlcpy(g_amtBuf, amt.c_str(), sizeof(g_amtBuf));
  strlcpy(g_l1Buf, l1.c_str(), sizeof(g_l1Buf));
  strlcpy(g_l2Buf, l2.c_str(), sizeof(g_l2Buf));
  g_until = millis() + BANNER_MS;
  g_dirty = true;
  portEXIT_CRITICAL(&g_mux);
}

// ------------------------------------------------------------------- am thanh --
static void playUrl(const String &url) {
  AudioFileSourceHTTPStream *src = new AudioFileSourceHTTPStream(url.c_str());
  AudioFileSourceBuffer *buf = new AudioFileSourceBuffer(src, 4096);
  AudioGeneratorMP3 *gen = new AudioGeneratorMP3();
  if (!gen->begin(buf, out)) {
    Serial.println("[pay] khong mo duoc mp3");
    delete gen; delete buf; delete src;
    return;
  }
  unsigned long t0 = millis();
  while (gen->isRunning() && millis() - t0 < PLAY_MAX_MS) {
    if (!gen->loop()) break;
    vTaskDelay(1);                       // bat buoc: I2S write timeout=0 -> busy-spin -> WDT
  }
  gen->stop();                           // loop()==false KHONG tu clear isRunning()
  delete gen; delete buf; delete src;
  Serial.printf("[pay] phat xong %lums heap=%u\n", millis() - t0, (unsigned)ESP.getFreeHeap());
}

// ------------------------------------------------------------------ HTTP ------
static bool fetchPending(Pending &p) {
  HTTPClient http;
  String url = String("http://") + SRV_HOST + ":" + SRV_PORT + "/api/pay/wait?timeout=20";
  http.setConnectTimeout(4000);
  http.setTimeout(POLL_TIMEOUT_MS);
  if (!http.begin(url)) return false;
  int code = http.GET();
  if (code != 200) {
    http.end();
    delay(1000);
    return false;
  }
  String body = http.getString();
  http.end();

  JsonDocument doc;
  if (deserializeJson(doc, body)) return false;
  JsonArray items = doc["items"].as<JsonArray>();
  if (items.size() == 0) return false;
  JsonObject it = items[0];

  p.id     = it["id"] | 0LL;            // id 64-bit: long (32-bit) se cat mat
  p.amount = it["amount"] | 0LL;
  p.text   = it["text"].as<String>();
  p.disp   = it["disp"].as<String>();
  String mp3 = it["mp3"] | "";
  if (!mp3.length()) return false;
  if (!mp3.startsWith("/")) mp3 = "/" + mp3;
  p.url = String("http://") + SRV_HOST + ":" + SRV_PORT + mp3;
  return true;
}

static void ack(long long id) {
  HTTPClient http;
  String url = String("http://") + SRV_HOST + ":" + SRV_PORT + "/api/pay/ack";
  if (!http.begin(url)) return;
  http.addHeader("Content-Type", "application/json");
  String body = String("{\"id\":") + String(id) + "}";
  http.POST(body);
  http.end();
}

// ------------------------------------------------------------------ task ------
static void payTask(void *) {
  for (;;) {
    if (WiFi.status() != WL_CONNECTED) {
      WiFi.reconnect();
      vTaskDelay(pdMS_TO_TICKS(3000));
      continue;
    }
    Pending p;
    if (!fetchPending(p)) {
      vTaskDelay(pdMS_TO_TICKS(300));
      continue;
    }
    Serial.printf("[pay] id=%lld amount=%lld %s\n", p.id, p.amount, p.text.c_str());
    bannerPush(p.amount, p.disp);
    playUrl(p.url);
    ack(p.id);
    vTaskDelay(pdMS_TO_TICKS(400));
  }
}

// ------------------------------------------------------------------ setup -----
static void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);                 // modem-sleep cong 50-150 ms vao moi request
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) delay(200);
}

void setup() {
  Serial.begin(115200);
  delay(200);

  tft.init();
  tft.setRotation(DISP_ROTATION);
  tft.invertDisplay(DISP_INVERT);
  tft.setSwapBytes(true);
  ledcAttach(TFT_BL_PIN, 5000, 8);      // SAU tft.init(): init ghi digitalWrite(BL) de LEDC
  ledcWrite(TFT_BL_PIN, 255);

  drawIdle("dang ket noi WiFi...");
  connectWiFi();
  drawIdle(WiFi.status() == WL_CONNECTED ? "dang cho thong bao..." : "WiFi loi - kiem tra config.h");

  // MOT kenh I2S mo duy nhat luc boot, dung chung cho moi thong bao (khong tao/huy moi lan).
  out = new AudioOutputI2S(0, AudioOutputI2S::EXTERNAL_I2S, 8, AudioOutputI2S::APLL_DISABLE);
  out->SetPinout(I2S_BCLK, I2S_LRC, I2S_DIN);
  out->SetOutputModeMono(true);         // MAX98357A mono: mix (L+R)/2 ra ca 2 kenh
  out->SetGain(SPK_GAIN);

  xTaskCreatePinnedToCore(payTask, "pay", 9216, NULL, 1, NULL, 0);   // core 0 cho audio/HTTP
}

void loop() {
  if (g_dirty) {
    char a[20], l1[24], l2[24];
    portENTER_CRITICAL(&g_mux);
    strlcpy(a, g_amtBuf, sizeof(a));
    strlcpy(l1, g_l1Buf, sizeof(l1));
    strlcpy(l2, g_l2Buf, sizeof(l2));
    g_dirty = false;
    portEXIT_CRITICAL(&g_mux);
    drawBanner(a, l1, l2);
    bannerOn = true;
  }
  if (bannerOn && (long)(millis() - g_until) >= 0) {
    bannerOn = false;
    tft.fillRect(0, BANNER_Y, SCR_W, BANNER_H, COL_BG);
  }
  delay(20);
}
