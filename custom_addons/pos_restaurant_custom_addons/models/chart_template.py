from odoo import models


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    def _load(self, template_code, company, install_demo):
        """Setelah chart of accounts dimuat, pertahankan Rupiah (tanpa desimal) sebagai mata uang perusahaan."""
        result = super()._load(template_code, company, install_demo)
        idr = self.env.ref("base.IDR", raise_if_not_found=False)
        if idr and company.currency_id != idr:
            idr.write({"active": True, "rounding": 1})
            company.write({"currency_id": idr.id})
        self.env["pos.payment.method"].with_company(company)._setup_edc_methods()
        return result
