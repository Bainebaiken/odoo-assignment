from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    # An RFQ can be issued to several vendors, a vendor can receive many RFQs
    vendor_ids = fields.Many2many(
        'res.partner',
        'purchase_order_rfq_vendor_rel', 'order_id', 'partner_id',
        string='RFQ Vendors',
        copy=True,
        help="All vendors this Request for Quotation is issued to. "
             "Each of them can submit a bid against the RFQ.",
    )
    bid_ids = fields.One2many('purchase.rfq.bid', 'rfq_id', string='Bids', copy=False)
    bid_count = fields.Integer(compute='_compute_bid_count')
    winning_bid_id = fields.Many2one(
        'purchase.rfq.bid', string='Winning Bid', readonly=True, copy=False,
        index='btree_not_null')

    @api.depends('bid_ids')
    def _compute_bid_count(self):
        for order in self:
            order.bid_count = len(order.bid_ids)

    # Keep the main vendor (partner_id) and the RFQ vendors consistent
    @api.onchange('vendor_ids')
    def _onchange_vendor_ids_set_partner(self):
        if not self.partner_id and self.vendor_ids:
            self.partner_id = self.vendor_ids[:1]

    @api.onchange('partner_id')
    def _onchange_partner_id_add_vendor(self):
        if self.partner_id and self.partner_id not in self.vendor_ids:
            self.vendor_ids = [Command.link(self.partner_id.id)]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('partner_id') and vals.get('vendor_ids'):
                vendor_ids = self.new({'vendor_ids': vals['vendor_ids']}).vendor_ids
                if vendor_ids:
                    vals['partner_id'] = vendor_ids[:1]._origin.id
        orders = super().create(vals_list)
        orders._sync_partner_in_vendors()
        return orders

    def write(self, vals):
        res = super().write(vals)
        if 'partner_id' in vals or 'vendor_ids' in vals:
            self._sync_partner_in_vendors()
        return res

    def _sync_partner_in_vendors(self):
        for order in self:
            if order.partner_id and order.partner_id not in order.vendor_ids:
                order.vendor_ids = [Command.link(order.partner_id.id)]

    # Bids
    def action_prepare_bids(self):
        """Create an empty (draft) bid for every RFQ vendor that has none yet.

        The bid lines mirror the RFQ lines so the procurement team only has to
        fill in the prices quoted by each vendor.
        """
        self.ensure_one()
        if self.state not in ('draft', 'sent'):
            raise UserError(self.env._("Bids can only be prepared for RFQs that are not confirmed yet."))
        if not self.vendor_ids:
            raise UserError(self.env._("Assign at least one vendor to the RFQ first."))
        if not self.order_line.filtered(lambda l: not l.display_type):
            raise UserError(self.env._("Add at least one product line to the RFQ first."))
        existing = self.bid_ids.filtered(lambda b: b.state != 'cancel').partner_id
        missing = self.vendor_ids - existing
        self.env['purchase.rfq.bid'].create([
            {'rfq_id': self.id, 'partner_id': vendor.id} for vendor in missing
        ])
        return self.action_view_bids()

    def action_view_bids(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'purchase_rfq_multi_vendor.action_purchase_rfq_bid')
        action['domain'] = [('rfq_id', '=', self.id)]
        action['context'] = {'default_rfq_id': self.id}
        return action
