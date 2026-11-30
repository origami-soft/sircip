##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import fields, models

# Index of each jurisdiction in padron field 7 (campo 7): 25 digits read right to left, where the
# rightmost char (index 24) is always '0' and index = 924 - jurisdiction_code.
# Source: SIRCIP record design of the Comision Arbitral
SIRCIP_CAMPO7_POSITION = {
    "901": 23,  # CABA (code C)
    "902": 22,  # Buenos Aires (code B)
    "903": 21,  # Catamarca (code K)
    "904": 20,  # Córdoba (code X)
    "905": 19,  # Corrientes (code W)
    "906": 18,  # Chaco (code H)
    "907": 17,  # Chubut (code U)
    "908": 16,  # Entre Ríos (code E)
    "909": 15,  # Formosa (code P)
    "910": 14,  # Jujuy (code Y)
    "911": 13,  # La Pampa (code L)
    "912": 12,  # La Rioja (code F)
    "913": 11,  # Mendoza (code M)
    "914": 10,  # Misiones (code N)
    "915": 9,  # Neuquén (code Q)
    "916": 8,  # Río Negro (code R)
    "917": 7,  # Salta (code A)
    "918": 6,  # San Juan (code J)
    "919": 5,  # San Luis (code D)
    "920": 4,  # Santa Cruz (code Z)
    "921": 3,  # Santa Fe (code S)
    "922": 2,  # Santiago del Estero (code G)
    "923": 1,  # Tierra del Fuego (code V)
    "924": 0,  # Tucumán (code T)
}


class ResCountryState(models.Model):
    _inherit = "res.country.state"

    l10n_ar_jurisdiction_code = fields.Char(
        string="Jurisdiction Code",
        size=3,
        help="Code of the jurisdiction (901 to 924) used by the Argentinian tax authorities in the IIBB files. "
        "Odoo 17 keeps it on the jurisdiction tags only, so it is loaded here by l10n_ar_sircip for the DDJJ and for "
        "reading the padron field 7.",
    )
    l10n_ar_is_sircip = fields.Boolean(
        string="Adhered to SIRCIP",
        help=(
            "Indicates that the province adheres to the SIRCIP (Sistema de "
            "Recaudación del Control sobre Ingresos Brutos de Convenio "
            "Multilateral). Invoices to customers with a delivery address in "
            "this province may generate SIRCIP perceptions."
        ),
    )

    def _l10n_ar_sircip_campo7_digit(self, campo7):
        """Field 7 digit (1-5) of this province, or 0 if it cannot be read."""
        self.ensure_one()
        if not campo7:
            return 0
        pos = SIRCIP_CAMPO7_POSITION.get(self.l10n_ar_jurisdiction_code or "")
        if pos is None or pos >= len(campo7):
            return 0
        try:
            return int(campo7[pos])
        except ValueError:
            return 0
