/** @odoo-module **/

import { reactive } from "@odoo/owl";

let _loadPromise = null;

/**
 * Reactive store profil hak akses pengguna aktif yang diambil dari backend
 * `res.users.get_restaurant_access_profile()`.
 *
 * Sistem tidak memiliki peran guest; akun tanpa salah satu dari 7 peran
 * operasional restoran akan ditolak oleh backend dan bertanda `unauthorized: true`.
 */
export const accessStore = reactive({
    loaded: false,
    unauthorized: false,
    id: null,
    name: "",
    login: "",
    role: "",
    roles: [],
    role_label: "",
    branch_id: false,
    branch_name: "",
    allowed_config_sections: [],
    allowed_sales_reports: [],
    can_access_reconciliation: false,
    can_access_configuration: false,
    can_access_petty_cash: false,
    can_access_daily_report: false,
    can_access_online_orders: false,
});

export function resetAccessProfile() {
    _loadPromise = null;
    Object.assign(accessStore, {
        loaded: false,
        unauthorized: false,
        id: null,
        name: "",
        login: "",
        role: "",
        roles: [],
        role_label: "",
        branch_id: false,
        branch_name: "",
        allowed_config_sections: [],
        allowed_sales_reports: [],
        can_access_reconciliation: false,
        can_access_configuration: false,
        can_access_petty_cash: false,
        can_access_daily_report: false,
        can_access_online_orders: false,
    });
}

export async function ensureAccessProfileLoaded(orm, { force = false } = {}) {
    if (force) {
        _loadPromise = null;
        accessStore.loaded = false;
    }
    if (accessStore.loaded) {
        return accessStore;
    }
    if (!_loadPromise) {
        _loadPromise = orm
            .call("res.users", "get_restaurant_access_profile", [])
            .then((profile) => {
                if (profile && typeof profile === "object") {
                    Object.assign(accessStore, profile, {
                        loaded: true,
                        unauthorized: false,
                    });
                }
                return accessStore;
            })
            .catch(() => {
                _loadPromise = null;
                accessStore.unauthorized = true;
                return accessStore;
            });
    }
    return _loadPromise;
}
