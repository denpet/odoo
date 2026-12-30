from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import TestPoSCommon


@tagged("post_install", "-at_install")
class TestMultiCashControl(TestPoSCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.config = cls.basic_config
        cls.emergency_journal = cls.env["account.journal"].create({
            "name": "Emergency", "code": "EMGT", "type": "cash",
            "profit_account_id": cls.company.default_cash_difference_income_account_id.id,
            "loss_account_id": cls.company.default_cash_difference_expense_account_id.id,
        })
        cls.emergency = cls.env["pos.payment.method"].create({
            "name": "Emergency", "journal_id": cls.emergency_journal.id,
            "receivable_account_id": cls.pos_receivable_cash.id,
        })
        cls.config.payment_method_ids = [(6, 0, (cls.cash_pm1 | cls.emergency | cls.bank_pm1).ids)]
        cls.product = cls.create_product("Beer", cls.categ_basic, 100.0)

    def _sell(self, payment_method):
        order = self.create_ui_order_data([(self.product, 1)], payments=[(payment_method, 100.0)])
        self.env["pos.order"].sync_from_ui([order])

    def _close(self, session, cash, emergency=None):
        if emergency is not None:
            session.post_extra_cash_closing([{"id": self.emergency.id, "amount": emergency, "details": ""}])
        self.assertTrue(session.post_closing_cash_details(cash)["successful"])
        session.update_closing_control_state_session("")
        self.assertTrue(session.close_session_from_ui()["successful"])
        self.assertEqual(session.state, "closed")

    def _lines(self, session, journal):
        return session.statement_line_ids.filtered(lambda l: l.journal_id == journal).sorted("id")

    def _emergency_data(self, session):
        data = session.get_closing_control_data()
        return next(m for m in data["non_cash_payment_methods"] if m["id"] == self.emergency.id)

    def test_loss_and_carry_over(self):
        session = self.open_new_session(0)
        self._sell(self.cash_pm1)
        self._sell(self.emergency)
        data = self._emergency_data(session)
        self.assertTrue(data["is_extra_cash"])
        self.assertEqual((data["opening"], data["payment_amount"], data["amount"]), (0, 100, 100))

        self._close(session, 100, emergency=90)
        lines = self._lines(session, self.emergency_journal)
        self.assertEqual(lines.mapped("amount"), [100, -10])
        self.assertIn(self.emergency_journal.loss_account_id, lines[1].move_id.line_ids.account_id)
        self.assertEqual(lines[1].move_id.state, "posted")
        # The main drawer was right, and keeps its own journal
        self.assertEqual(session.cash_journal_id, self.cash_pm1.journal_id)
        self.assertEqual(self._lines(session, self.cash_pm1.journal_id).mapped("amount"), [100])

        # The next session starts with what was counted
        session = self.open_new_session(100)
        self.assertEqual(self._emergency_data(session)["amount"], 90)
        self._close(session, 100, emergency=95)
        lines = self._lines(session, self.emergency_journal)
        self.assertEqual(lines.mapped("amount"), [5])
        self.assertIn(self.emergency_journal.profit_account_id, lines.move_id.line_ids.account_id)

    def test_main_drawer_difference_stays_separate(self):
        session = self.open_new_session(0)
        self._sell(self.cash_pm1)
        self._sell(self.emergency)
        self._close(session, 80, emergency=100)
        self.assertEqual(self._lines(session, self.cash_pm1.journal_id).mapped("amount"), [100, -20])
        self.assertEqual(self._lines(session, self.emergency_journal).mapped("amount"), [100])

    def test_opening_count(self):
        self.config.open_ui()
        session = self.config.current_session_id
        session.set_extra_cash_opening([{"id": self.emergency.id, "amount": 500, "details": ""}])
        session.set_opening_control(0, "")
        # Ignored once the register is open
        session.set_extra_cash_opening([{"id": self.emergency.id, "amount": 1, "details": ""}])
        self.assertEqual(self._emergency_data(session)["opening"], 500)
        loaded = session.load_data(["pos.config"])["pos.session"][0]["_extra_cash_opening"]
        self.assertEqual(loaded, [{"id": self.emergency.id, "name": "Emergency", "amount": 500}])

    def test_not_counted_books_nothing(self):
        session = self.open_new_session(0)
        self._sell(self.emergency)
        self._close(session, 0)
        self.assertEqual(self._lines(session, self.emergency_journal).mapped("amount"), [100])
        self.assertEqual(session.cash_count_ids.balance_end_real, 100)

    def test_sales_report(self):
        session = self.open_new_session(0)
        self._sell(self.cash_pm1)
        self._sell(self.emergency)
        self._close(session, 100, emergency=90)
        report = self.env["report.point_of_sale.report_saledetails"].get_sale_details(session_ids=session.ids)
        rows = {p["id"]: p for p in report["payments"]}
        row = rows[self.emergency.id]
        self.assertEqual((row["final_count"], row["money_counted"], row["money_difference"]), (100, 90, -10))
        self.assertEqual([m["amount"] for m in row["cash_moves"]], [100, -10])
        row = rows[self.cash_pm1.id]
        self.assertEqual((row["money_counted"], row["money_difference"]), (100, 0))
        self.assertEqual([m["amount"] for m in row["cash_moves"]], [100])

    def test_cashier_without_accounting_rights(self):
        cashier = self.env["res.users"].create({
            "name": "Cashier", "login": "cashier_multi_cash",
            "group_ids": [(6, 0, [self.env.ref("base.group_user").id, self.env.ref("point_of_sale.group_pos_user").id])],
            "company_id": self.company.id, "company_ids": [(6, 0, self.company.ids)],
        })
        session = self.open_new_session(0)
        self._sell(self.emergency)
        self._close(session.with_user(cashier), 0, emergency=70)
        self.assertEqual(self._lines(session, self.emergency_journal).mapped("amount"), [100, -30])
