/** @odoo-module */

import { useState } from "@odoo/owl";
import { AbstractAwaitablePopup } from "@point_of_sale/app/popup/abstract_awaitable_popup";
import { useService } from "@web/core/utils/hooks";

/**
 * Popup Layar Kitchen Ticket & Struk Pembayaran (F-05 / UC-05)
 * Mendukung pesanan gerai (POS Order) maupun pesanan online (F-04),
 * pemilihan koneksi printer (LAN/Bluetooth), simulasi gagal cetak, dan Cetak Ulang (Reprint).
 */
export class KitchenTicketPopup extends AbstractAwaitablePopup {
    static template = "pos_restaurant_custom_addons.KitchenTicketPopup";
    static defaultProps = {
        closePopup: "Tutup",
        confirmText: "🖨️ Cetak Dokumen",
    };

    setup() {
        super.setup();
        this.notification = useService("pos_notification");
        this.orm = useService("orm");
        this.order = this.props.order || null;
        this.onlineOrder = this.props.onlineOrder || null;
        this.pos = this.props.pos || null;
        this.timeStr =
            (this.onlineOrder?.created_at) ||
            new Date().toLocaleTimeString("id-ID", {
                hour: "2-digit",
                minute: "2-digit",
            }) + " WIB";

        this.mode = this.props.mode || (this.onlineOrder ? "both" : "kitchen_only");
        const initialDoc = this.mode === "receipt_only" ? "receipt" : "kitchen_ticket";

        this.state = useState({
            activeDoc: initialDoc, // 'kitchen_ticket' | 'receipt'
            connectionType: "lan", // 'lan' | 'bluetooth'
            printerConnected: true,
            printFailed: false,
            lastJobId: null,
            lastError: "",
            busy: false,
        });
    }

    get showKitchenTab() {
        return this.mode === "kitchen_only" || this.mode === "both";
    }

    get showReceiptTab() {
        return this.mode === "receipt_only" || this.mode === "both";
    }

    get popupTitle() {
        if (this.mode === "kitchen_only") {
            return "CETAK TIKET DAPUR (F-05)";
        }
        if (this.mode === "receipt_only") {
            return "CETAK STRUK PEMBAYARAN (F-05)";
        }
        return "CETAK TIKET DAPUR & STRUK (F-05)";
    }

    get printButtonLabel() {
        if (this.state.activeDoc === "kitchen_ticket") {
            return "🖨️ Cetak Tiket Dapur";
        }
        return "🖨️ Cetak Struk Pembayaran";
    }

    get isOnlineOrder() {
        return Boolean(this.onlineOrder);
    }

    get orderRef() {
        if (this.onlineOrder) {
            return this.onlineOrder.name;
        }
        return this.order?.name || "ORD-000";
    }

    get tableName() {
        if (this.onlineOrder) {
            return `Online - ${this.onlineOrder.platform_name}`;
        }
        const table = this.order?.getTable?.();
        if (table) {
            return `Meja ${table.name}`;
        }
        return "Bungkus / Kasir";
    }

    get customerName() {
        if (this.onlineOrder) {
            return this.onlineOrder.customer_name || "Pelanggan Online";
        }
        return this.order?.get_partner?.()?.name || this.order?.partner?.name || "Pelanggan Restoran";
    }

    get cashierName() {
        return this.pos?.get_cashier?.()?.name || "Kasir";
    }

    get guestCount() {
        return this.order?.customer_count || 1;
    }

    get paymentMethod() {
        if (this.onlineOrder) {
            return `Platform ${this.onlineOrder.platform_name} (Lunas)`;
        }
        const paymentlines = this.order?.paymentlines || [];
        if (paymentlines.length > 0) {
            return paymentlines.map((p) => p.payment_method?.name || p.name || "Tunai").join(", ");
        }
        return "Tunai / POS";
    }

    get orderLines() {
        if (this.onlineOrder) {
            return (this.onlineOrder.items || []).map((item, idx) => ({
                id: item.id || idx,
                qty: item.qty || 1,
                name: item.name || "-",
                price: item.price || 0,
                subtotal: (item.qty || 1) * (item.price || 0),
                sauce_variant: item.sauce_variant || "",
                note: item.portion_note || "",
            }));
        }
        return (this.order?.orderlines || []).map((line) => {
            const rawNote = (line.getNote?.() || line.get_customer_note?.() || line.note || "").trim();
            let sauce = "";
            let portionNote = rawNote;
            if (rawNote.toLowerCase().includes("saus:")) {
                const parts = rawNote.split("|");
                const saucePart = parts.find((p) => p.toLowerCase().includes("saus:"));
                if (saucePart) {
                    sauce = saucePart.replace(/saus:/i, "").trim();
                    portionNote = parts.filter((p) => p !== saucePart).join(" | ").trim();
                }
            }
            const qty = line.get_quantity();
            const price = line.get_unit_display_price?.() ?? line.price ?? 0;
            return {
                id: line.id,
                qty,
                name: line.get_full_product_name(),
                price,
                subtotal: qty * price,
                sauce_variant: sauce,
                note: portionNote,
            };
        });
    }

