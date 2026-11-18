# BubuBook — AI Personal Finance

## Prototipe HTML 32 Halaman (Modern Warm Finance)

BubuBook merupakan konsep aplikasi personal finance self-hosted dari Indonesia. Paket ini adalah **prototipe antarmuka**, bukan aplikasi pengelola keuangan produksi.

### Membuka paket

1. Ekstrak ZIP ke satu folder.
2. Buka `index.html` untuk landing page atau `DAFTAR_HALAMAN.html` untuk daftar lengkap 32 halaman.
3. Buka `pages/06-dashboard.html` untuk langsung masuk dashboard.
4. Navigasi antarhalaman tersedia pada sidebar desktop dan bottom navigation mobile. Ubah ukuran browser atau buka pada perangkat mobile untuk melihat versi responsif.
5. Beberapa browser dapat membatasi `localStorage` pada URL `file://`. Jika itu terjadi, jalankan `python -m http.server 8000` dari folder paket, lalu buka `http://localhost:8000`. Server ini hanya menyajikan berkas statis lokal.

### Design system

- Arah: modern, hangat, profesional, ramah; maskot Bubu realistis dari referensi percakapan.
- Latar `#f6f7f3`, permukaan `#fffefa`, teks `#20372e`, hijau `#2f7455`, kuning `#e7b54e`, coral `#da7b70`.
- Komponen: card 16–23 px, radius 12–20 px, border tipis, shadow lembut.
- Font: Plus Jakarta Sans (Google Fonts jika internet tersedia; fallback sistem jika offline).
- Format rupiah sesuai locale Indonesia: `Rp1.250.000`.
- Tampilan desktop sidebar, mobile bottom bar.
- Nama merek **BubuBook**, tagline resmi **AI Personal Finance**.

### Interaksi demo yang berfungsi

- Menambah transaksi manual, mengubah transaksi contoh, pencarian/filter transaksi, pemisahan dompet.
- Menambah rencana, menambah simulasi setoran rencana utama, kalkulasi target bulanan.
- Status Bubu senang/lapar/marah serta onboarding 3 langkah.
- Chat Bubu dengan jawaban simulasi berbasis kata kunci (bukan model AI).
- Preferensi tema terang/gelap; ekspor/impor JSON transaksi demo.
- Pemilihan dan drag-drop file secara lokal menampilkan nama file, **tanpa parsing sungguhan**.
- Penyimpanan data demo di `localStorage` browser.

### Bukan fungsi yang sudah diimplementasikan

- Login dan registrasi hanya mockup; tidak ada autentikasi nyata.
- Tidak ada koneksi bank, e-wallet, OCR/PDF parser atau mesin kategorisasi otomatis.
- Tidak ada akses folder perangkat atau penyimpanan database nyata.
- Belum ada penyambungan Ollama, Claude, Codex, API key, ataupun backend.
- Backup, audit keamanan, add-on GitHub, insight AI, laporan dan kalender menggunakan data/contoh simulasi.
- Klaim keamanan/privasi dalam marketing adalah **tujuan arsitektur produk**, bukan jaminan keamanan prototipe ini. Mode AI eksternal berpotensi mengirim data ke penyedia layanan sesuai konfigurasi.

### Susunan berkas

```
index.html                 Landing publik
DAFTAR_HALAMAN.html        Daftar semua halaman, tautan langsung
pages/                     32 berkas HTML terpisah
assets/style.css           Design system responsif
assets/app.js              Renderer, navigasi dan interaksi demo
assets/bubu-*.webp         Ilustrasi maskot dari referensi desain
```

### Peta halaman

#### Akses & Onboarding

- `01-landing.html` — Landing Page Publik
- `02-login.html` — Login / Buka Brankas
- `03-register.html` — Registrasi / Profil Lokal
- `04-setup.html` — Setup Folder Data & AI
- `05-welcome.html` — Kenalan dengan Bubu

#### Dashboard & Bubu

- `06-dashboard.html` — Dashboard Keuangan
- `07-moods.html` — Status Bubu
- `08-house.html` — Rumah Bubu
- `09-rewards.html` — Aktivitas & Reward

#### Keuangan

- `10-record.html` — Catat Transaksi
- `11-import.html` — Impor Mutasi
- `12-review.html` — Review Hasil Impor
- `13-transactions.html` — Riwayat Transaksi
- `14-detail-transaction.html` — Detail / Edit Transaksi
- `15-wallets.html` — Dompet Keuangan
- `16-budget.html` — Pos Anggaran

#### Rencana

- `17-plans.html` — Daftar Rencana
- `18-new-plan.html` — Buat / Edit Rencana
- `19-plan-detail.html` — Detail Rencana Menikah
- `20-simulation.html` — Simulasi Target
- `21-emergency.html` — Dana Darurat & Proteksi

#### AI & Laporan

- `22-chat.html` — Ngobrol dengan Bubu
- `23-ai-review.html` — Review Kategori AI
- `24-reports.html` — Laporan Bulanan
- `25-trends.html` — Analisis Pengeluaran
- `26-calendar.html` — Kalender Pendapatan
- `27-insights.html` — Insight AI

#### Pengaturan

- `28-profile.html` — Profil & Preferensi
- `29-ai-settings.html` — Model AI & Integrasi
- `30-storage.html` — Penyimpanan & Backup
- `31-addons.html` — Galeri Add-on
- `32-security.html` — Keamanan & Audit

### Catatan untuk pengembangan lebih lanjut

Direkomendasikan mengubah konten saat ini menjadi komponen frontend (Next.js/React atau stack pilihan), dengan service lokal untuk file ingestion, database terenkripsi, audit, dan adapter model AI. Batasi izin ekstensi, validasi dokumen input, serta pisahkan domain data Pribadi/Keluarga/Bisnis.
