##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

# DDJJ TXT record type (field 5) declared by each SIRCIP tax. Types 2 (informative), 3 (excluded) and
# 6 (cancelled) have no tax: 2 comes from the period invoices, 6 from credit notes.
SIRCIP_RECORD_PERCEPTION = "1"
SIRCIP_RECORD_NOT_REGISTERED = "4"
SIRCIP_RECORD_SURCHARGE = "5"


class AccountTax(models.Model):
    _inherit = "account.tax"

    amount_type = fields.Selection(
        selection_add=[("sircip", "Percepción SIRCIP")],
        ondelete={"sircip": "set default"},
    )
    l10n_ar_sircip_record_type = fields.Selection(
        [
            (SIRCIP_RECORD_PERCEPTION, "1 - Percepción"),
            (SIRCIP_RECORD_NOT_REGISTERED, "4 - No inscripto"),
            (SIRCIP_RECORD_SURCHARGE, "5 - Sobretasa"),
        ],
        string="SIRCIP Record Type",
        help="Record type (field 5) with which this tax is reported in the SIRCIP DDJJ file. It also defines how the "
        "tax is computed:\n"
        "* 1 - Percepción: the letter aliquot of the customer in the SIRCIP padron.\n"
        "* 4 - No inscripto: the tax amount, if the customer is not in the padron and the delivery is in a province "
        "adhered to SIRCIP.\n"
        "* 5 - Sobretasa: the tax amount, if the customer is in the padron and has digit 2 (adhered, no alta) in the "
        "delivery province.",
    )

    @api.constrains("amount_type", "l10n_ar_sircip_record_type", "invoice_repartition_line_ids")
    def _check_l10n_ar_sircip(self):
        tag = self.env.ref("l10n_ar_sircip.tag_jurisdiccion_sircip", raise_if_not_found=False)
        for rec in self:
            if rec.amount_type == "sircip" and not rec.l10n_ar_sircip_record_type:
                raise ValidationError(_("The SIRCIP taxes need a SIRCIP record type (tax %s).", rec.display_name))
            if rec.l10n_ar_sircip_record_type and rec.amount_type != "sircip":
                raise ValidationError(
                    _("The SIRCIP record type only applies to taxes computed as SIRCIP (tax %s).", rec.display_name)
                )
            # The padron aliquots of the partner are looked up by tag, and the settlement journal too
            if rec.amount_type == "sircip" and tag and tag not in rec.invoice_repartition_line_ids.tag_ids:
                raise ValidationError(
                    _(
                        "The SIRCIP taxes need the tag %(tag)s in their repartition lines (tax %(tax)s).",
                        tag=tag.name,
                        tax=rec.display_name,
                    )
                )

    def _compute_amount(self, base_amount, price_unit, quantity=1.0, product=None, partner=None, fixed_multiplicator=1):
        if self.amount_type != "sircip":
            return super()._compute_amount(
                base_amount, price_unit, quantity, product, partner, fixed_multiplicator=fixed_multiplicator
            )
        return base_amount * self.sudo()._l10n_ar_sircip_get_aliquot(partner) / 100.0

    # -------------------------------------------------------------------------
    # SIRCIP computation
    # -------------------------------------------------------------------------

    def _l10n_ar_sircip_date(self):
        """Date of the padron month: the document date sent in context, by ``l10n_ar_sircip_date`` or, as
        l10n_ar_account_withholding does, by ``invoice_date``."""
        date = self.env.context.get("l10n_ar_sircip_date") or self.env.context.get("invoice_date")
        date = fields.Date.to_date(date) if date else False
        # Patch of l10n_ar_account_withholding: some flows send the epoch to force exchange rate updates
        if not date or str(date) == "1970-01-01":
            date = fields.Date.context_today(self)
        return date

    def _l10n_ar_sircip_get_aliquot(self, partner):
        """Aliquot (%) of this SIRCIP tax for the partner, the delivery province (context
        ``l10n_ar_delivery_partner_id``) and the date."""
        self.ensure_one()
        partner = partner and partner.sudo()
        if not partner:
            return 0.0
        commercial = partner.commercial_partner_id
        delivery_id = self.env.context.get("l10n_ar_delivery_partner_id")
        delivery = self.env["res.partner"].sudo().browse(delivery_id) if delivery_id else commercial
        state = delivery.state_id or commercial.state_id

        data = self._l10n_ar_sircip_padron_data(commercial, self._l10n_ar_sircip_date())
        record_type = self.l10n_ar_sircip_record_type
        if record_type == SIRCIP_RECORD_PERCEPTION:
            return data["aliquot"] if data["in_padron"] else 0.0
        if record_type == SIRCIP_RECORD_NOT_REGISTERED:
            return self.amount if not data["in_padron"] and state.l10n_ar_is_sircip else 0.0
        if record_type == SIRCIP_RECORD_SURCHARGE:
            return self.amount if data["in_padron"] and state._l10n_ar_sircip_campo7_digit(data["campo7"]) == 2 else 0.0
        return 0.0

    def _l10n_ar_sircip_padron_data(self, partner, date):
        """Padron data of the partner for the month of ``date``.

        Cached once per partner, company and month in ``res.partner.arba_alicuot`` (CRC in the voucher number, letter
        and field 7 in their own fields), because the taxes depend on each invoice's delivery province.
        """
        self.ensure_one()
        tag = self.env.ref("l10n_ar_sircip.tag_jurisdiccion_sircip")
        company = self.company_id
        from_date = date + relativedelta(day=1)
        to_date = from_date + relativedelta(months=1, days=-1)
        Alicuot = self.env["res.partner.arba_alicuot"].sudo()
        cache = Alicuot.search(
            [
                ("partner_id", "=", partner.id),
                ("company_id", "=", company.id),
                ("tag_id", "=", tag.id),
                ("from_date", "=", from_date),
                ("to_date", "=", to_date),
            ],
            limit=1,
        )
        if not cache:
            padron_file = (
                self.env["res.company.jurisdiction.padron"]
                .sudo()
                .search(
                    [
                        ("company_id", "=", company.id),
                        ("jurisdiction_id", "=", tag.id),
                        ("l10n_ar_padron_from_date", "<=", date),
                        ("l10n_ar_padron_to_date", ">=", date),
                    ],
                    limit=1,
                )
            )
            if not padron_file:
                raise UserError(
                    _(
                        "No SIRCIP padron loaded for the period %(from)s to %(to)s. "
                        "Upload it at 'Accounting / Configuration / AFIP / Company Aliquot Padron' "
                        "using the 'SIRCIP' jurisdiction.",
                        **{"from": from_date, "to": to_date},
                    )
                )
            in_padron, aliquot, campo7, crc, letter = padron_file._get_sircip_aliquot(partner)
            cache = Alicuot.create(
                {
                    "partner_id": partner.id,
                    "company_id": company.id,
                    "tag_id": tag.id,
                    "from_date": from_date,
                    "to_date": to_date,
                    "numero_comprobante": crc if in_padron else "No inscripto",
                    "alicuota_percepcion": aliquot,
                    "l10n_ar_sircip_in_padron": in_padron,
                    "l10n_ar_sircip_letter": letter,
                    "l10n_ar_sircip_campo7": campo7,
                }
            )
        return cache._l10n_ar_sircip_data()
