from odoo import api, fields, models
from odoo.exceptions import UserError


class PosPrintJob(models.Model):
    _name = "pos.print.job"
    _description = "Log Pencetakan Kitchen Ticket & Struk Pembayaran (F-05)"
    _order = "id desc"

    name = fields.Char(string="Referensi Cetak", required=True, default="PRT/NEW")
    order_ref = fields.Char(string="Nomor Order", required=True)
    order_source = fields.Selection(
        [("pos", "Pesanan Gerai"), ("online", "Pesanan Online")],
        string="Sumber Pesanan",
        default="pos",
        required=True,
    )
    online_order_id = fields.Many2one("online.order", string="Pesanan Online", ondelete="set null")
    document_type = fields.Selection(
        [
            ("kitchen_ticket", "Kitchen Ticket"),
            ("receipt", "Struk Pembayaran"),
        ],
        string="Jenis Dokumen",
        required=True,
        default="kitchen_ticket",
    )
    connection_type = fields.Selection(
        [("bluetooth", "Bluetooth"), ("lan", "LAN / Ethernet")],
        string="Koneksi Thermal Printer",
        default="lan",
        required=True,
    )
    state = fields.Selection(
        [("printed", "Berhasil Dicetak"), ("failed", "Gagal Cetak")],
        string="Status Cetak",
        default="printed",
        required=True,
    )
    reprint_count = fields.Integer(string="Jumlah Cetak Ulang", default=0)
    document_content = fields.Text(string="Isi Dokumen Thermal")
    error_message = fields.Char(string="Pesan Error Printer")
    printed_at = fields.Datetime(string="Waktu Cetak", default=fields.Datetime.now)
    printed_by = fields.Many2one("res.users", string="Dicetak Oleh", default=lambda self: self.env.user)

    @api.model
    def compose_kitchen_ticket(self, order_data):
        """Menyusun konten teks kitchen ticket (nomor order, waktu, item, qty, varian saus, catatan porsi)."""
        order_ref = order_data.get("order_ref") or order_data.get("name") or "-"
        order_time = order_data.get("order_time") or fields.Datetime.now().strftime("%H:%M WIB")
        location = order_data.get("location") or "Kasir / Gerai"
        customer = order_data.get("customer_name") or "Pelanggan Restoran"
        items = order_data.get("items") or []

        lines = [
            "========================================",
            "         TIKET DAPUR (KITCHEN)          ",
            "========================================",
            f"NO. ORDER : {order_ref}",
            f"JAM ORDER : {order_time}",
            f"LOKASI    : {location}",
            f"PELANGGAN : {customer}",
            "----------------------------------------",
            "QTY  MENU / INSTRUKSI DAPUR",
            "----------------------------------------",
        ]
        total_qty = 0
        for item in items:
            qty = int(item.get("qty") or 1)
            total_qty += qty
            lines.append(f"{qty}x   {item.get('name', '-')}")
            sauce = (item.get("sauce_variant") or "").strip()
            portion = (item.get("portion_note") or item.get("note") or "").strip()
            if sauce:
                lines.append(f"     Saus  : {sauce}")
            if portion:
                lines.append(f"     Porsi : {portion}")
        lines.extend(
            [
                "----------------------------------------",
                f"TOTAL PORSI: {total_qty} Porsi",
                "========================================",
            ]
        )
        return "\n".join(lines)

    @api.model
    def compose_receipt(self, order_data):
        """Menyusun konten struk pembayaran berisi rincian item, metode bayar, pajak 10%, dan total."""
        order_ref = order_data.get("order_ref") or order_data.get("name") or "-"
        order_time = order_data.get("order_time") or fields.Datetime.now().strftime("%H:%M WIB")
        payment_method = order_data.get("payment_method") or "Tunai"
        items = order_data.get("items") or []

        subtotal = float(order_data.get("subtotal") or 0.0)
        if not subtotal and items:
            subtotal = sum(float(i.get("price") or 0.0) * int(i.get("qty") or 1) for i in items)
        discount = float(order_data.get("discount_amount") or 0.0)
        net_base = max(0.0, subtotal - discount)
        tax_amount = float(order_data.get("tax_amount") if order_data.get("tax_amount") is not None else round(net_base * 0.10, 2))
        total_amount = float(order_data.get("total") if order_data.get("total") is not None else (net_base + tax_amount))

        lines = [
            "========================================",
            "        ROASTED BAR GROUP - POS         ",
            "========================================",
            f"NO. ORDER : {order_ref}",
            f"WAKTU     : {order_time}",
            f"BAYAR     : {payment_method}",
            "----------------------------------------",
        ]
        for item in items:
            qty = int(item.get("qty") or 1)
            price = float(item.get("price") or 0.0)
            line_total = qty * price
            lines.append(f"{qty}x {item.get('name', '-')}  Rp {line_total:,.0f}")
        lines.extend(
            [
                "----------------------------------------",
                f"Subtotal           : Rp {subtotal:,.0f}",
                f"Diskon             : Rp {discount:,.0f}",
                f"Pajak Restoran 10% : Rp {tax_amount:,.0f}",
                f"TOTAL BAYAR        : Rp {total_amount:,.0f}",
                "========================================",
                "     TERIMA KASIH ATAS KUNJUNGANNYA     ",
            ]
        )
        return "\n".join(lines)

    @api.model
    def send_to_printer(self, order_data, document_type="kitchen_ticket", connection_type="lan", printer_connected=True):
        """Mengirim dokumen ke thermal printer (Bluetooth/LAN) dan mencatat hasil cetak."""
        content = (
            self.compose_kitchen_ticket(order_data)
            if document_type == "kitchen_ticket"
            else self.compose_receipt(order_data)
        )
        order_ref = order_data.get("order_ref") or order_data.get("name") or "ORD-000"
        seq = self.search_count([]) + 1
        vals = {
            "name": f"PRT/{fields.Date.today().strftime('%Y%m%d')}/{seq:03d}",
            "order_ref": order_ref,
            "order_source": order_data.get("order_source") or "pos",
            "online_order_id": order_data.get("online_order_id") or False,
            "document_type": document_type,
            "connection_type": connection_type,
            "document_content": content,
            "state": "printed" if printer_connected else "failed",
            "error_message": False if printer_connected else f"Thermal printer ({connection_type.upper()}) tidak terhubung / offline.",
        }
        job = self.create(vals)
        return {
            "success": printer_connected,
            "job_id": job.id,
            "name": job.name,
            "state": job.state,
            "error": job.error_message or "",
            "content": content,
        }

    def action_reprint(self, printer_connected=True):
        """Mencetak ulang dokumen apabila terjadi kegagalan cetak (FR-04)."""
        self.ensure_one()
        if not printer_connected:
            self.write(
                {
                    "state": "failed",
                    "error_message": f"Thermal printer ({self.connection_type.upper()}) masih terputus.",
                }
            )
            return {
                "success": False,
                "job_id": self.id,
                "state": "failed",
                "error": self.error_message,
            }
        self.write(
            {
                "state": "printed",
                "reprint_count": self.reprint_count + 1,
                "error_message": False,
                "printed_at": fields.Datetime.now(),
            }
        )
        return {
            "success": True,
            "job_id": self.id,
            "state": "printed",
            "reprint_count": self.reprint_count,
        }
