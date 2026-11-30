##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
import base64
import re

from dateutil.relativedelta import relativedelta
from odoo import fields, models
from odoo.tools import file_open

# xmlid prefixes of the SIRCIP taxes of each company ("<key>_<company id>")
SIRCIP_TAX_KEYS = ("tax_sircip_percepcion", "tax_sircip_no_inscripto", "tax_sircip_sobretasa")


class ResCompany(models.Model):
    _inherit = "res.company"

    l10n_ar_sircip_agent = fields.Boolean(
        string="SIRCIP Perception Agent",
        help="The company is a SIRCIP perception agent. Saving the settings with this option creates the SIRCIP "
        "taxes, account, fiscal position and settlement journal, and adds the SIRCIP taxes to the fiscal positions "
        "with perceptions.",
    )
    l10n_ar_sircip_account_id = fields.Many2one(
        "account.account",
        string="SIRCIP Perception Account",
        check_company=True,
        help="Account of the SIRCIP perceptions. If empty, it is created next to the applied IIBB perceptions of the "
        "chart of accounts.",
    )

    def _l10n_ar_sircip_taxes(self):
        """The SIRCIP taxes of the company (perception, not registered and surcharge)."""
        self.ensure_one()
        taxes = [self.env.ref("l10n_ar_sircip.%s_%s" % (key, self.id), raise_if_not_found=False) for key in SIRCIP_TAX_KEYS]
        return self.env["account.tax"].browse([tax.id for tax in taxes if tax])

    def _l10n_ar_sircip_setup(self):
        """Create or complete the SIRCIP data of agent companies. Safe to run repeatedly."""
        from ..hooks import _create_sircip_data_for_company

        for company in self.filtered(lambda c: c.l10n_ar_sircip_agent and c.account_fiscal_country_id.code == "AR"):
            _create_sircip_data_for_company(self.env, company)

    def _l10n_ar_sircip_can_load_test_data(self):
        """The test padron has fictitious CUITs: only offered where it is harmless, i.e. databases with demo data
        or where the system parameter ``l10n_ar_sircip.allow_test_padron`` is set to 1 (the module creates it with 0).
        Never on a production database."""
        self.ensure_one()
        module = self.env["ir.module.module"].sudo().search([("name", "=", "l10n_ar_sircip")], limit=1)
        param = self.env["ir.config_parameter"].sudo().get_param("l10n_ar_sircip.allow_test_padron", "0")
        return bool(module.demo or param.strip().lower() in ("1", "true", "yes"))

    def _l10n_ar_sircip_load_test_padron(self, date):
        """Load the demo padron as the padron of the month of ``date``, with fictitious CUITs, so the company can
        try SIRCIP without a real file. Does nothing if that month already has a SIRCIP padron."""
        self.ensure_one()
        Padron = self.env["res.company.jurisdiction.padron"]
        tag = self.env.ref("l10n_ar_sircip.tag_jurisdiccion_sircip")
        month_start = date + relativedelta(day=1)
        existing = Padron.search(
            [
                ("company_id", "=", self.id),
                ("jurisdiction_id", "=", tag.id),
                ("l10n_ar_padron_from_date", "=", month_start),
            ],
            limit=1,
        )
        if existing:
            return existing
        period = month_start.strftime("%Y%m").encode()
        with file_open("l10n_ar_sircip/demo/padron_sircip_demo.txt", "rb") as demo_file:
            content = re.sub(rb"^\d{6},", period + b",", demo_file.read(), flags=re.M)
        return Padron.create(
            {
                "company_id": self.id,
                "jurisdiction_id": tag.id,
                "l10n_ar_padron_from_date": month_start,
                "l10n_ar_padron_to_date": month_start + relativedelta(months=1, days=-1),
                "file_padron": base64.b64encode(content),
            }
        )
