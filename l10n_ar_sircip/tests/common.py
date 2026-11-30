##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
import base64

from dateutil.relativedelta import relativedelta
from odoo import Command, fields
from odoo.addons.l10n_ar.tests.common import TestAr
from odoo.addons.l10n_ar_sircip.models.res_country_state import SIRCIP_CAMPO7_POSITION


def valid_cuit(prefix, number):
    """Valid CUIT (with check digit) from a 2-digit prefix and an 8-digit number."""
    while True:
        base = "%s%08d" % (prefix, number)
        dv = 11 - sum(int(d) * w for d, w in zip(base, (5, 4, 3, 2, 7, 6, 5, 4, 3, 2))) % 11
        if dv != 10:
            return base + str(0 if dv == 11 else dv)
        number += 1


def campo7(digits):
    """Padron field 7: the 24 jurisdictions at '5' (not adhered, not registered) except ``digits``, plus '0'.

    :param digits: dict {jurisdiction_code: digit}
    """
    chars = ["5"] * 24 + ["0"]
    for jcode, digit in digits.items():
        chars[SIRCIP_CAMPO7_POSITION[jcode]] = str(digit)
    return "".join(chars)


class TestSircipCommon(TestAr):
    """RI company with the SIRCIP setup, a current-month padron and one customer per case.

    Chaco (906) and Salta (917) are adhered; Corrientes (905) is not.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.sircip_tag = cls.env.ref("l10n_ar_sircip.tag_jurisdiccion_sircip")
        cls.settlement_tag = cls.env.ref("l10n_ar_sircip.tag_perc_iibb_sircip_aplicada")
        cls.chaco = cls.env.ref("base.state_ar_h")
        cls.salta = cls.env.ref("base.state_ar_a")
        cls.corrientes = cls.env.ref("base.state_ar_w")
        (cls.chaco | cls.salta).l10n_ar_is_sircip = True
        cls.corrientes.l10n_ar_is_sircip = False

        cls.company_ri.l10n_ar_sircip_agent = True
        cls.company_ri._l10n_ar_sircip_setup()
        cls.fiscal_position = cls.env.ref("l10n_ar_sircip.fiscal_position_sircip_%s" % cls.company_ri.id)
        cls.sircip_account = cls.env.ref("l10n_ar_sircip.account_sircip_%s" % cls.company_ri.id)
        cls.tax_perc = cls.env.ref("l10n_ar_sircip.tax_sircip_percepcion_%s" % cls.company_ri.id)
        cls.tax_not_registered = cls.env.ref("l10n_ar_sircip.tax_sircip_no_inscripto_%s" % cls.company_ri.id)
        cls.tax_surcharge = cls.env.ref("l10n_ar_sircip.tax_sircip_sobretasa_%s" % cls.company_ri.id)
        cls.sale_journal = cls._create_journal(cls, "preprinted")
        cls.settlement_journal = cls.env["account.journal"].search(
            [("code", "=", "SIRC"), ("company_id", "=", cls.company_ri.id)], limit=1
        )

        # (key, letter, partner province, field 7 digits); letter None means not in the padron
        cases = [
            ("digit1", "T", cls.chaco, {"906": 1, "917": 1}),
            ("digit2", "F", cls.chaco, {"906": 2, "917": 1}),
            ("digit3", "F", cls.chaco, {"906": 3}),
            ("digit5", "F", cls.corrientes, {"905": 5}),
            ("letter_a", "A", cls.chaco, {"906": 1}),
            ("letter_a_digit2", "A", cls.chaco, {"906": 2}),
            ("not_registered", None, cls.chaco, {}),
            ("not_registered_not_adhered", None, cls.corrientes, {}),
        ]
        cls.partners = {}
        cls.crc = {}
        rows = ["periodo,cuit,razon_social_contri,jurisdiccion_sede,crc,alicuota_unica_letra,campo7"]
        period = cls.today.strftime("%Y%m")
        for number, (key, letter, state, digits) in enumerate(cases, start=10):
            vat = valid_cuit("30", 71000000 + number * 17)
            cls.partners[key] = cls.env["res.partner"].create(
                {
                    "name": "SIRCIP %s" % key,
                    "vat": vat,
                    "l10n_latam_identification_type_id": cls.env.ref("l10n_ar.it_cuit").id,
                    "l10n_ar_afip_responsibility_type_id": cls.env.ref("l10n_ar.res_IVARI").id,
                    "country_id": cls.env.ref("base.ar").id,
                    "state_id": state.id,
                    "is_company": True,
                }
            )
            if letter:
                cls.crc[key] = "%02d" % number
                rows.append("%s,%s,SIRCIP %s SA,904,%s,%s,%s" % (period, vat, key, cls.crc[key], letter, campo7(digits)))
        cls.padron_content = "\n".join(rows) + "\n"
        cls.padron = cls._create_padron(cls.today, cls.padron_content)

    @classmethod
    def _create_padron(cls, date, content):
        month_start = date + relativedelta(day=1)
        return cls.env["res.company.jurisdiction.padron"].create(
            {
                "company_id": cls.company_ri.id,
                "jurisdiction_id": cls.sircip_tag.id,
                "l10n_ar_padron_from_date": month_start,
                "l10n_ar_padron_to_date": month_start + relativedelta(months=1, days=-1),
                "file_padron": base64.b64encode(content.encode("latin-1")),
            }
        )

    def _aliquots(self, key, delivery_state=None):
        """(perception, not registered, surcharge) aliquots of a customer delivering in ``delivery_state``."""
        partner = self.partners[key]
        delivery = partner
        if delivery_state:
            delivery = self.env["res.partner"].create(
                {"name": "Delivery %s" % key, "parent_id": partner.id, "type": "delivery", "state_id": delivery_state.id}
            )
        taxes = (self.tax_perc | self.tax_not_registered | self.tax_surcharge).with_context(
            l10n_ar_delivery_partner_id=delivery.id
        )
        return tuple(tax._l10n_ar_sircip_get_aliquot(partner) for tax in taxes)

    def _create_invoice_to(self, key, delivery_state=None, amount=1000.0, fiscal_position=None):
        """Draft invoice to a customer with the SIRCIP fiscal position and VAT 21%."""
        partner = self.partners[key]
        values = {
            "move_type": "out_invoice",
            "partner_id": partner.id,
            "journal_id": self.sale_journal.id,
            "company_id": self.company_ri.id,
            "invoice_date": self.today,
            "fiscal_position_id": (fiscal_position or self.fiscal_position).id,
            "l10n_latam_document_type_id": self.document_type["invoice_a"].id,
        }
        if delivery_state:
            values["partner_shipping_id"] = (
                self.env["res.partner"]
                .create(
                    {
                        "name": "Delivery %s" % key,
                        "parent_id": partner.id,
                        "type": "delivery",
                        "state_id": delivery_state.id,
                    }
                )
                .id
            )
        taxes = (fiscal_position or self.fiscal_position).map_tax(self.tax_21)
        values["invoice_line_ids"] = [
            Command.create(
                {
                    "product_id": self.product_iva_21.id,
                    "quantity": 1,
                    "price_unit": amount,
                    "tax_ids": [Command.set(taxes.ids)],
                }
            )
        ]
        return self.env["account.move"].with_context(default_move_type="out_invoice").create(values)

    def _sircip_lines(self, invoice):
        return invoice.line_ids.filtered(lambda x: x.tax_line_id.l10n_ar_sircip_record_type)
