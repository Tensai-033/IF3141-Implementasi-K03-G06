/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatRupiah } from "@pos_restaurant_custom_addons/shared/format";
import { USER_ROLE_OPTIONS } from "@pos_restaurant_custom_addons/shared/constants";
import {
    accessStore,
    ensureAccessProfileLoaded,
} from "@pos_restaurant_custom_addons/shared/access_store";
import { configurationStore } from "@pos_restaurant_custom_addons/dashboard/configuration/configuration_service";

/**
 * Komponen Dashboard Konfigurasi & Hak Akses (Administrasi POS Cloud — F-11).
 *
 * Hak akses ditegakkan di backend & frontend berdasarkan 7 peran internal Odoo
 * melalui `res.users.get_restaurant_access_profile()` dan `restaurant.configuration`:
 * - Admin: Menu & Harga, Akun & Hak Akses, Log Audit
 * - Finance / General Manager: Kategori Kas Kecil, Batas Toleransi, Log Audit
 */
export class RestaurantConfigurationDashboard extends Component {
    static template = "pos_restaurant_custom_addons.ConfigurationDashboard";

    setup() {
        this.notification = useService("notification");
        this.orm = useService("orm");
        this.store = useState(configurationStore);
        this.access = useState(accessStore);

        this.userRoleOptions = USER_ROLE_OPTIONS;

        this.state = useState({
            configSection: "audit_log",
            submitting: false,

            // Form Menu & Harga
            newMenuName: "",
            newMenuPrice: "",
            newMenuCategory: "",
            newMenuBranches: "Semua Cabang",

            // Form Akun Pengguna
            newUserName: "",
            newUserLogin: "",
            newUserPassword: "",
            newUserRole: "kasir",
            newUserBranchId: "",

            // Form Kategori Kas Kecil
            newCategoryName: "",

            // Form Batas Toleransi
            tempToleranceInput: this.store.toleranceLimit,

            // Pesan Feedback Validasi Form
            configErrorMessage: "",
            configSuccessMessage: "",
        });

        onWillStart(async () => {
            const profile = await ensureAccessProfileLoaded(this.orm, { force: true });
            const allowed = profile.allowed_config_sections || [];
            if (allowed.length > 0) {
                this.state.configSection = allowed[0];
                try {
                    await this.store.load(this.orm);
                    this.state.tempToleranceInput = this.store.toleranceLimit;
                    if (this.store.menuCategories.length > 0 && !this.state.newMenuCategory) {
                        this.state.newMenuCategory = this.store.menuCategories[0];
                    }
                    if (this.store.branches.length > 0) {
                        this.state.newMenuBranches = this.store.branches[0];
                    }
                } catch (err) {
                    this.state.configErrorMessage = this._extractError(
                        err,
                        "Gagal memuat data konfigurasi dari server."
                    );
                }
            }
        });
    }

    _extractError(err, fallback) {
        return err?.data?.message || err?.message || fallback;
    }

    formatRupiah(amount) {
        return formatRupiah(amount);
    }

    isRoleAuthorized(section) {
        const allowed = this.access.allowed_config_sections || [];
        return allowed.includes(section);
    }

    get requiredRoleForCurrentSection() {
        return this.store.getRequiredRoleLabel(this.state.configSection);
    }

    get activeAuthoritySummary() {
        const allowed = this.access.allowed_config_sections || [];
        if (allowed.length === 0) {
            return "";
        }
        const parts = [];
        if (allowed.includes("menu_prices")) parts.push("Menu & Harga");
        if (allowed.includes("users")) parts.push("Akun Pengguna & Hak Akses");
        if (allowed.includes("petty_categories")) parts.push("Kategori Kas Kecil");
        if (allowed.includes("tolerance_limit")) parts.push("Batas Toleransi Selisih");
        if (allowed.includes("audit_log")) parts.push("Log Audit");
        return parts.join(", ");
    }

    selectConfigSection(section) {
        this.state.configSection = section;
        this.state.configErrorMessage = "";
        this.state.configSuccessMessage = "";
    }

    async saveNewMenuItem() {
        this.state.configErrorMessage = "";
        this.state.configSuccessMessage = "";

        if (!this.isRoleAuthorized("menu_prices")) {
            this.state.configErrorMessage =
                "Akun Anda tidak memiliki wewenang untuk mengubah Menu & Harga.";
            return;
        }

        const name = this.state.newMenuName.trim();
        if (!name) {
            this.state.configErrorMessage = "Nama menu tidak boleh kosong!";
            return;
        }

        const priceNum = Number(this.state.newMenuPrice);
        if (!Number.isFinite(priceNum) || priceNum <= 0) {
            this.state.configErrorMessage = "Harga menu harus lebih besar dari Rp 0!";
            return;
        }

        this.state.submitting = true;
        try {
            const res = await this.store.saveMenuItem(this.orm, {
                name,
                category: this.state.newMenuCategory || this.store.menuCategories[0] || "Umum",
                price: priceNum,
                branches: this.state.newMenuBranches || "Semua Cabang",
            });
            const verb = res?.action === "updated" ? "diperbarui" : "disimpan";
            this.state.newMenuName = "";
            this.state.newMenuPrice = "";
            this.state.configSuccessMessage = `Menu "${res.item.name}" berhasil ${verb} (${this.formatRupiah(res.item.price)}) dan langsung aktif di POS.`;
            this.notification.add(this.state.configSuccessMessage, { type: "success" });
        } catch (err) {
            this.state.configErrorMessage = this._extractError(
                err,
                "Gagal menyimpan menu ke server."
            );
        } finally {
            this.state.submitting = false;
        }
    }

