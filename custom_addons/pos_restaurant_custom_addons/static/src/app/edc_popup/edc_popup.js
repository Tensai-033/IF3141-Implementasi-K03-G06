/** @odoo-module */

import { useState } from "@odoo/owl";
import { AbstractAwaitablePopup } from "@point_of_sale/app/popup/abstract_awaitable_popup";

//[F-03] Popup simulasi EDC untuk pembayaran non-tunai (QRIS / Kartu Debit)
export class EdcPopup extends AbstractAwaitablePopup {
    static template = "pos_restaurant_custom_addons.EdcPopup";
    static defaultProps = { cancelText: "Batal" };

    setup() {
        super.setup();
        this.state = useState({
            reference: `EDC-${Date.now().toString().slice(-8)}`,
            success: true,
            error: "",
        });
    }

    //[F-03] Hasil respons EDC disimulasikan lewat tombol Berhasil / Gagal
    respond(success) {
        const reference = this.state.reference.trim();
        if (success && !reference) {
            this.state.error = "ID referensi wajib diisi.";
            return;
        }
        this.state.success = success;
        this.confirm();
    }

    getPayload() {
        return { success: this.state.success, reference: this.state.reference.trim() };
    }
}
