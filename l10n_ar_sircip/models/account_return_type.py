##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import api, models

SIRCIP_RETURN_TYPE = "l10n_ar_sircip.ar_sircip_iibb_return_type"


class AccountReturnType(models.Model):
    _inherit = "account.return.type"

    def _is_l10n_ar_sircip(self):
        self.ensure_one()
        return self.get_external_id().get(self.id) == SIRCIP_RETURN_TYPE

    def _get_l10n_ar_activity_domain(self):
        # EXTEND l10n_ar_account_reports
        self.ensure_one()
        if self._is_l10n_ar_sircip():
            return [
                ("tax_line_id.l10n_ar_sircip_record_type", "!=", False),
                ("tax_line_id.type_tax_use", "=", "sale"),
            ]
        return super()._get_l10n_ar_activity_domain()

    def _can_return_exist(self, company, tax_unit=False):
        # EXTEND l10n_ar_account_reports
        res = super()._can_return_exist(company, tax_unit)
        if res and company.country_code == "AR" and self._is_l10n_ar_sircip():
            # Only SIRCIP perception agents file this return
            return company.l10n_ar_sircip_agent
        return res

    @api.model
    def _generate_all_returns(self, country_code, main_company, tax_unit=None):
        # EXTEND l10n_ar_account_reports
        super()._generate_all_returns(country_code, main_company, tax_unit=tax_unit)
        if country_code != "AR" or not main_company.l10n_ar_sircip_agent:
            return
        return_type = self.env.ref(SIRCIP_RETURN_TYPE, raise_if_not_found=False)
        if return_type and return_type._can_return_exist(main_company, tax_unit):
            # An agent files every month, with or without perceptions
            return_type._try_create_returns_for_fiscal_year(main_company, tax_unit, bypass_period_check=True)
