# POS Restaurant Custom Addons

Modul kustom Odoo 17 untuk manajemen operasional restoran multi-cabang (Roasted Bar Group), mengintegrasikan alur kasir POS (*front-office*) dan dashboard manajemen terpusat (*back-office*) secara persisten pada PostgreSQL dengan penegakan RBAC 7 peran internal.

---

## Daftar Akun Pengguna & Password (Seed Data)

Seluruh akun operasional berikut otomatis dibuat melalui `data/seed_users.xml` saat modul diinstal (tidak ada peran `guest`; akun tanpa salah satu dari 7 peran restoran akan ditolak oleh sistem):

| No | Peran Operasional | Username (`login`) | Password | Grup Odoo (`security.xml`) | Ringkasan Hak Akses |
|---|---|---|---|---|---|
| 1 | **Kru Dapur (Kasir)** | `kasir` | `kasir789` | `group_online_order_user` | POS Gerai, Pembayaran Non-Tunai (QRIS/Debit), Pesanan Online, Kitchen Ticket, Penutupan Kasir |
| 2 | **Kepala Toko** | `kepala_toko` | `kepala_toko789` | `group_restaurant_kepala_toko` | Seluruh akses Kasir + Pencatatan Kas Kecil (Petty Cash), Penutupan Kasir, Laporan Harian Cabang |
| 3 | **Finance** | `finance` | `finance789` | `group_restaurant_finance` | Rekonsiliasi Harian, Baca Pesanan Online & Petty Cash, Konfigurasi Kategori Kas Kecil & Batas Toleransi, Log Audit |
| 4 | **General Manager** | `gm` | `gm789` | `group_restaurant_gm` | Laporan Penjualan (Konsolidasi GM), Konfigurasi Kategori Kas Kecil & Batas Toleransi, Log Audit |
| 5 | **Purchasing** | `purchasing` | `purchasing789` | `group_restaurant_purchasing` | Laporan Penjualan (Konsumsi Bahan Baku & Stok / Purchasing) |
| 6 | **Marketing Manager** | `marketing` | `marketing789` | `group_restaurant_marketing` | Laporan Penjualan (Pangsa Pasar Kanal & Top Menu / Marketing) |
| 7 | **Admin Sistem Restoran** | `admin_pos` | `admin_pos789` | `group_online_order_manager` | Pengelolaan Menu & Harga, Pengelolaan Akun Pengguna & Hak Akses, Log Audit, serta akses operasional POS/Backend |
| 8 | **Administrator Default Odoo** | `admin` | `admin` | `base.group_system` + `group_online_order_manager` | Superuser Odoo (pengembangan lokal; wajib ganti password pada deployment) |

> **Catatan Multi-Peran & Multi-Cabang**:
> - Resolusi hak akses pada `res.users.get_restaurant_access_profile()` menggabungkan (*union*) seluruh peran yang dimiliki pengguna agar tidak terjadi *role shadowing*.
> - Isolasi multi-cabang ditegakkan melalui `ir.rule` berdasarkan field `restaurant_branch_id` pada `res.users` (kosongkan untuk akses seluruh cabang / Kantor Pusat).

---

## Fitur Sistem Saat Ini

### 1. Front-Office — Layar Kasir POS (Point of Sale)
- **F-02 & F-03 — Menu Restoran & Pembayaran Non-Tunai**: Daftar menu Roasted Bar Group (`data/pos_data.xml`), mata uang Rupiah (IDR tanpa desimal), serta metode pembayaran non-tunai **QRIS** dan **Kartu Debit** (`models/pos_payment_method.py` & `static/src/app/edc_popup/`).
- **F-04 — Integrasi Pesanan Online Delivery**: Webhook `POST /api/pos/online-order/webhook` (mendukung verifikasi opsional header `X-Webhook-Secret` via `ir.config_parameter` key `pos_restaurant_custom_addons.webhook_secret`) serta simulator dummy `POST /api/pos/online-order/simulate-dummy`. Dilengkapi tombol notifikasi di Navbar POS, popup ACC/Tolak pesanan (Sheepo/Grob/Gejok), state machine (`pending → accepted → cooking → ready → done`), serta mekanisme retry sinkronisasi (`models/online_order.py`).
- **F-05 — Kitchen Order Ticket (KOT) & Struk Thermal**: Modal cetak tiket dapur & struk pembayaran dengan pencatatan log cetak ulang pada model `pos.print.job`.
- **F-06 — Kas Kecil (Petty Cash)**: Tombol akses di Navbar dan Floor Screen (khusus Kepala Toko/Finance/Admin). Daftar kategori pengeluaran dimuat secara dinamis dari model persisten `restaurant.petty.cash.category`, wajib unggah bukti struk, validasi nominal & catatan di server, serta auto-numbering `PC/YYYYMMDD/XXX` (`models/petty_cash.py`).
- **F-07 & F-08 — Penutupan Kasir & Laporan Harian Cabang**: Validasi prasyarat tidak ada pesanan POS draft maupun pesanan online pending, wajib unggah bukti setoran/transfer bank (`models/cash_closing.py`), serta popup Laporan Harian Sesi POS siap cetak PDF/A4 (`branch_daily_report_popup`).

