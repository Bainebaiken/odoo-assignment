from odoo import api, fields, models

class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    purchase_request_id = fields.Many2one(
        'purchase.request', string='Purchase Request', index='btree_not_null',
        copy=False, readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders.purchase_request_id.sudo()._update_state_from_rfqs()
        return orders

    def write(self, vals):
        res = super().write(vals)
        if 'state' in vals or 'purchase_request_id' in vals:
            self.purchase_request_id.sudo()._update_state_from_rfqs()
        return res
