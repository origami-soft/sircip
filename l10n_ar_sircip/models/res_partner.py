##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import api, fields, models


class ResPartnerArbaAlicuot(models.Model):
    """In Odoo 17 the partner perception aliquots live in ``res.partner.arba_alicuot`` (l10n_ar_account_withholding),
    related to the taxes by tag. SIRCIP caches there the padron data of each customer and month."""

    _inherit = "res.partner.arba_alicuot"

    l10n_ar_sircip_in_padron = fields.Boolean(string="In the SIRCIP Padron")
    l10n_ar_sircip_letter = fields.Char(string="SIRCIP Letter", size=1, help="Unique aliquot letter (A to X).")
    l10n_ar_sircip_campo7 = fields.Char(
        string="SIRCIP Field 7", help="One digit per jurisdiction (1 to 5), read right to left."
    )

    @api.model
    def _l10n_ar_sircip_data_empty(self):
        """Padron data of a customer with no stored record: not in the padron."""
        return {"in_padron": False, "crc": "", "letra": "", "campo7": "", "aliquot": 0.0}

    def _l10n_ar_sircip_data(self):
        """Padron data stored in this record: the CRC goes in the voucher number."""
        self.ensure_one()
        in_padron = self.l10n_ar_sircip_in_padron
        return {
            "in_padron": in_padron,
            "crc": (self.numero_comprobante or "") if in_padron else "",
            "letra": self.l10n_ar_sircip_letter or "",
            "campo7": self.l10n_ar_sircip_campo7 or "",
            "aliquot": self.alicuota_percepcion if in_padron else 0.0,
        }
