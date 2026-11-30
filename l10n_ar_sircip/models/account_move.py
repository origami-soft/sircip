##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import api, models


class AccountMove(models.Model):
    _inherit = "account.move"

    @api.onchange("partner_shipping_id")
    def _onchange_l10n_ar_sircip_partner_shipping(self):
        self._l10n_ar_recompute_fiscal_position_taxes()

    def write(self, vals):
        res = super().write(vals)
        # Like l10n_ar_tax does with the date: recompute perceptions when the delivery changes from code
        if "partner_shipping_id" in vals and "invoice_line_ids" not in vals:
            self._l10n_ar_recompute_fiscal_position_taxes()
        return res
