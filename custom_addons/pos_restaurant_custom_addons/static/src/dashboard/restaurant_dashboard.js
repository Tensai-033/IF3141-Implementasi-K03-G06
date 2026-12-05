/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, onWillStart, useState, onWillUpdateProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { formatRupiah } from "@pos_restaurant_custom_addons/shared/format";
import {
    accessStore,
    ensureAccessProfileLoaded,
} from "@pos_restaurant_custom_addons/shared/access_store";
import { configurationStore } from "@pos_restaurant_custom_addons/dashboard/configuration/configuration_service";

/**
 * Komponen Dashboard Manajemen (F-09 Rekonsiliasi Harian & F-10 Laporan Penjualan).
 */
export class RestaurantManagementDashboard extends Component {
    static template = "pos_restaurant_custom_addons.RestaurantDashboard";

    setup() {
        this.notification = useService("notification");
        this.orm = useService("orm");
        this.access = useState(accessStore);

        const getTabFromProps = (props) => {
            if (this.constructor.defaultTab) {
                return this.constructor.defaultTab;
            }
            const tag = props?.action?.tag;
            if (tag === "restaurant_sales_reports_dashboard") return "sales_reports";
            if (tag === "restaurant_reconciliation_dashboard") return "reconciliation";

            const ctx = props?.action?.context;
            if (ctx && typeof ctx === "object" && ctx.default_tab) {
                return ctx.default_tab;
            }
            if (typeof ctx === "string" && ctx.includes("sales_reports")) {
                return "sales_reports";
            }
            return props?.action?.params?.default_tab || "reconciliation";
        };

        const initialTab = getTabFromProps(this.props);
        const today = new Date().toISOString().split("T")[0];

        this.state = useState({
            activeTab: initialTab,
            loading: false,

            // Filter & Data Rekonsiliasi Harian (F-09)
            reconBranch: "",
            reconDate: today,
            toleranceLimit: configurationStore.toleranceLimit,
            toleranceLoadedFromServer: false,
            reconBranches: [],
            reconData: null,

            // Filter & Data Laporan Penjualan (F-10)
            salesBranch: "",
            salesDate: today,
            marketingPeriod: "today",
            activeRole: "",
            salesBranches: [],
            purchasingItems: [],
            marketingChannels: [],
            marketingTopProducts: [],
            gmBranchConsolidation: [],
            gmTotals: {
                totalRevenue: 0,
                totalPetty: 0,
                totalNet: 0,
                closedCount: 0,
                totalBranches: 0,
                closedPct: 0,
            },
        });

        onWillStart(async () => {
            const profile = await ensureAccessProfileLoaded(this.orm);
            const allowedReports = profile.allowed_sales_reports || [];
            this.state.activeRole = allowedReports[0] || "";
            await this.loadActiveTabData();
        });

        onWillUpdateProps(async (nextProps) => {
            const nextTab = getTabFromProps(nextProps);
            if (nextTab && nextTab !== this.state.activeTab) {
                this.state.activeTab = nextTab;
                await this.loadActiveTabData();
            }
        });
    }

    async loadActiveTabData() {
        if (this.state.activeTab === "reconciliation") {
            await this.loadReconciliationData();
        } else {
            await this.loadSalesReportData();
        }
    }

    async loadReconciliationData() {
        if (!this.access.can_access_reconciliation) {
            return;
        }
        this.state.loading = true;
        try {
            const configId = this.state.reconBranch ? parseInt(this.state.reconBranch, 10) : null;
            const tolParam = this.state.toleranceLoadedFromServer
                ? Number(this.state.toleranceLimit || 0)
                : null;
            const res = await this.orm.call(
                "restaurant.daily.reconciliation",
                "get_reconciliation_dashboard_data",
                [configId, this.state.reconDate, tolParam]
            );
            if (!this.state.toleranceLoadedFromServer && typeof res.configured_tolerance === "number") {
                this.state.toleranceLimit = res.configured_tolerance;
                configurationStore.toleranceLimit = res.configured_tolerance;
                this.state.toleranceLoadedFromServer = true;
            }
            this.state.reconBranches = res.branches || [];
            if (res.selected_config_id) {
                this.state.reconBranch = String(res.selected_config_id);
            }
            this.state.reconData = res.reconciliation || null;
        } catch (err) {
            this.notification.add(err.message || "Gagal memuat data rekonsiliasi.", {
                type: "danger",
            });
        } finally {
            this.state.loading = false;
        }
    }

    async onReconFilterChange() {
        await this.loadReconciliationData();
    }

