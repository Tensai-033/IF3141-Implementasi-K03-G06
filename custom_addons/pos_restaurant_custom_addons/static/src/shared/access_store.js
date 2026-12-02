/** @odoo-module **/

import { reactive } from "@odoo/owl";

let _loadPromise = null;

/**
 * Reactive store profil hak akses pengguna aktif yang diambil dari backend
 * `res.users.get_restaurant_access_profile()`.
 *
 * Dipakai bersama oleh Dashboard Backend (Rekonsiliasi, Laporan Penjualan,
 * Konfigurasi) dan UI POS (Navbar, Floor Screen, Closing Popup).
 */
export const accessStore = reactive({
    loaded: false,
    id: null,
    name: "",
    login: "",
    role: "guest",
    role_label: "",
    allowed_config_sections: [],
    allowed_sales_reports: [],
    can_access_reconciliation: false,
    can_access_configuration: false,
    can_access_petty_cash: false,
    can_access_daily_report: false,
    can_access_online_orders: false,
});

export async function ensureAccessProfileLoaded(orm) {
    if (accessStore.loaded) {
        return accessStore;
    }
    if (!_loadPromise) {
        _loadPromise = orm
            .call("res.users", "get_restaurant_access_profile", [])
            .then((profile) => {
                if (profile && typeof profile === "object") {
                    Object.assign(accessStore, profile, { loaded: true });
                }
                return accessStore;
            })
            .catch(() => {
                _loadPromise = null;
                return accessStore;
            });
    }
    return _loadPromise;
}
