from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEdenPaymentMethods(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, eden_payment_methods=True))
        cls.Config = cls.env["pos.config"]

    def _kinds(self, config):
        return sorted(
            "room" if m.is_room_charge else m.eden_kind for m in config.payment_method_ids
        )

    def test_new_pos_gets_exactly_four_methods(self):
        bar = self.Config.create({"name": "Bar"})
        self.assertEqual(self._kinds(bar), ["card", "cash", "emergency", "room"])
        self.assertEqual(
            sorted(bar.payment_method_ids.mapped("name")),
            ["Card", "Cash", "Charge to Room", "Emergency"],
        )

    def test_card_uses_company_bank_journal(self):
        bar = self.Config.create({"name": "Bar"})
        card = bar.payment_method_ids.filtered(lambda m: m.eden_kind == "card")
        bank = self.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", self.env.company.id)], order="id", limit=1
        )
        self.assertEqual(card.journal_id, bank)
        self.assertFalse(card.is_room_charge)

    def test_second_pos_has_its_own_cash_and_shares_the_rest(self):
        bar = self.Config.create({"name": "Bar"})
        shop = self.Config.create({"name": "Shop"})
        self.assertEqual(self._kinds(shop), ["card", "cash", "emergency", "room"])
        cash_like = lambda c: c.payment_method_ids.filtered(lambda m: m.eden_kind in ("cash", "emergency"))
        self.assertFalse(cash_like(bar) & cash_like(shop))
        shared = lambda c: c.payment_method_ids - cash_like(c)
        self.assertEqual(shared(bar), shared(shop))

    def test_onboarding_scenario_drops_customer_account(self):
        res = self.Config.load_onboarding_restaurant_scenario(with_demo_data=False)
        config = self.Config.browse(res["config_id"])
        self.assertEqual(self._kinds(config), ["card", "cash", "emergency", "room"])
        pay_later = self.env["pos.payment.method"].search([("journal_id", "=", False)])
        self.assertFalse(pay_later, "Customer Account must be archived")

    def test_reapply_is_idempotent(self):
        bar = self.Config.create({"name": "Bar"})
        before = bar.payment_method_ids
        bar._eden_set_payment_methods()
        self.assertEqual(bar.payment_method_ids, before)