    async confirmReconciliation() {
        if (!this.selectedReconData || !this.selectedReconData.is_closed) {
            return;
        }
        try {
            const res = await this.orm.call(
                "restaurant.daily.reconciliation",
                "confirm_reconciliation",
                [
                    parseInt(this.state.reconBranch, 10),
                    this.state.reconDate,
                    Number(this.state.toleranceLimit || 0),
                    "",
                ]
            );
            if (res && res.successful) {
                this.state.reconData = {
                    ...this.state.reconData,
                    is_verified: true,
                    verified_by: res.verified_by,
                };
                this.notification.add(
                    `Rekonsiliasi harian untuk ${this.selectedReconData.name} berhasil diverifikasi dan disimpan.`,
                    { type: "success" }
                );
            }
        } catch (err) {
            this.notification.add(err.message || "Gagal memverifikasi rekonsiliasi.", {
                type: "danger",
            });
        }
    }

    get selectedReconData() {
        return this.state.reconData;
    }

    canViewSalesReport(reportKey) {
        return (this.access.allowed_sales_reports || []).includes(reportKey);
    }

    async selectSalesReport(reportKey) {
        if (this.canViewSalesReport(reportKey) && this.state.activeRole !== reportKey) {
            this.state.activeRole = reportKey;
            await this.loadSalesReportData();
        }
    }

    async loadSalesReportData() {
        const role = this.state.activeRole;
        if (!role || !this.canViewSalesReport(role)) {
            return;
        }
        this.state.loading = true;
        try {
            let configArg = null;
            if (this.state.salesBranch === "empty") {
                configArg = "empty";
            } else if (this.state.salesBranch) {
                configArg = parseInt(this.state.salesBranch, 10);
            }
            const res = await this.orm.call(
                "restaurant.sales.report",
                "get_sales_report_data",
                [role, configArg, this.state.salesDate, this.state.marketingPeriod]
            );
            if (role === "purchasing") {
                this.state.salesBranches = res.branches || [];
                if (res.selected_config_id && res.selected_config_id !== "empty") {
                    this.state.salesBranch = String(res.selected_config_id);
                }
                this.state.purchasingItems = res.items || [];
            } else if (role === "marketing") {
                this.state.marketingChannels = res.channels || [];
                this.state.marketingTopProducts = res.top_products || [];
            } else if (role === "gm") {
                this.state.gmBranchConsolidation = res.branches || [];
                this.state.gmTotals = res.totals || {
                    totalRevenue: 0,
                    totalPetty: 0,
                    totalNet: 0,
                    closedCount: 0,
                    totalBranches: 0,
                    closedPct: 0,
                };
            }
        } catch (err) {
            this.notification.add(err.message || "Gagal memuat laporan penjualan.", {
                type: "danger",
            });
        } finally {
            this.state.loading = false;
        }
    }

    async onSalesFilterChange() {
        await this.loadSalesReportData();
    }

    formatRupiah(amount) {
        return formatRupiah(amount);
    }

    get purchasingItems() {
        return this.state.purchasingItems;
    }

    get marketingChannels() {
        return this.state.marketingChannels;
    }

    get marketingTopProducts() {
        return this.state.marketingTopProducts;
    }

    get gmBranchConsolidation() {
        return this.state.gmBranchConsolidation;
    }

    get gmTotals() {
        return this.state.gmTotals;
    }

    exportReport(format) {
        if (format === "pdf") {
            window.print();
            return;
        }

        const params = new URLSearchParams({
            report_type: this.state.activeRole || "purchasing",
            export_format: format,
            config_id: this.state.salesBranch || "",
            target_date: this.state.salesDate || "",
            period: this.state.marketingPeriod || "today",
        });
        const url = `/pos_restaurant/sales_report/export?${params.toString()}`;
        const link = document.createElement("a");
        link.href = url;
        link.target = "_blank";
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);

        this.notification.add(
            `Mengunduh laporan format ${format.toUpperCase()}...`,
            { type: "info" }
        );
    }
}

export class RestaurantReconciliationDashboard extends RestaurantManagementDashboard {
    static defaultTab = "reconciliation";
}

export class RestaurantSalesReportsDashboard extends RestaurantManagementDashboard {
    static defaultTab = "sales_reports";
}

registry.category("actions").add("restaurant_management_dashboard", RestaurantManagementDashboard);
registry.category("actions").add("restaurant_reconciliation_dashboard", RestaurantReconciliationDashboard);
registry.category("actions").add("restaurant_sales_reports_dashboard", RestaurantSalesReportsDashboard);
