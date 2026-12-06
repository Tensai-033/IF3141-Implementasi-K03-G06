/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";
import { EdcPopup } from "@pos_restaurant_custom_addons/app/edc_popup/edc_popup";
import { KitchenTicketPopup } from "@pos_restaurant_custom_addons/app/kitchen_ticket_popup/kitchen_ticket_popup";
import { useService } from "@web/core/utils/hooks";

patch(PaymentScreen.prototype, {
    setup() {
        super.setup(...arguments);
        this.notification = useService("pos_notification");
    },

    //[F-03] Metode non-tunai (bank) tanpa terminal asli dikonfirmasi lewat popup EDC simulasi
    async addNewPaymentLine(paymentMethod) {
        const isEdcMethod = paymentMethod.type === "bank" && !paymentMethod.use_payment_terminal;
        const due = this.currentOrder.get_due();
        if (!isEdcMethod || due <= 0) {
            return super.addNewPaymentLine(...arguments);
        }
        const { confirmed, payload } = await this.popup.add(EdcPopup, {
            methodName: paymentMethod.name,
            amountText: this.env.utils.formatCurrency(due),
        });
        if (!confirmed) {
            return false;
        }
        if (!payload.success) {
            this.notification.add(
                `Pembayaran ${paymentMethod.name} gagal. Ulangi atau pilih metode lain.`,
                4000
            );
            return false;
        }
        const added = super.addNewPaymentLine(...arguments);
        if (added) {
            this.currentOrder.selected_paymentline.transaction_id = payload.reference;
        }
        return added;
    },

    //[F-05] Struk Pembayaran Resmi hanya tampil saat validasi pembayaran di layar Payment
    async afterOrderValidation(suggestToSync = true) {
        const paidOrder = this.currentOrder;
        await super.afterOrderValidation(...arguments);
        if (paidOrder && paidOrder.orderlines && paidOrder.orderlines.length > 0) {
            await this.popup.add(KitchenTicketPopup, {
                order: paidOrder,
                pos: this.pos,
                mode: "receipt_only",
            });
        }
    },
});
