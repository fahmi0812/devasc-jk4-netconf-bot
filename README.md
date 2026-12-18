# devasc-jk4-netconf-bot

Aplikasi otomasi jaringan berbasis **NETCONF + YANG** dan **Cisco Webex Teams** untuk Project Activity 5 (Network Programmability and Automation) Tim NetDevOps JK4.

## Ringkasan Fitur dan 3 Perubahan Aman

Aplikasi ini menerapkan 3 perubahan terisolasi pada `running-config` router Cisco IOS XE dalam satu operasi `<edit-config>` atomik tanpa mengganggu interface manajemen `GigabitEthernet1`:

1. **Membuat dan mengaktifkan `Loopback245`** dengan IPv4 `/32` (`10.245.5.1 / 255.255.255.255`) untuk endpoint monitoring L1.
2. **Membuat dan mengaktifkan `Loopback246`** dengan IPv4 `/32` (`10.245.6.1 / 255.255.255.255`) untuk endpoint cadangan/telemetry L2.
3. **Menetapkan deskripsi audit standar** pada kedua interface (`NetDevOps-JK4-Act5-L1-Monitor` dan `NetDevOps-JK4-Act5-L2-Backup`).

## YANG Model yang Digunakan

- `ietf-interfaces` (`urn:ietf:params:xml:ns:yang:ietf-interfaces`)
- `iana-if-type` (`urn:ietf:params:xml:ns:yang:iana-if-type`)
- `ietf-ip` (`urn:ietf:params:xml:ns:yang:ietf-ip`)

## Cara Menjalankan Mode `--mock` (Offline, Tanpa Router & Tanpa `.env`)

Mode `--mock` dapat langsung dijalankan di Windows maupun Linux tanpa `ncclient` dan tanpa file `.env`.

### Windows (PowerShell)

```powershell
python -m venv venv
.\venv\Scripts\pip.exe install -r requirements.txt
.\venv\Scripts\python.exe -m pytest -v
.\venv\Scripts\python.exe main.py --mock
```

Untuk simulasi otomatis tanpa ketik manual:

```powershell
.\venv\Scripts\python.exe main.py --mock --non-interactive
```

### Linux

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/python -m pytest -v
./venv/bin/python main.py --mock
```

Untuk simulasi otomatis tanpa ketik manual:

```bash
./venv/bin/python main.py --mock --non-interactive
```

## Cara Menjalankan Mode `--probe` dan `--live`

Mode `--probe` dan `--live` memakai `ncclient` untuk terhubung ke Cisco DevNet Always-On Catalyst 9000v Sandbox (`devnetsandboxiosxec9k.cisco.com:830`) serta Webex REST API.

1. Pasang `ncclient` di environment:
   ```bash
   ./venv/bin/pip install ncclient
   ```
2. Salin `.env.example` menjadi `.env` lalu isi kredensial sesi DevNet Sandbox (`NETCONF_USER`, `NETCONF_PASS`) dan token Webex (`WEBEX_TOKEN`).
3. Buat room Webex dan dapatkan `WEBEX_ROOM_ID` dengan helper:
   ```bash
   ./venv/bin/python scripts/setup_webex_room.py
   ```
4. Uji capability NETCONF router:
   ```bash
   ./venv/bin/python main.py --probe
   ```
5. Jalankan alur end-to-end live:
   ```bash
   ./venv/bin/python main.py --live
   ```

Hasil bukti non-rahasia akan tersimpan otomatis ke folder `evidence/`.

## Pembagian Tim NetDevOps JK4

| Anggota | NIM | Peran | Fokus Modul |
|---|---|---|---|
| **Fahmi Harun** | `2456301017` | Scrum Leader / NETCONF & Integrasi | `src/yang_payloads.py`, `src/netconf_client.py`, `main.py`, `scripts/setup_webex_room.py`, `tests/test_netconf_client.py` |
| **Muhammad Rhafa Juliandra** | `2456301039` | DevOps / Chatbot L1 Support & QA | `src/chatbot.py`, `tests/test_chatbot.py` (branch `feat/rhafa-l1-chatbot`) |
| **Rizki Azura** | `2456301053` | Recorder / Webex Notifier & Dokumentasi | `src/webex_notifier.py`, `tests/test_webex_notifier.py`, `docs/refleksi_act5.md` (branch `feat/zura-webex-notifier`) |
