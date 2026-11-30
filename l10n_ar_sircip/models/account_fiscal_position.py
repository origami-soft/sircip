##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import Command, _, api, fields, models

# AFIP tribute code of IIBB perceptions, same as the l10n_ar provincial groups
_AFIP_TRIBUTE_IIBB = "07"


class AccountFiscalPosition(models.Model):
    _inherit = "account.fiscal.position"

    l10n_ar_sircip_warning = fields.Text(string="SIRCIP Warning", compute="_compute_l10n_ar_sircip_warning")

    # In Odoo 17 the perceptions of a fiscal position are taxes added by its tax mapping lines (the mapped tax plus
    # the perception), so "the SIRCIP line" of Odoo 18 is here "the SIRCIP taxes among the destination taxes".

    def _l10n_ar_sircip_dest_taxes(self):
        self.ensure_one()
        return self.tax_ids.tax_dest_id

    def _l10n_ar_sircip_perceptions(self):
        """IIBB perception taxes (not SIRCIP) that the mapping of this fiscal position adds."""
        return self._l10n_ar_sircip_dest_taxes().filtered(
            lambda x: x.type_tax_use == "sale"
            and not x.l10n_ar_sircip_record_type
            and x.tax_group_id.l10n_ar_tribute_afip_code == _AFIP_TRIBUTE_IIBB
        )

    def _l10n_ar_sircip_taxes(self):
        return self._l10n_ar_sircip_dest_taxes().filtered("l10n_ar_sircip_record_type")

    def _l10n_ar_is_sircip_fp(self):
        self.ensure_one()
        return self == self.env.ref(
            "l10n_ar_sircip.fiscal_position_sircip_%s" % self.company_id.id, raise_if_not_found=False
        )

    @api.depends("company_id.l10n_ar_sircip_agent", "tax_ids.tax_dest_id", "sequence")
    def _compute_l10n_ar_sircip_warning(self):
        """Warn agent companies of perception positions lacking the SIRCIP taxes, holding adhered provinces, or
        ranked after the SIRCIP one."""
        adhered_states = self.env["res.country.state"].search([("l10n_ar_is_sircip", "=", True)])
        for rec in self:
            messages = []
            if rec.company_id.l10n_ar_sircip_agent and rec._origin:
                messages += rec._origin._l10n_ar_sircip_order_warnings()
            perceptions = rec._l10n_ar_sircip_perceptions()
            if rec.company_id.l10n_ar_sircip_agent and perceptions:
                if not rec._l10n_ar_sircip_taxes():
                    messages.append(
                        _("This fiscal position has perceptions but not the SIRCIP taxes: they are added when saving.")
                    )
                adhered = adhered_states.filtered(
                    lambda x: x.l10n_ar_jurisdiction_code
                    and x.l10n_ar_jurisdiction_code in perceptions.mapped("jurisdiction_code")
                )
                if adhered:
                    messages.append(
                        _(
                            "Perceptions of provinces adhered to SIRCIP: %(states)s. They are now collected through "
                            "SIRCIP, remove those taxes.",
                            states=", ".join(adhered.mapped("name")),
                        )
                    )
            rec.l10n_ar_sircip_warning = "\n".join(messages)

    def _l10n_ar_sircip_shadowed(self):
        """Auto-applied perception positions that tie with the SIRCIP one and do not come before it.

        Odoo picks the position by its ranking (responsibility, provinces, country, ...) and, on a tie, by the lowest
        sequence. The SIRCIP position covers the whole country with the same responsibilities, so a tied position
        that comes after it never applies and its provincial perceptions are lost, without any warning.
        """
        self.ensure_one()
        return self.search(
            [
                ("company_id", "=", self.company_id.id),
                ("id", "!=", self.id),
                ("auto_apply", "=", True),
                ("sequence", ">=", self.sequence),
                ("tax_ids.tax_dest_id.tax_group_id.l10n_ar_tribute_afip_code", "=", _AFIP_TRIBUTE_IIBB),
                ("country_id", "=", self.country_id.id),
                ("state_ids", "=", False),
                ("country_group_id", "=", False),
                ("vat_required", "=", self.vat_required),
                ("l10n_ar_afip_responsibility_type_ids", "in", self.l10n_ar_afip_responsibility_type_ids.ids),
            ]
        ).filtered(lambda x: not (x.zip_from and x.zip_to))

    def _l10n_ar_sircip_order_warnings(self):
        """Order warnings for the SIRCIP position and for the positions it shadows."""
        self.ensure_one()
        sircip = self.env.ref("l10n_ar_sircip.fiscal_position_sircip_%s" % self.company_id.id, raise_if_not_found=False)
        if not sircip or not sircip.auto_apply:
            return []
        if self == sircip:
            shadowed = sircip._l10n_ar_sircip_shadowed()
            if not shadowed:
                return []
            return [
                _(
                    "This fiscal position must be the last one (highest sequence) among the perception ones. "
                    "%(positions)s tie with it and come after it, so Odoo picks this one and never applies them.",
                    positions=", ".join(shadowed.mapped("display_name")),
                )
            ]
        if self in sircip._l10n_ar_sircip_shadowed():
            return [
                _(
                    "This fiscal position ties with %(sircip)s and comes after it, so Odoo picks that one and never "
                    "applies this one: give it a lower sequence.",
                    sircip=sircip.display_name,
                )
            ]
        return []

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._l10n_ar_sircip_ensure_taxes()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "tax_ids" in vals or "company_id" in vals:
            self._l10n_ar_sircip_ensure_taxes()
        return res

    def _l10n_ar_sircip_ensure_taxes(self):
        """An invoice takes a single fiscal position: on agent companies, every one with perceptions also needs the
        SIRCIP taxes, or SIRCIP would not be perceived on its invoices."""
        if self.env.context.get("l10n_ar_sircip_skip_ensure"):
            return
        for rec in self.filtered("company_id.l10n_ar_sircip_agent"):
            if rec._l10n_ar_sircip_perceptions() and not rec._l10n_ar_sircip_taxes():
                rec._l10n_ar_sircip_add_taxes()

    def _l10n_ar_sircip_add_taxes(self):
        """Add the SIRCIP taxes to the mapping of every sales VAT tax of the company, keeping the VAT tax itself where
        the position had no mapping for it."""
        self.ensure_one()
        sircip_taxes = self.company_id._l10n_ar_sircip_taxes()
        if not sircip_taxes:
            return
        vat_taxes = self.env["account.tax"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("type_tax_use", "=", "sale"),
                ("tax_group_id.l10n_ar_vat_afip_code", "!=", False),
            ]
        )
        commands = []
        for src in vat_taxes:
            mapped = self.tax_ids.filtered(lambda x: x.tax_src_id == src)
            if not mapped:
                commands.append(Command.create({"tax_src_id": src.id, "tax_dest_id": src.id}))
            missing = sircip_taxes - mapped.tax_dest_id
            commands += [Command.create({"tax_src_id": src.id, "tax_dest_id": tax.id}) for tax in missing]
        if commands:
            self.with_context(l10n_ar_sircip_skip_ensure=True).write({"tax_ids": commands})
