from odoo import api, fields, models
from odoo.tools import plaintext2html


class PosSession(models.Model):
    """Odoo only reconciles the first cash method of a POS. Do the same for the others."""

    _inherit = "pos.session"

    cash_count_ids = fields.One2many("pos.session.cash.count", "session_id", "Other Cash Counts", readonly=True)

    def _get_extra_cash_counts(self):
        """The (sudo) counts of all cash methods but the first, created if they are missing."""
        self.ensure_one()
        session = self.sudo()
        # Odoo itself handles the first one: see _compute_cash_balance
        methods = session.payment_method_ids.filtered("is_cash_count")[1:]
        Count = session.env["pos.session.cash.count"]
        for method in methods - session.cash_count_ids.payment_method_id:
            previous = Count if session.rescue else Count.search([
                ("payment_method_id", "=", method.id),
                ("session_id", "!=", session.id),
                ("session_id.config_id", "=", session.config_id.id),
                ("session_id.rescue", "=", False),
            ], limit=1)
            Count.create({
                "session_id": session.id,
                "payment_method_id": method.id,
                "balance_start": previous.balance_end_real,
            })
        return session.cash_count_ids.filtered(lambda c: c.payment_method_id in methods)

    # --- Opening ------------------------------------------------------------------------------

    def action_pos_session_open(self):
        opening = self.filtered(lambda s: s.state == "opening_control")
        res = super().action_pos_session_open()
        for session in opening:
            session._get_extra_cash_counts()
        return res

    @api.model
    def _load_pos_data_read(self, records, config):
        read_records = super()._load_pos_data_read(records, config)
        for record in read_records:
            record["_extra_cash_opening"] = [
                {"id": c.payment_method_id.id, "name": c.payment_method_id.name, "amount": c.balance_start}
                for c in self.browse(record["id"]).sudo().cash_count_ids
            ]
        return read_records

    def set_extra_cash_opening(self, amounts):
        """:param amounts: list of {id: payment method, amount: counted, details: bills and coins}"""
        self.ensure_one()
        self.check_access("write")
        if self.state != "opening_control":
            return
        by_method = {a["id"]: a for a in amounts}
        for count in self._get_extra_cash_counts():
            vals = by_method.get(count.payment_method_id.id)
            if vals:
                expected = count.balance_start
                count.balance_start = vals["amount"]
                self._post_extra_cash_message(
                    self.env._("%s opening", count.payment_method_id.name), expected, vals["amount"], vals.get("details")
                )

    # --- Closing ------------------------------------------------------------------------------

    def get_closing_control_data(self):
        data = super().get_closing_control_data()
        counts = {c.payment_method_id.id: c for c in self._get_extra_cash_counts()}
        for method in data["non_cash_payment_methods"]:
            count = counts.get(method["id"])
            method["is_extra_cash"] = bool(count)
            if count:
                method["opening"] = count.balance_start
                method["payment_amount"] = method["amount"]
                method["amount"] += count.balance_start
        # Show them right below the main cash drawer
        data["non_cash_payment_methods"].sort(key=lambda m: not m["is_extra_cash"])
        return data

    def post_extra_cash_closing(self, amounts):
        """Store the closing counts; the differences are booked when the session is validated.

        :param amounts: list of {id: payment method, amount: counted, details: bills and coins}
        """
        self.ensure_one()
        self.check_access("write")
        if self.state == "closed":
            return  # the closing calls that follow report this to the cashier
        by_method = {a["id"]: a for a in amounts}
        for count in self._get_extra_cash_counts():
            vals = by_method.get(count.payment_method_id.id)
            if vals:
                count.write({"balance_end_real": vals["amount"], "counted": True})
                self._post_extra_cash_message(
                    self.env._("%s closing", count.payment_method_id.name),
                    count.balance_end, vals["amount"], vals.get("details"),
                )

    def _post_statement_difference(self, amount):
        res = super()._post_statement_difference(amount)
        cash_journal = self.cash_journal_id
        for count in self._get_extra_cash_counts():
            if not count.counted:
                # Closed from the backend, or a rescue session: nobody counted, so assume it is right
                count.balance_end_real = count.balance_end
            elif not self.currency_id.is_zero(count.difference):
                # Odoo books the difference on cash_journal_id; borrow it for this method's journal
                self.cash_journal_id = count.payment_method_id.journal_id
                super()._post_statement_difference(count.difference)
                self.cash_journal_id = cash_journal
        return res

    def _post_extra_cash_message(self, title, expected, counted, details):
        fmt = self.currency_id.format
        lines = [
            self.env._("%(title)s difference: %(amount)s", title=title, amount=fmt(counted - expected)),
            self.env._("%(title)s expected: %(amount)s", title=title, amount=fmt(expected)),
            self.env._("%(title)s counted: %(amount)s", title=title, amount=fmt(counted)),
        ]
        if details:
            lines.append(details)
        self.message_post(
            body=plaintext2html("\n".join(lines)), email_from=self.env.user.email or "admin@example.com"
        )
