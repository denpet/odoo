from odoo import api, models


class ReportSaleDetails(models.AbstractModel):
    _inherit = "report.point_of_sale.report_saledetails"

    @api.model
    def get_sale_details(self, *args, **kwargs):
        """Odoo shows the main drawer's opening, moves and count on every cash method."""
        data = super().get_sale_details(*args, **kwargs)
        session_ids = {p["session"] for p in data["payments"] if p.get("session")}
        for session in self.env["pos.session"].sudo().browse(session_ids):
            counts = {c.payment_method_id: c for c in session.cash_count_ids}
            if not counts:
                continue
            for payment in data["payments"]:
                if payment.get("session") != session.id or not payment.get("cash"):
                    continue
                method = self.env["pos.payment.method"].sudo().browse(payment["id"])
                count = counts.get(method)
                if count:
                    payment.update({
                        "final_count": count.balance_end,
                        "money_counted": count.balance_end_real,
                        "money_difference": count.difference,
                    })
                opening = count.balance_start if count else session.cash_register_balance_start
                moves = [{"name": self.env._("Cash Opening"), "amount": opening}] if opening else []
                moves += [
                    {"name": line.payment_ref, "amount": line.amount}
                    for line in session.statement_line_ids.sorted("id")
                    if line.journal_id == method.journal_id
                ]
                payment["cash_moves"] = moves
        return data
