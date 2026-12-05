import math
import re

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

DEFAULT_PETTY_CASH_CATEGORIES = [
    ("kitchen", "Bahan Baku & Dapur Darurat (Bumbu, Es Batu, Sayur)", 10),
    ("gas_lpg", "Gas LPG & Listrik Operasional", 20),
    ("hygiene", "Kebersihan & Sanitasi Toko (Sabun, Plastik Sampah)", 30),
    ("galon_konsumsi", "Konsumsi Karyawan & Air Galon", 40),
    ("store", "Perlengkapan Toko / Kasir (Kertas Struk, ATK, Baterai)", 50),
    ("maintenance", "Perbaikan & Servis Alat Restoran", 60),
    ("transport", "Transportasi & Kurir Pengambilan Bahan", 70),
    ("other", "Keperluan Mendesak Lain-lain", 80),
]

TOLERANCE_PARAM_KEY = "pos_restaurant_custom_addons.tolerance_limit"
DEFAULT_TOLERANCE_LIMIT = 50000.0

ROLE_GROUP_MAP = {
    "kasir": (
        "Kru Dapur (Kasir)",
        [
            "base.group_user",
            "point_of_sale.group_pos_user",
            "pos_restaurant_custom_addons.group_online_order_user",
        ],
    ),
    "kepala_toko": (
        "Kepala Toko",
        [
            "base.group_user",
            "point_of_sale.group_pos_manager",
            "pos_restaurant_custom_addons.group_restaurant_kepala_toko",
        ],
    ),
    "finance": (
        "Finance",
        [
            "base.group_user",
            "pos_restaurant_custom_addons.group_restaurant_finance",
        ],
    ),
    "purchasing": (
        "Purchasing",
        [
            "base.group_user",
            "pos_restaurant_custom_addons.group_restaurant_purchasing",
        ],
    ),
    "marketing": (
        "Marketing Manager",
        [
            "base.group_user",
            "pos_restaurant_custom_addons.group_restaurant_marketing",
        ],
    ),
    "gm": (
        "General Manager",
        [
            "base.group_user",
            "pos_restaurant_custom_addons.group_restaurant_gm",
        ],
    ),
    "admin": (
        "Admin Sistem Restoran",
        [
            "base.group_user",
            "point_of_sale.group_pos_manager",
            "pos_restaurant_custom_addons.group_online_order_manager",
        ],
    ),
}

ROLE_ALIAS_MAP = {
    "kasir": "kasir",
    "kasir cabang": "kasir",
    "kru dapur (kasir)": "kasir",
    "kepala_toko": "kepala_toko",
    "kepala toko": "kepala_toko",
    "finance": "finance",
    "finance & rekonsiliasi": "finance",
    "purchasing": "purchasing",
    "purchasing & logistik": "purchasing",
    "marketing": "marketing",
    "marketing manager": "marketing",
    "gm": "gm",
    "general manager": "gm",
    "admin": "admin",
    "admin sistem": "admin",
    "admin sistem restoran": "admin",
    "admin sistem & kepala toko": "admin",
}

LOGIN_REGEX = re.compile(r"^[a-z0-9._@-]+$")


