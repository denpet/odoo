from odoo import api, fields, models


class ProductComboItem(models.Model):
    _inherit = "product.combo.item"

    # Stored, so that a product price change also updates the item's write_date: the POS only
    # reloads changed records. No default, it would win over the compute on new items.
    extra_price = fields.Float(
        compute="_compute_extra_price", store=True, readonly=False, default=None,
    )

    @api.depends("combo_id.charge_own_price", "product_id.lst_price")
    def _compute_extra_price(self):
        for item in self:
            if item.combo_id.charge_own_price:
                item.extra_price = item.product_id.with_context(uom=None).lst_price
            else:
                item.extra_price = item.extra_price or 0.0
