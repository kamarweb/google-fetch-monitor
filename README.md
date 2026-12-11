# Google Fetch Monitor v1.1

Upload isi ZIP (termasuk folder tersembunyi `.github`) ke root private repository GitHub, pada default branch. Buka Settings → Secrets and variables → Actions → New repository secret. Tambahkan setiap secret di bawah secara terpisah (tanpa tanda kutip kecuali JSON). Aktifkan PageSpeed Insights API pada Google Cloud dan gunakan API key yang dibatasi untuk API tersebut. Hubungkan device Fonnte dan pastikan device sudah masuk grup tujuan.

| Secret | Contoh value |
|---|---|
| PAGESPEED_API_KEY | API key Anda |
| PAGESPEED_API_URL | https://www.googleapis.com/pagespeedonline/v5/runPagespeed |
| FONNTE_TOKEN | Token Anda |
| FONNTE_API_URL | https://api.fonnte.com/send |
| MONITOR_URLS | [{"client":"Test","urls":["https://example.com"]}] |
| TEST_STRATEGY | mobile |
| TEST_CATEGORY | seo |
| TEST_LOCALE | en |
| FONNTE_GROUP_TARGETS | ID grup@g.us (pisahkan dengan koma) |
| FONNTE_PERSONAL_TARGETS | nomor format 628... (pisahkan dengan koma) |
| FONNTE_COUNTRY_CODE | 62 |
| FONNTE_LINK_PREVIEW | false |
| FONNTE_DELAY | 5 |
| ENABLE_GROUP_NOTIFICATION | true |
| ENABLE_PERSONAL_NOTIFICATION | true |
| NOTIFICATION_TITLE | Google Fetch Monitor |
| MONITOR_INTERVAL_HOURS | 3 |
| MAX_RETRIES | 2 |
| RETRY_DELAY_SECONDS | 30 |
| API_TIMEOUT_SECONDS | 180 |
| FONNTE_TIMEOUT_SECONDS | 30 |
| ALERT_ON_ERROR | true |
| ALERT_ON_RECOVERY | true |
| ALERT_ON_SYSTEM_ERROR | true |
| ENABLE_DAILY_SUMMARY | true |
| DAILY_SUMMARY_TIME | 09:00 |
| TIMEZONE | Asia/Jakarta |
| SUPPRESS_DUPLICATE_ALERTS | true |

Jika channel dimatikan, target channel tersebut tidak wajib diisi. Minimal satu channel aktif. Gunakan TEST_CATEGORY=seo agar audit HTTP tersedia. Gunakan interval positif, retries nonnegatif, dan timeout positif. Semua contoh adalah input user, bukan default program.

## Testing
1. Actions → Google Fetch Monitor → Run workflow → notification_test. Pastikan pesan diterima di grup dan personal. API accepted tidak menjamin delivery; cek dashboard Fonnte.
2. Run workflow → monitor. Gunakan URL normal dan URL error yang Anda miliki/izinkan. Lihat logs: PASS, HTTP 403, HTTP 500, UNKNOWN. Tidak ada notifikasi normal pertama; daily summary grup jika sudah melewati jam konfigurasi. Manual monitor mengabaikan interval.
3. Ulangi URL error untuk tes dedup; pulihkan URL untuk tes recovery. UNKNOWN adalah kegagalan pengujian, bukan bukti website error. PASS setelah UNKNOWN adalah pemulihan monitoring, bukan bukti website sebelumnya down.
4. Untuk uji lokal tanpa API: pip install -r requirements.txt lalu python -m unittest -v.

## State dan scheduler
Workflow dipicu setiap 15 menit (cron GitHub statis); secret MONITOR_INTERVAL_HOURS menentukan kapan API dipanggil. Daily summary dikirim pada pengecekan pertama setelah jam yang ditentukan, bukan tepat pada jam tersebut. GitHub dapat menunda jadwal. State disimpan sebagai commit state.json pada default branch; berisi hash identitas target/URL, status dan timestamp, bukan token atau URL mentah. Repository harus mengizinkan GITHUB_TOKEN menulis dan push ke default branch. Jalankan manual dari default branch. Jika push gagal, perbaiki izin sebelum mengulang; duplicate alert mungkin terjadi. Jangan gunakan repository publik. Gunakan interval dan jumlah URL yang sesuai dengan kuota API serta batas waktu workflow 120 menit. Perubahan state tidak dapat dijamin jika runner dihentikan paksa. Notifikasi yang sudah diterima sebelum runner gagal dapat terkirim ulang.

## Batasan
PageSpeed Insights adalah live Lighthouse fetch, bukan Googlebot atau Google Inspection Tool. Score 1 bukan bukti HTTP tepat 200. API HTTP error berbeda dari HTTP website. Tidak ada browser lokal. Endpoint API, penerima, URL dan preferensi semua berasal dari Secrets; cron pemicu, nama field protokol, dan batas runtime workflow adalah logika infrastruktur tetap. Tidak ada live test API atau Fonnte dalam paket ini.

Referensi: https://developers.google.com/speed/docs/insights/v5/reference/pagespeedapi/runpagespeed ; https://docs.fonnte.com/api-send-message/ ; https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

## Upgrade v1.1
Replace monitor.py, test_monitor.py, .github/workflows/monitor.yml and README.md. Keep state.json and existing Secrets. Add required FONNTE_LINK_PREVIEW=false; set NOTIFICATION_TITLE to MEDIAN | WEBSITE MONITORING if desired. Message templates are English, use configured timezone, and distinguish monitoring recovery from HTTP recovery. Daily summary reflects latest run, not aggregated daily history. Link previews controlled by Fonnte API; verify actual WhatsApp delivery.

## v1.2
Manual `monitor` runs always send a monitoring summary to all enabled recipients, even when statuses have not changed. Scheduled runs retain duplicate alert suppression and group-only daily summaries. No additional secrets are required. A manual report sent after the daily summary time also satisfies a pending daily group report.
