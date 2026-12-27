from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ProductCombo(models.Model):
    _inherit = "product.combo"

    charge_own_price = fields.Boolean(
        "Charge each product's own price",
        help="Every product selected in this choice is added to the combo at its own sales price, "
        "e.g. pizza toppings. The price of the combo product itself goes to its other choices.",
    )

    # Odoo charges base_price + extra_price for a selected item, in the POS, self-ordering and
    # sales orders alike. With a zero base price and the product's price as extra price, they all
    # charge exactly the product's price.
    @api.depends("charge_own_price")
    def _compute_base_price(self):
        own_price = self.filtered("charge_own_price")
        own_price.base_price = 0
        super(ProductCombo, self - own_price)._compute_base_price()

    @api.onchange("charge_own_price")
    def _onchange_charge_own_price(self):
        if self.charge_own_price:
            self.qty_free = 0

    @api.constrains("charge_own_price", "qty_free", "combo_item_ids")
    def _check_charge_own_price(self):
        for combo in self:
            if combo.charge_own_price and combo.qty_free:
                raise ValidationError(self.env._(
                    "%s charges each product's own price, so it can't include free items. "
                    "Set Includes to 0.", combo.name,
                ))
        self.env["product.template"].sudo().search([
            ("combo_ids", "in", self.ids),
        ])._check_combo_price_has_line()

    def write(self, vals):
        turned_off = self.browse()
        if "charge_own_price" in vals and not vals["charge_own_price"]:
            turned_off = self.filtered("charge_own_price")
            # Finish pending price updates while the option is still on.
            turned_off.combo_item_ids.mapped("extra_price")
        res = super().write(vals)
        # Back to Odoo's pricing: keep what the customer pays, now that the base price counts again.
        for combo in turned_off:
            for item in combo.combo_item_ids:
                if item.extra_price == item.lst_price:
                    item.extra_price = item.lst_price - combo.base_price
        return res
