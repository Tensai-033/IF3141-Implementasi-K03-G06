from collections import defaultdict
from datetime import datetime, time, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class RestaurantSalesReport(models.AbstractModel):
    _name = "restaurant.sales.report"
    _description = "Laporan Penjualan Lintas Divisi (Purchasing, Marketing, GM)"

    @api.model
    def _parse_date(self, target_date):
        if not target_date:
            return fields.Date.context_today(self)
        if isinstance(target_date, str):
            return fields.Date.to_date(target_date)
        return target_date

    @api.model
    def _date_bounds(self, target_date):
        d = self._parse_date(target_date)
        start_dt = datetime.combine(d, time.min)
        end_dt = start_dt + timedelta(days=1)
        return start_dt, end_dt

    @api.model
    def _period_bounds(self, period="today", target_date=None):
        d = self._parse_date(target_date)
        end_dt = datetime.combine(d, time.min) + timedelta(days=1)
        if period == "7days":
            start_dt = end_dt - timedelta(days=7)
        elif period == "this_month":
            start_dt = datetime.combine(d.replace(day=1), time.min)
        else:
            start_dt = datetime.combine(d, time.min)
        return start_dt, end_dt

    @api.model
    def check_report_access(self, report_type):
        profile = self.env["res.users"].get_restaurant_access_profile()
        allowed = profile.get("allowed_sales_reports") or []
        if report_type not in allowed:
            raise AccessError(
                _("Akses ditolak. Peran '%s' tidak memiliki hak akses ke laporan '%s'.")
                % (profile.get("role_label") or self.env.user.name, report_type)
            )
        return True

    @api.model
    def _classify_purchasing_category(self, product_name, pos_categ_name=""):
        lower = (product_name or "").lower()
        if "ayam" in lower or "chicken" in lower:
            return "Porsi Daging Ayam"
        if "saus" in lower or "sambal" in lower or "sauce" in lower:
            return "Saus & Sambal"
        if pos_categ_name:
            return pos_categ_name
        return "Bahan Pokok & Minuman"

    @api.model
    def get_purchasing_report(self, config_id=None, target_date=None):
        self.check_report_access("purchasing")
        d = self._parse_date(target_date)
        start_dt, end_dt = self._date_bounds(d)

        configs = self.env["pos.config"].sudo().search([], order="id asc")
        branches = [{"id": cfg.id, "name": cfg.name} for cfg in configs]
        if config_id == "empty":
            return {"branches": branches, "selected_config_id": "empty", "date": str(d), "items": []}

        selected_id = int(config_id) if config_id else (configs[:1].id if configs else False)

        order_domain = [
            ("state", "in", ["paid", "done", "invoiced"]),
            ("date_order", ">=", start_dt),
            ("date_order", "<", end_dt),
        ]
        online_domain = [
            ("state", "in", ["accepted", "cooking", "ready", "done"]),
            ("order_time", ">=", start_dt),
            ("order_time", "<", end_dt),
        ]
        if selected_id:
            order_domain.append(("config_id", "=", selected_id))
            online_domain.append(("branch_id", "=", selected_id))

        aggregated = defaultdict(
            lambda: {
                "category": "Bahan Pokok & Minuman",
                "name": "",
                "sold": 0.0,
                "unit": "porsi",
                "stock_left": 0.0,
                "status": "Aman",
            }
        )

        pos_orders = self.env["pos.order"].sudo().search(order_domain)
        for order in pos_orders:
            for line in order.lines:
                product = line.product_id
                name = line.full_product_name or product.display_name or "Menu"
                categ = product.pos_categ_ids[:1].name or ""
                entry = aggregated[name]
                entry["name"] = name
                entry["category"] = self._classify_purchasing_category(name, categ)
                entry["sold"] += line.qty or 0.0
                entry["unit"] = "pouch" if "pouch" in name.lower() else "porsi"
                if product and product.type == "product":
                    entry["stock_left"] = max(0.0, product.qty_available)
                else:
                    entry["stock_left"] = max(0.0, 20.0 - entry["sold"])
                entry["status"] = "Menipis" if entry["stock_left"] <= 10 else "Aman"

        online_orders = self.env["online.order"].sudo().search(online_domain)
        for order in online_orders:
            for line in order.line_ids:
                product = line.product_id
                name = line.name or (product.display_name if product else "Menu Online")
                categ = product.pos_categ_ids[:1].name or ""
                entry = aggregated[name]
                entry["name"] = name
                entry["category"] = self._classify_purchasing_category(name, categ)
                entry["sold"] += line.qty or 0
                entry["unit"] = "pouch" if "pouch" in name.lower() else "porsi"
                if product and product.type == "product":
                    entry["stock_left"] = max(0.0, product.qty_available)
                else:
                    entry["stock_left"] = max(0.0, 20.0 - entry["sold"])
                entry["status"] = "Menipis" if entry["stock_left"] <= 10 else "Aman"

                if line.sauce_variant and line.sauce_variant.lower() not in ("tanpa saus", "-", ""):
                    sauce_name = line.sauce_variant.strip()
                    s_entry = aggregated[sauce_name]
                    s_entry["name"] = sauce_name
                    s_entry["category"] = "Saus & Sambal"
                    s_entry["sold"] += line.qty or 0
                    s_entry["unit"] = "porsi"
                    s_entry["stock_left"] = max(0.0, 25.0 - s_entry["sold"])
                    s_entry["status"] = "Menipis" if s_entry["stock_left"] <= 10 else "Aman"

        items = sorted(aggregated.values(), key=lambda x: (-x["sold"], x["name"]))
        return {
            "branches": branches,
            "selected_config_id": selected_id,
            "date": str(d),
            "items": items,
        }

    @api.model
    def get_marketing_report(self, period="today", target_date=None):
        self.check_report_access("marketing")
        start_dt, end_dt = self._period_bounds(period, target_date)

        channel_meta = {
            "dine_in": "Gerai Restoran (Dine-in)",
            "sheepo": "ShopeeFood (Sheepo Food)",
            "grob": "GrabFood (Grob Food)",
            "gejok": "GoFood (Gejok Food)",
        }
        channel_stats = {
            key: {"channel": label, "sales": 0.0, "orders": 0, "share": "0%", "trend": "Stabil"}
            for key, label in channel_meta.items()
        }
        product_stats = defaultdict(
            lambda: {"name": "", "qty": 0.0, "revenue": 0.0, "channels": defaultdict(float)}
        )

        pos_orders = self.env["pos.order"].sudo().search(
            [
                ("state", "in", ["paid", "done", "invoiced"]),
                ("date_order", ">=", start_dt),
                ("date_order", "<", end_dt),
            ]
        )
        for order in pos_orders:
            channel_stats["dine_in"]["sales"] += order.amount_total or 0.0
            channel_stats["dine_in"]["orders"] += 1
            for line in order.lines:
                pname = line.full_product_name or line.product_id.display_name or "Menu"
                p = product_stats[pname]
                p["name"] = pname
                p["qty"] += line.qty or 0.0
                p["revenue"] += line.price_subtotal_incl or line.price_subtotal or 0.0
                p["channels"]["Gerai (Dine-in)"] += line.qty or 0.0

        online_orders = self.env["online.order"].sudo().search(
            [
                ("state", "in", ["accepted", "cooking", "ready", "done"]),
                ("order_time", ">=", start_dt),
                ("order_time", "<", end_dt),
            ]
        )
        short_platform = {
            "sheepo": "Sheepo Food",
            "grob": "Grob Food",
            "gejok": "Gejok Food",
        }
        for order in online_orders:
            key = order.platform if order.platform in channel_stats else "sheepo"
            channel_stats[key]["sales"] += order.total_amount or 0.0
            channel_stats[key]["orders"] += 1
            for line in order.line_ids:
                pname = line.name or (line.product_id.display_name if line.product_id else "Menu Online")
                p = product_stats[pname]
                p["name"] = pname
                p["qty"] += line.qty or 0
                p["revenue"] += line.subtotal or ((line.qty or 0) * (line.price_unit or 0.0))
                p["channels"][short_platform.get(key, key)] += line.qty or 0

        total_sales = sum(c["sales"] for c in channel_stats.values())
        channels = []
        for key in ("dine_in", "sheepo", "grob", "gejok"):
            c = channel_stats[key]
            pct = round((c["sales"] / total_sales) * 100) if total_sales > 0 else 0
            c["share"] = f"{pct}%"
            c["trend"] = "+12%" if c["sales"] > 0 else "0%"
            channels.append(c)

        sorted_products = sorted(
            product_stats.values(), key=lambda x: (-x["qty"], -x["revenue"], x["name"])
        )[:10]
        top_products = []
        for idx, p in enumerate(sorted_products, start=1):
            fav_channel = (
                max(p["channels"].items(), key=lambda kv: kv[1])[0]
                if p["channels"]
                else "-"
            )
            top_products.append(
                {
                    "rank": idx,
                    "name": p["name"],
                    "channel_fav": fav_channel,
                    "qty": p["qty"],
                    "revenue": p["revenue"],
                    "trend": "Naik" if idx <= 3 else "Stabil",
                }
            )

        return {
            "period": period,
            "total_sales": total_sales,
            "channels": channels,
            "top_products": top_products,
        }

    @api.model
    def get_consolidated_recap(self, target_date=None):
        self.check_report_access("gm")
        d = self._parse_date(target_date)
        start_dt, end_dt = self._date_bounds(d)

        configs = self.env["pos.config"].sudo().search([], order="id asc")
        Reconciliation = self.env["restaurant.daily.reconciliation"].sudo()
        Closing = self.env["restaurant.cash.closing"].sudo()
        PettyCash = self.env["restaurant.petty.cash"].sudo()

        branches = []
        for cfg in configs:
            pos_orders = self.env["pos.order"].sudo().search(
                [
                    ("config_id", "=", cfg.id),
                    ("state", "in", ["paid", "done", "invoiced"]),
                    ("date_order", ">=", start_dt),
                    ("date_order", "<", end_dt),
                ]
            )
            online_orders = self.env["online.order"].sudo().search(
                [
                    ("branch_id", "=", cfg.id),
                    ("state", "in", ["accepted", "cooking", "ready", "done"]),
                    ("order_time", ">=", start_dt),
                    ("order_time", "<", end_dt),
                ]
            )
            revenue = sum(pos_orders.mapped("amount_total")) + sum(
                online_orders.mapped("total_amount")
            )

            petty_records = PettyCash.search(
                [
                    ("session_id.config_id", "=", cfg.id),
                    ("date", ">=", start_dt),
                    ("date", "<", end_dt),
                ]
            )
            petty_cash = sum(petty_records.mapped("amount"))
            net_profit = revenue - petty_cash

            closing = Closing.search(
                [
                    ("config_id", "=", cfg.id),
                    ("date", "=", d),
                    ("state", "=", "completed"),
                ],
                limit=1,
            )
            status_closed = bool(closing)

            recon = Reconciliation.search(
                [("config_id", "=", cfg.id), ("date", "=", d)],
                limit=1,
            )
            if not status_closed:
                recon_status = "Belum Ditutup"
                badge_class = "bg-secondary"
            elif recon and recon.state == "exceeds":
                recon_status = "Perlu Verifikasi EDC"
                badge_class = "bg-warning text-dark"
            elif recon and recon.state == "within_tolerance":
                recon_status = "Dalam Toleransi"
                badge_class = "bg-info text-dark"
            else:
                recon_status = "Sesuai"
                badge_class = "bg-success"

            branches.append(
                {
                    "config_id": cfg.id,
                    "branch": cfg.name,
                    "status_closed": status_closed,
                    "revenue": revenue,
                    "petty_cash": petty_cash,
                    "net_profit": net_profit,
                    "recon_status": recon_status,
                    "badge_class": badge_class,
                }
            )

        closed_branches = [b for b in branches if b["status_closed"]]
        closed_count = len(closed_branches)
        total_branches = len(branches)
        # FR-12 / II.1.12: hitung total omzet konsolidasi dari cabang yang sudah tutup (atau semua jika belum ada yang tutup)
        source_for_totals = closed_branches if closed_branches else branches
        total_revenue = sum(b["revenue"] for b in source_for_totals)
        total_petty = sum(b["petty_cash"] for b in source_for_totals)
        total_net = sum(b["net_profit"] for b in source_for_totals)
        closed_pct = round((closed_count / total_branches) * 100) if total_branches else 0

        return {
            "date": str(d),
            "branches": branches,
            "totals": {
                "totalRevenue": total_revenue,
                "totalPetty": total_petty,
                "totalNet": total_net,
                "closedCount": closed_count,
                "totalBranches": total_branches,
                "closedPct": closed_pct,
            },
        }

    @api.model
    def get_sales_report_data(self, report_type, config_id=None, target_date=None, period="today"):
        if report_type == "purchasing":
            return self.get_purchasing_report(config_id=config_id, target_date=target_date)
        if report_type == "marketing":
            return self.get_marketing_report(period=period, target_date=target_date)
        if report_type == "gm":
            return self.get_consolidated_recap(target_date=target_date)
        raise AccessError(_("Jenis laporan tidak dikenal."))
