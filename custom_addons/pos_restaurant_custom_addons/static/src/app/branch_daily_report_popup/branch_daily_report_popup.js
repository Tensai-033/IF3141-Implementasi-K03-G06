/** @odoo-module */

import { AbstractAwaitablePopup } from "@point_of_sale/app/popup/abstract_awaitable_popup";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { useService } from "@web/core/utils/hooks";
import { useState } from "@odoo/owl";

const EMPTY_REPORT = {
    session_name: "-",
    company_name: "-",
    cashier_name: "-",
    closing_completed: false,
    sales_groups: [],
    online_orders: [],
    petty_cash: [],
    payments: [],
    total_store_sales: 0,
    total_store_qty: 0,
    total_online: 0,
    total_discounts: 0,
    discount_count: 0,
    petty_total: 0,
    gross_sales: 0,
    net_revenue: 0,
    transaction_count: 0,
};

/** Daily store report backed by the selected Odoo POS session. */
export class BranchDailyReportPopup extends AbstractAwaitablePopup {
    static template = "pos_restaurant_custom_addons.BranchDailyReportPopup";
    static defaultProps = {
        closePopup: "Close",
        confirmText: "Print Report",
    };

    setup() {
        super.setup();
        this.pos = usePos();
        this.orm = useService("orm");
        this.notification = useService("pos_notification");
        this.report = EMPTY_REPORT;
        this.state = useState({
            selectedSessionId: String(this.pos.pos_session?.id || ""),
            sessions: [],
            loading: true,
            errorMessage: "",
        });
        this.loadSessions();
    }

    async loadSessions() {
        try {
            const result = await this.orm.call("restaurant.cash.closing", "get_session_choices", [
                this.pos.config?.id,
                this.pos.pos_session?.id,
            ]);
            this.state.sessions = result.sessions || [];
            if (!this.state.selectedSessionId && this.state.sessions.length) {
                this.state.selectedSessionId = String(this.state.sessions[0].id);
            }
            await this.loadReport();
        } catch (error) {
            this.state.loading = false;
            this.state.errorMessage = error?.data?.message || error?.message || "Sesi laporan tidak dapat dimuat.";
        }
    }

    async onSessionChange() {
        await this.loadReport();
    }

    async loadReport() {
        if (!this.state.selectedSessionId) {
            this.report = EMPTY_REPORT;
            this.state.loading = false;
            return;
        }
        this.state.loading = true;
        this.state.errorMessage = "";
        try {
            this.report = await this.orm.call("restaurant.cash.closing", "get_daily_report", [
                Number(this.state.selectedSessionId),
            ]);
        } catch (error) {
            this.report = EMPTY_REPORT;
            this.state.errorMessage = error?.data?.message || error?.message || "Laporan tidak dapat dimuat.";
        } finally {
            this.state.loading = false;
        }
    }

    formatCurrency(amount) {
        return "Rp " + Math.round(Number(amount) || 0).toLocaleString("id-ID");
    }

    get currentSessionObj() {
        return this.state.sessions.find((session) => String(session.id) === String(this.state.selectedSessionId)) || {};
    }

    get isCurrentSession() {
        return String(this.currentSessionObj.id) === String(this.pos.pos_session?.id);
    }

    get companyName() {
        return this.report.company_name || this.pos.company?.name || "Restoran Cabang Utama";
    }

    get sessionName() {
        return this.report.session_name || this.currentSessionObj.name || "-";
    }

    get cashierName() {
        return this.report.cashier_name || this.pos.get_cashier()?.name || "-";
    }

    get closingCompleted() {
        return Boolean(this.report.closing_completed);
    }

    get pettyCashVisible() {
        return this.closingCompleted;
    }

    get salesGrouped() {
        return this.report.sales_groups || [];
    }

    get totalSalesQuantity() {
        return Number(this.report.total_store_qty) || 0;
    }

    get totalSalesAmount() {
        return Number(this.report.total_store_sales) || 0;
    }

    get onlineOrdersList() {
        return this.report.online_orders || [];
    }

    get totalOnlineOrdersAmount() {
        return Number(this.report.total_online) || 0;
    }

    get totalOnlineDiscounts() {
        return Number(this.report.total_discounts) || 0;
    }

    get discountCount() {
        return Number(this.report.discount_count) || 0;
    }

    get pettyCashRecords() {
        return this.pettyCashVisible ? this.report.petty_cash || [] : [];
    }

    get totalPettyCashExpenses() {
        return this.pettyCashVisible ? Number(this.report.petty_total) || 0 : 0;
    }

    get paymentRows() {
        return this.report.payments || [];
    }

    get totalGrossSales() {
        return Number(this.report.gross_sales) || 0;
    }

    get netSessionRevenue() {
        return Number(this.report.net_revenue) || 0;
    }

    get transactionCount() {
        return Number(this.report.transaction_count) || 0;
    }

    get printDateTime() {
        const now = new Date();
        return now.toLocaleString("id-ID", {
            year: "numeric",
            month: "2-digit",
            day: "2-digit",
            hour: "2-digit",
            minute: "2-digit",
        });
    }

    printReport() {
        if (this.state.loading) {
            this.notification.add("Tunggu sampai laporan selesai dimuat.", 3000);
            return;
        }
        window.print();
    }
}
