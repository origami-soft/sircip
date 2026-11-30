##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
{
    "name": "SIRCIP - Percepciones Convenio Multilateral",
    "version": "17.0.1.0.0",
    "category": "Localization/Argentina",
    "author": "ADHOC SA, Origami Software",
    "website": "https://github.com/fsuleorigami/sircip",
    "license": "LGPL-3",
    "maintainers": ["fsuleorigami"],
    "summary": "Módulo exclusivo para empresas Agentes de Percepción del SIRCIP (Sistema de Recaudación del Control "
    "sobre Ingresos Brutos de Convenio Multilateral). Gestiona la carga de padrones, el cálculo de alícuotas y "
    "sobrealícuotas por provincia, y la generación del TXT de presentación de DDJJ. Adaptación a Odoo 17.",
    "depends": [
        "l10n_ar_account_tax_settlement",
    ],
    "data": [
        "data/data.xml",
        "data/ir_config_parameter.xml",
        "views/account_tax_views.xml",
        "views/res_country_state_views.xml",
        "views/download_files_wizard_views.xml",
        "views/res_partner_views.xml",
        "views/account_fiscal_position_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "demo": [
        "demo/res_country_state_demo.xml",
        "demo/res_partner_demo.xml",
    ],
    "post_init_hook": "l10n_ar_sircip_post_init_hook",
    "installable": True,
    "auto_install": False,
    "application": False,
}
