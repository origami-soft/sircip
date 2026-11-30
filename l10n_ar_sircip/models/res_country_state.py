##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import fields, models
from odoo.fields import Domain


class ResCountryState(models.Model):
    _inherit = "res.country.state"

    l10n_ar_is_sircip = fields.Boolean(
        string="Adhered to SIRCIP",
        help=(
            "Indicates that the province adheres to the SIRCIP (Sistema de "
            "Recaudación del Control sobre Ingresos Brutos de Convenio "
            "Multilateral). Invoices to customers with a delivery address in "
            "this province may generate SIRCIP perceptions."
        ),
    )

    def _search_display_name(self, operator, value):
        """Offer the SIRCIP pseudo-province only where it is used: the padron and the tax."""
        domain = super()._search_display_name(operator, value)
        sircip_state = self.env.ref("l10n_ar_sircip.state_ar_sircip", raise_if_not_found=False)
        if sircip_state and not self.env.context.get("l10n_ar_sircip_show_state"):
            domain = Domain(domain) & Domain("id", "!=", sircip_state.id)
        return domain
