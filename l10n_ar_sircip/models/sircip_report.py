##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
import io
import zipfile

from odoo import api, fields, models
from odoo.addons.l10n_ar_account_reports.models.helpers import (
    get_pos_and_number,
    get_standard_lines_domain,
)
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round

# ARCA document code -> SIRCIP DDJJ document code (field 8)
_DOCUMENT_CODES = {
    "4": 3,  # receipts A, B and C
    "9": 3,
    "15": 3,
    "5": 4,  # cash sale notes A and B
    "10": 4,
    "19": 5,  # export invoice
    "20": 6,  # export debit note
    "21": 106,  # export credit note
    "17": 7,  # settlements
    "18": 7,
    "27": 7,
    "28": 7,
    "29": 7,
    "63": 7,
    "64": 7,
}
# Fallback by Odoo document type; other debits go as 20 and other credits as 120
_DOCUMENT_TYPES = {
    "invoice": 1,
    "debit_note": 2,
    "credit_note": 102,
}

# Record type (field 5) with no tax of its own; the rest come from account.tax.l10n_ar_sircip_record_type
_RECORD_INFORMATIVE = "2"


class L10nArSircipReportHandler(models.AbstractModel):
    _name = "l10n_ar.sircip.report.handler"
    _inherit = ["account.tax.report.handler"]
    _description = "Argentinian SIRCIP Report Custom Handler"

    def _custom_options_initializer(self, report, options, previous_options):
        super()._custom_options_initializer(report, options, previous_options=previous_options)
        options["buttons"].append(
            {
                "name": self.env._("TXT DDJJ SIRCIP"),
                "sequence": 30,
                "action": "export_file",
                "action_param": "sircip_ddjj_txt",
                "file_export_type": "ZIP",
                "branch_allowed": True,
            }
        )

    @api.model
    def _sircip_get_txt_lines(self, options):
        if options.get("all_entries"):
            raise UserError(
                self.env._(
                    "Can only generate TXT files using posted entries."
                    " Please remove Include unposted entries filter and try again"
                )
            )
        # The ORM decides which records the user can see (record rules and the companies of the report). Everything
        # else is read in batches from these ids.
        company_ids = self.env["account.report"].get_report_company_ids(options)
        domain = [
            ("tax_line_id.l10n_ar_sircip_record_type", "!=", False),
            # Only sales: a SIRCIP perception suffered on a vendor bill is not declared by the company
            ("tax_line_id.type_tax_use", "=", "sale"),
        ] + get_standard_lines_domain(company_ids, options)
        return self.env["account.move.line"].search(domain, order="date, id")

    def sircip_ddjj_txt(self, options):
        """SIRCIP DDJJ TXT: 17-field CSV, one record per perception.

        Fields: 1 CUIT, 2 period CRC, 3 date, 4 regime (always 1), 5 record type, 6 exempt operation code
        (always 0), 7 delivery jurisdiction, 8 document type, 9 letter, 10 point of sale, 11 number, 12 base,
        13 aliquot, 14 amount (12 x 13 / 100, rounded to 2), 15 original document (credit notes), 16 refund CRC
        (not used yet), 17 ABM (A).

        Record types 1, 4 and 5 come from the line tax, also on credit notes, which go with negative amounts and
        the original invoice. Type 2 (informative, letter A) comes from the period invoices to those customers.
        Type 3 (excluded) is not supported yet.
        Sources: the SIRCIP record design and operating guide of the Comision Arbitral.

        Queries do not grow with the number of records: the padron data of the period is read once, the tax bases
        with one grouped read, and the rest is prefetched by the ORM in batches.
        """
        move_lines = self._sircip_get_txt_lines(options)
        moves = move_lines.move_id
        originals = moves.filtered(lambda m: m.move_type == "out_refund").reversed_entry_id
        date_from = fields.Date.to_date(options["date"]["date_from"])
        date_to = fields.Date.to_date(options["date"]["date_to"])
        dates = [date_from, date_to, *originals.mapped("date")]
        padron = self._sircip_padron_cache(min(dates), max(dates))
        ctx = {
            "padron": padron,
            "bases": self._sircip_tax_bases(move_lines),
            "vat": {},
        }
        rows = []
        for line in move_lines:
            tax = line.tax_line_id
            sign = -1 if line.move_id.move_type == "out_refund" else 1
            base = ctx["bases"].get((line.move_id.id, tax.id), 0.0)
            rows.append(
                self._sircip_ddjj_row(
                    line.move_id, line.date, tax.l10n_ar_sircip_record_type, sign * abs(base), tax.amount, ctx
                )
            )
        rows += self._sircip_informative_rows(options, ctx)
        content = "".join(",".join(row) + "\r\n" for row in rows)
        # The portal takes a ZIP with a single TXT, and the record count and total amount typed by hand: they go in
        # the file name so they are at hand when filing.
        periods = sorted({date_from.strftime("%Y%m"), date_to.strftime("%Y%m")})
        total = sum(float(row[13]) for row in rows)
        name = "_".join(["SIRCIP_DDJJ", *periods, "registros-%d" % len(rows), "total-%.2f" % total])
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            zip_file.writestr("%s.txt" % name, content)
        return {
            "file_name": "%s.zip" % name,
            "file_content": buffer.getvalue(),
            "file_type": "zip",
        }

    # ------------------------------------------------------------------
    # Batch reads
    # ------------------------------------------------------------------
    @api.model
    def _sircip_tax_bases(self, move_lines):
        """Base of each perception: sum of the balance of the lines of the move that carry the tax, for every
        (move, tax) with one grouped read, instead of walking the lines of the move once per perception."""
        if not move_lines:
            return {}
        groups = self.env["account.move.line"]._read_group(
            [("move_id", "in", move_lines.move_id.ids), ("tax_ids", "in", move_lines.tax_line_id.ids)],
            groupby=["move_id", "tax_ids"],
            aggregates=["balance:sum"],
        )
        return {(move.id, tax.id): balance for move, tax, balance in groups}

    @api.model
    def _sircip_padron_cache(self, date_from, date_to):
        """SIRCIP padron data stored on the partners that is valid in some day of the range, in one search:
        {partner id: [(from date, to date, parsed ref), ...]} in the search order."""
        records = (
            self.env["l10n_ar.partner.tax"]
            .sudo()
            .search(
                [
                    ("tax_id.l10n_ar_sircip_record_type", "!=", False),
                    ("from_date", "<=", date_to),
                    ("to_date", ">=", date_from),
                ]
            )
        )
        parse = self.env["account.fiscal.position.l10n_ar_tax"]._sircip_parse_ref
        cache = {}
        for record in records:
            cache.setdefault(record.partner_id.id, []).append((record.from_date, record.to_date, parse(record.ref)))
        return cache

    def _sircip_padron_data(self, move, ctx):
        """SIRCIP padron data stored on the partner for the month of the move."""
        for from_date, to_date, data in ctx["padron"].get(move.commercial_partner_id.id, ()):
            if from_date <= move.date <= to_date:
                return data
        return self.env["account.fiscal.position.l10n_ar_tax"]._sircip_parse_ref(False)

    def _sircip_crc(self, move, ctx):
        return self._sircip_padron_data(move, ctx)["crc"]

    # ------------------------------------------------------------------
    # Rows
    # ------------------------------------------------------------------
    def _sircip_ddjj_row(self, move, date, record_type, base, aliquot, ctx):
        partner = move.commercial_partner_id
        delivery_state = (move.partner_shipping_id or move.partner_id).state_id or partner.state_id
        if not delivery_state.jurisdiction_code:
            raise ValidationError(
                self.env._(
                    "The delivery province of %(move)s has no jurisdiction code, required by the SIRCIP DDJJ.",
                    move=move.display_name,
                )
            )
        doc_type = move.l10n_latam_document_type_id
        pos, number = get_pos_and_number(move.l10n_latam_document_number or "")
        crc = self._sircip_crc(move, ctx)
        original_number = ""
        if move.move_type == "out_refund":
            original = move.reversed_entry_id
            if not original:
                raise ValidationError(
                    self.env._(
                        "Credit note %(move)s has no original invoice. It is mandatory in the SIRCIP DDJJ.",
                        move=move.display_name,
                    )
                )
            original_type = original.l10n_latam_document_type_id
            original_pos, original_doc_number = get_pos_and_number(original.l10n_latam_document_number or "")
            original_number = "%03d%s%05d%08d" % (
                self._sircip_document_code(original),
                original_type.l10n_ar_letter or "",
                int(original_pos or 0),
                int(original_doc_number or 0),
            )
            crc = self._sircip_crc(original, ctx)
        vat = ctx["vat"]
        if partner.id not in vat:
            vat[partner.id] = partner.ensure_vat()
        return [
            vat[partner.id],
            crc,
            date.strftime("%d/%m/%Y"),
            "1",
            record_type,
            "0",
            delivery_state.jurisdiction_code,
            str(self._sircip_document_code(move)),
            doc_type.l10n_ar_letter or "",
            str(int(pos or 0)),
            str(int(number or 0)),
            "%.2f" % base,
            "%.2f" % aliquot,
            "%.2f" % float_round(base * aliquot / 100.0, precision_digits=2),
            original_number,
            "",
            "A",
        ]

    def _sircip_document_code(self, move):
        """SIRCIP DDJJ document code (field 8) of the move."""
        doc_type = move.l10n_latam_document_type_id
        code = _DOCUMENT_CODES.get(doc_type.code) or _DOCUMENT_TYPES.get(doc_type.internal_type)
        if code:
            return code
        return 120 if move.move_type == "out_refund" else 20

    def _sircip_informative_moves(self, options, letter_a_partner_ids=None):
        """Invoices of the period that may need a type 2 record: SIRCIP fiscal position, customer in the padron
        with letter A. The letter is filtered in the database, with the partners found in the padron cache."""
        company_ids = self.env["account.report"].get_report_company_ids(options)
        fiscal_positions = self.env["account.fiscal.position"].search(
            [("l10n_ar_tax_ids.default_tax_id.l10n_ar_sircip_record_type", "!=", False)]
        )
        domain = [
            ("company_id", "in", company_ids),
            ("move_type", "=", "out_invoice"),
            ("state", "=", "posted"),
            ("date", ">=", options["date"]["date_from"]),
            ("date", "<=", options["date"]["date_to"]),
            ("fiscal_position_id", "in", fiscal_positions.ids),
        ]
        if letter_a_partner_ids is not None:
            domain.append(("commercial_partner_id", "in", list(letter_a_partner_ids)))
        return self.env["account.move"].search(domain, order="date, id")

    def _sircip_informative_rows(self, options, ctx):
        """Type 2 records: invoices of the period to letter A (0%) customers, delivered in any province, which carry
        no perception but must be declared."""
        letter_a_partner_ids = {
            partner_id
            for partner_id, entries in ctx["padron"].items()
            if any(data["in_padron"] and not data["aliquot"] for _from, _to, data in entries)
        }
        rows = []
        for move in self._sircip_informative_moves(options, letter_a_partner_ids):
            data = self._sircip_padron_data(move, ctx)
            if data["in_padron"] and not data["aliquot"]:
                rows.append(
                    self._sircip_ddjj_row(
                        move, move.date, _RECORD_INFORMATIVE, abs(move.amount_untaxed_signed), 0.0, ctx
                    )
                )
        return rows