    async saveNewUser() {
        this.state.configErrorMessage = "";
        this.state.configSuccessMessage = "";

        if (!this.isRoleAuthorized("users")) {
            this.state.configErrorMessage =
                "Akun Anda tidak memiliki wewenang untuk mengelola Akun Pengguna.";
            return;
        }

        const name = this.state.newUserName.trim();
        const login = this.state.newUserLogin.trim().toLowerCase();
        const password = this.state.newUserPassword || "";

        if (!name || !login) {
            this.state.configErrorMessage = "Nama dan ID login pengguna wajib diisi!";
            return;
        }
        if (password.length < 6) {
            this.state.configErrorMessage = "Password minimal terdiri dari 6 karakter!";
            return;
        }

        this.state.submitting = true;
        try {
            const branchId = this.state.newUserBranchId
                ? parseInt(this.state.newUserBranchId, 10)
                : false;
            const res = await this.store.createUserAccount(this.orm, {
                name,
                login,
                password,
                role: this.state.newUserRole,
                branch_id: branchId,
            });
            this.state.newUserName = "";
            this.state.newUserLogin = "";
            this.state.newUserPassword = "";
            this.state.configSuccessMessage = `Pengguna "${res.user.name}" (${res.user.login}) berhasil dibuat dan langsung dapat digunakan untuk login.`;
            this.notification.add(this.state.configSuccessMessage, { type: "success" });
        } catch (err) {
            this.state.configErrorMessage = this._extractError(
                err,
                "Gagal membuat akun pengguna."
            );
        } finally {
            this.state.submitting = false;
        }
    }

    async saveNewPettyCategory() {
        this.state.configErrorMessage = "";
        this.state.configSuccessMessage = "";

        if (!this.isRoleAuthorized("petty_categories")) {
            this.state.configErrorMessage =
                "Akun Anda tidak memiliki wewenang untuk mengubah Kategori Kas Kecil.";
            return;
        }

        const catName = this.state.newCategoryName.trim();
        if (!catName) {
            this.state.configErrorMessage = "Nama kategori kas kecil tidak boleh kosong!";
            return;
        }

        this.state.submitting = true;
        try {
            const res = await this.store.addPettyCategory(this.orm, catName);
            this.state.newCategoryName = "";
            this.state.configSuccessMessage = `Kategori "${res.category.label}" berhasil disimpan dan langsung tersedia pada tablet POS Kepala Toko.`;
            this.notification.add(this.state.configSuccessMessage, { type: "success" });
        } catch (err) {
            this.state.configErrorMessage = this._extractError(
                err,
                "Gagal menambahkan kategori kas kecil."
            );
        } finally {
            this.state.submitting = false;
        }
    }

    async saveToleranceConfig() {
        this.state.configErrorMessage = "";
        this.state.configSuccessMessage = "";

        if (!this.isRoleAuthorized("tolerance_limit")) {
            this.state.configErrorMessage =
                "Akun Anda tidak memiliki wewenang untuk mengubah Batas Toleransi.";
            return;
        }

        const rawVal = String(this.state.tempToleranceInput ?? "").trim();
        const tolNum = rawVal === "" ? NaN : Number(rawVal);
        if (!Number.isFinite(tolNum) || tolNum < 0) {
            this.state.configErrorMessage = "Batas toleransi harus berupa angka positif!";
            return;
        }

        this.state.submitting = true;
        try {
            const res = await this.store.updateToleranceLimit(this.orm, tolNum);
            this.state.tempToleranceInput = res.tolerance_limit;
            if (res.changed === false) {
                this.state.configSuccessMessage = `Batas toleransi selisih sudah bernilai ${this.formatRupiah(res.tolerance_limit)} (tidak ada perubahan).`;
            } else {
                this.state.configSuccessMessage = `Batas toleransi selisih berhasil diperbarui menjadi ${this.formatRupiah(res.tolerance_limit)}.`;
            }
            this.notification.add(this.state.configSuccessMessage, { type: "success" });
        } catch (err) {
            this.state.configErrorMessage = this._extractError(
                err,
                "Gagal memperbarui batas toleransi."
            );
        } finally {
            this.state.submitting = false;
        }
    }
}

registry
    .category("actions")
    .add("restaurant_configuration_dashboard", RestaurantConfigurationDashboard);
