from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase


class TestF09F10(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Reconciliation = cls.env["restaurant.daily.reconciliation"]
        cls.SalesReport = cls.env["restaurant.sales.report"]
        cls.Closing = cls.env["restaurant.cash.closing"]
        cls.OnlineOrder = cls.env["online.order"]

        cls.pos_config = cls.env["pos.config"].search([], limit=1)
        if not cls.pos_config:
            cls.pos_config = cls.env["pos.config"].create({"name": "Cabang Dago Test"})

        cls.user_finance = cls.env.ref("pos_restaurant_custom_addons.user_role_finance")
        cls.user_purchasing = cls.env.ref("pos_restaurant_custom_addons.user_role_purchasing")
        cls.user_marketing = cls.env.ref("pos_restaurant_custom_addons.user_role_marketing")
        cls.user_gm = cls.env.ref("pos_restaurant_custom_addons.user_role_gm")
        cls.user_kasir = cls.env.ref("pos_restaurant_custom_addons.user_role_kasir")

        cls.session = cls.env["pos.session"].create(
            {"config_id": cls.pos_config.id, "user_id": cls.user_kasir.id}
        )
        cls.product_ayam = cls.env["product.product"].create(
            {
                "name": "Ayam Goreng Kremes Test",
                "lst_price": 35000.0,
                "available_in_pos": True,
            }
        )
        cls.OnlineOrder.create(
            {
                "name": "SHP-TEST-F10",
                "platform": "sheepo",
                "branch_id": cls.pos_config.id,
                "customer_name": "Pelanggan F10",
                "subtotal_amount": 70000.0,
                "total_amount": 70000.0,
                "state": "accepted",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.product_ayam.id,
                            "name": "Ayam Goreng Kremes Test",
                            "qty": 2,
                            "price_unit": 35000.0,
                            "sauce_variant": "Sambal Korek",
                        },
                    )
                ],
            }
        )

    def test_01_f09_not_closed_then_closed_and_flagged(self):
        today = fields.Date.context_today(self.Reconciliation)
        recon_env = self.Reconciliation.with_user(self.user_finance)

        # Before closing: branch should be marked not_closed
        dash_before = recon_env.get_reconciliation_dashboard_data(self.pos_config.id, today, 50000.0)
        self.assertFalse(dash_before["reconciliation"]["is_closed"])
        self.assertEqual(dash_before["reconciliation"]["status"], "not_closed")

        # Complete closing with counted_cash = 0 while non-cash online = 70000
        self.Closing.create(
            {
                "session_id": self.session.id,
                "date": today,
                "counted_cash": 0.0,
                "state": "completed",
                "closed_at": fields.Datetime.now(),
            }
        )
        rec = recon_env.run_reconciliation(
            self.pos_config.id,
            today,
            tolerance_limit=50000.0,
            edc_settlement=0.0,
            bank_mutation=0.0,
        )
        self.assertTrue(rec.exceeds_tolerance)
        self.assertEqual(rec.state, "exceeds")
        self.assertEqual(rec.non_cash_diff, 70000.0)

        confirmed = recon_env.confirm_reconciliation(self.pos_config.id, today, 50000.0, "Perlu cek EDC")
        self.assertTrue(confirmed["is_verified"])

    def test_02_f09_access_denied_for_kasir(self):
        today = fields.Date.context_today(self.Reconciliation)
        with self.assertRaises(AccessError):
            self.Reconciliation.with_user(self.user_kasir).get_reconciliation_dashboard_data(
                self.pos_config.id, today
            )

    def test_03_f10_role_reports_and_access_control(self):
        today = fields.Date.context_today(self.Reconciliation)

        # Purchasing
        purchasing_data = self.SalesReport.with_user(self.user_purchasing).get_sales_report_data(
            "purchasing", config_id=self.pos_config.id, target_date=today
        )
        self.assertTrue(len(purchasing_data["items"]) >= 1)

        # Marketing
        marketing_data = self.SalesReport.with_user(self.user_marketing).get_sales_report_data(
            "marketing", period="today", target_date=today
        )
        self.assertEqual(len(marketing_data["channels"]), 4)
        self.assertTrue(len(marketing_data["top_products"]) >= 1)

        # GM
        gm_data = self.SalesReport.with_user(self.user_gm).get_sales_report_data(
            "gm", target_date=today
        )
        self.assertTrue(gm_data["totals"]["totalBranches"] >= 1)

        # Cross-role access blocked
        with self.assertRaises(AccessError):
            self.SalesReport.with_user(self.user_kasir).get_sales_report_data("marketing")
        with self.assertRaises(AccessError):
            self.SalesReport.with_user(self.user_purchasing).get_sales_report_data("gm")
