from odoo import api, fields, models
from odoo.exceptions import UserError


class PosPaymentMethod(models.Model):
    _inherit = "pos.payment.method"

    eden_kind = fields.Selection(
        [("cash", "Cash"), ("emergency", "Emergency"), ("card", "Card")],
        "Eden Role",
        copy=False,
        help="Set by pos_eden_payment_methods to recognise the methods it manages.",
    )

    @api.model
    def _eden_create_cash(self, config, kind):
        """A cash method of its own for one POS (Odoo allows a cash method in one POS only)."""
        label = "Cash" if kind == "cash" else "Emergency"
        journal = self.env["account.journal"].create({
            "name": f"{label} {config.name}",
            "type": "cash",
            "company_id": config.company_id.id,
            "show_on_dashboard": False,
        })
        return self.create({
            "name": label,
            "journal_id": journal.id,
            "company_id": config.company_id.id,
            "eden_kind": kind,
        })

    @api.model
    def _eden_card(self, company):
        """The company's "Card" method (shared by all POS), as Odoo creates it by default:
        on the company's Bank journal, with the chart's outstanding-payments account.

        Odoo only creates it when the company has no bank-type POS method yet, and Charge to Room
        already is one, so on a fresh database it has to be created here.
        """
        Method = self.with_context(active_test=False)
        method = Method.search([("eden_kind", "=", "card"), ("company_id", "=", company.id)], limit=1)
        if method:
            method.active = True
            return method
        room_journals = Method.search([("is_room_charge", "=", True)]).journal_id
        method = Method.search([
            ("name", "=", "Card"),
            ("journal_id.type", "=", "bank"),
            ("journal_id", "not in", room_journals.ids),
            ("is_room_charge", "=", False),
            ("company_id", "=", company.id),
        ], limit=1)
        if method:
            method.write({"eden_kind": "card", "active": True})
            return method
        bank = self.env["account.journal"].search([
            ("type", "=", "bank"),
            ("id", "not in", room_journals.ids),
            ("company_id", "=", company.id),
        ], order="id", limit=1)
        if not bank:
            raise UserError(self.env._("Company %s has no Bank journal for the Card payment method.", company.name))
        chart = self.with_context(allowed_company_ids=company.root_id.ids).env["account.chart.template"]
        outstanding = (
            chart.ref("account_journal_payment_debit_account_id", raise_if_not_found=False)
            or company.transfer_account_id
        )
        return self.create({
            "name": "Card",
            "journal_id": bank.id,
            "outstanding_account_id": outstanding.id if outstanding else False,
            "company_id": company.id,
            "eden_kind": "card",
        })
