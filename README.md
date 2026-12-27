# HİDO AI Media Factory — VPS’siz & Kredi Kartsız FFmpeg Render Worker (0 TL)

Paylaşımlı hosting (`hido.com.tr`) üzerinde ağır FFmpeg işlemi çalıştırmadan **0 TL maliyetle** video birleştirme, H.264/AAC kodlama, A/V senkronizasyon ve SRT/VTT altyazı üretimi yapan çift modlu worker:

## 1. Yerel PC Pull Worker (Hemen Hazır — Port / Tünel / VPS Gerekmez)
Bilgisayarınızdaki hazır **Python + FFmpeg 8.1** ile çalışır. `worker/hido_media_worker/.env` otomatik yapılandırılmıştır.

- **Tek seferlik kuyruk işleme:**
  ```powershell
  python worker\hido_media_worker\pull_worker.py --once
  ```
- **Sürekli çalışan mod (çift tıklayın):**
  `worker\hido_media_worker\start_hido_worker.bat`

## 2. GitHub Actions 7/24 Ücretsiz Bulut Render (Bilgisayar Kapalıyken de Çalışır)
`.github/workflows/hido-ffmpeg-worker.yml` hazırdır (GitHub Free: **ayda 2.000 dakika ücretsiz Ubuntu runner, kredi kartı gerektirmez**).

Etkinleştirmek için:
1. Projeyi özel (private) bir GitHub reposuna gönderin (`.env` dosyası `.gitignore` ile korunur, repoya gitmez).
2. GitHub Repo → **Settings → Secrets and variables → Actions → New repository secret**:
   - Name: `HIDO_WORKER_HMAC_SECRET`
   - Value: `https://hido.com.tr/admin/ai-media-factory/settings` ekranındaki HMAC gizli anahtarı.
3. Artık GitHub Actions her **10 dakikada bir** (veya Actions sekmesinden **Run workflow** ile anında) bekleyen render işlerini çekip FFmpeg ile MP4 üreterek `hido.com.tr`’ye geri yükler!
