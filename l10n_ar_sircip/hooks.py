##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
import logging

from dateutil.relativedelta import relativedelta
from odoo import Command, _, fields
from odoo.exceptions import UserError

from .models.account_tax import (
    SIRCIP_RECORD_NOT_REGISTERED,
    SIRCIP_RECORD_PERCEPTION,
    SIRCIP_RECORD_SURCHARGE,
)

_logger = logging.getLogger(__name__)

# Per-company taxes: (xmlid key, name, amount, DDJJ record type). Odoo 17 computes the aliquot of the perception from
# the padron, so there is one tax per record type (no copies per aliquot and province as in Odoo 18). The amount is
# only used by the "no inscripto" (2%) and the surcharge (1%).
# Names are the legal wording the Comisión Arbitral requires on the invoice.
SIRCIP_TAXES = [
    ("tax_sircip_percepcion", "Percepción SIRCIP", 0.0, SIRCIP_RECORD_PERCEPTION),
    ("tax_sircip_no_inscripto", "Percepción SIRCIP por no inscripto", 2.0, SIRCIP_RECORD_NOT_REGISTERED),
    ("tax_sircip_sobretasa", "Percepción SIRCIP por falta de alta", 1.0, SIRCIP_RECORD_SURCHARGE),
]

# AFIP tribute code of IIBB perceptions, same as the l10n_ar provincial groups
_AFIP_TRIBUTE_IIBB = "07"


def l10n_ar_sircip_post_init_hook(env):
    """With demo data, set the demo RI company as SIRCIP agent with its padron; otherwise do nothing."""
    company = env.ref("l10n_ar.company_ri", raise_if_not_found=False)
    if not company or not env.ref("base.user_demo", raise_if_not_found=False):
        return
    company.l10n_ar_sircip_agent = True
    company._l10n_ar_sircip_setup()
    _setup_demo_sircip_padron_data(env, company)


def _xmlid(env, name, record):
    env["ir.model.data"].create(
        {"name": name, "module": "l10n_ar_sircip", "model": record._name, "res_id": record.id, "noupdate": True}
    )


def _get_or_create_account(env, company):
    """Return the settings account, or create one next to the chart's applied IIBB perception accounts."""
    if company.l10n_ar_sircip_account_id:
        return company.l10n_ar_sircip_account_id
    account = env.ref("l10n_ar_sircip.account_sircip_%s" % company.id, raise_if_not_found=False)
    if not account:
        sibling = env.ref("account.%s_ri_percepcion_iibb_tf_aplicada" % company.id, raise_if_not_found=False)
        if not sibling:
            raise UserError(
                _(
                    "The chart of accounts of %(company)s has no account for applied IIBB perceptions. Set the "
                    "'SIRCIP Perception Account' in the Accounting settings.",
                    company=company.name,
                )
            )
        Account = env["account.account"].with_company(company)
        account = Account.create(
            {
                "name": "Percepción IIBB SIRCIP aplicada",
                "code": _next_account_code(Account, company, sibling.code),
                "account_type": sibling.account_type,
                "company_id": company.id,
            }
        )
        _xmlid(env, "account_sircip_%s" % company.id, account)
    company.l10n_ar_sircip_account_id = account
    return account


def _next_account_code(Account, company, code):
    """First free code after ``code``, raising its last numeric segment (2.1.3.02.260 -> 2.1.3.02.261)."""
    prefix, sep, last = code.rpartition(".")
    number = int(last) if last.isdigit() else 0
    while True:
        number += 1
        new_code = "%s%s%0*d" % (prefix, sep, len(last), number)
        if not Account.search_count([("company_id", "=", company.id), ("code", "=", new_code)]):
            return new_code


