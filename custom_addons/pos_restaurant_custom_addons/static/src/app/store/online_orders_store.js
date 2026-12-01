/** @odoo-module */

import { reactive } from "@odoo/owl";

/**
 * Store Layanan Pesanan Online Delivery (F-04)
 * Terintegrasi dengan model backend `online.order` (GoFood/Gejok, GrabFood/Grob, ShopeeFood/Sheepo)
 */
export const onlineOrdersStore = reactive({
    orders: [],
    loading: false,
    loaded: false,
    simulateSyncFailure: false,

    get pendingOrders() {
        return this.orders.filter((order) => order.status === "pending");
    },

    get activeOrders() {
        return this.orders.filter((order) =>
            ["accepted", "cooking", "ready"].includes(order.status)
        );
    },

    get historyOrders() {
        return this.orders.filter((order) =>
            ["done", "rejected", "failed"].includes(order.status)
        );
    },

    get pendingCount() {
        return this.pendingOrders.length;
    },

    get activeCount() {
        return this.activeOrders.length;
    },

    async loadOrders(orm, branchId = false) {
        if (!orm) return this.orders;
        this.loading = true;
        try {
            const data = await orm.call("online.order", "get_pos_online_orders", [
                branchId || false,
            ]);
            this.orders = Array.isArray(data) ? data : [];
            this.loaded = true;
        } catch (err) {
            console.warn("Gagal memuat pesanan online dari server:", err);
        } finally {
            this.loading = false;
        }
        return this.orders;
    },

    async updateOrderStatus(orm, orderId, newState) {
        const updated = await orm.call("online.order", "update_pos_order_status", [
            orderId,
            newState,
            Boolean(this.simulateSyncFailure),
        ]);
        this._upsertOrder(updated);
        return updated;
    },

    async retrySync(orm, orderId) {
        const updated = await orm.call("online.order", "retry_pos_order_sync", [orderId]);
        this._upsertOrder(updated);
        return updated;
    },

    async simulateIncomingOrder(rpc, orm, branchId = false, simulateInvalid = false) {
        const result = await rpc("/api/pos/online-order/simulate-dummy", {
            branch_id: branchId || false,
            simulate_invalid: simulateInvalid,
        });
        await this.loadOrders(orm, branchId);
        return result;
    },

    _upsertOrder(updated) {
        if (!updated || !updated.id) return;
        const idx = this.orders.findIndex((o) => o.id === updated.id);
        if (idx >= 0) {
            this.orders[idx] = updated;
        } else {
            this.orders.unshift(updated);
        }
    },
});
