from odoo import models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _eligible_for_stock_account(self):
        # The POS session already books the cost of goods charged to a room.
        if any(self.sale_line_ids.mapped("is_room_charge")):
            return False
        return super()._eligible_for_stock_account()
