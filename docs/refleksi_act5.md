# Refleksi Tim NetDevOps JK4 - Project Activity 5

Dokumen ini memuat tujuh poin refleksi sesuai rubrik `Project_Activity_5_Rubric.pdf` untuk proyek otomasi jaringan `devasc-jk4-netconf-bot` pada perangkat Cisco Catalyst 9000v Always On (`IOS XE 17.15.01`).

## Refleksi Umum

**Pertanyaan:** Jenis kendala apa saja yang dihadapi selama pengerjaan proyek, bagaimana cara menemukan solusinya, dan pelajaran apa yang diperoleh?

Kendala yang muncul terbagi menjadi dua kelompok: teknis dan koordinasi waktu. Dari sisi teknis, perangkat lab `devnetsandboxiosxec9k.cisco.com:830` mendukung datastore `:candidate` untuk perubahan bertahap sebelum diterapkan ke `running-config`. Selain itu, pengujian kode tidak boleh selalu bergantung pada koneksi lab aktif atau token Webex asli. Solusi yang dipakai adalah menyusun modul `src/yang_payloads.py` dengan mode `--mock` offline, membangun payload XML atomik berdasarkan model YANG `ietf-interfaces`, `iana-if-type`, dan `ietf-ip`, serta mengunci seluruh token agar disamarkan lewat fungsi `redact_secrets`. Dari sisi waktu, salah satu anggota tim harus pulang kampung menjelang batas pengumpulan. Tim mengatasi situasi ini dengan menjaga kontrak fungsi tetap jelas sejak awal sehingga penyelesaian modul notifikasi Webex, unit test, dan dokumen refleksi dapat dituntaskan bersama tepat waktu. Pelajaran utama dari proyek ini adalah pemisahan tugas yang rapi dan pengujian offline membuat pengerjaan jauh lebih aman saat kondisi jaringan atau jadwal tim berubah.

## Jawaban Pertanyaan Manager

### a. Hal yang disukai dari kerja tim dan hal yang berjalan baik

Pembagian peran berdasarkan modul berjalan sangat rapi. Fahmi Harun (`2456301017`) menangani kontrak payload YANG, koneksi NETCONF ke Catalyst 9000v, dan integrasi utama di `main.py`. Muhammad Rhafa Juliandra (`2456301039`, GitHub `rhafa24trk-droid`) menyelesaikan alur chatbot L1 beserta konfirmasi target dan pengujian di branch `feat/rhafa-l1-chatbot` melalui PR #1. Rizki Azura (`2456301053`, GitHub `rizkiazzr`) memegang fokus notifikasi Webex serta pencatatan dokumentasi. Karena setiap modul punya kontrak input dan output yang sama, hasil kerja tiap anggota bisa langsung digabung dan diuji bersama lewat `pytest` tanpa saling merusak kode lain.

### b. Masalah tim yang dihadapi dan cara menyelesaikannya

Masalah tim utama adalah jadwal pengerjaan asinkron dan keterbatasan waktu ketika Rizki Azura sedang pulang kampung sekitar 25 menit sebelum tenggat pengumpulan. Komunikasi tidak bisa dilakukan secara langsung di satu ruangan pada saat yang sama. Untuk menyelesaikan kendala tersebut, tim tetap berpegang pada daftar tugas tertulis dan struktur repository yang sudah disepakati. Penyelesaian akhir `src/webex_notifier.py`, penambahan `tests/test_webex_notifier.py`, dan penyusunan `docs/refleksi_act5.md` dikerjakan bersama oleh tim pada branch baru `feat/webex-notifier-and-reflection`, lalu diuji menyeluruh sebelum digabung ke branch `main`.

### c. Masalah teknis yang dihadapi dan cara menyelesaikannya

Ada tiga masalah teknis utama yang ditemukan dan diselesaikan:

1. **Perubahan konfigurasi harus aman terhadap interface manajemen.** Pengeditan langsung pada `GigabitEthernet1` berisiko memutus akses ke sandbox. Solusinya adalah mengisolasi perubahan hanya pada dua interface baru, yaitu `Loopback245` (`10.245.5.1/32`) dengan deskripsi audit `NetDevOps-JK4-Act5-L1-Monitor` dan `Loopback246` (`10.245.6.1/32`) dengan deskripsi audit `NetDevOps-JK4-Act5-L2-Backup`, serta memanfaatkan datastore `:candidate` sebelum commit ke `running-config`.
2. **Ketergantungan pada perangkat live dan risiko gagal tengah jalan.** Saat koneksi sandbox lambat atau perintah dibatalkan, router tidak boleh tertinggal dalam kondisi setengah berubah. Solusinya adalah membuat mekanisme konfirmasi sebelum perubahan maupun rollback, menyediakan fitur rollback untuk menghapus kedua interface loopback, dan menyiapkan mode `--mock` agar seluruh alur dapat diverifikasi secara offline.
3. **Risiko kebocoran token Webex pada log atau pesan error.** Respons HTTP 401 atau error jaringan terkadang memuat kembali isi header otorisasi. Solusinya adalah memvalidasi nilai `WEBEX_TOKEN` dan `WEBEX_ROOM_ID` agar bukan nilai kosong maupun placeholder berawalan `isi_`, lalu selalu menyamarkan token dan pola `Bearer` menggunakan fungsi `redact_secrets`.

### d. Cara menjaga tanggung jawab individu dan tim

Tanggung jawab individu dijaga lewat pemisahan branch Git, cakupan file yang jelas per anggota, dan kewajiban menyertakan unit test pada setiap fitur yang masuk. Sebagai contoh, perubahan chatbot dari `rhafa24trk-droid` masuk melalui Pull Request #1 di GitHub sebelum digabung ke `main`. Tanggung jawab tim dijaga lewat pengecekan bersama terhadap file `.gitignore` agar `.env` dan folder `evidence/` tidak ikut terkirim ke repository publik, serta kewajiban menjalankan `pytest` dan simulasi `main.py --mock --non-interactive` sebelum setiap penggabungan akhir.

### e. Proses pengambilan keputusan tim

Keputusan teknis diambil secara praktis berdasarkan kebutuhan rubrik dan keamanan perangkat lab. Pilihan fitur ditentukan agar mudah diverifikasi ulang oleh dosen: membuat `Loopback245`, membuat `Loopback246`, serta memasang deskripsi audit standar memakai tiga model YANG IETF yang tersedia di Cisco IOS XE 17.15.01 (`ietf-interfaces`, `iana-if-type`, dan `ietf-ip`). Saat menghadapi keterbatasan waktu di akhir pengerjaan, tim memilih tetap mengutamakan alur Git yang bersih dengan branch terpisah, unit test offline yang lengkap, dan redaksi rahasia yang konsisten dibanding mengambil jalan pintas yang berisiko merusak branch `main`.

### f. Dinamika tim secara keseluruhan dan pelajaran yang dipetik

Dinamika tim tetap tenang dan saling mendukung walaupun ada kendala jarak dan waktu di jam terakhir. Setiap anggota fokus pada tujuan bersama untuk menghasilkan kode yang jalan, teruji, dan aman. Pelajaran terpenting yang didapat adalah kontrak modul yang ditetapkan sejak hari pertama sangat menghemat waktu integrasi. Selain itu, membiasakan pengujian otomatis tanpa internet dan selalu menjaga file rahasia di luar Git membantu tim bekerja lebih percaya diri saat tenggat waktu semakin dekat.
