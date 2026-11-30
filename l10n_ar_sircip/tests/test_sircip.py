##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
import base64
import io
import zipfile

from dateutil.relativedelta import relativedelta
from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import TestSircipCommon, campo7


@tagged("post_install", "-at_install", "l10n_ar_sircip")
class TestSircipPadron(TestSircipCommon):
    def test_lookup(self):
        in_padron, aliquot, field7, crc, letter = self.padron._get_sircip_aliquot(self.partners["digit1"])
        self.assertTrue(in_padron)
        self.assertEqual(aliquot, 3.0)
        self.assertEqual(letter, "T")
        self.assertEqual(crc, self.crc["digit1"])
        self.assertEqual(field7, campo7({"906": 1, "917": 1}))

    def test_not_in_padron(self):
        self.assertEqual(self.padron._get_sircip_aliquot(self.partners["not_registered"])[0], False)

    def test_zip_file(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zip_file:
            zip_file.writestr("padron.txt", self.padron_content)
        self.padron.file_padron = base64.b64encode(buffer.getvalue())
        self.assertEqual(self.padron._get_sircip_aliquot(self.partners["digit2"])[1], 0.3)

    def test_zip_with_several_files(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zip_file:
            zip_file.writestr("a.txt", self.padron_content)
            zip_file.writestr("b.txt", self.padron_content)
        with self.assertRaises(ValidationError):
            self.padron.file_padron = base64.b64encode(buffer.getvalue())

    def test_period_must_match_month(self):
        next_month = self.today + relativedelta(months=1)
        with self.assertRaises(ValidationError):
            self._create_padron(next_month, self.padron_content)

    def test_no_padron_for_the_month(self):
        tax = self.tax_perc.with_context(l10n_ar_sircip_date=self.today + relativedelta(months=3))
        with self.assertRaises(UserError):
            tax._l10n_ar_sircip_get_aliquot(self.partners["digit1"])

    def test_other_jurisdictions_still_only_arba(self):
        with self.assertRaises(ValidationError):
            self.env["res.company.jurisdiction.padron"].create(
                {
                    "company_id": self.company_ri.id,
                    "jurisdiction_id": self.env.ref("l10n_ar_ux.tag_tax_jurisdiccion_901").id,
                    "l10n_ar_padron_from_date": self.today,
                    "l10n_ar_padron_to_date": self.today,
                    "file_padron": base64.b64encode(b"x"),
                }
            )


@tagged("post_install", "-at_install", "l10n_ar_sircip")
class TestSircipTax(TestSircipCommon):
    def test_digit_1(self):
        self.assertEqual(self._aliquots("digit1"), (3.0, 0.0, 0.0))

    def test_digit_2_adds_surcharge(self):
        self.assertEqual(self._aliquots("digit2"), (0.3, 0.0, 1.0))

    def test_digit_3(self):
        self.assertEqual(self._aliquots("digit3"), (0.3, 0.0, 0.0))

    def test_digit_comes_from_the_delivery_province(self):
        # Digit 2 in Chaco, 1 in Salta: the delivery decides, not the province of the customer
        self.assertEqual(self._aliquots("digit2", delivery_state=self.salta), (0.3, 0.0, 0.0))

    def test_letter_a_no_perception(self):
        self.assertEqual(self._aliquots("letter_a"), (0.0, 0.0, 0.0))

    def test_letter_a_with_digit_2_only_surcharge(self):
        self.assertEqual(self._aliquots("letter_a_digit2"), (0.0, 0.0, 1.0))

    def test_not_registered_adhered_province(self):
        self.assertEqual(self._aliquots("not_registered"), (0.0, 2.0, 0.0))

    def test_not_registered_delivery_not_adhered(self):
        self.assertEqual(self._aliquots("not_registered_not_adhered"), (0.0, 0.0, 0.0))

    def test_not_registered_delivery_decides(self):
        # The customer is in a non adhered province but the delivery is in an adhered one
        self.assertEqual(self._aliquots("not_registered_not_adhered", delivery_state=self.chaco), (0.0, 2.0, 0.0))

    def test_padron_data_is_cached_per_month(self):
        Alicuot = self.env["res.partner.arba_alicuot"]
        partner = self.partners["digit1"]
        self._aliquots("digit1")
        cache = Alicuot.search([("partner_id", "=", partner.id), ("tag_id", "=", self.sircip_tag.id)])
        self.assertEqual(len(cache), 1)
        self.assertEqual(cache.numero_comprobante, self.crc["digit1"])
        self.assertEqual(cache.l10n_ar_sircip_letter, "T")
        # Not in the padron: stored too, so the padron file is not read again
        self._aliquots("not_registered")
        cache = Alicuot.search(
            [("partner_id", "=", self.partners["not_registered"].id), ("tag_id", "=", self.sircip_tag.id)]
        )
        self.assertEqual(cache.numero_comprobante, "No inscripto")
        self.assertFalse(cache.l10n_ar_sircip_in_padron)

    def test_constraints(self):
        with self.assertRaises(ValidationError):
            self.tax_perc.l10n_ar_sircip_record_type = False
        with self.assertRaises(ValidationError):
            self.tax_21.l10n_ar_sircip_record_type = "1"

    def test_tax_data(self):
        for tax in self.tax_perc | self.tax_not_registered | self.tax_surcharge:
            self.assertEqual(tax.amount_type, "sircip")
            self.assertEqual(tax.tax_group_id.l10n_ar_tribute_afip_code, "07")
            tax_line = tax.invoice_repartition_line_ids.filtered(lambda x: x.repartition_type == "tax")
            self.assertEqual(tax_line.account_id, self.sircip_account)
            self.assertIn(self.sircip_tag, tax_line.tag_ids)
            self.assertIn(self.settlement_tag, tax_line.tag_ids)


@tagged("post_install", "-at_install", "l10n_ar_sircip")
class TestSircipSetup(TestSircipCommon):
    def test_setup_is_idempotent(self):
        taxes = self.company_ri._l10n_ar_sircip_taxes()
        self.assertEqual(len(taxes), 3)
        fiscal_pos_lines = len(self.fiscal_position.tax_ids)
        self.company_ri._l10n_ar_sircip_setup()
        self.assertEqual(self.company_ri._l10n_ar_sircip_taxes(), taxes)
        self.assertEqual(len(self.fiscal_position.tax_ids), fiscal_pos_lines)
        self.assertEqual(
            self.env["account.journal"].search_count([("code", "=", "SIRC"), ("company_id", "=", self.company_ri.id)]), 1
        )

    def test_fiscal_position_maps_vat_to_vat_plus_sircip(self):
        mapped = self.fiscal_position.map_tax(self.tax_21)
        self.assertEqual(mapped, self.tax_21 | self.company_ri._l10n_ar_sircip_taxes())

    def test_position_with_perceptions_gets_sircip(self):
        # The chart brings the provincial perceptions archived
        self.tax_perc_iibb.active = True
        fiscal_position = self.env["account.fiscal.position"].create(
            {
                "name": "Perception ARBA test",
                "company_id": self.company_ri.id,
                "tax_ids": [
                    Command.create({"tax_src_id": self.tax_21.id, "tax_dest_id": self.tax_21.id}),
                    Command.create({"tax_src_id": self.tax_21.id, "tax_dest_id": self.tax_perc_iibb.id}),
                ],
            }
        )
        self.assertEqual(
            fiscal_position.tax_ids.tax_dest_id.filtered("l10n_ar_sircip_record_type"),
            self.company_ri._l10n_ar_sircip_taxes(),
        )
        # The perception of the province is kept
        self.assertIn(self.tax_perc_iibb, fiscal_position.map_tax(self.tax_21))
        # Saving again does not duplicate anything
        lines = len(fiscal_position.tax_ids)
        fiscal_position.write({"name": "Renamed", "tax_ids": []})
        self.assertEqual(len(fiscal_position.tax_ids), lines)

    def test_position_without_perceptions_is_untouched(self):
        fiscal_position = self.env["account.fiscal.position"].create(
            {
                "name": "No perceptions",
                "company_id": self.company_ri.id,
                "tax_ids": [Command.create({"tax_src_id": self.tax_21.id, "tax_dest_id": self.tax_0.id})],
            }
        )
        self.assertFalse(fiscal_position.tax_ids.tax_dest_id.filtered("l10n_ar_sircip_record_type"))

    def test_warning_shadowed_position(self):
        sircip = self.fiscal_position
        other = sircip.copy({"name": "Same ranking after SIRCIP", "sequence": sircip.sequence + 1})
        self.env.invalidate_all()
        self.assertIn(other.display_name, sircip.l10n_ar_sircip_warning)
        self.assertIn(sircip.display_name, other.l10n_ar_sircip_warning)
        other.sequence = sircip.sequence - 1
        self.env.invalidate_all()
        self.assertFalse(other.l10n_ar_sircip_warning)

    def test_agent_company_only(self):
        self.company_ri.l10n_ar_sircip_agent = False
        fiscal_position = self.env["account.fiscal.position"].create(
            {
                "name": "Perception ARBA test",
                "company_id": self.company_ri.id,
                "tax_ids": [Command.create({"tax_src_id": self.tax_21.id, "tax_dest_id": self.tax_perc_iibb.id})],
            }
        )
        self.assertFalse(fiscal_position.tax_ids.tax_dest_id.filtered("l10n_ar_sircip_record_type"))


@tagged("post_install", "-at_install", "l10n_ar_sircip")
class TestSircipInvoice(TestSircipCommon):
    def _amounts(self, invoice):
        return {line.tax_line_id.l10n_ar_sircip_record_type: line.credit for line in self._sircip_lines(invoice)}

    def test_digit_1_invoice(self):
        invoice = self._create_invoice_to("digit1")
        # 3% of the untaxed amount, plus VAT
        self.assertEqual(self._amounts(invoice), {"1": 30.0})
        self.assertEqual(invoice.amount_total, 1000 * 1.21 + 30.0)

    def test_digit_2_invoice_has_two_lines(self):
        invoice = self._create_invoice_to("digit2")
        self.assertEqual(self._amounts(invoice), {"1": 3.0, "5": 10.0})

    def test_not_registered_invoice(self):
        invoice = self._create_invoice_to("not_registered")
        self.assertEqual(self._amounts(invoice), {"4": 20.0})

    def test_not_registered_not_adhered_has_no_perception(self):
        invoice = self._create_invoice_to("not_registered_not_adhered")
        self.assertFalse(self._amounts(invoice))
        self.assertEqual(invoice.amount_total, 1210.0)

    def test_letter_a_has_no_perception(self):
        invoice = self._create_invoice_to("letter_a")
        self.assertFalse(self._amounts(invoice))

    def test_delivery_province_change_recomputes(self):
        invoice = self._create_invoice_to("digit2")
        self.assertEqual(self._amounts(invoice), {"1": 3.0, "5": 10.0})
        salta = self.env["res.partner"].create(
            {
                "name": "Delivery Salta",
                "parent_id": self.partners["digit2"].id,
                "type": "delivery",
                "state_id": self.salta.id,
            }
        )
        # Digit 1 in Salta: no surcharge
        invoice.partner_shipping_id = salta
        self.assertEqual(self._amounts(invoice), {"1": 3.0})

    def test_tax_totals_include_sircip(self):
        invoice = self._create_invoice_to("digit1")
        groups = invoice.tax_totals["groups_by_subtotal"]
        names = [group["tax_group_name"] for subtotal in groups.values() for group in subtotal]
        self.assertIn("SIRCIP", names)

    def test_report_does_not_break(self):
        invoice = self._create_invoice_to("digit2")
        self.assertTrue(invoice._l10n_ar_get_invoice_totals_for_report())


@tagged("post_install", "-at_install", "l10n_ar_sircip")
class TestSircipDdjj(TestSircipCommon):
    def _post(self, invoice, number):
        invoice.l10n_latam_document_number = "%05d-%08d" % (int(self.sale_journal.l10n_ar_afip_pos_number), number)
        invoice.action_post()
        self.assertEqual(invoice.state, "posted")
        return invoice

    def _rows(self, invoices):
        lines = invoices.line_ids.filtered("tax_line_id.l10n_ar_sircip_record_type")
        files = self.settlement_journal.iibb_aplicado_sircip_files_values(lines)
        self.assertEqual(len(files), 1)
        with zipfile.ZipFile(io.BytesIO(files[0]["txt_content"])) as zip_file:
            names = zip_file.namelist()
            self.assertEqual(names, [files[0]["txt_filename"].replace(".zip", ".txt")])
            content = zip_file.read(names[0]).decode()
        return files[0], [row.split(",") for row in content.splitlines()]

    def test_perception_and_surcharge_rows(self):
        invoice = self._post(self._create_invoice_to("digit2"), 3431222)
        file_values, rows = self._rows(invoice)
        self.assertEqual(len(rows), 2)
        perception, surcharge = sorted(rows, key=lambda x: x[4])
        partner = self.partners["digit2"]
        self.assertEqual(perception[0], partner.vat)
        self.assertEqual(perception[1], self.crc["digit2"])
        self.assertEqual(perception[3:7], ["1", "1", "0", "906"])
        self.assertEqual(perception[7:9], ["1", "A"])
        self.assertEqual(perception[9:11], [str(int(self.sale_journal.l10n_ar_afip_pos_number)), "3431222"])
        self.assertEqual(perception[11:14], ["1000.00", "0.30", "3.00"])
        self.assertEqual(perception[14:], ["", "", "A"])
        self.assertEqual(surcharge[4], "5")
        self.assertEqual(surcharge[11:14], ["1000.00", "1.00", "10.00"])
        self.assertIn("2", str(file_values["notes"]))
        self.assertIn("13.00", str(file_values["notes"]))

    def test_not_registered_row_has_no_crc(self):
        invoice = self._post(self._create_invoice_to("not_registered"), 1)
        _file_values, rows = self._rows(invoice)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "")
        self.assertEqual(rows[0][4], "4")
        self.assertEqual(rows[0][11:14], ["1000.00", "2.00", "20.00"])

    def test_informative_row_for_letter_a(self):
        perception_invoice = self._post(self._create_invoice_to("digit1"), 1)
        informative_invoice = self._post(self._create_invoice_to("letter_a"), 2)
        _file_values, rows = self._rows(perception_invoice)
        informative = [row for row in rows if row[4] == "2"]
        self.assertEqual(len(informative), 1)
        self.assertEqual(informative[0][0], informative_invoice.commercial_partner_id.vat)
        self.assertEqual(informative[0][11:14], ["1000.00", "0.00", "0.00"])

    def test_credit_note_row(self):
        invoice = self._post(self._create_invoice_to("digit1"), 3431222)
        refund = self._create_credit_note(invoice)
        refund.l10n_latam_document_number = "%05d-%08d" % (int(self.sale_journal.l10n_ar_afip_pos_number), 5)
        refund.action_post()
        _file_values, rows = self._rows(refund)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row[4], "1")
        self.assertEqual(row[7], "102")
        self.assertEqual(row[11:14], ["-1000.00", "3.00", "-30.00"])
        self.assertEqual(row[14], "001A%05d%08d" % (int(self.sale_journal.l10n_ar_afip_pos_number), 3431222))
        self.assertEqual(row[1], self.crc["digit1"])

    def test_missing_jurisdiction_code(self):
        invoice = self._post(self._create_invoice_to("digit1"), 1)
        invoice.partner_id.state_id.l10n_ar_jurisdiction_code = False
        with self.assertRaises(ValidationError):
            self._rows(invoice)
