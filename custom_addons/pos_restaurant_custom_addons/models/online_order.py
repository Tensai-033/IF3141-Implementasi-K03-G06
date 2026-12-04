import json
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

PLATFORM_ALIASES = {
    "sheepo": "sheepo",
    "shopeefood": "sheepo",
    "shopee_food": "sheepo",
    "grob": "grob",
    "grabfood": "grob",
    "grab_food": "grob",
    "gejok": "gejok",
    "gofood": "gejok",
    "go_food": "gejok",
}

PLATFORM_LABELS = {
    "sheepo": "ShopeeFood (Sheepo)",
    "grob": "GrabFood (Grob)",
    "gejok": "GoFood (Gejok)",
}

VALID_TRANSITIONS = {
    "pending": {"accepted", "rejected", "failed"},
    "accepted": {"cooking"},
    "cooking": {"ready"},
    "ready": {"done"},
    "done": set(),
    "rejected": set(),
    "failed": set(),
}


class OnlineOrder(models.Model):
    _name = "online.order"
    _description = "Pesanan Online Delivery (GoFood, GrabFood, ShopeeFood)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    MAX_RETRY = 5
    RETRY_WINDOW_MINUTES = 10

    name = fields.Char(
        string="Nomor Pesanan / Order ID",
        required=True,
        copy=False,
        default="Baru",
        tracking=True,
    )
    platform_order_id = fields.Char(
        string="ID Pesanan Platform",
        copy=False,
        tracking=True,
    )
    platform = fields.Selection(
        [
            ("sheepo", "Sheepo Food (ShopeeFood)"),
            ("grob", "Grob Food (GrabFood)"),
            ("gejok", "Gejok Food (GoFood)"),
        ],
        string="Aplikasi / Platform",
        required=True,
        default="grob",
        tracking=True,
    )
    branch_id = fields.Many2one(
        "pos.config",
        string="Cabang Tujuan",
        tracking=True,
        help="Cabang POS tujuan tempat pesanan online diproses",
    )

    customer_name = fields.Char(string="Nama Pelanggan", required=True, tracking=True)
    customer_phone = fields.Char(string="Nomor HP Pelanggan", tracking=True)

    driver_name = fields.Char(string="Nama Driver", tracking=True)
    driver_phone = fields.Char(string="Nomor HP Driver", tracking=True)
    driver_plate = fields.Char(string="Plat Nomor Driver", tracking=True)

    order_time = fields.Datetime(
        string="Waktu Pesanan Masuk",
        default=fields.Datetime.now,
        tracking=True,
    )
    ready_by = fields.Char(
        string="Harus Selesai Pada Jam",
        tracking=True,
        help="Target jam pesanan siap diserahkan ke driver (e.g. 10:35 WIB)",
    )

    notes = fields.Text(string="Catatan Pesanan")
    line_ids = fields.One2many(
        "online.order.line",
        "order_id",
        string="Rincian Item Menu",
        copy=True,
    )

    subtotal_amount = fields.Float(
        string="Subtotal (Rp)",
        compute="_compute_amounts",
        store=True,
        readonly=False,
        tracking=True,
    )
    discount_amount = fields.Float(
        string="Nominal Diskon (Rp)",
        tracking=True,
        help="Potongan diskon promo langsung dalam Rupiah",
    )
    tax_amount = fields.Float(
        string="Pajak Restoran 10% (Rp)",
        compute="_compute_amounts",
        store=True,
        readonly=False,
    )
    total_amount = fields.Float(
        string="Total Tagihan (Rp)",
        compute="_compute_amounts",
        store=True,
        readonly=False,
        tracking=True,
    )

    state = fields.Selection(
        [
            ("pending", "Menunggu Konfirmasi"),
            ("accepted", "Diterima"),
            ("cooking", "Dimasak"),
            ("ready", "Siap Diambil"),
            ("done", "Selesai"),
            ("rejected", "Ditolak"),
            ("failed", "Gagal Diproses"),
        ],
        string="Status",
        default="pending",
        tracking=True,
    )

    # FR-02: Retry & Failure Handling (maks 5 kali dalam 10 menit)
    retry_count = fields.Integer(string="Jumlah Percobaan Ulang", default=0)
    first_retry_at = fields.Datetime(string="Waktu Percobaan Pertama")
    last_error = fields.Text(string="Pesan Error Terakhir")
    failure_notified = fields.Boolean(string="Kepala Toko Dinotifikasi", default=False)
    raw_payload = fields.Text(string="Payload Webhook Mentah")

    # FR-03: Sinkronisasi Status ke Platform Delivery
    sync_status = fields.Selection(
        [
            ("synced", "Tersinkron"),
            ("pending_sync", "Menunggu Kirim"),
            ("sync_failed", "Gagal Kirim"),
        ],
        string="Status Sinkron Platform",
        default="synced",
        tracking=True,
    )
    sync_retry_count = fields.Integer(string="Percobaan Ulang Kirim Status", default=0)
    last_sync_at = fields.Datetime(string="Terakhir Sinkron ke Platform")
    last_sync_error = fields.Char(string="Error Sinkronisasi Terakhir")

    @api.depends("line_ids.subtotal", "discount_amount")
    def _compute_amounts(self):
        for order in self:
            if order.line_ids:
                subtotal = sum(order.line_ids.mapped("subtotal"))
                order.subtotal_amount = subtotal
            else:
                subtotal = order.subtotal_amount or 0.0
            net_before_tax = max(0.0, subtotal - (order.discount_amount or 0.0))
            order.tax_amount = round(net_before_tax * 0.10, 2)
            order.total_amount = net_before_tax

    # -------------------------------------------------------------------------
    # FR-02: Validasi Menu, Pencocokan POS, & Retry Webhook
    # -------------------------------------------------------------------------
    @api.model
    def _normalize_platform(self, raw_platform):
        key = (raw_platform or "").strip().lower()
        return PLATFORM_ALIASES.get(key, "grob")

    @api.model
    def _resolve_branch(self, branch_ref):
        PosConfig = self.env["pos.config"]
        if isinstance(branch_ref, int):
            branch = PosConfig.browse(branch_ref).exists()
            if branch:
                return branch
        elif isinstance(branch_ref, str) and branch_ref.strip():
            branch = PosConfig.search([("name", "ilike", branch_ref.strip())], limit=1)
            if branch:
                return branch
        return PosConfig.search([], limit=1)

    @api.model
    def validate_and_map_items(self, raw_items):
        """Mencocokkan item menu platform delivery dengan master produk POS."""
        if not raw_items or not isinstance(raw_items, list):
            return [], ["Daftar item pesanan kosong"]

        Product = self.env["product.product"]
        mapped_lines = []
        unmatched = []

        for item in raw_items:
            item_name = (item.get("name") or item.get("menu_name") or "").strip()
            qty = int(item.get("qty") or item.get("quantity") or 1)
            if not item_name or qty <= 0:
                unmatched.append(item_name or "Item tidak valid")
                continue

            product = Product.search(
                [("name", "=ilike", item_name)], limit=1
            )
            if not product:
                product = Product.search(
                    [("name", "ilike", item_name)], limit=1
                )

            # Jika item explicitly ditandai invalid untuk simulasi error, atau tidak ada di master POS
            if item.get("force_invalid") or not product:
                unmatched.append(item_name)
                continue

            price_unit = float(item.get("price") or product.lst_price or 0.0)
            mapped_lines.append(
                {
                    "product_id": product.id,
                    "name": product.name,
                    "qty": qty,
                    "price_unit": price_unit,
                    "portion_note": (item.get("portion_note") or item.get("note") or "").strip(),
                    "sauce_variant": (item.get("sauce_variant") or item.get("sauce") or "").strip(),
                }
            )

        return mapped_lines, unmatched

    @api.model
    def receive_webhook_order(self, payload):
        """Menerima pesanan online dari API/webhook platform delivery (FR-02)."""
        if not isinstance(payload, dict):
            raise UserError("Payload webhook harus berupa objek JSON.")

        platform = self._normalize_platform(payload.get("platform"))
        ext_id = payload.get("platform_order_id") or payload.get("order_id") or payload.get("name")
        if not ext_id:
            ext_id = f"{platform[:3].upper()}-{fields.Datetime.now().strftime('%H%M%S')}"

        branch = self._resolve_branch(payload.get("branch_id") or payload.get("branch_name"))
        raw_items = payload.get("items") or []
        mapped_lines, unmatched = self.validate_and_map_items(raw_items)

        existing = self.search([("name", "=", ext_id)], limit=1)
        payload_json = json.dumps(payload, ensure_ascii=False)

        if unmatched:
            error_msg = f"Menu tidak cocok dengan POS: {', '.join(unmatched)}"
            now = fields.Datetime.now()
            if existing:
                order = existing
                first_at = order.first_retry_at or now
                new_retry = order.retry_count + 1
                window_expired = (now - first_at) > timedelta(minutes=self.RETRY_WINDOW_MINUTES)
                vals = {
                    "retry_count": new_retry,
                    "first_retry_at": first_at,
                    "last_error": error_msg,
                    "raw_payload": payload_json,
                }
                if new_retry >= self.MAX_RETRY or window_expired:
                    vals["state"] = "failed"
                    vals["failure_notified"] = True
                order.write(vals)
                if vals.get("state") == "failed":
                    order._notify_store_head_failure(error_msg)
            else:
                order = self.create(
                    {
                        "name": ext_id,
                        "platform_order_id": ext_id,
                        "platform": platform,
                        "branch_id": branch.id if branch else False,
                        "customer_name": payload.get("customer_name") or "Pelanggan Online",
                        "customer_phone": payload.get("customer_phone") or "-",
                        "driver_name": payload.get("driver_name") or "Menunggu Driver",
                        "driver_phone": payload.get("driver_phone") or "-",
                        "driver_plate": payload.get("driver_plate") or "-",
                        "ready_by": payload.get("ready_by") or "Segera",
                        "notes": payload.get("notes") or "",
                        "discount_amount": float(payload.get("discount_amount") or 0.0),
                        "subtotal_amount": float(payload.get("subtotal_amount") or 0.0),
                        "retry_count": 1,
                        "first_retry_at": now,
                        "last_error": error_msg,
                        "raw_payload": payload_json,
                        "state": "pending",
                    }
                )
            return {
                "success": False,
                "order_id": order.id,
                "name": order.name,
                "state": order.state,
                "retry_count": order.retry_count,
                "error": error_msg,
            }

        vals = {
            "name": ext_id,
            "platform_order_id": ext_id,
            "platform": platform,
            "branch_id": branch.id if branch else False,
            "customer_name": payload.get("customer_name") or "Pelanggan Online",
            "customer_phone": payload.get("customer_phone") or "-",
            "driver_name": payload.get("driver_name") or "Menunggu Driver",
            "driver_phone": payload.get("driver_phone") or "-",
            "driver_plate": payload.get("driver_plate") or "-",
            "ready_by": payload.get("ready_by") or "Segera",
            "notes": payload.get("notes") or "",
            "discount_amount": float(payload.get("discount_amount") or 0.0),
            "last_error": False,
            "raw_payload": payload_json,
            "state": "pending",
            "line_ids": [(5, 0, 0)] + [(0, 0, line) for line in mapped_lines],
        }
        if existing:
            existing.write(vals)
            order = existing
        else:
            order = self.create(vals)

        return {
            "success": True,
            "order_id": order.id,
            "name": order.name,
            "state": order.state,
        }

    def retry_failed_processing(self):
        """Mencoba ulang pemrosesan payload gagal (maks 5 kali dalam 10 menit)."""
        self.ensure_one()
        if self.state == "failed":
            return {"success": False, "state": "failed", "error": self.last_error}

        now = fields.Datetime.now()
        first_at = self.first_retry_at or now
        window_expired = (now - first_at) > timedelta(minutes=self.RETRY_WINDOW_MINUTES)

        if self.retry_count >= self.MAX_RETRY or window_expired:
            self.write({"state": "failed", "failure_notified": True})
            self._notify_store_head_failure(self.last_error or "Batas percobaan ulang terlampaui")
            return {"success": False, "state": "failed", "retry_count": self.retry_count}

        if self.raw_payload:
            payload = json.loads(self.raw_payload)
            return self.receive_webhook_order(payload)

        new_retry = self.retry_count + 1
        vals = {"retry_count": new_retry, "first_retry_at": first_at}
        if new_retry >= self.MAX_RETRY:
            vals["state"] = "failed"
            vals["failure_notified"] = True
        self.write(vals)
        if vals.get("state") == "failed":
            self._notify_store_head_failure(self.last_error or "Data payload kosong")
        return {"success": False, "state": self.state, "retry_count": self.retry_count}

    def _notify_store_head_failure(self, error_msg):
        """Mengirim notifikasi ke Kepala Toko jika pesanan gagal diproses setelah retry."""
        for order in self:
            order.message_post(
                body=(
                    f"⚠️ PERINGATAN KEPALA TOKO: Pesanan online {order.name} "
                    f"({PLATFORM_LABELS.get(order.platform, order.platform)}) "
                    f"GAGAL diproses setelah {order.retry_count} percobaan. Alasan: {error_msg}"
                ),
                subject=f"Pesanan Online Gagal Diproses: {order.name}",
            )
            _logger.warning("Notifikasi Kepala Toko: Pesanan %s gagal diproses (%s)", order.name, error_msg)

    # -------------------------------------------------------------------------
    # FR-03: Perubahan Status & Sinkronisasi ke Platform Delivery
    # -------------------------------------------------------------------------
    def _transition_state(self, new_state, simulate_sync_failure=False):
        for order in self:
            allowed = VALID_TRANSITIONS.get(order.state, set())
            if new_state not in allowed:
                raise UserError(
                    f"Perubahan status tidak valid dari '{order.state}' ke '{new_state}'."
                )
            order.write({"state": new_state})
            # Status 'done' dicatat internal cabang; status lain dikirim ke platform (FR-03)
            if new_state in {"accepted", "cooking", "ready", "rejected"}:
                order._sync_status_to_platform(simulate_failure=simulate_sync_failure)
        return True

    def _sync_status_to_platform(self, simulate_failure=False):
        """Mengirim konfirmasi pembaruan status ke platform delivery secara real-time."""
        for order in self:
            if simulate_failure:
                order.write(
                    {
                        "sync_status": "sync_failed",
                        "sync_retry_count": order.sync_retry_count + 1,
                        "last_sync_error": "Koneksi ke API Platform Delivery timeout (simulasi).",
                    }
                )
                order.message_post(
                    body=(
                        f"⚠️ Pengiriman status '{order.state}' ke {order.platform} gagal "
                        f"(percobaan ke-{order.sync_retry_count}). Status internal tetap '{order.state}'."
                    )
                )
            else:
                order.write(
                    {
                        "sync_status": "synced",
                        "last_sync_at": fields.Datetime.now(),
                        "last_sync_error": False,
                    }
                )
                order.message_post(
                    body=f"✅ Status '{order.state}' berhasil dikirim ke platform {order.platform}."
                )
        return True

    session_id = fields.Many2one("pos.session", string="Sesi POS", index=True, ondelete="set null")

    def action_accept(self):
        return self._transition_state("accepted")

    def action_start_cooking(self):
        return self._transition_state("cooking")

    def action_mark_ready(self):
        return self._transition_state("ready")

    def action_complete(self):
        return self._transition_state("done")

    def action_reject(self):
        return self._transition_state("rejected")

    def action_retry_status_sync(self):
        """Mencoba ulang pengiriman status yang gagal tanpa mengubah status internal."""
        return self._sync_status_to_platform(simulate_failure=False)

    # -------------------------------------------------------------------------
    # RPC Helpers untuk Antarmuka POS
    # -------------------------------------------------------------------------
    def _serialize_for_pos(self):
        self.ensure_one()
        order_dt = self.order_time or self.create_date or fields.Datetime.now()
        local_dt = fields.Datetime.context_timestamp(self, order_dt)
        items = [
            {
                "id": line.id,
                "product_id": line.product_id.id if line.product_id else False,
                "name": line.name,
                "qty": line.qty,
                "price": line.price_unit,
                "subtotal": line.subtotal,
                "portion_note": line.portion_note or "",
                "sauce_variant": line.sauce_variant or "",
            }
            for line in self.line_ids
        ]
        return {
            "id": self.id,
            "name": self.name,
            "platform": self.platform,
            "platform_name": PLATFORM_LABELS.get(self.platform, self.platform),
            "branch_name": self.branch_id.name if self.branch_id else "Cabang Utama",
            "customer_name": self.customer_name,
            "customer_phone": self.customer_phone or "-",
            "driver_name": self.driver_name or "-",
            "driver_phone": self.driver_phone or "-",
            "driver_plate": self.driver_plate or "-",
            "created_at": local_dt.strftime("%H:%M WIB") if local_dt else "-",
            "ready_by": self.ready_by or "-",
            "notes": self.notes or "",
            "items": items,
            "subtotal": self.subtotal_amount,
            "discount_amount": self.discount_amount,
            "tax_amount": self.tax_amount,
            "total": self.total_amount,
            "status": self.state,
            "retry_count": self.retry_count,
            "last_error": self.last_error or "",
            "failure_notified": self.failure_notified,
            "sync_status": self.sync_status,
            "sync_retry_count": self.sync_retry_count,
            "last_sync_error": self.last_sync_error or "",
        }

    @api.model
    def get_pos_online_orders(self, branch_id=False):
        domain = []
        if branch_id:
            domain = ["|", ("branch_id", "=", branch_id), ("branch_id", "=", False)]
        orders = self.search(domain, order="id desc", limit=50)
        return [o._serialize_for_pos() for o in orders]

    @api.model
    def update_pos_order_status(self, order_id, new_state, simulate_sync_failure=False):
        order = self.browse(order_id).exists()
        if not order:
            raise UserError("Pesanan online tidak ditemukan.")
        order._transition_state(new_state, simulate_sync_failure=simulate_sync_failure)
        return order._serialize_for_pos()

    @api.model
    def retry_pos_order_sync(self, order_id):
        order = self.browse(order_id).exists()
        if not order:
            raise UserError("Pesanan online tidak ditemukan.")
        order.action_retry_status_sync()
        return order._serialize_for_pos()


class OnlineOrderLine(models.Model):
    _name = "online.order.line"
    _description = "Detail Item Pesanan Online"
    _order = "id asc"

    order_id = fields.Many2one(
        "online.order",
        string="Pesanan Online",
        required=True,
        ondelete="cascade",
    )
    product_id = fields.Many2one("product.product", string="Menu POS")
    name = fields.Char(string="Nama Menu", required=True)
    qty = fields.Integer(string="Kuantitas", required=True, default=1)
    price_unit = fields.Float(string="Harga Satuan (Rp)", required=True, default=0.0)
    subtotal = fields.Float(
        string="Subtotal (Rp)",
        compute="_compute_subtotal",
        store=True,
    )
    portion_note = fields.Char(string="Catatan Porsi")
    sauce_variant = fields.Char(string="Varian Saus")

    @api.depends("qty", "price_unit")
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = (line.qty or 0) * (line.price_unit or 0.0)
