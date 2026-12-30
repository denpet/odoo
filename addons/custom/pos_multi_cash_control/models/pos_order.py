from odoo import models

from .emergency_replenish import EMERGENCY_REPLENISH_ACCOUNTS


class PosOrder(models.Model):
    _inherit = "pos.order"

    def _emergency_replenish_payments(self):
        return self.payment_ids.filtered(
            lambda payment: not payment.is_change
            and payment.payment_method_id.journal_id.name in EMERGENCY_REPLENISH_ACCOUNTS
        )

    def _emergency_replenish_amount(self):
        return sum(self._emergency_replenish_payments().mapped("amount"))

    def _prepare_tax_base_line_values(self):
        if not self.env.context.get("pos_emergency_replenish"):
            return super()._prepare_tax_base_line_values()

        base_lines = super()._prepare_tax_base_line_values()
        result = []
        for order in self:
            order_lines = [
                line for line in base_lines if line["record"].order_id == order
            ]
            replenish_payments = order._emergency_replenish_payments()
            if not replenish_payments:
                result.extend(order_lines)
                continue

            captured_amount = sum(
                order.payment_ids.filtered(lambda payment: not payment.is_change).mapped("amount")
            )
            if order.currency_id.is_zero(captured_amount):
                continue
            sales_share = abs(
                (captured_amount - order._emergency_replenish_amount()) / captured_amount
            )
            sales_share = min(1.0, max(0.0, sales_share))
            if order.currency_id.is_zero(sales_share):
                continue
            for line in order_lines:
                line["quantity"] *= sales_share
            result.extend(order_lines)
        return result
