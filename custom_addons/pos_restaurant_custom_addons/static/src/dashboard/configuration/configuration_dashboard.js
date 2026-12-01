/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatRupiah } from "@pos_restaurant_custom_addons/shared/format";
import {
    BRANCH_OPTIONS,
    MENU_CATEGORY_OPTIONS,
    USER_BRANCH_OPTIONS,
    USER_ROLE_OPTIONS,
} from "@pos_restaurant_custom_addons/shared/constants";
import { configurationStore } from "@pos_restaurant_custom_addons/dashboard/configuration/configuration_service";

/**
 * Komponen Dashboard Konfigurasi & Hak Akses (Administrasi POS Cloud).
 *
 * Mengelola:
 * - Simulasi peran & otorisasi akses (Administrator, Finance, General Manager)
 * - Menu & Harga per cabang
 * - Akun Pengguna & Hak Akses
 * - Kategori Kas Kecil (Petty Cash)
 * - Batas Toleransi Selisih Rekonsiliasi
 * - Log Audit Perubahan Konfigurasi
 */
export class RestaurantConfigurationDashboard extends Component {
    static template = "pos_restaurant_custom_addons.ConfigurationDashboard";

    setup() {
        this.notification = useService("notification");
        this.store = configurationStore;

        this.branchOptions = BRANCH_OPTIONS;
        this.userBranchOptions = USER_BRANCH_OPTIONS;
        this.menuCategoryOptions = MENU_CATEGORY_OPTIONS;
        this.userRoleOptions = USER_ROLE_OPTIONS;

        this.state = useState({
            configRole: "admin", // 'admin' | 'finance' | 'gm'
            configSection: "menu_prices", // 'menu_prices' | 'users' | 'petty_categories' | 'tolerance_limit' | 'audit_log'

            // Form Menu & Harga
            newMenuName: "",
            newMenuPrice: "",
            newMenuCategory: "Makanan",
            newMenuBranches: "Semua Cabang",

            // Form Akun Pengguna
            newUserName: "",
            newUserLogin: "",
            newUserRole: "Kasir Cabang",
            newUserBranch: "Cabang Dago",

            // Form Kategori Kas Kecil
            newCategoryName: "",

            // Form Batas Toleransi
            tempToleranceInput: this.store.toleranceLimit,

            // Pesan Feedback Validasi Form
            configErrorMessage: "",
            configSuccessMessage: "",
        });
    }

    formatRupiah(amount) {
        return formatRupiah(amount);
    }

    isRoleAuthorized(section) {
        return this.store.isRoleAuthorized(this.state.configRole, section);
    }

    get requiredRoleForCurrentSection() {
        return this.store.getRequiredRoleLabel(this.state.configSection);
    }

    selectRole(role) {
        this.state.configRole = role;
        this.state.configErrorMessage = "";
        this.state.configSuccessMessage = "";
    }

    selectConfigSection(section) {
        this.state.configSection = section;
        this.state.configErrorMessage = "";
        this.state.configSuccessMessage = "";
    }

    saveNewMenuItem() {
        this.state.configErrorMessage = "";
        this.state.configSuccessMessage = "";

        const name = this.state.newMenuName.trim();
        if (!name) {
            this.state.configErrorMessage = "Nama menu tidak boleh kosong!";
            return;
        }

        const priceNum = parseFloat(this.state.newMenuPrice);
        if (!priceNum || priceNum <= 0) {
            this.state.configErrorMessage = "Harga menu harus lebih besar dari Rp 0!";
            return;
        }

        const newItem = this.store.addMenuItem({
            name,
            category: this.state.newMenuCategory,
            price: priceNum,
            branches: this.state.newMenuBranches,
        });

        this.store.addAuditLog({
            role: this.state.configRole,
            section: "Menu & Harga",
            description: `Penambahan menu baru "${newItem.name}" seharga ${this.formatRupiah(priceNum)}`,
            branch: newItem.branches,
        });

        this.state.newMenuName = "";
        this.state.newMenuPrice = "";
        this.state.configSuccessMessage = `Menu "${newItem.name}" berhasil disimpan dan langsung aktif di ${newItem.branches}.`;
        this.notification.add(this.state.configSuccessMessage, { type: "success" });
    }

    saveNewUser() {
        this.state.configErrorMessage = "";
        this.state.configSuccessMessage = "";

        const name = this.state.newUserName.trim();
        const login = this.state.newUserLogin.trim().toLowerCase();
        if (!name || !login) {
            this.state.configErrorMessage = "Nama dan ID login pengguna wajib diisi!";
            return;
        }

        const newUser = this.store.addUser({
            name,
            login,
            role: this.state.newUserRole,
            branch: this.state.newUserBranch,
        });

        this.store.addAuditLog({
            role: this.state.configRole,
            section: "Akun Pengguna",
            description: `Pembuatan akun pengguna baru "${newUser.name}" (Peran: ${newUser.role})`,
            branch: newUser.branch,
        });

        this.state.newUserName = "";
        this.state.newUserLogin = "";
        this.state.configSuccessMessage = `Pengguna "${newUser.name}" berhasil dibuat dan hak akses aktif.`;
        this.notification.add(this.state.configSuccessMessage, { type: "success" });
    }

    saveNewPettyCategory() {
        this.state.configErrorMessage = "";
        this.state.configSuccessMessage = "";

        const catName = this.state.newCategoryName.trim();
        if (!catName) {
            this.state.configErrorMessage = "Nama kategori kas kecil tidak boleh kosong!";
            return;
        }

        this.store.addPettyCategory(catName);
        this.store.addAuditLog({
            role: this.state.configRole,
            section: "Kategori Kas Kecil",
            description: `Penambahan kategori pengeluaran kas kecil "${catName}"`,
        });

        this.state.newCategoryName = "";
        this.state.configSuccessMessage = `Kategori "${catName}" berhasil disimpan dan aktif di seluruh tablet POS cabang.`;
        this.notification.add(this.state.configSuccessMessage, { type: "success" });
    }

    saveToleranceConfig() {
        this.state.configErrorMessage = "";
        this.state.configSuccessMessage = "";

        const tolNum = parseFloat(this.state.tempToleranceInput);
        if (isNaN(tolNum) || tolNum < 0) {
            this.state.configErrorMessage = "Batas toleransi harus berupa angka positif!";
            return;
        }

        this.store.updateToleranceLimit(tolNum);
        this.store.addAuditLog({
            role: this.state.configRole,
            section: "Batas Toleransi",
            description: `Pembaruan batas toleransi selisih rekonsiliasi menjadi ${this.formatRupiah(tolNum)}`,
        });

        this.state.configSuccessMessage = `Batas toleransi selisih berhasil diperbarui menjadi ${this.formatRupiah(tolNum)}.`;
        this.notification.add(this.state.configSuccessMessage, { type: "success" });
    }
}

registry
    .category("actions")
    .add("restaurant_configuration_dashboard", RestaurantConfigurationDashboard);
