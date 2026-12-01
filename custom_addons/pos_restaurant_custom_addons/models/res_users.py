from odoo import api, models


class ResUsers(models.Model):
    """Ekstensi model pengguna Odoo untuk otorisasi peran & profil akses restoran."""

    _inherit = "res.users"

    @api.model
    def get_restaurant_access_profile(self):
        """Mengembalikan profil login aktif beserta peran & wewenang modul restoran.

        Digunakan sebagai kontrak backend saat frontend dashboard/POS memeriksa
        identitas pengguna yang sedang login dan hak akses konfigurasi.
        """
        user = self.env.user
        is_admin = user.has_group("base.group_system")
        is_manager = user.has_group(
            "pos_restaurant_custom_addons.group_online_order_manager"
        )
        is_finance = user.has_group(
            "pos_restaurant_custom_addons.group_restaurant_finance"
        )

        if is_admin:
            role = "admin"
            allowed_sections = ["menu_prices", "users", "audit_log"]
        elif is_manager:
            role = "gm"
            allowed_sections = ["petty_categories", "tolerance_limit", "audit_log"]
        elif is_finance:
            role = "finance"
            allowed_sections = ["petty_categories", "tolerance_limit", "audit_log"]
        else:
            role = "cashier"
            allowed_sections = []

        return {
            "id": user.id,
            "name": user.name,
            "login": user.login,
            "role": role,
            "allowed_config_sections": allowed_sections,
            "can_access_configuration": bool(allowed_sections),
        }
