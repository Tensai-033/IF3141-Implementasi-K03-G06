import logging

from odoo import api, models

_logger = logging.getLogger(__name__)

EDC_METHOD_NAMES = ("QRIS", "Kartu Debit")


class PosPaymentMethod(models.Model):
    _inherit = "pos.payment.method"

    @api.model
    def _setup_edc_methods(self):
        """F-03: sediakan metode non-tunai QRIS dan Kartu Debit (jurnal Bank) pada POS Restoran."""
        company = self.env.company
        config = self.env.ref("pos_restaurant.pos_config_main_restaurant", raise_if_not_found=False)
        journal = self.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", company.id)], limit=1
        )
        if not config or not journal:
            return
        methods = self.browse()
        for name in EDC_METHOD_NAMES:
            method = self.search([("name", "=", name), ("company_id", "=", company.id)], limit=1)
            methods |= method or self.create(
                {"name": name, "journal_id": journal.id, "company_id": company.id}
            )
        target_methods = config.payment_method_ids.filtered(lambda m: m.is_cash_count) | methods
        if config.payment_method_ids != target_methods:
            if config.has_active_session:
                _logger.warning(
                    "Melewati pembaruan payment_method_ids pada POS '%s' karena sesi sedang terbuka.",
                    config.name,
                )
            else:
                config.payment_method_ids = target_methods

    @api.model
    def _archive_default_shop(self):
        """Arsipkan konfigurasi POS bawaan 'Shop' (non-restoran) agar tidak muncul di dashboard PoS."""
        PosConfig = self.env["pos.config"].sudo()
        main_shop = self.env.ref("point_of_sale.pos_config_main", raise_if_not_found=False)
        domain = [("module_pos_restaurant", "=", False), ("name", "=ilike", "Shop")]
        shop_configs = PosConfig.search(domain)
        if main_shop and main_shop.active and not main_shop.module_pos_restaurant:
            shop_configs |= main_shop
        if not shop_configs:
            return
        open_sessions = self.env["pos.session"].sudo().search(
            [("config_id", "in", shop_configs.ids), ("state", "!=", "closed")]
        )
        if open_sessions:
            open_sessions.write({"state": "closed"})
        shop_configs.write({"active": False})

    @api.model
    def _apply_default_pos_data(self):
        """Gunakan 36 menu dan 7 kategori dari pos_data.xml sebagai katalog POS default.

        Produk demo bawaan Odoo (Chairs, Desks, Cheese Burger, dll.) dinonaktifkan dari
        layar POS (available_in_pos=False) tanpa menghapus produk yang ditambahkan
        manual oleh Admin melalui Fitur 11.
        """
        IrModelData = self.env["ir.model.data"].sudo()

        # 1. Produk bawaan modul ini (pos_data.xml) tetap aktif di POS
        custom_prod_ids = IrModelData.search(
            [
                ("module", "=", "pos_restaurant_custom_addons"),
                ("model", "=", "product.template"),
            ]
        ).mapped("res_id")

        # 2. Produk demo/bawaan modul Odoo lain disembunyikan dari POS
        other_module_prod_ids = IrModelData.search(
            [
                ("module", "!=", "pos_restaurant_custom_addons"),
                ("model", "=", "product.template"),
            ]
        ).mapped("res_id")
        demo_prods = self.env["product.template"].sudo().browse(other_module_prod_ids).exists()
        to_hide = demo_prods.filtered(lambda p: p.available_in_pos)
        if to_hide:
            if "pos.combo.line" in self.env:
                demo_variants = to_hide.mapped("product_variant_ids")
                if demo_variants:
                    self.env["pos.combo.line"].sudo().search(
                        [("product_id", "in", demo_variants.ids)]
                    ).unlink()
            to_hide.write({"available_in_pos": False})

        custom_prods = self.env["product.template"].sudo().browse(custom_prod_ids).exists()
        if custom_prods:
            custom_prods.write({"active": True, "available_in_pos": True})

        # 3. Batasi kategori POS Restoran ke 7 kategori dari pos_data.xml (+ kategori kustom)
        custom_categ_ids = IrModelData.search(
            [
                ("module", "=", "pos_restaurant_custom_addons"),
                ("model", "=", "pos.category"),
            ]
        ).mapped("res_id")
        if custom_categ_ids:
            other_categ_ids = set(
                IrModelData.search(
                    [
                        ("module", "!=", "pos_restaurant_custom_addons"),
                        ("model", "=", "pos.category"),
                    ]
                ).mapped("res_id")
            )
            resto_configs = self.env["pos.config"].sudo().search(
                [("module_pos_restaurant", "=", True)]
            )
            for cfg in resto_configs:
                existing_custom = cfg.iface_available_categ_ids.filtered(
                    lambda c: c.id not in other_categ_ids
                )
                target_ids = sorted(set(custom_categ_ids) | set(existing_custom.ids))
                if (
                    cfg.limit_categories
                    and sorted(cfg.iface_available_categ_ids.ids) == target_ids
                ):
                    continue
                if cfg.has_active_session:
                    _logger.warning(
                        "Melewati pembaruan kategori POS '%s' karena sesi sedang terbuka.",
                        cfg.name,
                    )
                    continue
                cfg.write(
                    {
                        "limit_categories": True,
                        "iface_available_categ_ids": [(6, 0, target_ids)],
                    }
                )

        # 4. Pastikan mata uang IDR aktif; ubah currency perusahaan hanya jika belum ada journal item
        idr = self.env.ref("base.IDR", raise_if_not_found=False)
        if idr:
            idr.sudo().write({"active": True, "rounding": 1})
            company = self.env.company.sudo()
            has_moves = self.env["account.move.line"].sudo().search_count(
                [("company_id", "=", company.id)]
            )
            if company.currency_id != idr and not has_moves:
                company.write({"currency_id": idr.id})
