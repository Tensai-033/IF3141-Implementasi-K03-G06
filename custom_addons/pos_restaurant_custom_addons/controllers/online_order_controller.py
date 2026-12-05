import random
from datetime import datetime, timedelta

from odoo import http
from odoo.http import request


class OnlineOrderWebhookController(http.Controller):
    @http.route(
        "/api/pos/online-order/webhook",
        type="json",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def receive_online_order_webhook(self, **kwargs):
        """Webhook API untuk menerima pesanan online dari GoFood, GrabFood, ShopeeFood.

        Jika parameter sistem `pos_restaurant_custom_addons.webhook_secret` dikonfigurasi,
        pemanggil wajib menyertakan header `X-Webhook-Secret` yang cocok.
        """
        expected_secret = (
            request.env["ir.config_parameter"]
            .sudo()
            .get_param("pos_restaurant_custom_addons.webhook_secret", default="")
            .strip()
        )
        if expected_secret:
            provided_secret = (
                request.httprequest.headers.get("X-Webhook-Secret", "").strip()
            )
            if provided_secret != expected_secret:
                return {
                    "success": False,
                    "error": "Unauthorized webhook secret.",
                }
        payload = request.get_json_data() if hasattr(request, "get_json_data") else kwargs
        if isinstance(payload, dict) and "params" in payload and isinstance(payload["params"], dict):
            payload = payload["params"]
        return request.env["online.order"].sudo().receive_webhook_order(payload or kwargs)

    @http.route(
        "/api/pos/online-order/simulate-dummy",
        type="json",
        auth="user",
        methods=["POST"],
    )
    def simulate_dummy_order(self, simulate_invalid=False, branch_id=False, **kwargs):
        """Membuat simulasi pesanan dummy masuk ke POS (untuk pengujian & demo F-04)."""
        env = request.env
        platform_choice = random.choice(["gejok", "grob", "sheepo"])
        prefix_map = {"gejok": "GJK", "grob": "GRB", "sheepo": "SHP"}
        order_code = f"{prefix_map[platform_choice]}-{random.randint(1000, 9999)}"

        customers = [
            ("Rina Kusuma", "0812-8877-6655"),
            ("Andi Pratama", "0856-4433-2211"),
            ("Dewi Lestari", "0813-5566-7788"),
            ("Fajar Nugroho", "0877-9900-1122"),
        ]
        drivers = [
            ("Asep Suryana", "0819-1122-3344", "D 4821 ZXC"),
            ("Budi Hartono", "0857-2233-4455", "D 6109 ABC"),
            ("Candra Wijaya", "0821-3344-5566", "D 3318 KLM"),
        ]
        cust_name, cust_phone = random.choice(customers)
        drv_name, drv_phone, drv_plate = random.choice(drivers)
        ready_dt = datetime.now() + timedelta(minutes=20)
        ready_by = ready_dt.strftime("%H:%M WIB")

        if simulate_invalid:
            items = [
                {
                    "name": "Menu Tidak Terdaftar (Simulasi Error)",
                    "qty": 1,
                    "price": 35000,
                    "force_invalid": True,
                }
            ]
            notes = "Simulasi pesanan dengan menu tidak valid (FR-02 retry)"
        else:
            domain = [
                ("available_in_pos", "=", True),
                ("type", "!=", "service"),
                ("name", "not ilike", "Discount"),
                ("name", "not ilike", "Tips"),
            ]
            products = env["product.product"].sudo().search(domain, limit=10)
            if not products:
                products = env["product.product"].sudo().search(
                    [("name", "not ilike", "Discount"), ("name", "not ilike", "Tips")],
                    limit=10,
                )
            chosen = random.sample(list(products), min(len(products), 2)) if products else []
            sauces = ["Saus Madu", "Sambal Korek", "Saus Blackpepper", "Tanpa Saus"]
            portions = ["Porsi Normal", "Nasi Dipisah", "Tidak Pedas"]
            items = [
                {
                    "name": prod.name,
                    "qty": random.randint(1, 2),
                    "price": prod.lst_price or 25000,
                    "sauce_variant": random.choice(sauces),
                    "portion_note": random.choice(portions),
                }
                for prod in chosen
            ]
            notes = "Mohon dipastikan saus terpisah dan alat makan lengkap."

        payload = {
            "platform": platform_choice,
            "platform_order_id": order_code,
            "branch_id": branch_id,
            "customer_name": cust_name,
            "customer_phone": cust_phone,
            "driver_name": f"{drv_name} ({platform_choice.title()})",
            "driver_phone": drv_phone,
            "driver_plate": drv_plate,
            "ready_by": ready_by,
            "notes": notes,
            "discount_amount": 5000 if not simulate_invalid else 0,
            "items": items,
        }
        res = env["online.order"].sudo().receive_webhook_order(payload)
        return res