class RestaurantPettyCashCategory(models.Model):
    _name = "restaurant.petty.cash.category"
    _description = "Kategori Pengeluaran Kas Kecil Sah (F-11)"
    _order = "sequence asc, id asc"

    _sql_constraints = [
        ("code_unique", "unique(code)", "Kode kategori kas kecil harus unik."),
    ]

    name = fields.Char(string="Nama Kategori", required=True)
    code = fields.Char(string="Kode Kategori", required=True, index=True)
    sequence = fields.Integer(string="Urutan", default=100)
    active = fields.Boolean(string="Aktif", default=True)

    @api.model
    def _ensure_default_categories(self):
        existing_codes = set(
            self.sudo().with_context(active_test=False).search([]).mapped("code")
        )
        to_create = []
        for code, label, seq in DEFAULT_PETTY_CASH_CATEGORIES:
            if code not in existing_codes:
                to_create.append({"code": code, "name": label, "sequence": seq, "active": True})
        if to_create:
            self.sudo().create(to_create)

    @api.model
    def get_active_categories(self):
        self._ensure_default_categories()
        categories = self.sudo().search([("active", "=", True)], order="sequence asc, id asc")
        return [
            {
                "id": cat.id,
                "key": cat.code,
                "label": cat.name,
            }
            for cat in categories
        ]

    @api.model
    def _generate_unique_code(self, name):
        base_slug = re.sub(r"[^a-z0-9]+", "_", (name or "").strip().lower()).strip("_") or "cat"
        base_slug = base_slug[:40]
        candidate = base_slug
        suffix = 1
        while self.sudo().with_context(active_test=False).search_count([("code", "=", candidate)]):
            suffix += 1
            candidate = f"{base_slug}_{suffix}"
        return candidate


class RestaurantConfigAuditLog(models.Model):
    _name = "restaurant.config.audit.log"
    _description = "Log Audit Perubahan Konfigurasi Restoran (F-11)"
    _order = "timestamp desc, id desc"

    timestamp = fields.Datetime(
        string="Waktu Perubahan",
        default=fields.Datetime.now,
        required=True,
        readonly=True,
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Pengguna",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
    )
    user_login = fields.Char(string="ID Pengguna", required=True, readonly=True)
    section = fields.Char(string="Bagian Konfigurasi", required=True, readonly=True)
    branch = fields.Char(
        string="Cabang Terkait",
        default="Semua Cabang",
        required=True,
        readonly=True,
    )
    description = fields.Text(string="Rincian Perubahan", required=True, readonly=True)
    status = fields.Char(
        string="Status",
        default="Diterapkan Aktif",
        required=True,
        readonly=True,
    )

    def write(self, vals):
        raise AccessError(
            _("Log audit perubahan bersifat permanen dan tidak dapat diubah.")
        )

    def unlink(self):
        raise AccessError(
            _("Log audit perubahan bersifat permanen dan tidak dapat dihapus.")
        )

    @api.model
    def record_change(self, section, description, branch="Semua Cabang", status="Diterapkan Aktif"):
        user = self.env.user
        return self.sudo().create(
            {
                "timestamp": fields.Datetime.now(),
                "user_id": user.id,
                "user_login": user.login or user.name,
                "section": section,
                "branch": branch or "Semua Cabang",
                "description": description,
                "status": status,
            }
        )

    def _to_display_dict(self):
        self.ensure_one()
        local_dt = fields.Datetime.context_timestamp(self, self.timestamp)
        return {
            "id": self.id,
            "timestamp": local_dt.strftime("%d %b %Y, %H:%M WIB") if local_dt else "-",
            "user": self.user_login,
            "section": self.section,
            "branch": self.branch,
            "description": self.description,
            "status": self.status,
        }


