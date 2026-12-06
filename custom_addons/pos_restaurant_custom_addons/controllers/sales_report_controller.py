import csv
import io

from odoo import http
from odoo.http import content_disposition, request


class SalesReportExportController(http.Controller):
    @http.route(
        "/pos_restaurant/sales_report/export",
        type="http",
        auth="user",
        methods=["GET"],
        csrf=False,
    )
    def export_sales_report(
        self,
        report_type="purchasing",
        export_format="csv",
        config_id=None,
        target_date=None,
        period="today",
        **kwargs,
    ):
        report_model = request.env["restaurant.sales.report"]
        data = report_model.get_sales_report_data(
            report_type=report_type,
            config_id=config_id or None,
            target_date=target_date or None,
            period=period or "today",
        )

        if report_type == "purchasing":
            headers = ["Kategori", "Nama Item", "Jumlah Terjual", "Satuan", "Sisa Stok", "Status"]
            rows = [
                [
                    item["category"],
                    item["name"],
                    item["sold"],
                    item["unit"],
                    item["stock_left"],
                    item["status"],
                ]
                for item in data.get("items", [])
            ]
            base_name = "Laporan_Bahan_Baku"
        elif report_type == "marketing":
            headers = ["Saluran Penjualan", "Pangsa Pasar", "Total Omzet", "Jumlah Transaksi", "Tren"]
            rows = [
                [ch["channel"], ch["share"], ch["sales"], ch["orders"], ch["trend"]]
                for ch in data.get("channels", [])
            ]
            base_name = "Laporan_Penjualan_Kanal"
        else:
            headers = [
                "Cabang",
                "Status Penutupan",
                "Omzet",
                "Kas Kecil",
                "Laba Bersih",
                "Status Rekonsiliasi",
            ]
            rows = [
                [
                    b["branch"],
                    "Selesai" if b["status_closed"] else "Belum Ditutup",
                    b["revenue"],
                    b["petty_cash"],
                    b["net_profit"],
                    b["recon_status"],
                ]
                for b in data.get("branches", [])
            ]
            base_name = "Konsolidasi_Omzet_Cabang"

        if export_format == "xlsx":
            xlsx_bytes = self._build_xlsx(headers, rows, sheet_name=base_name[:31])
            return request.make_response(
                xlsx_bytes,
                headers=[
                    (
                        "Content-Type",
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    ),
                    ("Content-Disposition", content_disposition(f"{base_name}.xlsx")),
                ],
            )

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(headers)
        writer.writerows(rows)
        return request.make_response(
            output.getvalue().encode("utf-8-sig"),
            headers=[
                ("Content-Type", "text/csv; charset=utf-8"),
                ("Content-Disposition", content_disposition(f"{base_name}.csv")),
            ],
        )

    @staticmethod
    def _build_xlsx(headers, rows, sheet_name="Laporan"):
        buf = io.BytesIO()
        try:
            import xlsxwriter

            workbook = xlsxwriter.Workbook(buf, {"in_memory": True})
            ws = workbook.add_worksheet(sheet_name)
            header_fmt = workbook.add_format({"bold": True, "bg_color": "#E9ECEF", "border": 1})
            for col_idx, h in enumerate(headers):
                ws.write(0, col_idx, h, header_fmt)
            for row_idx, row in enumerate(rows, start=1):
                for col_idx, val in enumerate(row):
                    ws.write(row_idx, col_idx, val)
            workbook.close()
        except ImportError:
            import openpyxl

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = sheet_name
            ws.append(headers)
            for row in rows:
                ws.append(row)
            wb.save(buf)
        return buf.getvalue()
