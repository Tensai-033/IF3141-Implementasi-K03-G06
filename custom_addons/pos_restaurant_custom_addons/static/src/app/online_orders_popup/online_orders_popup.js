/** @odoo-module */

import { useState } from "@odoo/owl";
import { AbstractAwaitablePopup } from "@point_of_sale/app/popup/abstract_awaitable_popup";
import { onlineOrdersStore } from "@pos_restaurant_custom_addons/app/store/online_orders_store";
import { KitchenTicketPopup } from "@pos_restaurant_custom_addons/app/kitchen_ticket_popup/kitchen_ticket_popup";
import { useService } from "@web/core/utils/hooks";
import { usePos } from "@point_of_sale/app/store/pos_hook";

/**
 * Popup Modal untuk Pengelolaan Pesanan Online (F-04)
 * Mendukung Terima/Tolak, Update Status (Diterima -> Dimasak -> Siap Diambil -> Selesai),
 * Simulasi Webhook Dummy, Retry Sinkronisasi, dan Cetak Kitchen Ticket & Struk (F-05).
 */
export class OnlineOrdersPopup extends AbstractAwaitablePopup {
    static template = "pos_restaurant_custom_addons.OnlineOrdersPopup";
    static defaultProps = {
        closePopup: "Tutup",
        title: "Pesanan Online Delivery",
    };

    setup() {
        super.setup();
        this.store = useState(onlineOrdersStore);
        this.notification = useService("pos_notification");
        this.orm = useService("orm");
        this.rpc = useService("rpc");
        this.popup = useService("popup");
        this.pos = usePos();
        this.state = useState({
            activeTab: "pending", // 'pending' | 'active' | 'history'
            busy: false,
        });
    }

    get displayedOrders() {
        if (this.state.activeTab === "active") {
            return this.store.activeOrders;
        }
        if (this.state.activeTab === "history") {
            return this.store.historyOrders;
        }
        return this.store.pendingOrders;
    }

    formatRupiah(amount) {
        return "Rp " + Math.round(amount || 0).toLocaleString("id-ID");
    }

    getPlatformBadge(platform) {
        switch (platform) {
            case "sheepo":
                return { label: "ShopeeFood (Sheepo)", class: "bg-warning text-dark" };
            case "grob":
                return { label: "GrabFood (Grob)", class: "bg-success text-white" };
            case "gejok":
                return { label: "GoFood (Gejok)", class: "bg-danger text-white" };
            default:
                return { label: platform, class: "bg-secondary text-white" };
        }
    }

    getStatusBadge(status) {
        const map = {
            pending: { label: "Menunggu Konfirmasi", class: "bg-info text-dark" },
            accepted: { label: "Diterima", class: "bg-primary text-white" },
            cooking: { label: "Dimasak", class: "bg-warning text-dark" },
            ready: { label: "Siap Diambil", class: "bg-success text-white" },
            done: { label: "Selesai", class: "bg-secondary text-white" },
            rejected: { label: "Ditolak", class: "bg-danger text-white" },
            failed: { label: "Gagal Diproses", class: "bg-dark text-white" },
        };
        return map[status] || { label: status, class: "bg-secondary text-white" };
    }

    toggleSimulateSyncFailure() {
        this.store.simulateSyncFailure = !this.store.simulateSyncFailure;
    }

    async onSimulateDummy(simulateInvalid = false) {
        this.state.busy = true;
        try {
            const branchId = this.pos?.config?.id || false;
            const res = await this.store.simulateIncomingOrder(
                this.rpc,
                this.orm,
                branchId,
                simulateInvalid
            );
            if (res?.success) {
                this.notification.add(
                    `🛵 Pesanan online baru #${res.name} masuk dari webhook!`,
                    3000
                );
                this.state.activeTab = "pending";
            } else {
                this.notification.add(
                    `⚠️ Simulasi error validasi #${res?.name}: ${res?.error || "Menu tidak cocok"}`,
                    4000
                );
            }
        } catch (err) {
            this.notification.add("Gagal menjalankan simulasi webhook.", 3000);
        } finally {
            this.state.busy = false;
        }
    }

    async onAccept(order) {
        this.state.busy = true;
        try {
            const updated = await this.store.updateOrderStatus(this.orm, order.id, "accepted");
            this.notification.add(
                `✅ Pesanan [${updated.platform_name}] #${updated.name} diterima!`,
                3000
            );
            if (updated.sync_status === "sync_failed") {
                this.notification.add(
                    `⚠️ Status internal Diterima, namun gagal kirim ke platform. Gunakan tombol Kirim Ulang.`,
                    4000
                );
            }
            // UC-04 include UC-05: langsung tampilkan Kitchen Ticket & Struk Pembayaran
            await this.popup.add(KitchenTicketPopup, {
                onlineOrder: updated,
                pos: this.pos,
            });
            this.state.activeTab = "active";
        } catch (err) {
            this.notification.add(`Gagal menerima pesanan: ${err.message || err}`, 3500);
        } finally {
            this.state.busy = false;
        }
    }

    async onReject(order) {
        this.state.busy = true;
        try {
            const updated = await this.store.updateOrderStatus(this.orm, order.id, "rejected");
            this.notification.add(
                `❌ Pesanan [${updated.platform_name}] #${updated.name} telah ditolak.`,
                3000
            );
        } catch (err) {
            this.notification.add(`Gagal menolak pesanan: ${err.message || err}`, 3500);
        } finally {
            this.state.busy = false;
        }
    }

    async onAdvanceStatus(order, nextStatus, label) {
        this.state.busy = true;
        try {
            const updated = await this.store.updateOrderStatus(this.orm, order.id, nextStatus);
            this.notification.add(
                `🔄 Status pesanan #${updated.name} diperbarui menjadi "${label}".`,
                3000
            );
            if (updated.sync_status === "sync_failed") {
                this.notification.add(
                    `⚠️ Gagal kirim status ke platform. Status internal tetap "${label}".`,
                    4000
                );
            }
        } catch (err) {
            this.notification.add(`Gagal memperbarui status: ${err.message || err}`, 3500);
        } finally {
            this.state.busy = false;
        }
    }

    async onRetrySync(order) {
        this.state.busy = true;
        try {
            const updated = await this.store.retrySync(this.orm, order.id);
            this.notification.add(
                `✅ Sinkronisasi status #${updated.name} ke platform berhasil!`,
                3000
            );
        } catch (err) {
            this.notification.add("Gagal mengirim ulang status ke platform.", 3000);
        } finally {
            this.state.busy = false;
        }
    }

    async onPrintDocuments(order) {
        await this.popup.add(KitchenTicketPopup, {
            onlineOrder: order,
            pos: this.pos,
        });
    }
}