class RestaurantConfiguration(models.AbstractModel):
    _name = "restaurant.configuration"
    _description = "Layanan Konfigurasi, Hak Akses, & Audit Log Restoran (F-11)"

    @api.model
    def get_configured_tolerance_limit(self):
        raw = self.env["ir.config_parameter"].sudo().get_param(
            TOLERANCE_PARAM_KEY, default=str(DEFAULT_TOLERANCE_LIMIT)
        )
        try:
            val = float(raw)
            return val if math.isfinite(val) and val >= 0 else DEFAULT_TOLERANCE_LIMIT
        except (TypeError, ValueError):
            return DEFAULT_TOLERANCE_LIMIT

    @api.model
    def _require_section_access(self, section):
        profile = self.env["res.users"].get_restaurant_access_profile()
        allowed = profile.get("allowed_config_sections") or []
        if section not in allowed:
            raise AccessError(
                _(
                    "Akses ditolak. Peran '%s' tidak memiliki wewenang untuk bagian '%s'."
                )
                % (profile.get("role_label") or self.env.user.name, section)
            )
        return profile

    @api.model
    def _format_rupiah(self, amount):
        try:
            num = int(round(float(amount)))
        except (TypeError, ValueError):
            num = 0
        return "Rp " + f"{num:,}".replace(",", ".")

    @api.model
    def get_configuration_data(self):
        profile = self.env["res.users"].get_restaurant_access_profile()
        allowed = profile.get("allowed_config_sections") or []
        if not allowed:
            raise AccessError(
                _(
                    "Akses ditolak. Peran '%s' tidak memiliki wewenang mengakses Konfigurasi & Hak Akses."
                )
                % (profile.get("role_label") or self.env.user.name)
            )

        petty_categories = self.env["restaurant.petty.cash.category"].get_active_categories()
        tolerance_limit = self.get_configured_tolerance_limit()

        # Daftar cabang POS nyata dari database
        configs = self.env["pos.config"].sudo().search([], order="id asc")
        branch_names = ["Semua Cabang"] + [c.name for c in configs]
        user_branches = [
            {"id": c.id, "name": c.name} for c in configs
        ]

        # Daftar kategori menu POS (hanya kategori aktif yang dipakai POS Restoran / bukan demo)
        demo_categ_ids = (
            self.env["ir.model.data"]
            .sudo()
            .search(
                [
                    ("module", "!=", "pos_restaurant_custom_addons"),
                    ("model", "=", "pos.category"),
                ]
            )
            .mapped("res_id")
        )
        pos_categories = self.env["pos.category"].sudo().search(
            [("id", "not in", demo_categ_ids)], order="sequence asc, name asc"
        )
        menu_category_names = [c.name for c in pos_categories] or ["Ala Carte", "Combo", "Extra"]

        # Daftar produk/menu aktif di POS
        products = self.env["product.template"].sudo().search(
            [("available_in_pos", "=", True)], order="id desc", limit=200
        )
        menu_items = [
            {
                "id": prod.id,
                "name": prod.name,
                "category": prod.pos_categ_ids[:1].name or "Umum",
                "price": prod.list_price,
                "branches": "Semua Cabang",
                "status": "Aktif" if prod.active else "Nonaktif",
            }
            for prod in products
        ]

        # Daftar akun pengguna internal dengan peran restoran
        restaurant_group_xmlids = [
            "pos_restaurant_custom_addons.group_online_order_user",
            "pos_restaurant_custom_addons.group_restaurant_kepala_toko",
            "pos_restaurant_custom_addons.group_restaurant_finance",
            "pos_restaurant_custom_addons.group_restaurant_gm",
            "pos_restaurant_custom_addons.group_restaurant_purchasing",
            "pos_restaurant_custom_addons.group_restaurant_marketing",
            "pos_restaurant_custom_addons.group_online_order_manager",
        ]
        group_ids = [
            self.env.ref(xid).id
            for xid in restaurant_group_xmlids
            if self.env.ref(xid, raise_if_not_found=False)
        ]
        users = self.env["res.users"].sudo().search(
            [("share", "=", False), ("groups_id", "in", group_ids)],
            order="id asc",
        )
        users_list = []
        for u in users:
            u_profile = self.env["res.users"].with_user(u).get_restaurant_access_profile()
            users_list.append(
                {
                    "id": u.id,
                    "name": u.name,
                    "login": u.login,
                    "role": u_profile.get("role_label") or "-",
                    "branch": u.restaurant_branch_id.name if u.restaurant_branch_id else "Semua Cabang",
                    "status": "Aktif" if u.active else "Nonaktif",
                }
            )

        # Log audit persisten
        logs = self.env["restaurant.config.audit.log"].sudo().search(
            [], order="timestamp desc, id desc", limit=200
        )
        audit_logs = [log._to_display_dict() for log in logs]

        return {
            "tolerance_limit": tolerance_limit,
            "menu_items": menu_items,
            "users_list": users_list,
            "petty_categories": petty_categories,
            "audit_logs": audit_logs,
            "branches": branch_names,
            "user_branches": user_branches,
            "menu_categories": menu_category_names,
        }

    @api.model
    def save_menu_item(self, values):
        self._require_section_access("menu_prices")
        values = dict(values or {})
        name = (values.get("name") or "").strip()
        if not name:
            raise ValidationError(_("Nama menu tidak boleh kosong!"))

        try:
            price = float(values.get("price"))
        except (TypeError, ValueError) as err:
            raise ValidationError(_("Harga menu harus berupa angka yang valid!")) from err

        if not math.isfinite(price) or price <= 0:
            raise ValidationError(_("Harga menu harus lebih besar dari Rp 0!"))

        category_name = (values.get("category") or "").strip() or "Umum"
        branches = (values.get("branches") or "Semua Cabang").strip() or "Semua Cabang"

        pos_categ = self.env["pos.category"].sudo().search(
            [("name", "=ilike", category_name)], limit=1
        )
        if not pos_categ and category_name:
            pos_categ = self.env["pos.category"].sudo().create({"name": category_name})
        if pos_categ:
            resto_configs = self.env["pos.config"].sudo().search(
                [("module_pos_restaurant", "=", True), ("limit_categories", "=", True)]
            )
            for cfg in resto_configs:
                if pos_categ not in cfg.iface_available_categ_ids:
                    cfg.write({"iface_available_categ_ids": [(4, pos_categ.id)]})

        existing = self.env["product.template"].sudo().search(
            [("name", "=ilike", name), ("available_in_pos", "=", True)], limit=1
        )
        if existing:
            old_price = existing.list_price
            write_vals = {"list_price": price}
            if pos_categ:
                write_vals["pos_categ_ids"] = [(6, 0, [pos_categ.id])]
            existing.write(write_vals)
            product = existing
            action_desc = (
                f'Pembaruan harga menu "{product.name}" dari '
                f"{self._format_rupiah(old_price)} menjadi {self._format_rupiah(price)}"
            )
            action_type = "updated"
        else:
            create_vals = {
                "name": name,
                "list_price": price,
                "detailed_type": "consu",
                "available_in_pos": True,
                "taxes_id": [(5, 0, 0)],
            }
            if pos_categ:
                create_vals["pos_categ_ids"] = [(6, 0, [pos_categ.id])]
            product = self.env["product.template"].sudo().create(create_vals)
            action_desc = (
                f'Penambahan menu baru "{product.name}" seharga {self._format_rupiah(price)}'
            )
            action_type = "created"

        log = self.env["restaurant.config.audit.log"].record_change(
            section="Menu & Harga",
            description=action_desc,
            branch=branches,
        )

        return {
            "action": action_type,
            "item": {
                "id": product.id,
                "name": product.name,
                "category": product.pos_categ_ids[:1].name or category_name,
                "price": product.list_price,
                "branches": branches,
                "status": "Aktif",
            },
            "audit_log": log._to_display_dict(),
        }

    @api.model
    def create_user_account(self, values):
        self._require_section_access("users")
        values = dict(values or {})
        name = (values.get("name") or "").strip()
        login = (values.get("login") or "").strip().lower()
        password = values.get("password") or ""
        role_raw = (values.get("role") or "kasir").strip().lower()
        branch_id = values.get("branch_id")

        if not name or not login:
            raise ValidationError(_("Nama dan ID login pengguna wajib diisi!"))
        if not LOGIN_REGEX.match(login):
            raise ValidationError(
                _(
                    "ID login hanya boleh berisi huruf kecil, angka, titik (.), garis bawah (_), tanda hubung (-), atau @ tanpa spasi."
                )
            )
        if len(password) < 6:
            raise ValidationError(_("Password minimal terdiri dari 6 karakter!"))

        duplicate = self.env["res.users"].sudo().with_context(active_test=False).search(
            [("login", "=ilike", login)], limit=1
        )
        if duplicate:
            raise ValidationError(
                _("ID login '%s' sudah terdaftar. Gunakan ID login lain.") % login
            )

        role_key = ROLE_ALIAS_MAP.get(role_raw)
        if not role_key or role_key not in ROLE_GROUP_MAP:
            raise ValidationError(_("Peran pengguna tidak valid."))

        role_label, group_xmlids = ROLE_GROUP_MAP[role_key]
        group_ids = [self.env.ref(xid).id for xid in group_xmlids]

        branch = False
        branch_label = "Semua Cabang"
        if branch_id:
            branch = self.env["pos.config"].sudo().browse(int(branch_id)).exists()
            if not branch:
                raise ValidationError(_("Cabang penempatan tidak ditemukan."))
            branch_label = branch.name

        new_user = self.env["res.users"].sudo().create(
            {
                "name": name,
                "login": login,
                "password": password,
                "email": f"{login}@roastedbargroup.local",
                "groups_id": [(6, 0, group_ids)],
                "restaurant_branch_id": branch.id if branch else False,
            }
        )

        log = self.env["restaurant.config.audit.log"].record_change(
            section="Akun Pengguna",
            description=f'Pembuatan akun pengguna baru "{new_user.name}" (Login: {new_user.login}, Peran: {role_label})',
            branch=branch_label,
        )

        return {
            "user": {
                "id": new_user.id,
                "name": new_user.name,
                "login": new_user.login,
                "role": role_label,
                "branch": branch_label,
                "status": "Aktif",
            },
            "audit_log": log._to_display_dict(),
        }

    @api.model
    def add_petty_cash_category(self, category_name):
        self._require_section_access("petty_categories")
        name = (category_name or "").strip()
        if not name:
            raise ValidationError(_("Nama kategori kas kecil tidak boleh kosong!"))

        Category = self.env["restaurant.petty.cash.category"]
        Category._ensure_default_categories()

        duplicate = Category.sudo().with_context(active_test=False).search(
            [("name", "=ilike", name)], limit=1
        )
        if duplicate:
            raise ValidationError(
                _("Kategori kas kecil '%s' sudah terdaftar!") % duplicate.name
            )

        code = Category._generate_unique_code(name)
        new_cat = Category.sudo().create(
            {
                "name": name,
                "code": code,
                "active": True,
            }
        )

        log = self.env["restaurant.config.audit.log"].record_change(
            section="Kategori Kas Kecil",
            description=f'Penambahan kategori pengeluaran kas kecil "{new_cat.name}"',
            branch="Semua Cabang",
        )

        return {
            "category": {
                "id": new_cat.id,
                "key": new_cat.code,
                "label": new_cat.name,
            },
            "audit_log": log._to_display_dict(),
        }

    @api.model
    def update_tolerance_limit(self, limit):
        self._require_section_access("tolerance_limit")
        try:
            tol_num = float(limit)
        except (TypeError, ValueError) as err:
            raise ValidationError(_("Batas toleransi harus berupa angka positif!")) from err

        if not math.isfinite(tol_num) or tol_num < 0:
            raise ValidationError(_("Batas toleransi harus berupa angka positif!"))

        current_limit = self.get_configured_tolerance_limit()
        if tol_num == current_limit:
            return {
                "tolerance_limit": tol_num,
                "changed": False,
                "audit_log": None,
            }

        self.env["ir.config_parameter"].sudo().set_param(TOLERANCE_PARAM_KEY, str(tol_num))
        log = self.env["restaurant.config.audit.log"].record_change(
            section="Batas Toleransi",
            description=(
                f"Pembaruan batas toleransi selisih rekonsiliasi dari "
                f"{self._format_rupiah(current_limit)} menjadi {self._format_rupiah(tol_num)}"
            ),
            branch="Semua Cabang",
        )

        return {
            "tolerance_limit": tol_num,
            "changed": True,
            "audit_log": log._to_display_dict(),
        }