    get totalItems() {
        return this.orderLines.reduce((acc, item) => acc + item.qty, 0);
    }

    get subtotalAmount() {
        if (this.onlineOrder) {
            return this.onlineOrder.subtotal || this.orderLines.reduce((acc, i) => acc + i.subtotal, 0);
        }
        return this.order?.get_total_without_tax?.() ?? this.orderLines.reduce((acc, i) => acc + i.subtotal, 0);
    }

    get discountAmount() {
        if (this.onlineOrder) {
            return this.onlineOrder.discount_amount || 0;
        }
        return this.order?.get_total_discount?.() ?? 0;
    }

    get taxAmount() {
        if (this.onlineOrder) {
            const base = Math.max(0, this.subtotalAmount - this.discountAmount);
            return this.onlineOrder.tax_amount ?? Math.round(base * 0.10);
        }
        const posTax = this.order?.get_total_tax?.();
        if (posTax && posTax > 0) return posTax;
        const base = Math.max(0, this.subtotalAmount - this.discountAmount);
        return Math.round(base * 0.10);
    }

    get totalAmount() {
        const base = Math.max(0, this.subtotalAmount - this.discountAmount);
        return base + this.taxAmount;
    }

    formatRupiah(amount) {
        return "Rp " + Math.round(amount || 0).toLocaleString("id-ID");
    }

    togglePrinterConnection() {
        this.state.printerConnected = !this.state.printerConnected;
    }

    _buildBackendPayload() {
        return {
            order_ref: this.orderRef,
            order_source: this.isOnlineOrder ? "online" : "pos",
            online_order_id: this.onlineOrder?.id || false,
            order_time: this.timeStr,
            location: this.tableName,
            customer_name: this.customerName,
            payment_method: this.paymentMethod,
            subtotal: this.subtotalAmount,
            discount_amount: this.discountAmount,
            tax_amount: this.taxAmount,
            total: this.totalAmount,
            items: this.orderLines.map((l) => ({
                name: l.name,
                qty: l.qty,
                price: l.price,
                sauce_variant: l.sauce_variant,
                portion_note: l.note,
            })),
        };
    }

    async onPrint() {
        this.state.busy = true;
        try {
            const res = await this.orm.call("pos.print.job", "send_to_printer", [
                this._buildBackendPayload(),
                this.state.activeDoc,
                this.state.connectionType,
                this.state.printerConnected,
            ]);

            if (!res.success) {
                this.state.printFailed = true;
                this.state.lastJobId = res.job_id;
                this.state.lastError = res.error;
                this.notification.add(`❌ Gagal cetak: ${res.error}`, 4000);
                return;
            }

            this.state.printFailed = false;
            this.state.lastError = "";
            this._triggerBrowserPrint();
            this.notification.add(
                `✅ ${this.state.activeDoc === "kitchen_ticket" ? "Tiket dapur" : "Struk pembayaran"} (${this.orderRef}) berhasil dicetak via ${this.state.connectionType.toUpperCase()}!`,
                3000
            );
            this.confirm({ printed: true, jobId: res.job_id });
        } catch (err) {
            this.state.printFailed = true;
            this.state.lastError = err.message || "Gagal menghubungi printer.";
            this.notification.add(`❌ Gagal cetak: ${this.state.lastError}`, 3500);
        } finally {
            this.state.busy = false;
        }
    }

    async onReprint() {
        if (!this.state.lastJobId) {
            return this.onPrint();
        }
        this.state.busy = true;
        try {
            const res = await this.orm.call("pos.print.job", "action_reprint", [
                [this.state.lastJobId],
                this.state.printerConnected,
            ]);
            if (!res.success) {
                this.state.lastError = res.error;
                this.notification.add(`❌ Cetak ulang gagal: ${res.error}`, 3500);
                return;
            }
            this.state.printFailed = false;
            this.state.lastError = "";
            this._triggerBrowserPrint();
            this.notification.add(
                `✅ Cetak ulang (${this.orderRef}) berhasil!`,
                3000
            );
            this.confirm({ printed: true, reprinted: true, jobId: res.job_id });
        } finally {
            this.state.busy = false;
        }
    }

    _triggerBrowserPrint() {
        try {
            window.print();
        } catch (e) {
            console.log("Print triggered:", e);
        }
    }
}
