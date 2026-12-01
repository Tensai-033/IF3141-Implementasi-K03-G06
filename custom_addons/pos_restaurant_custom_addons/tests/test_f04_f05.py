from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestF04F05(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product_ayam = cls.env["product.product"].create(
            {
                "name": "Ayam Bakar Madu Test",
                "lst_price": 42000.0,
                "available_in_pos": True,
            }
        )
        cls.OnlineOrder = cls.env["online.order"]
        cls.PrintJob = cls.env["pos.print.job"]

    def test_01_f04_webhook_valid_and_lifecycle(self):
        payload = {
            "platform": "GoFood",
            "platform_order_id": "GJK-TEST-001",
            "customer_name": "Budi Test",
            "customer_phone": "0812000000",
            "driver_name": "Driver Test",
            "driver_plate": "D 1234 XX",
            "ready_by": "11:00 WIB",
            "discount_amount": 2000,
            "items": [
                {
                    "name": "Ayam Bakar Madu Test",
                    "qty": 2,
                    "price": 42000,
                    "sauce_variant": "Saus Madu",
                    "portion_note": "Tidak pedas",
                }
            ],
        }
        res = self.OnlineOrder.receive_webhook_order(payload)
        self.assertTrue(res["success"])
        order = self.OnlineOrder.browse(res["order_id"])
        self.assertEqual(order.platform, "gejok")
        self.assertEqual(order.state, "pending")
        self.assertEqual(order.subtotal_amount, 84000.0)
        self.assertEqual(order.total_amount, 82000.0)
        self.assertEqual(order.tax_amount, 8200.0)
        self.assertEqual(len(order.line_ids), 1)
        self.assertEqual(order.line_ids[0].product_id, self.product_ayam)

        # Lifecycle: pending -> accepted -> cooking -> ready -> done
        order.action_accept()
        self.assertEqual(order.state, "accepted")
        self.assertEqual(order.sync_status, "synced")

        order.action_start_cooking()
        self.assertEqual(order.state, "cooking")

        order.action_mark_ready()
        self.assertEqual(order.state, "ready")

        order.action_complete()
        self.assertEqual(order.state, "done")

    def test_02_f04_invalid_menu_retries_and_fails(self):
        payload = {
            "platform": "GrabFood",
            "platform_order_id": "GRB-ERR-001",
            "customer_name": "Siti Error",
            "items": [{"name": "Menu Tidak Ada XYZ", "qty": 1}],
        }
        for attempt in range(1, 5):
            res = self.OnlineOrder.receive_webhook_order(payload)
            self.assertFalse(res["success"])
            self.assertEqual(res["retry_count"], attempt)
            self.assertEqual(res["state"], "pending")

        res_final = self.OnlineOrder.receive_webhook_order(payload)
        self.assertFalse(res_final["success"])
        self.assertEqual(res_final["retry_count"], 5)
        self.assertEqual(res_final["state"], "failed")
        order = self.OnlineOrder.browse(res_final["order_id"])
        self.assertTrue(order.failure_notified)

    def test_03_f04_sync_failure_preserves_internal_state(self):
        order = self.OnlineOrder.create(
            {
                "name": "SHP-SYNC-001",
                "platform": "sheepo",
                "customer_name": "Andi Sync",
                "state": "pending",
            }
        )
        updated = self.OnlineOrder.update_pos_order_status(
            order.id, "accepted", simulate_sync_failure=True
        )
        self.assertEqual(updated["status"], "accepted")
        self.assertEqual(updated["sync_status"], "sync_failed")
        self.assertEqual(updated["sync_retry_count"], 1)

        retried = self.OnlineOrder.retry_pos_order_sync(order.id)
        self.assertEqual(retried["status"], "accepted")
        self.assertEqual(retried["sync_status"], "synced")

        with self.assertRaises(UserError):
            order.action_complete()

    def test_04_f05_compose_and_reprint(self):
        order_data = {
            "order_ref": "ORD-F05-001",
            "order_time": "12:00 WIB",
            "location": "Meja 3",
            "customer_name": "Pelanggan F05",
            "payment_method": "QRIS",
            "discount_amount": 0,
            "items": [
                {
                    "name": "Ayam Bakar Madu Test",
                    "qty": 2,
                    "price": 42000,
                    "sauce_variant": "Saus Madu",
                    "portion_note": "Nasi dipisah",
                }
            ],
        }
        ticket = self.PrintJob.compose_kitchen_ticket(order_data)
        self.assertIn("ORD-F05-001", ticket)
        self.assertIn("Saus Madu", ticket)
        self.assertIn("Nasi dipisah", ticket)

        receipt = self.PrintJob.compose_receipt(order_data)
        self.assertIn("QRIS", receipt)
        self.assertIn("Pajak Restoran 10%", receipt)

        fail_res = self.PrintJob.send_to_printer(
            order_data,
            document_type="kitchen_ticket",
            connection_type="bluetooth",
            printer_connected=False,
        )
        self.assertFalse(fail_res["success"])
        self.assertEqual(fail_res["state"], "failed")

        job = self.PrintJob.browse(fail_res["job_id"])
        reprint_res = job.action_reprint(printer_connected=True)
        self.assertTrue(reprint_res["success"])
        self.assertEqual(reprint_res["state"], "printed")
        self.assertEqual(reprint_res["reprint_count"], 1)
