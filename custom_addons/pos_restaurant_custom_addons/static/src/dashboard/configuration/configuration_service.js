/** @odoo-module **/

import { reactive } from "@odoo/owl";
import {
    CONFIG_ROLE_PERMISSIONS,
    CONFIG_SECTION_REQUIRED_ROLE,
    DEFAULT_PETTY_CASH_CATEGORIES,
} from "@pos_restaurant_custom_addons/shared/constants";
import { getCurrentTimestampWib } from "@pos_restaurant_custom_addons/shared/format";

/**
 * Store & Service Data untuk modul Konfigurasi & Hak Akses.
 *
 * Saat ini menggunakan data mock di memori agar UI dapat diuji langsung.
 * Saat integrasi backend siap, method pada store ini cukup diarahkan ke
 * `orm.call(...)` tanpa mengubah komponen tampilan OWL.
 */

const initialTime = getCurrentTimestampWib();

export const configurationStore = reactive({
    toleranceLimit: 50000,

    menuItems: [
        { id: 1, name: "Ayam Bakar Madu Spesial", category: "Makanan", price: 42000, branches: "Semua Cabang", status: "Aktif" },
        { id: 2, name: "Ayam Goreng Kremes", category: "Makanan", price: 35000, branches: "Semua Cabang", status: "Aktif" },
        { id: 3, name: "Ayam Geprek Sambal Korek", category: "Makanan", price: 32000, branches: "Semua Cabang", status: "Aktif" },
        { id: 4, name: "Nasi Goreng Seafood", category: "Makanan", price: 38000, branches: "Cabang Dago & Riau", status: "Aktif" },
        { id: 5, name: "Ice Tea Resto", category: "Minuman", price: 10000, branches: "Semua Cabang", status: "Aktif" },
        { id: 6, name: "Kopi Susu Gula Aren", category: "Minuman", price: 18000, branches: "Semua Cabang", status: "Aktif" },
    ],

    usersList: [
        { id: 1, name: "Kru Dapur (Kasir)", login: "kasir", role: "Kru Dapur (Kasir)", branch: "Cabang Dago", status: "Aktif" },
        { id: 2, name: "Kepala Toko", login: "kepala_toko", role: "Kepala Toko", branch: "Cabang Dago", status: "Aktif" },
        { id: 3, name: "Finance", login: "finance", role: "Finance & Rekonsiliasi", branch: "Kantor Pusat", status: "Aktif" },
        { id: 4, name: "General Manager", login: "gm", role: "General Manager", branch: "Semua Cabang", status: "Aktif" },
        { id: 5, name: "Purchasing", login: "purchasing", role: "Purchasing & Logistik", branch: "Gudang Pusat", status: "Aktif" },
        { id: 6, name: "Marketing Manager", login: "marketing", role: "Marketing Manager", branch: "Kantor Pusat", status: "Aktif" },
        { id: 7, name: "Admin Sistem Restoran", login: "admin_pos", role: "Admin Sistem", branch: "Semua Cabang", status: "Aktif" },
    ],

    pettyCategories: DEFAULT_PETTY_CASH_CATEGORIES.map((c) => c.label),

    auditLogs: [
        {
            timestamp: initialTime.full,
            user: "admin",
            section: "Menu & Harga",
            branch: "Semua Cabang",
            description: "Penyesuaian harga Ayam Bakar Madu Spesial menjadi Rp 42.000",
            status: "Diterapkan Aktif",
        },
        {
            timestamp: "08 Nov 2026, 13:15 WIB",
            user: "siti_finance",
            section: "Batas Toleransi Selisih",
            branch: "Semua Cabang",
            description: "Konfigurasi batas toleransi selisih rekonsiliasi diset ke Rp 50.000",
            status: "Aktif",
        },
        {
            timestamp: "07 Nov 2026, 17:30 WIB",
            user: "admin",
            section: "Akun & Hak Akses",
            branch: "Cabang Dago",
            description: "Pemberian hak akses Kasir Cabang untuk Budi Santoso",
            status: "Aktif",
        },
        {
            timestamp: "07 Nov 2026, 11:20 WIB",
            user: "irwan_gm",
            section: "Kategori Kas Kecil",
            branch: "Semua Cabang",
            description: "Penambahan kategori operasional Gas LPG & Listrik",
            status: "Aktif",
        },
    ],

    isRoleAuthorized(role, section) {
        const allowedSections = CONFIG_ROLE_PERMISSIONS[role] || [];
        return allowedSections.includes(section);
    },

    getRequiredRoleLabel(section) {
        return CONFIG_SECTION_REQUIRED_ROLE[section] || "Administrator";
    },

    resolveAuditActor(role, actorLogin = "") {
        if (actorLogin) return actorLogin;
        if (role === "admin") return "admin_pos";
        if (role === "finance") return "finance";
        return "gm";
    },

    addAuditLog({ role, actorLogin = "", section, description, branch = "Semua Cabang" }) {
        const now = getCurrentTimestampWib();
        this.auditLogs.unshift({
            timestamp: now.full,
            user: this.resolveAuditActor(role, actorLogin),
            section,
            branch,
            description,
            status: "Diterapkan Aktif",
        });
    },

    addMenuItem({ name, category, price, branches }) {
        const newItem = {
            id: this.menuItems.length + 1,
            name,
            category,
            price,
            branches,
            status: "Aktif",
        };
        this.menuItems.push(newItem);
        return newItem;
    },

    addUser({ name, login, role, branch }) {
        const newUser = {
            id: this.usersList.length + 1,
            name,
            login,
            role,
            branch,
            status: "Aktif",
        };
        this.usersList.push(newUser);
        return newUser;
    },

    addPettyCategory(categoryName) {
        this.pettyCategories.push(categoryName);
        return categoryName;
    },

    updateToleranceLimit(limit) {
        this.toleranceLimit = limit;
        return limit;
    },
});
