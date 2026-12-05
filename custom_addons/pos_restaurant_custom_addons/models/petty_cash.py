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
    
    # Kategori dinamis merujuk ke model restaurant.petty.cash.category (F-11)
    category = fields.Selection(
        selection="_selection_categories",
        string="Kategori Keperluan",
        required=True,
        tracking=True,
    )
    category_id = fields.Many2one(
        "restaurant.petty.cash.category",
        string="Referensi Kategori",
        compute="_compute_category_id",
        store=True,
        readonly=False,
        tracking=True,
    )
    branch_id = fields.Many2one(
        "pos.config",
        related="session_id.config_id",
        store=True,
        string="Cabang",
        index=True,
    )

    notes = fields.Text(string="Catatan Keperluan", required=True, tracking=True, help="Deskripsi detail untuk apa uang kas kecil digunakan")
    
    receipt_image = fields.Binary(string="Foto Bukti Struk/Nota", attachment=True)
    receipt_filename = fields.Char(string="Nama File Foto")
    
    cashier_id = fields.Many2one("res.users", string="Dicatat Oleh (Kepala Toko)", default=lambda self: self.env.user, tracking=True)
    session_id = fields.Many2one(
        "pos.session", string="Sesi PoS Terkait", index=True, ondelete="cascade"
    )

    @api.model
    def _selection_categories(self):
        from .restaurant_configuration import DEFAULT_PETTY_CASH_CATEGORIES

        default_pairs = [(code, label) for code, label, _seq in DEFAULT_PETTY_CASH_CATEGORIES]
        self.env.cr.execute("SELECT to_regclass('public.restaurant_petty_cash_category')")
        if not self.env.cr.fetchone()[0]:
            return default_pairs
        self.env.cr.execute(
            "SELECT code, name FROM restaurant_petty_cash_category WHERE active = TRUE ORDER BY sequence ASC, id ASC"
        )
        rows = self.env.cr.fetchall()
        return [(code, name) for code, name in rows] if rows else default_pairs

    @api.depends("category")
    def _compute_category_id(self):
        Category = self.env["restaurant.petty.cash.category"]
        Category._ensure_default_categories()
        code_map = {
            c.code: c.id
            for c in Category.sudo().with_context(active_test=False).search([])
        }
        for record in self:
            record.category_id = code_map.get(record.category) or False

    @api.constrains("amount", "notes", "category")
    def _check_expense_values(self):
        Category = self.env["restaurant.petty.cash.category"]
        Category._ensure_default_categories()
        valid_codes = set(Category.sudo().search([("active", "=", True)]).mapped("code"))
        for record in self:
            if record.amount <= 0:
                raise ValidationError(_("Nominal petty cash harus lebih besar dari Rp 0."))
            if not record.notes or not record.notes.strip():
                raise ValidationError(_("Catatan keperluan wajib diisi."))
            if record.category not in valid_codes:
                raise ValidationError(
                    _("Kategori petty cash tidak termasuk daftar kategori yang sah.")
                )

    @api.model
    def create_from_pos(self, values):
        """Create a petty-cash entry from the POS and return its display data.

        The POS uses this method instead of writing the model directly so the
        required proof upload and session ownership are validated server-side.
        """
        values = dict(values or {})
        if not values.get("receipt_image"):
            raise ValidationError(_("Foto bukti struk/nota wajib diunggah."))
        Category = self.env["restaurant.petty.cash.category"]
        Category._ensure_default_categories()
        valid_codes = set(Category.sudo().search([("active", "=", True)]).mapped("code"))
        if values.get("category") not in valid_codes:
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
        cat_label = self.category_id.name if self.category_id else self.category
        return {
            "id": self.id,
            "name": self.name,
            "time": fields.Datetime.context_timestamp(self, self.date).strftime("%H:%M WIB"),
            "date": fields.Datetime.context_timestamp(self, self.date).strftime("%d %b %Y"),
            "category": cat_label,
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
