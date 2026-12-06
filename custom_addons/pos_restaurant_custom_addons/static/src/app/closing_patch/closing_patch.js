/** @odoo-module */

import { onWillStart, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { ClosePosPopup } from "@point_of_sale/app/navbar/closing_popup/closing_popup";
import { pettyCashStore } from "@pos_restaurant_custom_addons/app/store/petty_cash_store";
import { BranchDailyReportPopup } from "@pos_restaurant_custom_addons/app/branch_daily_report_popup/branch_daily_report_popup";
import {
    accessStore,
    ensureAccessProfileLoaded,
} from "@pos_restaurant_custom_addons/shared/access_store";
import { ErrorPopup } from "@point_of_sale/app/errors/popups/error_popup";
import { parseFloat } from "@web/views/fields/parsers";

patch(ClosePosPopup.prototype, {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.restaurantAccess = useState(accessStore);
        this.state.bankTransferFileName = "";
        this.state.bankTransferBase64 = "";
        onWillStart(() => ensureAccessProfileLoaded(this.orm));
    },

    get pettyCashTotalToday() {
        return pettyCashStore.totalToday || 0;
    },

    get pettyCashTotalFormatted() {
        return "Rp " + (pettyCashStore.totalToday || 0).toLocaleString("id-ID");
    },

    async onBankTransferFileChange(ev) {
        const file = ev.target.files[0];
        if (!file) return;

        const allowedExt = /\.(pdf|png|jpe?g|gif|webp|bmp)$/i;
        const mime = (file.type || "").toLowerCase();
        const isAllowedMime = mime === "application/pdf" || mime.startsWith("image/");
        if (!allowedExt.test(file.name) || (mime && !isAllowedMime)) {
            ev.target.value = "";
            this.state.bankTransferFileName = "";
            this.state.bankTransferBase64 = "";
            await this.popup.add(ErrorPopup, {
                title: "Format File Tidak Didukung",
                body: "Bukti transfer hanya menerima file PDF atau gambar (PNG, JPG, JPEG, WEBP, GIF, BMP).",
            });
            return;
        }

        this.state.bankTransferFileName = file.name;
        const reader = new FileReader();
        reader.onload = (e) => {
            this.state.bankTransferBase64 = e.target.result.split(",")[1];
        };
        reader.readAsDataURL(file);
    },

    removeBankTransferFile() {
        this.state.bankTransferFileName = "";
        this.state.bankTransferBase64 = "";
    },

    async openDailyReport() {
        if (!this.restaurantAccess.can_access_daily_report) {
            return;
        }
        await this.popup.add(BranchDailyReportPopup);
    },

    async closeSession() {
        const sessionId = this.pos.pos_session?.id;
        const cashId = this.props.default_cash_details?.id;
        const countedValue = cashId ? this.state.payments?.[cashId]?.counted : "0";
        const countedCash = parseFloat(countedValue || "0");

        if (!sessionId) {
            await this.popup.add(ErrorPopup, {
                title: "Penutupan Gagal",
                body: "Sesi POS aktif tidak ditemukan.",
            });
            return;
        }
        if (!this.state.bankTransferBase64) {
            await this.popup.add(ErrorPopup, {
                title: "Bukti Setoran Diperlukan",
                body: "Unggah foto atau dokumen bukti setoran/transfer sebelum menutup kasir.",
            });
            return;
        }

        try {
            await this.orm.call("restaurant.cash.closing", "save_closing", [sessionId, {
                counted_cash: Number.isFinite(countedCash) ? countedCash : 0,
                deposit_proof: this.state.bankTransferBase64,
                deposit_proof_filename: this.state.bankTransferFileName,
                closing_note: this.state.notes || "",
            }]);
        } catch (error) {
            await this.popup.add(ErrorPopup, {
                title: "Penutupan Gagal",
                body: error?.data?.message || error?.message || "Data penutupan tidak dapat disimpan.",
            });
            return;
        }

        // Odoo's standard close flow still performs order synchronisation,
        // cash-control checks, and the actual session close.
        await super.closeSession();
        try {
            await this.orm.call("restaurant.cash.closing", "complete_closing", [sessionId]);
        } catch (error) {
            // The POS session is already closed; surface the follow-up issue
            // so the manager can complete the record from the backend menu.
            await this.popup.add(ErrorPopup, {
                title: "Status Penutupan Belum Lengkap",
                body: error?.data?.message || error?.message || "Sesi tertutup, tetapi status laporan belum diperbarui.",
            });
        }
    },
});