### 2. Back-Office — Dashboard Manajemen (`Restoran & Online`)
- **F-09 — Rekonsiliasi Harian** (`models/reconciliation.py`): Khusus peran **Finance**. Filter cabang, tanggal, dan batas toleransi selisih (otomatis membaca nilai persisten dari Fitur 11). Menampilkan status penutupan shift, perhitungan selisih tunai & non-tunai (EDC/QRIS), deteksi batas toleransi, lampiran bukti transfer, dan konfirmasi verifikasi.
- **F-10 — Laporan Penjualan Lintas Divisi** (`models/sales_report.py` & `controllers/sales_report_controller.py`):
  - *Purchasing*: Konsumsi porsi bahan baku ayam, saus, & status stok tersisa.
  - *Marketing Manager*: Pangsa pasar saluran penjualan (Dine-in vs Ojol) dan Top Menu.
  - *General Manager*: Konsolidasi omzet, kas kecil, dan laba bersih seluruh cabang.
  - Mendukung ekspor **CSV** dan **XLSX** (`/pos_restaurant/sales_report/export`) serta cetak PDF.
- **F-11 — Pengelolaan Konfigurasi, Hak Akses, & Audit Log** (`models/restaurant_configuration.py` & `static/src/dashboard/configuration/`):
  - **Menu & Harga** *(Admin)*: Menambah atau memperbarui produk `product.template` (`available_in_pos=True`) langsung ke PostgreSQL.
  - **Akun & Hak Akses** *(Admin)*: Membuat akun `res.users` nyata (lengkap dengan validasi format login, unik, password minimal 6 karakter, peran, dan cabang penempatan) yang langsung dapat digunakan untuk login.
  - **Kategori Kas Kecil** *(Finance & GM)*: Menambah kategori sah pada `restaurant.petty.cash.category` (anti-duplikat) yang langsung muncul di formulir Petty Cash POS Kepala Toko.
  - **Batas Toleransi Selisih** *(Finance & GM)*: Menyimpan nominal batas toleransi pada `ir.config_parameter` (`pos_restaurant_custom_addons.tolerance_limit`) dan langsung diterapkan pada Rekonsiliasi Harian.
  - **Log Audit Perubahan** *(Admin, Finance, GM)*: Tersimpan permanen pada `restaurant.config.audit.log` dan bersifat **immutable** (operasi `write` dan `unlink` ditolak di level ORM & ACL).

---

## Struktur Direktori Modul

| Path | Keterangan |
|---|---|
| `models/` | Model ORM (`online_order`, `print_job`, `petty_cash`, `cash_closing`, `reconciliation`, `sales_report`, `res_users`, `restaurant_configuration`, `pos_payment_method`, `chart_template`) |
| `controllers/` | Endpoint webhook pesanan online & ekspor laporan CSV/XLSX |
| `security/` | 7 grup RBAC, 3 record rule isolasi multi-cabang (`security.xml`), dan ACL (`ir.model.access.csv`) |
| `views/` | Tree/Form/Action view backend & struktur menu berbasis grup (`menus.xml`) |
| `data/` | Data produk & meja POS (`pos_data.xml`), data contoh (`seed_data.xml`), dan 7 akun seed (`seed_users.xml`) |
| `static/src/app/` | Komponen & patch OWL untuk POS Tablet |
| `static/src/dashboard/` | Komponen OWL Dashboard Rekonsiliasi, Laporan Penjualan, dan Konfigurasi F-11 |
| `static/src/shared/` | `access_store.js`, `constants.js`, dan `format.js` bersama |
| `tests/` | Unit test Odoo (`test_f04_f05.py`, `test_f09_f10.py`, `test_f11_rbac.py`) |

---

## Pengujian Modul

Jalankan seluruh test suite modul (F-04, F-05, F-09, F-10, F-11, dan RBAC):

```bash
docker compose run --rm web odoo -d odoo_test -i pos_restaurant_custom_addons --test-enable --test-tags /pos_restaurant_custom_addons --stop-after-init --without-demo=all
```

Jika database `odoo_test` sudah pernah dibuat sebelumnya, ganti `-i` dengan `-u`.
