/** @odoo-module */

import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { onlineOrdersStore } from "@pos_restaurant_custom_addons/app/store/online_orders_store";
import { OnlineOrdersPopup } from "@pos_restaurant_custom_addons/app/online_orders_popup/online_orders_popup";

/**
 * Tombol Notifikasi Pesanan Online di Navbar PoS (F-04)
 */
export class OnlineOrdersButton extends Component {
    static template = "pos_restaurant_custom_addons.OnlineOrdersButton";

    setup() {
        super.setup();
        this.store = useState(onlineOrdersStore);
        this.popup = useService("popup");
        this.orm = useService("orm");
        this.pos = usePos();
        this._pollTimer = null;

        onMounted(() => {
            const branchId = this.pos?.config?.id || false;
            this.store.loadOrders(this.orm, branchId);
            // Polling tiap 15 detik (< 20 detik sesuai QR-06)
            this._pollTimer = setInterval(() => {
                this.store.loadOrders(this.orm, branchId);
            }, 15000);
        });

        onWillUnmount(() => {
            if (this._pollTimer) {
                clearInterval(this._pollTimer);
                this._pollTimer = null;
            }
        });
    }

    async onClick() {
        const branchId = this.pos?.config?.id || false;
        await this.store.loadOrders(this.orm, branchId);
        await this.popup.add(OnlineOrdersPopup);
    }
}
