from odoo import api, fields, models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    is_room_charge = fields.Boolean(
        "POS Room Charge",
        readonly=True,
        copy=False,
        help="The product was sold and handed over in the Point of Sale, so this line must not "
        "deliver it again.",
    )
    room_charge_account_id = fields.Many2one(
        "account.account",
        "Room Charge Income Account",
        readonly=True,
        copy=False,
        help="Income account of the POS product charged to the room. The folio invoice books "
        "the line there, whatever the product's account is by then.",
    )

    def _action_launch_stock_rule(self, **kwargs):
        lines = self.filtered(lambda line: not line.is_room_charge)
        return super(SaleOrderLine, lines)._action_launch_stock_rule(**kwargs)

    @api.depends("is_room_charge")
    def _compute_qty_delivered_method(self):
        room_charges = self.filtered("is_room_charge")
        super(SaleOrderLine, self - room_charges)._compute_qty_delivered_method()
        room_charges.qty_delivered_method = "manual"

    @api.depends("is_room_charge", "product_uom_qty")
    def _compute_qty_delivered(self):
        super()._compute_qty_delivered()

    def _prepare_qty_delivered(self):
        # Delivered at the POS. Also makes products invoiced on delivery billable.
        room_charges = self.filtered("is_room_charge")
        delivered_qties = super(SaleOrderLine, self - room_charges)._prepare_qty_delivered()
        for line in room_charges:
            delivered_qties[line] = line.product_uom_qty
        return delivered_qties

    def _prepare_invoice_line(self, **optional_values):
        res = super()._prepare_invoice_line(**optional_values)
        if self.room_charge_account_id and res.get("display_type", "product") == "product":
            res["account_id"] = self.room_charge_account_id.id
        return res
