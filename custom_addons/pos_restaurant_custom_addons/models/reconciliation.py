from datetime import datetime, time, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class RestaurantDailyReconciliation(models.Model):
    _name = "restaurant.daily.reconciliation"
    _description = "Rekonsiliasi Harian Cabang"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    _sql_constraints = [
        (
            "config_date_unique",
            "unique(config_id, date)",
            "Rekonsiliasi harian untuk cabang dan tanggal ini sudah ada.",
        ),
    ]

    name = fields.Char(
        string="Referensi Rekonsiliasi",
        required=True,
        copy=False,
        default="RECON/NEW",
        tracking=True,
    )
    config_id = fields.Many2one(
        "pos.config",
        string="Cabang Restoran",
        required=True,
        index=True,
        ondelete="cascade",
        tracking=True,
    )
    date = fields.Date(
        string="Tanggal Operasional",
        required=True,
        default=fields.Date.context_today,
        index=True,
        tracking=True,
    )
    closing_id = fields.Many2one(
        "restaurant.cash.closing",
        string="Penutupan Kasir",
        ondelete="set null",
        tracking=True,
    )
    cash_sales_system = fields.Float(string="Penjualan Tunai POS (Rp)", default=0.0)
    cash_physical = fields.Float(string="Kas Fisik Laci (Rp)", default=0.0)
    cash_deposit = fields.Float(string="Setoran Tunai Bank (Rp)", default=0.0)
    non_cash_sales_system = fields.Float(string="Penjualan Non-Tunai POS (Rp)", default=0.0)
    edc_settlement = fields.Float(string="Batch Settlement EDC/QRIS (Rp)", default=0.0)
    bank_mutation = fields.Float(string="Mutasi Bank Non-Tunai (Rp)", default=0.0)

    cash_diff = fields.Float(
        string="Selisih Tunai (Rp)",
        compute="_compute_reconciliation_status",
        store=True,
    )
    non_cash_diff = fields.Float(
        string="Selisih Non-Tunai (Rp)",
        compute="_compute_reconciliation_status",
        store=True,
    )
    total_diff = fields.Float(
        string="Total Selisih (Rp)",
        compute="_compute_reconciliation_status",
        store=True,
    )
    tolerance_limit = fields.Float(
        string="Batas Toleransi Selisih (Rp)",
        default=50000.0,
        tracking=True,
    )
    exceeds_tolerance = fields.Boolean(
        string="Penanda Selisih (Melewati Toleransi)",
        compute="_compute_reconciliation_status",
        store=True,
        tracking=True,
    )
    state = fields.Selection(
        [
            ("not_closed", "Belum Ditutup"),
            ("matched", "Sesuai"),
            ("within_tolerance", "Dalam Batas Toleransi"),
            ("exceeds", "Melewati Batas Toleransi"),
        ],
        string="Status Rekonsiliasi",
        compute="_compute_reconciliation_status",
        store=True,
        tracking=True,
    )
    is_verified = fields.Boolean(
        string="Terverifikasi Finance",
        default=False,
        tracking=True,
    )
    verified_by = fields.Many2one(
        "res.users",
        string="Diverifikasi Oleh",
        tracking=True,
    )
    verified_at = fields.Datetime(string="Waktu Verifikasi", tracking=True)
    bank_transfer_proof_name = fields.Char(string="Lampiran Bukti Transfer Bank")
    reconciled_at = fields.Datetime(
        string="Waktu Rekonsiliasi",
        default=fields.Datetime.now,
    )
    notes = fields.Text(string="Catatan Rekonsiliasi")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "RECON/NEW") == "RECON/NEW":
                date_str = str(vals.get("date") or fields.Date.context_today(self))
                config_id = vals.get("config_id") or 0
                vals["name"] = f"RECON/{date_str}/{config_id}"
        return super().create(vals_list)

    @api.depends(
        "closing_id",
        "closing_id.state",
        "cash_sales_system",
        "cash_physical",
        "non_cash_sales_system",
        "edc_settlement",
        "tolerance_limit",
    )
    def _compute_reconciliation_status(self):
        for rec in self:
            rec.cash_diff = (rec.cash_sales_system or 0.0) - (rec.cash_physical or 0.0)
            rec.non_cash_diff = (rec.non_cash_sales_system or 0.0) - (rec.edc_settlement or 0.0)
            rec.total_diff = abs(rec.cash_diff) + abs(rec.non_cash_diff)
            limit = rec.tolerance_limit if rec.tolerance_limit is not None else 50000.0
            rec.exceeds_tolerance = rec.total_diff > limit

            if not rec.closing_id or rec.closing_id.state != "completed":
                rec.state = "not_closed"
            elif rec.exceeds_tolerance:
                rec.state = "exceeds"
            elif rec.total_diff > 0:
                rec.state = "within_tolerance"
            else:
                rec.state = "matched"

    def calculate_cash_difference(self):
        self.ensure_one()
        return (self.cash_sales_system or 0.0) - (self.cash_physical or 0.0)

    def calculate_non_cash_difference(self):
        self.ensure_one()
        return (self.non_cash_sales_system or 0.0) - (self.edc_settlement or 0.0)

    def flag_if_exceeds(self, tolerance=None):
        self.ensure_one()
        limit = self.tolerance_limit if tolerance is None else float(tolerance)
        return (abs(self.calculate_cash_difference()) + abs(self.calculate_non_cash_difference())) > limit

    def has_difference_flag(self):
        self.ensure_one()
        return bool(self.exceeds_tolerance)

    @api.model
    def _check_finance_access(self):
        user = self.env.user
        is_allowed = (
            user.has_group("pos_restaurant_custom_addons.group_restaurant_finance")
            or user.has_group("pos_restaurant_custom_addons.group_online_order_manager")
            or user.has_group("base.group_system")
        )
        if not is_allowed:
            raise AccessError(
                _("Akses ditolak. Fitur Rekonsiliasi Harian khusus untuk peran Finance.")
            )

    @api.model
    def _parse_date(self, target_date):
        if not target_date:
            return fields.Date.context_today(self)
        if isinstance(target_date, str):
            return fields.Date.to_date(target_date)
        return target_date

    @api.model
    def _date_bounds(self, target_date):
        d = self._parse_date(target_date)
        start_dt = datetime.combine(d, time.min)
        end_dt = start_dt + timedelta(days=1)
        return start_dt, end_dt

    @api.model
    def is_branch_closed(self, config_id, target_date=None):
        d = self._parse_date(target_date)
        closing = self.env["restaurant.cash.closing"].sudo().search(
            [
                ("config_id", "=", config_id),
                ("date", "=", d),
                ("state", "=", "completed"),
            ],
            limit=1,
        )
        return bool(closing)

    @api.model
    def get_cash_sales(self, config_id, target_date=None):
        start_dt, end_dt = self._date_bounds(target_date)
        payments = self.env["pos.payment"].sudo().search(
            [
                ("pos_order_id.config_id", "=", config_id),
                ("pos_order_id.state", "in", ["paid", "done", "invoiced"]),
                ("pos_order_id.date_order", ">=", start_dt),
                ("pos_order_id.date_order", "<", end_dt),
                ("payment_method_id.is_cash_count", "=", True),
            ]
        )
        return sum(payments.mapped("amount"))

    @api.model
    def get_non_cash_sales(self, config_id, target_date=None):
        start_dt, end_dt = self._date_bounds(target_date)
        payments = self.env["pos.payment"].sudo().search(
            [
                ("pos_order_id.config_id", "=", config_id),
                ("pos_order_id.state", "in", ["paid", "done", "invoiced"]),
                ("pos_order_id.date_order", ">=", start_dt),
                ("pos_order_id.date_order", "<", end_dt),
                ("payment_method_id.is_cash_count", "=", False),
            ]
        )
        pos_non_cash = sum(payments.mapped("amount"))

        online_orders = self.env["online.order"].sudo().search(
            [
                ("branch_id", "=", config_id),
                ("state", "in", ["accepted", "cooking", "ready", "done"]),
                ("order_time", ">=", start_dt),
                ("order_time", "<", end_dt),
            ]
        )
        return pos_non_cash + sum(online_orders.mapped("total_amount"))

    @api.model
    def run_reconciliation(
        self,
        config_id,
        target_date=None,
        tolerance_limit=None,
        edc_settlement=None,
        bank_mutation=None,
    ):
        d = self._parse_date(target_date)
        config = self.env["pos.config"].sudo().browse(int(config_id)).exists()
        if not config:
            raise UserError(_("Cabang POS tidak ditemukan."))

        closing = self.env["restaurant.cash.closing"].sudo().search(
            [
                ("config_id", "=", config.id),
                ("date", "=", d),
                ("state", "=", "completed"),
            ],
            limit=1,
        )
        if not closing:
            return None

        cash_sales = self.get_cash_sales(config.id, d)
        non_cash_sales = self.get_non_cash_sales(config.id, d)
        opening_cash = closing.session_id.cash_register_balance_start or 0.0
        cash_physical = max(0.0, (closing.counted_cash or 0.0) - opening_cash)
        cash_deposit = cash_physical

        existing = self.sudo().search([("config_id", "=", config.id), ("date", "=", d)], limit=1)
        resolved_edc = (
            float(edc_settlement)
            if edc_settlement is not None
            else (existing.edc_settlement if existing else non_cash_sales)
        )
        resolved_mutation = (
            float(bank_mutation)
            if bank_mutation is not None
            else (existing.bank_mutation if existing else resolved_edc)
        )
        default_tol = self.env["restaurant.configuration"].get_configured_tolerance_limit()
        resolved_tolerance = (
            float(tolerance_limit)
            if tolerance_limit is not None
            else (existing.tolerance_limit if existing else default_tol)
        )

        vals = {
            "config_id": config.id,
            "date": d,
            "closing_id": closing.id,
            "cash_sales_system": cash_sales,
            "cash_physical": cash_physical,
            "cash_deposit": cash_deposit,
            "non_cash_sales_system": non_cash_sales,
            "edc_settlement": resolved_edc,
            "bank_mutation": resolved_mutation,
            "tolerance_limit": resolved_tolerance,
            "bank_transfer_proof_name": closing.deposit_proof_filename or "bukti_setoran_bank.jpg",
            "reconciled_at": fields.Datetime.now(),
        }
        if existing:
            existing.write(vals)
            return existing
        return self.sudo().create(vals)

    @api.model
    def get_reconciliation_dashboard_data(self, config_id=None, target_date=None, tolerance_limit=None):
        self._check_finance_access()
        configured_tolerance = self.env["restaurant.configuration"].get_configured_tolerance_limit()
        effective_tolerance = (
            float(tolerance_limit) if tolerance_limit is not None else configured_tolerance
        )
        d = self._parse_date(target_date)
        configs = self.env["pos.config"].sudo().search([], order="id asc")
        branches = []
        for cfg in configs:
            closed = self.is_branch_closed(cfg.id, d)
            branches.append(
                {
                    "id": cfg.id,
                    "name": cfg.name,
                    "is_closed": closed,
                }
            )

        selected_id = int(config_id) if config_id else (configs[:1].id if configs else False)
        selected_data = None
        if selected_id:
            cfg = self.env["pos.config"].sudo().browse(selected_id).exists()
            if cfg:
                rec = self.sudo().search([("config_id", "=", cfg.id), ("date", "=", d)], limit=1)
                if not rec and self.is_branch_closed(cfg.id, d):
                    rec = self.sudo().run_reconciliation(cfg.id, d, tolerance_limit=effective_tolerance)

                if rec:
                    if tolerance_limit is not None and float(tolerance_limit) != rec.tolerance_limit:
                        rec.write({"tolerance_limit": float(tolerance_limit)})
                    closing = rec.closing_id
                    closed_at_str = "-"
                    if closing and closing.closed_at:
                        local_dt = fields.Datetime.context_timestamp(self, closing.closed_at)
                        closed_at_str = local_dt.strftime("%H:%M WIB")
                    status_labels = {
                        "not_closed": "Belum Ditutup",
                        "matched": "Sesuai",
                        "within_tolerance": "Dalam Batas Toleransi",
                        "exceeds": "Melewati Batas Toleransi",
                    }
                    selected_data = {
                        "id": rec.id,
                        "config_id": cfg.id,
                        "name": cfg.name,
                        "is_closed": rec.state != "not_closed",
                        "closing_time": closed_at_str,
                        "closed_by": closing.closed_by.name if closing and closing.closed_by else "-",
                        "bank_transfer_proof": rec.bank_transfer_proof_name or (closing.deposit_proof_filename if closing else "-"),
                        "cash_sales_system": rec.cash_sales_system,
                        "cash_physical": rec.cash_physical,
                        "cash_deposit": rec.cash_deposit,
                        "non_cash_sales_system": rec.non_cash_sales_system,
                        "edc_settlement": rec.edc_settlement,
                        "bank_mutation": rec.bank_mutation,
                        "cash_diff": rec.cash_diff,
                        "non_cash_diff": rec.non_cash_diff,
                        "total_diff": rec.total_diff,
                        "tolerance_limit": rec.tolerance_limit,
                        "exceeds_tolerance": rec.exceeds_tolerance,
                        "status": rec.state,
                        "status_label": status_labels.get(rec.state, rec.state),
                        "is_verified": rec.is_verified,
                        "verified_by": rec.verified_by.name if rec.verified_by else "",
                    }
                else:
                    cash_sales = self.get_cash_sales(cfg.id, d)
                    non_cash_sales = self.get_non_cash_sales(cfg.id, d)
                    selected_data = {
                        "id": False,
                        "config_id": cfg.id,
                        "name": cfg.name,
                        "is_closed": False,
                        "closing_time": "-",
                        "closed_by": "-",
                        "bank_transfer_proof": None,
                        "cash_sales_system": cash_sales,
                        "cash_physical": 0.0,
                        "cash_deposit": 0.0,
                        "non_cash_sales_system": non_cash_sales,
                        "edc_settlement": 0.0,
                        "bank_mutation": 0.0,
                        "cash_diff": 0.0,
                        "non_cash_diff": 0.0,
                        "total_diff": 0.0,
                        "tolerance_limit": effective_tolerance,
                        "exceeds_tolerance": False,
                        "status": "not_closed",
                        "status_label": "Belum Ditutup",
                        "is_verified": False,
                        "verified_by": "",
                    }

        return {
            "date": str(d),
            "branches": branches,
            "selected_config_id": selected_id,
            "configured_tolerance": configured_tolerance,
            "reconciliation": selected_data,
        }

    @api.model
    def confirm_reconciliation(self, config_id, target_date=None, tolerance_limit=None, notes=""):
        self._check_finance_access()
        configured_tolerance = self.env["restaurant.configuration"].get_configured_tolerance_limit()
        effective_tolerance = (
            float(tolerance_limit) if tolerance_limit is not None else configured_tolerance
        )
        d = self._parse_date(target_date)
        rec = self.sudo().search([("config_id", "=", int(config_id)), ("date", "=", d)], limit=1)
        if not rec:
            rec = self.sudo().run_reconciliation(config_id, d, tolerance_limit=tolerance_limit)
        if not rec or rec.state == "not_closed":
            raise UserError(_("Cabang belum menyelesaikan penutupan kasir pada tanggal ini."))

        vals = {
            "is_verified": True,
            "verified_by": self.env.user.id,
            "verified_at": fields.Datetime.now(),
        }
        if tolerance_limit is not None:
            vals["tolerance_limit"] = float(tolerance_limit)
        if notes:
            vals["notes"] = notes
        rec.write(vals)
        rec.message_post(
            body=_("Rekonsiliasi harian diverifikasi oleh %s (Total selisih: Rp %s).")
            % (self.env.user.name, f"{rec.total_diff:,.0f}")
        )
        return {
            "successful": True,
            "id": rec.id,
            "is_verified": True,
            "verified_by": self.env.user.name,
        }
