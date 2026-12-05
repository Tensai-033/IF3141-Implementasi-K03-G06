from odoo import _, api, fields, models
from odoo.exceptions import AccessError

ROLE_DEFINITIONS = {
    "finance": {
        "label": "Finance",
        "config_sections": ["petty_categories", "tolerance_limit", "audit_log"],
        "sales_reports": [],
        "can_access_reconciliation": True,
        "can_access_petty_cash": True,
        "can_access_daily_report": True,
        "can_access_online_orders": True,
    },
    "gm": {
        "label": "General Manager",
        "config_sections": ["petty_categories", "tolerance_limit", "audit_log"],
        "sales_reports": ["gm"],
        "can_access_reconciliation": False,
        "can_access_petty_cash": False,
        "can_access_daily_report": False,
        "can_access_online_orders": False,
    },
    "purchasing": {
        "label": "Purchasing",
        "config_sections": [],
        "sales_reports": ["purchasing"],
        "can_access_reconciliation": False,
        "can_access_petty_cash": False,
        "can_access_daily_report": False,
        "can_access_online_orders": False,
    },
    "marketing": {
        "label": "Marketing Manager",
        "config_sections": [],
        "sales_reports": ["marketing"],
        "can_access_reconciliation": False,
        "can_access_petty_cash": False,
        "can_access_daily_report": False,
        "can_access_online_orders": False,
    },
    "kepala_toko": {
        "label": "Kepala Toko",
        "config_sections": [],
        "sales_reports": [],
        "can_access_reconciliation": False,
        "can_access_petty_cash": True,
        "can_access_daily_report": True,
        "can_access_online_orders": True,
    },
    "kasir": {
        "label": "Kru Dapur (Kasir)",
        "config_sections": [],
        "sales_reports": [],
        "can_access_reconciliation": False,
        "can_access_petty_cash": False,
        "can_access_daily_report": False,
        "can_access_online_orders": True,
    },
    "admin": {
        "label": "Admin Sistem",
        "config_sections": ["menu_prices", "users", "audit_log"],
        "sales_reports": [],
        "can_access_reconciliation": False,
        "can_access_petty_cash": True,
        "can_access_daily_report": False,
        "can_access_online_orders": True,
    },
}

CONFIG_SECTION_ORDER = [
    "menu_prices",
    "users",
    "petty_categories",
    "tolerance_limit",
    "audit_log",
]

SALES_REPORT_ORDER = ["purchasing", "marketing", "gm"]


class ResUsers(models.Model):
    """Ekstensi model pengguna Odoo untuk otorisasi 7 peran internal restoran (Milestone 4)."""

    _inherit = "res.users"

    restaurant_branch_id = fields.Many2one(
        "pos.config",
        string="Cabang Penempatan Restoran",
        help="Kosongkan untuk akses seluruh cabang (Kantor Pusat / Manajemen).",
    )

    @api.model
    def get_restaurant_access_profile(self):
        """Mengembalikan profil login aktif beserta gabungan (union) wewenang dari 7 peran restoran.

        Sistem tidak mengenal peran guest; akun tanpa salah satu dari 7 peran
        operasional restoran akan ditolak dengan AccessError.
        """
        user = self.env.user

        active_roles = []
        if user.has_group("pos_restaurant_custom_addons.group_restaurant_finance"):
            active_roles.append("finance")
        if user.has_group("pos_restaurant_custom_addons.group_restaurant_gm"):
            active_roles.append("gm")
        if user.has_group("pos_restaurant_custom_addons.group_restaurant_purchasing"):
            active_roles.append("purchasing")
        if user.has_group("pos_restaurant_custom_addons.group_restaurant_marketing"):
            active_roles.append("marketing")

        has_kepala_toko = user.has_group(
            "pos_restaurant_custom_addons.group_restaurant_kepala_toko"
        )
        has_kasir = user.has_group(
            "pos_restaurant_custom_addons.group_online_order_user"
        )
        if has_kepala_toko:
            active_roles.append("kepala_toko")
        elif has_kasir:
            active_roles.append("kasir")

        if user.has_group(
            "pos_restaurant_custom_addons.group_online_order_manager"
        ) or user.has_group("base.group_system"):
            active_roles.append("admin")

        if not active_roles:
            raise AccessError(
                _(
                    "Akun '%s' tidak memiliki peran operasional restoran yang sah. "
                    "Hubungi Admin Sistem Restoran untuk penugasan hak akses."
                )
                % (user.login or user.name)
            )

        # Union wewenang dari seluruh peran aktif agar tidak terjadi role shadowing
        allowed_config_set = set()
        allowed_sales_set = set()
        can_recon = False
        can_petty = False
        can_daily = False
        can_online = False
        labels = []

        for role_key in active_roles:
            defn = ROLE_DEFINITIONS[role_key]
            labels.append(defn["label"])
            allowed_config_set.update(defn["config_sections"])
            allowed_sales_set.update(defn["sales_reports"])
            can_recon = can_recon or defn["can_access_reconciliation"]
            can_petty = can_petty or defn["can_access_petty_cash"]
            can_daily = can_daily or defn["can_access_daily_report"]
            can_online = can_online or defn["can_access_online_orders"]

        allowed_config_sections = [
            sec for sec in CONFIG_SECTION_ORDER if sec in allowed_config_set
        ]
        allowed_sales_reports = [
            rep for rep in SALES_REPORT_ORDER if rep in allowed_sales_set
        ]

        return {
            "id": user.id,
            "name": user.name,
            "login": user.login,
            "role": active_roles[0],
            "roles": active_roles,
            "role_label": ", ".join(labels),
            "branch_id": user.restaurant_branch_id.id or False,
            "branch_name": user.restaurant_branch_id.name or "Semua Cabang",
            "allowed_config_sections": allowed_config_sections,
            "allowed_sales_reports": allowed_sales_reports,
            "can_access_configuration": bool(allowed_config_sections),
            "can_access_reconciliation": can_recon,
            "can_access_petty_cash": can_petty,
            "can_access_daily_report": can_daily,
            "can_access_online_orders": can_online,
        }
