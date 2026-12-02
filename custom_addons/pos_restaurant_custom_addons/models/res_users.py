from odoo import api, models


class ResUsers(models.Model):
    """Ekstensi model pengguna Odoo untuk otorisasi 7 peran internal restoran (Milestone 4)."""

    _inherit = "res.users"

    @api.model
    def get_restaurant_access_profile(self):
        """Mengembalikan profil login aktif beserta peran & wewenang modul restoran.

        Digunakan oleh Dashboard OWL (Rekonsiliasi, Laporan Penjualan, Konfigurasi)
        dan UI POS (Petty Cash, Laporan Sesi, Pesanan Online) untuk menegakkan
        pemisahan hak akses sesuai dokumen Milestone 4.
        """
        user = self.env.user

        # Cek grup peran spesifik terlebih dahulu sebelum fallback superuser
        is_finance = user.has_group(
            "pos_restaurant_custom_addons.group_restaurant_finance"
        )
        is_gm = user.has_group("pos_restaurant_custom_addons.group_restaurant_gm")
        is_purchasing = user.has_group(
            "pos_restaurant_custom_addons.group_restaurant_purchasing"
        )
        is_marketing = user.has_group(
            "pos_restaurant_custom_addons.group_restaurant_marketing"
        )
        is_kepala_toko = user.has_group(
            "pos_restaurant_custom_addons.group_restaurant_kepala_toko"
        )
        is_kasir = user.has_group("pos_restaurant_custom_addons.group_online_order_user")
        is_admin = user.has_group(
            "pos_restaurant_custom_addons.group_online_order_manager"
        ) or user.has_group("base.group_system")

        if is_finance and not is_admin:
            profile = {
                "role": "finance",
                "role_label": "Finance",
                "allowed_config_sections": [
                    "petty_categories",
                    "tolerance_limit",
                    "audit_log",
                ],
                "allowed_sales_reports": [],
                "can_access_reconciliation": True,
                "can_access_petty_cash": True,
                "can_access_daily_report": True,
                "can_access_online_orders": True,
            }
        elif is_gm and not is_admin:
            profile = {
                "role": "gm",
                "role_label": "General Manager",
                "allowed_config_sections": [
                    "petty_categories",
                    "tolerance_limit",
                    "audit_log",
                ],
                "allowed_sales_reports": ["gm"],
                "can_access_reconciliation": False,
                "can_access_petty_cash": False,
                "can_access_daily_report": False,
                "can_access_online_orders": False,
            }
        elif is_purchasing and not is_admin:
            profile = {
                "role": "purchasing",
                "role_label": "Purchasing",
                "allowed_config_sections": [],
                "allowed_sales_reports": ["purchasing"],
                "can_access_reconciliation": False,
                "can_access_petty_cash": False,
                "can_access_daily_report": False,
                "can_access_online_orders": False,
            }
        elif is_marketing and not is_admin:
            profile = {
                "role": "marketing",
                "role_label": "Marketing Manager",
                "allowed_config_sections": [],
                "allowed_sales_reports": ["marketing"],
                "can_access_reconciliation": False,
                "can_access_petty_cash": False,
                "can_access_daily_report": False,
                "can_access_online_orders": False,
            }
        elif is_kepala_toko and not is_admin:
            profile = {
                "role": "kepala_toko",
                "role_label": "Kepala Toko",
                "allowed_config_sections": [],
                "allowed_sales_reports": [],
                "can_access_reconciliation": False,
                "can_access_petty_cash": True,
                "can_access_daily_report": True,
                "can_access_online_orders": True,
            }
        elif is_kasir and not is_admin:
            profile = {
                "role": "kasir",
                "role_label": "Kru Dapur (Kasir)",
                "allowed_config_sections": [],
                "allowed_sales_reports": [],
                "can_access_reconciliation": False,
                "can_access_petty_cash": False,
                "can_access_daily_report": False,
                "can_access_online_orders": True,
            }
        elif is_admin:
            profile = {
                "role": "admin",
                "role_label": "Admin Sistem",
                "allowed_config_sections": ["menu_prices", "users", "audit_log"],
                "allowed_sales_reports": [],
                "can_access_reconciliation": False,
                "can_access_petty_cash": True,
                "can_access_daily_report": False,
                "can_access_online_orders": True,
            }
        else:
            profile = {
                "role": "guest",
                "role_label": "Tanpa Peran Restoran",
                "allowed_config_sections": [],
                "allowed_sales_reports": [],
                "can_access_reconciliation": False,
                "can_access_petty_cash": False,
                "can_access_daily_report": False,
                "can_access_online_orders": False,
            }

        return {
            "id": user.id,
            "name": user.name,
            "login": user.login,
            "can_access_configuration": bool(profile["allowed_config_sections"]),
            **profile,
        }