def _create_sircip_data_for_company(env, company):
    Tax = env["account.tax"].with_company(company)
    FiscalPos = env["account.fiscal.position"].with_company(company)

    tax_group = env.ref("l10n_ar_sircip.tax_group_sircip_%s" % company.id, raise_if_not_found=False)
    if not tax_group:
        tax_group = (
            env["account.tax.group"]
            .with_company(company)
            .create({"name": "SIRCIP", "company_id": company.id, "l10n_ar_tribute_afip_code": _AFIP_TRIBUTE_IIBB})
        )
        _xmlid(env, "tax_group_sircip_%s" % company.id, tax_group)

    # The taxes share the account, the jurisdiction tag (padron lookup) and the tag the settlement journal relies on
    account = _get_or_create_account(env, company)
    tags = env.ref("l10n_ar_sircip.tag_jurisdiccion_sircip") | env.ref("l10n_ar_sircip.tag_perc_iibb_sircip_aplicada")
    settlement_tag = env.ref("l10n_ar_sircip.tag_perc_iibb_sircip_aplicada")
    repartition = [
        Command.clear(),
        Command.create({"repartition_type": "base"}),
        Command.create({"repartition_type": "tax", "account_id": account.id, "tag_ids": [Command.set(tags.ids)]}),
    ]
    for key, name, amount, record_type in SIRCIP_TAXES:
        if env.ref("l10n_ar_sircip.%s_%s" % (key, company.id), raise_if_not_found=False):
            continue
        tax = Tax.create(
            {
                "name": name,
                "amount": amount,
                "amount_type": "sircip",
                "type_tax_use": "sale",
                "tax_group_id": tax_group.id,
                "l10n_ar_sircip_record_type": record_type,
                "company_id": company.id,
                "invoice_repartition_line_ids": repartition,
                "refund_repartition_line_ids": repartition,
            }
        )
        _xmlid(env, "%s_%s" % (key, company.id), tax)

    # Catch-all fiscal position, last among the perception ones
    fiscal_pos = env.ref("l10n_ar_sircip.fiscal_position_sircip_%s" % company.id, raise_if_not_found=False)
    if not fiscal_pos:
        ivari = env.ref("l10n_ar.res_IVARI", raise_if_not_found=False)
        fiscal_pos = FiscalPos.with_context(l10n_ar_sircip_skip_ensure=True).create(
            {
                "name": "Percepción - SIRCIP",
                "auto_apply": True,
                "sequence": 9999,
                "country_id": env.ref("base.ar").id,
                "company_id": company.id,
                # Without an AFIP responsibility the position is never auto-applied
                "l10n_ar_afip_responsibility_type_ids": [Command.set(ivari.ids)] if ivari else [],
            }
        )
        _xmlid(env, "fiscal_position_sircip_%s" % company.id, fiscal_pos)
    # Idempotent: also picks up the VAT taxes created after the first setup
    fiscal_pos._l10n_ar_sircip_add_taxes()

    FiscalPos.search([("company_id", "=", company.id), ("id", "!=", fiscal_pos.id)])._l10n_ar_sircip_ensure_taxes()

    if not env["account.journal"].search([("code", "=", "SIRC"), ("company_id", "=", company.id)], limit=1):
        settlement_account = env.ref(
            "account.%s_ri_retencion_iibb_a_pagar" % company.id, raise_if_not_found=False
        ) or env.ref("account.%s_base_iibb_a_pagar" % company.id, raise_if_not_found=False)
        if settlement_account:
            partner_iibb = env.ref("l10n_ar.par_iibb_pagar", raise_if_not_found=False)
            env["account.journal"].with_company(company).create(
                {
                    "type": "general",
                    "name": "Liquidación SIRCIP Aplicado",
                    "code": "SIRC",
                    "tax_settlement": "allow_per_line",
                    "settlement_tax": "iibb_aplicado_sircip",
                    "settlement_partner_id": partner_iibb.id if partner_iibb else False,
                    "settlement_account_id": settlement_account.id,
                    "company_id": company.id,
                    "show_on_dashboard": False,
                    "settlement_account_tag_ids": [Command.set(settlement_tag.ids)],
                }
            )


def _setup_demo_sircip_padron_data(env, company):
    """Load the demo padron for the previous and the current month (tests may date documents some days back) and
    store the demo partners' padron data, as a first invoice would."""
    today = fields.Date.context_today(env["res.company.jurisdiction.padron"])
    previous = company._l10n_ar_sircip_load_test_padron(today - relativedelta(months=1))
    _xmlid(env, "padron_sircip_demo_previous", previous)
    padron = company._l10n_ar_sircip_load_test_padron(today)
    _xmlid(env, "padron_sircip_demo", padron)
    tax = company._l10n_ar_sircip_taxes().filtered(lambda x: x.l10n_ar_sircip_record_type == SIRCIP_RECORD_PERCEPTION)
    for partner in env["res.partner"].search([("name", "=like", "SIRCIP Demo%")]):
        tax._l10n_ar_sircip_padron_data(partner, today)
    _logger.info("l10n_ar_sircip: demo padron loaded for the previous and the current month.")
