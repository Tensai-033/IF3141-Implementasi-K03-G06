/** @odoo-module **/

import { reactive } from "@odoo/owl";
import { CONFIG_SECTION_REQUIRED_ROLE } from "@pos_restaurant_custom_addons/shared/constants";

/**
 * Store & Service Data Persisten untuk modul Konfigurasi & Hak Akses (F-11).
 * Seluruh operasi baca/tulis terhubung langsung ke model backend
 * `restaurant.configuration`, `restaurant.petty.cash.category`, dan
 * `restaurant.config.audit.log`.
 */
export const configurationStore = reactive({
    loaded: false,
    loading: false,
    toleranceLimit: 50000,
    menuItems: [],
    usersList: [],
    pettyCategories: [],
    auditLogs: [],
    branches: ["Semua Cabang"],
    userBranches: [],
    menuCategories: ["Makanan", "Minuman", "Paket Hemat"],

    getRequiredRoleLabel(section) {
        return CONFIG_SECTION_REQUIRED_ROLE[section] || "Administrator";
    },

    async load(orm) {
        this.loading = true;
        try {
            const data = await orm.call("restaurant.configuration", "get_configuration_data", []);
            if (data && typeof data === "object") {
                this.toleranceLimit = data.tolerance_limit ?? 50000;
                this.menuItems = data.menu_items || [];
                this.usersList = data.users_list || [];
                this.pettyCategories = data.petty_categories || [];
                this.auditLogs = data.audit_logs || [];
                this.branches = data.branches?.length ? data.branches : ["Semua Cabang"];
                this.userBranches = data.user_branches || [];
                this.menuCategories = data.menu_categories?.length
                    ? data.menu_categories
                    : ["Makanan", "Minuman", "Paket Hemat"];
                this.loaded = true;
            }
            return data;
        } finally {
            this.loading = false;
        }
    },

    async saveMenuItem(orm, payload) {
        const res = await orm.call("restaurant.configuration", "save_menu_item", [payload]);
        if (res?.item) {
            const idx = this.menuItems.findIndex((m) => m.id === res.item.id);
            if (idx >= 0) {
                this.menuItems[idx] = res.item;
            } else {
                this.menuItems.unshift(res.item);
            }
            if (res.item.category && !this.menuCategories.includes(res.item.category)) {
                this.menuCategories.push(res.item.category);
            }
        }
        if (res?.audit_log) {
            this.auditLogs.unshift(res.audit_log);
        }
        return res;
    },

    async createUserAccount(orm, payload) {
        const res = await orm.call("restaurant.configuration", "create_user_account", [payload]);
        if (res?.user) {
            this.usersList.push(res.user);
        }
        if (res?.audit_log) {
            this.auditLogs.unshift(res.audit_log);
        }
        return res;
    },

    async addPettyCategory(orm, categoryName) {
        const res = await orm.call("restaurant.configuration", "add_petty_cash_category", [
            categoryName,
        ]);
        if (res?.category) {
            this.pettyCategories.push(res.category);
        }
        if (res?.audit_log) {
            this.auditLogs.unshift(res.audit_log);
        }
        return res;
    },

    async updateToleranceLimit(orm, limit) {
        const res = await orm.call("restaurant.configuration", "update_tolerance_limit", [limit]);
        if (res && typeof res.tolerance_limit === "number") {
            this.toleranceLimit = res.tolerance_limit;
        }
        if (res?.audit_log) {
            this.auditLogs.unshift(res.audit_log);
        }
        return res;
    },
});
