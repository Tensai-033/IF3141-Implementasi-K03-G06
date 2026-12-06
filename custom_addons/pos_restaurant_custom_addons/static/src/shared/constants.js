/** @odoo-module **/

/**
 * Konstanta UI bersama antara POS Tablet dan Dashboard Manajemen.
 * Sumber kebenaran kategori kas kecil, hak akses, dan daftar cabang
 * dikelola langsung oleh backend Odoo (Single Source of Truth).
 */

export const USER_ROLE_OPTIONS = [
    { value: "kasir", label: "Kru Dapur (Kasir)" },
    { value: "kepala_toko", label: "Kepala Toko" },
    { value: "finance", label: "Finance" },
    { value: "purchasing", label: "Purchasing" },
    { value: "marketing", label: "Marketing Manager" },
    { value: "gm", label: "General Manager" },
    { value: "admin", label: "Admin Sistem Restoran" },
];

export const CONFIG_SECTION_REQUIRED_ROLE = {
    menu_prices: "Administrator",
    users: "Administrator",
    petty_categories: "Finance / General Manager",
    tolerance_limit: "Finance / General Manager",
    audit_log: "Administrator / Finance / General Manager",
};
