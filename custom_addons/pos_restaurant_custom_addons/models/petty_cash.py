from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

class RestaurantPettyCash(models.Model):
    _name = "restaurant.petty.cash"
    _description = "Pencatatan Kas Kecil (Petty Cash) Toko"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(string="No. Bukti Kas Kecil", required=True, copy=False, default="PC/NEW", tracking=True)
    date = fields.Datetime(string="Waktu Pengeluaran", default=fields.Datetime.now, required=True, tracking=True)
    
    amount = fields.Float(string="Nominal Pengeluaran (Rp)", required=True, tracking=True)
    
    # Daftar Kategori yang Sah (Valid Categories)
    category = fields.Selection([
        ("kitchen", "Bahan Baku & Dapur Darurat (Bumbu, Es Batu, Sayur)"),
        ("gas_lpg", "Gas LPG & Listrik Operasional"),
        ("hygiene", "Kebersihan & Sanitasi Toko (Sabun, Plastik Sampah)"),
        ("galon_konsumsi", "Konsumsi Karyawan & Air Galon"),
        ("store", "Perlengkapan Toko / Kasir (Kertas Struk, ATK, Baterai)"),
        ("maintenance", "Perbaikan & Servis Alat Restoran"),
        ("transport", "Transportasi & Kurir Pengambilan Bahan"),
        ("other", "Keperluan Mendesak Lain-lain"),
    ], string="Kategori Keperluan", required=True, tracking=True)

    notes = fields.Text(string="Catatan Keperluan", required=True, tracking=True, help="Deskripsi detail untuk apa uang kas kecil digunakan")
    
    receipt_image = fields.Binary(string="Foto Bukti Struk/Nota", attachment=True)
    receipt_filename = fields.Char(string="Nama File Foto")
    
    cashier_id = fields.Many2one("res.users", string="Dicatat Oleh (Kepala Toko)", default=lambda self: self.env.user, tracking=True)
    session_id = fields.Many2one(
        "pos.session", string="Sesi PoS Terkait", index=True, ondelete="cascade"
    )

    @api.constrains("amount", "notes")
    def _check_expense_values(self):
        for record in self:
            if record.amount <= 0:
                raise ValidationError(_("Nominal petty cash harus lebih besar dari Rp 0."))
            if not record.notes or not record.notes.strip():
                raise ValidationError(_("Catatan keperluan wajib diisi."))

    @api.model
    def create_from_pos(self, values):
        """Create a petty-cash entry from the POS and return its display data.

        The POS uses this method instead of writing the model directly so the
        required proof upload and session ownership are validated server-side.
        """
        values = dict(values or {})
        if not values.get("receipt_image"):
            raise ValidationError(_("Foto bukti struk/nota wajib diunggah."))
        category_keys = {key for key, _label in self._fields["category"].selection}
        if values.get("category") not in category_keys:
            raise ValidationError(_("Kategori petty cash tidak termasuk daftar kategori yang sah."))
        session_id = values.get("session_id")
        if not session_id:
            raise ValidationError(_("Petty cash harus terkait dengan sesi POS."))
        session = self.env["pos.session"].browse(session_id).exists()
        if not session:
            raise ValidationError(_("Sesi POS tidak ditemukan."))

        record = self.create({
            "date": values.get("date") or fields.Datetime.now(),
            "amount": values.get("amount"),
            "category": values.get("category"),
            "notes": values.get("notes"),
            "receipt_image": values.get("receipt_image"),
            "receipt_filename": values.get("receipt_filename"),
            "cashier_id": self.env.user.id,
            "session_id": session.id,
        })
        return record._pos_display_values()

    def _pos_display_values(self):
        self.ensure_one()
        return {
            "id": self.id,
            "name": self.name,
            "time": fields.Datetime.context_timestamp(self, self.date).strftime("%H:%M WIB"),
            "date": fields.Datetime.context_timestamp(self, self.date).strftime("%d %b %Y"),
            "category": dict(self._fields["category"].selection).get(self.category, self.category),
            "category_key": self.category,
            "amount": self.amount,
            "notes": self.notes,
            "cashier_id": self.cashier_id.id,
            "cashier": self.cashier_id.name,
            "has_receipt": bool(self.receipt_image),
        }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "PC/NEW") == "PC/NEW":
                date_str = fields.Date.today().strftime("%Y%m%d")
                count = self.search_count([("date", ">=", fields.Date.today())]) + 1
                vals["name"] = f"PC/{date_str}/{count:03d}"
        return super().create(vals_list)
