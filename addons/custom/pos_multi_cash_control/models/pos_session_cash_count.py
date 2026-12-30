from odoo import api, fields, models


class PosSessionCashCount(models.Model):
    _name = "pos.session.cash.count"
    _description = "Cash Count of an Extra Cash Method"
    _order = "session_id desc, id"

    session_id = fields.Many2one("pos.session", required=True, index=True, ondelete="cascade")
    payment_method_id = fields.Many2one("pos.payment.method", required=True, ondelete="restrict")
    currency_id = fields.Many2one(related="session_id.currency_id")
    counted = fields.Boolean("Is Counted", help="The cashier entered a closing count.")
    balance_start = fields.Monetary("Opening")
    payment_amount = fields.Monetary("Payments", compute="_compute_balance")
    balance_end = fields.Monetary("Expected", compute="_compute_balance")
    balance_end_real = fields.Monetary("Counted")
    difference = fields.Monetary(compute="_compute_balance")

    _session_method_unique = models.Constraint(
        "UNIQUE(session_id, payment_method_id)",
        "A cash method is counted once per session.",
    )

    @api.depends("session_id.order_ids.state", "session_id.order_ids.payment_ids.amount", "balance_start", "balance_end_real")
    def _compute_balance(self):
        for count in self:
            domain = count.session_id._get_captured_payments_domain() + [
                ("payment_method_id", "=", count.payment_method_id.id),
            ]
            count.payment_amount = self.env["pos.payment"]._read_group(domain, aggregates=["amount:sum"])[0][0] or 0.0
            count.balance_end = count.balance_start + count.payment_amount
            count.difference = count.balance_end_real - count.balance_end
