BubuBook: catatan keuangan pribadi di komputermu sendiri
=========================================================

YANG DIPERLUKAN

  Windows 10 atau 11 (64-bit), sambungan internet saat memasang, dan ruang
  kosong sekitar 500 MB. Sesudah terpasang, BubuBook berjalan tanpa internet.


MEMASANG (sekali saja, butuh internet)

  Windows
    1. Pastikan berkas zip sudah diekstrak (klik kanan berkas zip, "Extract All"),
       dan folder BubuBook ini sudah ditaruh di tempat yang tetap, misalnya Documents.
    2. Klik dua kali "Pasang BubuBook.bat" dan tunggu sampai muncul tulisan "Selesai".
       Tidak ada yang perlu dipasang lebih dulu: kalau Python (program yang dipakai
       BubuBook) belum ada di komputermu, pemasang mengunduhnya sendiri ke dalam
       folder ini. Node.js dan Git tidak diperlukan.
    3. Klik dua kali ikon "BubuBook" di Desktop.

  macOS dan Linux
    Buka Terminal di folder ini, lalu:
       bash pasang.sh
       bash jalankan.sh


MEMAKAI SEHARI-HARI

  Membuka      : ikon "BubuBook" di Desktop, atau "Jalankan BubuBook.bat".
                 BubuBook terbuka di peramban (browser) di alamat http://127.0.0.1:8787
  Menghentikan : tutup jendela hitam kecil berjudul "BubuBook sedang berjalan",
                 atau klik dua kali "Hentikan BubuBook.bat".
                 (macOS/Linux: tekan Ctrl+C di Terminal.)

  Mengimpor banyak mutasi sekaligus: taruh berkas CSV, XLSX, atau PDF dari bank,
  dompet digital, atau marketplace di folder "rekening" di dalam folder "data". BubuBook membacanya
  otomatis; hasilnya terlihat di menu Impor.

  Semua catatanmu ada di folder "data" di dalam folder ini. Tidak ada yang dikirim
  ke internet. Jangan pindahkan atau ganti nama folder BubuBook; kalau terpaksa,
  jalankan "Pasang BubuBook.bat" sekali lagi sesudahnya.


KALAU ADA MASALAH

  Pemasangan gagal        : periksa internet, lalu jalankan "Pasang BubuBook.bat"
                            sekali lagi. Aman diulang; catatanmu tidak diubah.
  Windows menampilkan     : klik "More info" (Info selengkapnya), lalu "Run anyway"
  "Windows protected        (Tetap jalankan). Peringatan itu muncul untuk berkas
  your PC"                  yang diunduh dari internet.
  BubuBook tidak terbuka  : lihat jendela "BubuBook" yang dikecilkan di taskbar;
                            pesan di sana menjelaskan penyebabnya.


MEMPERBARUI KE VERSI BARU

    1. Hentikan BubuBook.
    2. Ganti nama folder yang lama, misalnya menjadi "BubuBook-lama".
    3. Ekstrak zip versi baru di tempat yang sama, sehingga ada folder "BubuBook" baru.
    4. Pindahkan folder "data" dari "BubuBook-lama" ke dalam folder "BubuBook" baru.
       Kalau kamu pernah membuat berkas ".env", pindahkan juga.
    5. Klik dua kali "Pasang BubuBook.bat" di folder baru, lalu buka BubuBook
       seperti biasa. Catatan lama disesuaikan sendiri saat BubuBook dibuka.
    6. Kalau semuanya sudah beres, folder "BubuBook-lama" boleh dihapus.


MENGHAPUS BUBUBOOK

    1. Hentikan BubuBook.
    2. Kalau catatannya masih penting, salin dulu folder "data" ke tempat lain.
    3. Hapus folder BubuBook ini, lalu hapus ikon "BubuBook" di Desktop dan di menu Start.
    Python yang diunduh pemasang ada di dalam folder ini, jadi ikut terhapus.
    Python yang kamu pasang sendiri tidak ikut terhapus.


Petunjuk lengkap (memasang dan memakai) ada di "Petunjuk-BubuBook.pdf".
Penjelasan teknis ada di README.md.
