from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PosPaymentMethod(models.Model):
    _inherit = "pos.payment.method"

    is_room_charge = fields.Boolean(
        "Charge to Room",
        help="Orders paid with this method are added to a checked-in guest's hotel folio "
        "and billed at checkout.",
    )

    @api.constrains("is_room_charge", "journal_id", "outstanding_account_id")
    def _check_room_charge_config(self):
        for method in self.filtered("is_room_charge"):
            if method.type != "bank":
                raise ValidationError(self.env._("A Charge to Room method needs a Bank journal."))
            if method.split_transactions:
                raise ValidationError(self.env._("A Charge to Room method can't split transactions."))

    @api.model
    def _load_pos_data_fields(self, config):
        return super()._load_pos_data_fields(config) + ["is_room_charge"]
