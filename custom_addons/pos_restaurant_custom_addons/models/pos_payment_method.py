from odoo import api, models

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
        config.payment_method_ids = config.payment_method_ids.filtered(
            lambda m: m.is_cash_count
        ) | methods
