/** @odoo-module **/

/**
 * Konstanta domain bersama antara POS Tablet dan Dashboard Manajemen.
 */

export const DEFAULT_PETTY_CASH_CATEGORIES = [
    { key: "kitchen", label: "Bahan Baku & Dapur Darurat (Bumbu, Es Batu, Sayur)" },
    { key: "gas_lpg", label: "Gas LPG & Listrik Operasional" },
    { key: "hygiene", label: "Kebersihan & Sanitasi Toko (Sabun, Plastik Sampah)" },
    { key: "galon_konsumsi", label: "Konsumsi Karyawan & Air Galon" },
    { key: "store", label: "Perlengkapan Toko / Kasir (Kertas Struk, ATK, Baterai)" },
    { key: "maintenance", label: "Perbaikan & Servis Alat Restoran" },
    { key: "transport", label: "Transportasi & Kurir Pengambilan Bahan" },
    { key: "other", label: "Keperluan Mendesak Lain-lain" },
];

export const BRANCH_OPTIONS = [
    "Semua Cabang",
    "Cabang Dago (Utama)",
    "Cabang Dipatiukur",
    "Cabang Riau",
    "Cabang Buah Batu",
];

export const USER_BRANCH_OPTIONS = [
    "Cabang Dago",
    "Cabang Dipatiukur",
    "Cabang Riau",
    "Cabang Buah Batu",
    "Kantor Pusat",
    "Semua Cabang",
];

export const MENU_CATEGORY_OPTIONS = ["Makanan", "Minuman", "Paket Hemat"];

export const USER_ROLE_OPTIONS = [
    { value: "Kasir Cabang", label: "Kasir Cabang" },
    { value: "Kepala Toko", label: "Kepala Toko" },
    { value: "Finance & Rekonsiliasi", label: "Finance & Rekonsiliasi" },
    { value: "Purchasing & Logistik", label: "Purchasing & Logistik" },
    { value: "Marketing Manager", label: "Marketing Manager" },
    { value: "General Manager", label: "General Manager" },
    { value: "Admin Sistem & Kepala Toko", label: "Admin Sistem" },
];

/**
 * Matriks wewenang peran terhadap sub-bagian Konfigurasi & Hak Akses.
 */
export const CONFIG_ROLE_PERMISSIONS = {
    admin: ["menu_prices", "users", "audit_log"],
    finance: ["petty_categories", "tolerance_limit", "audit_log"],
    gm: ["petty_categories", "tolerance_limit", "audit_log"],
};

export const CONFIG_SECTION_REQUIRED_ROLE = {
    menu_prices: "Administrator",
    users: "Administrator",
    petty_categories: "Finance / General Manager",
    tolerance_limit: "Finance / General Manager",
    audit_log: "Semua Peran",
};
