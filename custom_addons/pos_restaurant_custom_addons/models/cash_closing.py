import base64
import binascii
import os
import re
from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

ALLOWED_PROOF_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
DEPOSIT_PROOF_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "uploads", "deposit_proofs")
)


class RestaurantCashClosing(models.Model):
    _name = "restaurant.cash.closing"
    _description = "Penutupan Kasir Cabang"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    _sql_constraints = [
        ("session_unique", "unique(session_id)", "Sesi POS hanya dapat ditutup satu kali."),
    ]

    name = fields.Char(
        string="Referensi Penutupan", required=True, copy=False, default="CLOSE/NEW", tracking=True
    )
    session_id = fields.Many2one(
        "pos.session", string="Sesi POS", required=True, index=True, ondelete="cascade", tracking=True
    )
    config_id = fields.Many2one(related="session_id.config_id", store=True, string="Cabang", index=True)
    date = fields.Date(string="Tanggal Operasional", required=True, default=fields.Date.context_today)
    counted_cash = fields.Float(string="Kas Fisik Terhitung (Rp)", required=True, tracking=True)
    deposit_proof = fields.Binary(string="Bukti Setoran / Transfer", attachment=True)
    deposit_proof_filename = fields.Char(string="Nama File Bukti")
    deposit_proof_path = fields.Char(string="Lokasi File di Repository", readonly=True)
    closing_note = fields.Text(string="Catatan Penutupan")
    state = fields.Selection(
        [("pending", "Menunggu Penutupan POS"), ("completed", "Selesai")],
        string="Status",
        default="pending",
        required=True,
        tracking=True,
    )
    closed_by = fields.Many2one("res.users", string="Ditutup Oleh", default=lambda self: self.env.user, tracking=True)
    closed_at = fields.Datetime(string="Waktu Penutupan", tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "CLOSE/NEW") == "CLOSE/NEW":
                vals["name"] = "CLOSE/%s" % (vals.get("session_id") or "NEW")
            if vals.get("deposit_proof") and not self.env.context.get("skip_proof_store"):
                stored_filename, rel_path = self._validate_and_store_deposit_proof(
                    vals["deposit_proof"],
                    vals.get("deposit_proof_filename"),
                    vals.get("session_id"),
                )
                vals["deposit_proof_filename"] = stored_filename
                vals["deposit_proof_path"] = rel_path
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("deposit_proof") and not self.env.context.get("skip_proof_store"):
            vals = dict(vals)
            session_id = vals.get("session_id") or (self[:1].session_id.id if self else None)
            filename = vals.get("deposit_proof_filename") or (
                self[:1].deposit_proof_filename if self else None
            )
            stored_filename, rel_path = self._validate_and_store_deposit_proof(
                vals["deposit_proof"],
                filename,
                session_id,
            )
            vals["deposit_proof_filename"] = stored_filename
            vals["deposit_proof_path"] = rel_path
        return super().write(vals)

    @api.constrains("counted_cash")
    def _check_counted_cash(self):
        for record in self:
            if record.counted_cash < 0:
                raise ValidationError(_("Kas fisik terhitung tidak boleh negatif."))

    @api.model
    def _session(self, session_id):
        session = self.env["pos.session"].browse(session_id).exists()
        if not session:
            raise UserError(_("Sesi POS tidak ditemukan."))
        return session

    @api.model
    def _check_prerequisites(self, session):
        # Draft orders are still waiting for payment/confirmation and must be
        # resolved before the cashier can close the shift.
        pending_orders = self.env["pos.order"].search_count([
            ("session_id", "=", session.id),
            ("state", "=", "draft"),
        ])
        pending_online = self.env["online.order"].search_count([
            ("session_id", "=", session.id),
            ("state", "=", "pending"),
        ])
        if pending_orders or pending_online:
            raise UserError(
                _(
                    "Penutupan ditolak. Selesaikan %s pesanan POS dan %s pesanan online "
                    "yang masih tertunda terlebih dahulu."
                )
                % (pending_orders, pending_online)
            )

    @api.model
    def _detect_proof_extension(self, raw_bytes):
        """Validasi magic bytes agar hanya menerima file PDF atau gambar."""
        if raw_bytes.startswith(b"%PDF-"):
            return ".pdf"
        if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            return ".png"
        if raw_bytes.startswith(b"\xff\xd8\xff"):
            return ".jpg"
        if raw_bytes.startswith((b"GIF87a", b"GIF89a")):
            return ".gif"
        if len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
            return ".webp"
        if raw_bytes.startswith(b"BM"):
            return ".bmp"
        return None

    @api.model
    def _validate_and_store_deposit_proof(self, deposit_proof_b64, filename, session_id):
        if isinstance(deposit_proof_b64, str):
            raw_b64 = deposit_proof_b64.split(",", 1)[-1].strip()
        elif isinstance(deposit_proof_b64, bytes):
            raw_b64 = deposit_proof_b64
        else:
            raise ValidationError(_("Format bukti transfer tidak valid."))

        try:
            raw_bytes = base64.b64decode(raw_b64, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ValidationError(_("Data file bukti transfer tidak valid.")) from error

        detected_ext = self._detect_proof_extension(raw_bytes)
        if not detected_ext:
            raise ValidationError(
                _(
                    "Bukti transfer hanya menerima file PDF atau gambar "
                    "(PNG, JPG, JPEG, WEBP, GIF, BMP)."
                )
            )

        base_name = os.path.basename((filename or "").strip())
        stem, ext = os.path.splitext(base_name)
        ext_lower = ext.lower()
        if ext_lower and ext_lower not in ALLOWED_PROOF_EXTENSIONS:
            raise ValidationError(
                _(
                    "Ekstensi file '%s' tidak didukung. Hanya file PDF dan gambar "
                    "(PNG, JPG, JPEG, WEBP, GIF, BMP) yang diperbolehkan."
                )
                % ext_lower
            )

        final_ext = ext_lower or detected_ext
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-") or "bukti_transfer"
        timestamp = fields.Datetime.now().strftime("%Y%m%d_%H%M%S")
        stored_filename = f"session_{session_id or 'na'}_{timestamp}_{safe_stem}{final_ext}"

        os.makedirs(DEPOSIT_PROOF_DIR, exist_ok=True)
        abs_path = os.path.join(DEPOSIT_PROOF_DIR, stored_filename)
        with open(abs_path, "wb") as proof_file:
            proof_file.write(raw_bytes)

        rel_path = f"uploads/deposit_proofs/{stored_filename}"
        return stored_filename, rel_path

    @api.model
    def save_closing(self, session_id, values=None):
        values = dict(values or {})
        session = self._session(session_id)
        self._check_prerequisites(session)
        if not values.get("deposit_proof"):
            raise ValidationError(_("Bukti setoran atau transfer wajib diunggah."))
        try:
            counted_cash = float(values.get("counted_cash", 0))
        except (TypeError, ValueError) as error:
            raise ValidationError(_("Nominal kas fisik tidak valid.")) from error
        if counted_cash < 0:
            raise ValidationError(_("Kas fisik terhitung tidak boleh negatif."))

        stored_filename, rel_path = self._validate_and_store_deposit_proof(
            values["deposit_proof"],
            values.get("deposit_proof_filename"),
            session.id,
        )

        closing = self.search([("session_id", "=", session.id)], limit=1)
        closing_values = {
            "session_id": session.id,
            "date": fields.Date.context_today(self),
            "counted_cash": counted_cash,
            "deposit_proof": values["deposit_proof"],
            "deposit_proof_filename": stored_filename,
            "deposit_proof_path": rel_path,
            "closing_note": values.get("closing_note"),
            "closed_by": self.env.user.id,
            "state": "pending",
        }
        if closing:
            if closing.state == "completed":
                raise UserError(_("Sesi POS ini sudah ditutup."))
            closing.with_context(skip_proof_store=True).write(closing_values)
        else:
            closing = self.with_context(skip_proof_store=True).create(closing_values)
        return {
            "successful": True,
            "id": closing.id,
            "name": closing.name,
            "deposit_proof_path": rel_path,
        }

    @api.model
    def complete_closing(self, session_id):
        session = self._session(session_id)
        if session.state not in ("closed", "closing_control"):
            raise UserError(_("Sesi POS belum berhasil ditutup oleh proses standar Odoo."))
        closing = self.search([("session_id", "=", session.id)], limit=1)
        if not closing:
            raise UserError(_("Data penutupan belum disimpan."))
        closing.write({"state": "completed", "closed_at": fields.Datetime.now()})
        if session.config_id:
            self.env["restaurant.daily.reconciliation"].sudo().run_reconciliation(
                session.config_id.id, closing.date
            )
        return {"successful": True, "closing_id": closing.id}

    @api.model
    def get_session_choices(self, config_id=None, current_session_id=None):
        domain = []
        if config_id:
            domain.append(("config_id", "=", config_id))
        sessions = self.env["pos.session"].search(domain, order="id desc", limit=20)
        if current_session_id and current_session_id not in sessions.ids:
            current = self.env["pos.session"].browse(current_session_id).exists()
            sessions = current | sessions
        choices = []
        for session in sessions:
            closing = self.search([("session_id", "=", session.id)], limit=1)
            start = session.start_at and fields.Datetime.context_timestamp(self, session.start_at)
            stop = session.stop_at and fields.Datetime.context_timestamp(self, session.stop_at)
            date_text = start.strftime("%d %b %Y") if start else "Hari Ini"
            if start and stop:
                label = "%s - %s" % (start.strftime("%H:%M"), stop.strftime("%H:%M"))
            else:
                label = "Shift Berjalan" if session.state != "closed" else "Sesi Ditutup"
            choices.append({
                "id": session.id,
                "name": session.name,
                "label": "%s (%s)" % (label, date_text),
                "date": date_text,
                "is_active": session.state != "closed",
                "closing_completed": bool(closing and closing.state == "completed"),
            })
        return {"sessions": choices}

    @api.model
    def get_daily_report(self, session_id):
        session = self._session(session_id)
        closing = self.search([("session_id", "=", session.id), ("state", "=", "completed")], limit=1)
        orders = self.env["pos.order"].search([
            ("session_id", "=", session.id),
            ("state", "in", ["paid", "done", "invoiced"]),
        ], order="id")
        groups = defaultdict(lambda: {"name": "", "items": [], "total": 0.0, "qty": 0.0})
        total_store_sales = 0.0
        total_store_qty = 0.0
        for order in orders:
            for line in order.lines:
                category = line.product_id.pos_categ_ids[:1].name or "Food & Drinks"
                group = groups[category]
                group["name"] = category
                qty = line.qty or 0.0
                amount = line.price_subtotal_incl or line.price_subtotal or 0.0
                group["qty"] += qty
                group["total"] += amount
                group["items"].append({
                    "name": line.full_product_name or line.product_id.display_name,
                    "qty": qty,
                    "total": amount,
                })
                total_store_qty += qty
                total_store_sales += amount

        online_orders = self.env["online.order"].search([
            ("session_id", "=", session.id),
            ("state", "=", "accepted"),
        ], order="id")
        online_values = []
        total_online = 0.0
        total_discounts = 0.0
        for order in online_orders:
            total_online += order.total_amount or 0.0
            total_discounts += order.discount_amount or 0.0
            online_values.append({
                "id": order.name,
                "platform": dict(order._fields["platform"].selection).get(order.platform, order.platform),
                "customer": order.customer_name,
                "driver": order.driver_name or "-",
                "items": "-",
                "total": order.total_amount or 0.0,
                "discount": order.discount_amount or 0.0,
                "time": fields.Datetime.context_timestamp(self, order.create_date).strftime("%H:%M WIB"),
            })

        petty_values = []
        if closing:
            petty_values = [record._pos_display_values() for record in self.env["restaurant.petty.cash"].search([
                ("session_id", "=", session.id),
            ], order="date,id")]
        petty_total = sum(record["amount"] for record in petty_values)

        payments = defaultdict(float)
        payments_model = self.env["pos.payment"]
        if orders:
            for payment in payments_model.search([("pos_order_id", "in", orders.ids)]):
                payments[payment.payment_method_id.name] += payment.amount

        return {
            "session_id": session.id,
            "session_name": session.name,
            "company_name": session.company_id.name,
            "cashier_name": self.env.user.name,
            "closing_completed": bool(closing),
            "sales_groups": list(groups.values()),
            "online_orders": online_values,
            "petty_cash": petty_values,
            "payments": [{"name": name, "total": total} for name, total in payments.items()],
            "total_store_sales": total_store_sales,
            "total_store_qty": total_store_qty,
            "total_online": total_online,
            "total_discounts": total_discounts,
            "discount_count": len([order for order in online_orders if order.discount_amount]),
            "petty_total": petty_total,
            "gross_sales": total_store_sales + total_online,
            "net_revenue": total_store_sales + total_online - petty_total,
            "transaction_count": len(orders) + len(online_orders),
            "counted_cash": closing.counted_cash if closing else 0.0,
        }

    @api.model
    def get_session_petty_cash(self, session_id):
        session = self._session(session_id)
        records = self.env["restaurant.petty.cash"].search([
            ("session_id", "=", session.id),
        ], order="date desc,id desc")
        return [record._pos_display_values() for record in records]
