##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import api, models


class AccountMove(models.Model):
    _inherit = "account.move"

    def _l10n_ar_sircip_context_values(self):
        """SIRCIP depends on the delivery province and on the month of the document, which Odoo does not pass along
        to the tax computation: they go in context, read by ``account.tax._l10n_ar_sircip_get_aliquot``."""
        self.ensure_one()
        original = self.reversed_entry_id or self
        return {
            "l10n_ar_delivery_partner_id": self.partner_shipping_id.id,
            "l10n_ar_sircip_date": original.invoice_date or original.date or False,
        }

    def _l10n_ar_sircip_context(self):
        self.ensure_one()
        return self.with_context(**self._l10n_ar_sircip_context_values())

    def _compute_tax_totals(self):
        # EXTEND account
        for move in self:
            super(AccountMove, move._l10n_ar_sircip_context())._compute_tax_totals()

    def _prepare_invoice_aggregated_taxes(self, *args, **kwargs):
        # EXTEND account
        return super(AccountMove, self._l10n_ar_sircip_context())._prepare_invoice_aggregated_taxes(*args, **kwargs)

    def _l10n_ar_get_invoice_totals_for_report(self):
        # EXTEND l10n_ar
        self.ensure_one()
        return super(AccountMove, self._l10n_ar_sircip_context())._l10n_ar_get_invoice_totals_for_report()


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _l10n_ar_sircip_context(self):
        self.ensure_one()
        if not self.move_id:
            return self
        return self.with_context(**self.move_id._l10n_ar_sircip_context_values())

    @api.depends("move_id.partner_shipping_id")
    def _compute_totals(self):
        # EXTEND account
        for line in self:
            super(AccountMoveLine, line._l10n_ar_sircip_context())._compute_totals()

    @api.depends("move_id.partner_shipping_id")
    def _compute_all_tax(self):
        # EXTEND account
        for line in self:
            super(AccountMoveLine, line._l10n_ar_sircip_context())._compute_all_tax()
