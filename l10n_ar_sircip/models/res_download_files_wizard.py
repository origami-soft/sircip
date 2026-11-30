##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
import base64

from odoo import api, fields, models


class DownloadFilesWizard(models.TransientModel):
    """The SIRCIP portal takes a ZIP, and asks to type by hand the number of records and the total amount. The
    generic wizard of account_tax_settlement only takes text files, so it is extended to take binary content and a
    note to show above the files."""

    _inherit = "res.download_files_wizard"

    notes = fields.Html(readonly=True)

    @api.model
    def action_get_files(self, files_values):
        # EXTEND account_tax_settlement
        if not any(isinstance(x.get("txt_content"), bytes) or x.get("notes") for x in files_values):
            return super().action_get_files(files_values)
        lines = []
        for file_values in files_values:
            content = file_values["txt_content"]
            if not content:
                continue
            if not isinstance(content, bytes):
                content = content.encode("utf-8")
            lines.append(
                (0, False, {"txt_filename": file_values["txt_filename"], "txt_binary": base64.b64encode(content)})
            )
        notes = "".join(str(x["notes"]) for x in files_values if x.get("notes"))
        wizard = self.create({"line_ids": lines, "notes": notes})
        return {
            "type": "ir.actions.act_window",
            "res_id": wizard.id,
            "res_model": wizard._name,
            "view_mode": "form",
            "target": "new",
        }
