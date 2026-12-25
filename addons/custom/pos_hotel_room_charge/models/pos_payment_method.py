from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PosPaymentMethod(models.Model):
    _inherit = "pos.payment.method"

    is_room_charge = fields.Boolean(
        "Charge to Room",
        help="Orders paid with this method are added to a checked-in guest's hotel folio "
        "and billed at checkout.",
    )
    room_charge_product_id = fields.Many2one(
        "product.product",
        "Room Charge Product",
        domain=[("type", "=", "service")],
        help="Service product used for the folio lines. Each line keeps the VAT and income "
        "account of the product sold in the POS, so revenue and VAT are booked once, by the "
        "folio invoice at checkout.",
    )

    @api.constrains("is_room_charge", "room_charge_product_id", "journal_id", "outstanding_account_id")
    def _check_room_charge_config(self):
        for method in self.filtered("is_room_charge"):
            if method.type != "bank":
                raise ValidationError(self.env._("A Charge to Room method needs a Bank journal."))
            if method.split_transactions:
                raise ValidationError(self.env._("A Charge to Room method can't split transactions."))
            product = method.room_charge_product_id
            if not product:
                raise ValidationError(self.env._("Set a Room Charge Product on %s.", method.name))
            if product.type != "service":
                raise ValidationError(
                    self.env._("Room Charge Product %s must be a service, so the folio doesn't "
                               "deliver the items a second time.", product.display_name)
                )

    @api.model
    def _load_pos_data_fields(self, config):
        return super()._load_pos_data_fields(config) + ["is_room_charge"]
