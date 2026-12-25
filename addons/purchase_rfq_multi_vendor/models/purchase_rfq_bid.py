from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

class PurchaseRfqBid(models.Model):
    _name = 'purchase.rfq.bid'
    _description = 'Vendor Bid on an RFQ'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'rfq_id desc, amount_total, id'

    name = fields.Char(
        string='Reference', required=True, readonly=True, copy=False, default='New')
    rfq_id = fields.Many2one(
        'purchase.order', string='RFQ', required=True, index=True, ondelete='cascade',
        domain="[('state', 'in', ('draft', 'sent'))]", tracking=True)
    rfq_state = fields.Selection(related='rfq_id.state', string='RFQ Status')
    allowed_vendor_ids = fields.Many2many(related='rfq_id.vendor_ids')
    partner_id = fields.Many2one(
        'res.partner', string='Vendor', required=True, index=True, tracking=True,
        domain="[('id', 'in', allowed_vendor_ids)]")
    company_id = fields.Many2one(related='rfq_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='rfq_id.currency_id', store=True)
    user_id = fields.Many2one(
        'res.users', string='Received By', default=lambda self: self.env.user)
    date_received = fields.Datetime(string='Date Received', copy=False)
    validity_date = fields.Date(string='Valid Until')
    lead_time = fields.Integer(string='Delivery Lead Time (days)', aggregator='avg')
    vendor_reference = fields.Char(string='Vendor Reference')
    note = fields.Html(string='Terms & Conditions')
    line_ids = fields.One2many('purchase.rfq.bid.line', 'bid_id', string='Bid Lines', copy=True)
    amount_total = fields.Monetary(
        string='Total (excl. taxes)', compute='_compute_amount_total', store=True,
        currency_field='currency_id')
    is_best_offer = fields.Boolean(
        string='Lowest Offer', compute='_compute_is_best_offer',
        help="Lowest total among the bids received for this RFQ (kept after the award).")
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('selected', 'Winner'),
        ('rejected', 'Rejected'),
        ('cancel', 'Cancelled'),
    ], string='Status', default='draft', required=True, copy=False, tracking=True, index=True)

    _rfq_vendor_uniq = models.Constraint(
        "EXCLUDE (rfq_id WITH =, partner_id WITH =) WHERE (state != 'cancel')",
        "A vendor can only have one active bid per RFQ.",
    )

    @api.depends('line_ids.price_subtotal')
    def _compute_amount_total(self):
        for bid in self:
            bid.amount_total = sum(bid.line_ids.mapped('price_subtotal'))

    @api.depends('state', 'amount_total', 'date_received',
                 'rfq_id.bid_ids.state', 'rfq_id.bid_ids.amount_total', 'rfq_id.bid_ids.date_received')
    def _compute_is_best_offer(self):
        # received bids = submitted at some point (date_received set), still competing,
        # awarded or rejected at award time; drafts and cancelled bids are ignored
        def is_received(b):
            return b.date_received and b.state in ('submitted', 'selected', 'rejected')
        for bid in self:
            competing = bid.rfq_id.bid_ids.filtered(is_received)
            bid.is_best_offer = bool(
                is_received(bid)
                and len(competing) > 1
                and bid.amount_total == min(competing.mapped('amount_total'))
            )

    @api.constrains('partner_id', 'rfq_id')
    def _check_partner_is_rfq_vendor(self):
        for bid in self:
            if bid.partner_id not in bid.rfq_id.vendor_ids:
                raise ValidationError(self.env._(
                    "%(vendor)s is not one of the vendors the RFQ %(rfq)s was issued to.",
                    vendor=bid.partner_id.display_name, rfq=bid.rfq_id.name))

    # ORM
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('purchase.rfq.bid') or 'New'
        bids = super().create(vals_list)
        bids.filtered(lambda b: not b.line_ids)._populate_lines_from_rfq()
        return bids

    @api.onchange('rfq_id')
    def _onchange_rfq_id(self):
        if self.rfq_id:
            self.line_ids = [Command.clear()] + [
                Command.create(vals) for vals in self._prepare_line_vals()]
            if self.partner_id and self.partner_id not in self.rfq_id.vendor_ids:
                self.partner_id = False

    def _prepare_line_vals(self):
        self.ensure_one()
        return [
            {'rfq_line_id': line.id, 'price_unit': 0.0}
            for line in self.rfq_id.order_line.filtered(lambda l: not l.display_type)
        ]

    def _populate_lines_from_rfq(self):
        for bid in self:
            bid.line_ids = [Command.create(vals) for vals in bid._prepare_line_vals()]

    def unlink(self):
        if any(bid.state == 'selected' for bid in self):
            raise UserError(self.env._("A winning bid cannot be deleted."))
        return super().unlink()

    def action_submit(self):
        for bid in self:
            if bid.state != 'draft':
                raise UserError(self.env._("Only draft bids can be submitted."))
            if not bid.line_ids:
                raise UserError(self.env._("Bid %s has no lines.", bid.name))
            if any(line.price_unit <= 0 for line in bid.line_ids):
                raise UserError(self.env._(
                    "Please enter the unit price quoted by the vendor on every line of bid %s.",
                    bid.name))
        self.write({'state': 'submitted', 'date_received': fields.Datetime.now()})
        return True

    def action_reset_draft(self):
        if any(bid.state not in ('submitted', 'rejected', 'cancel') for bid in self):
            raise UserError(self.env._("Only submitted, rejected or cancelled bids can be reset to draft."))
        if any(bid.rfq_id.state not in ('draft', 'sent') for bid in self):
            raise UserError(self.env._("The RFQ has already been awarded."))
        self.write({'state': 'draft'})
        return True

    def action_reject(self):
        if any(bid.state == 'selected' for bid in self):
            raise UserError(self.env._("The winning bid cannot be rejected."))
        self.write({'state': 'rejected'})
        return True

    def action_cancel(self):
        if any(bid.state == 'selected' for bid in self):
            raise UserError(self.env._("The winning bid cannot be cancelled."))
        self.write({'state': 'cancel'})
        return True

    def action_select_winner(self):
        """Award the RFQ to this bid's vendor.

        * this bid becomes the winner, every other open bid is rejected;
        * the RFQ vendor is set to the winning vendor and the RFQ line prices
          are replaced by the prices of the winning bid;
        * the RFQ is confirmed, i.e. it becomes the vendor's Purchase Order.
        """
        self.ensure_one()
        if self.state != 'submitted':
            raise UserError(self.env._("Only a submitted bid can be selected as the winner."))
        rfq = self.rfq_id
        if rfq.state not in ('draft', 'sent'):
            raise UserError(self.env._("RFQ %s has already been confirmed or cancelled.", rfq.name))

        losers = rfq.bid_ids.filtered(lambda b: b != self and b.state in ('draft', 'submitted'))
        losers.write({'state': 'rejected'})
        self.state = 'selected'

        rfq.write({
            'partner_id': self.partner_id.id,
            'partner_ref': self.vendor_reference or rfq.partner_ref,
            'winning_bid_id': self.id,
        })
        for line in self.line_ids:
            line.rfq_line_id.price_unit = line.price_unit
        rfq.message_post(body=self.env._(
            "RFQ awarded to %(vendor)s (bid %(bid)s, %(amount)s).",
            vendor=self.partner_id.display_name, bid=self.name,
            amount=self.currency_id.format(self.amount_total)))
        rfq.button_confirm()

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'purchase.order',
            'res_id': rfq.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }


class PurchaseRfqBidLine(models.Model):
    _name = 'purchase.rfq.bid.line'
    _description = 'Vendor Bid Line'
    _order = 'bid_id, sequence, id'

    bid_id = fields.Many2one('purchase.rfq.bid', required=True, index=True, ondelete='cascade')
    rfq_line_id = fields.Many2one(
        'purchase.order.line', string='RFQ Line', required=True, ondelete='cascade',
        domain="[('order_id', '=', parent.rfq_id), ('display_type', '=', False)]")
    sequence = fields.Integer(related='rfq_line_id.sequence', store=True)
    product_id = fields.Many2one(related='rfq_line_id.product_id', string='Product')
    name = fields.Text(related='rfq_line_id.name', string='Description')
    product_qty = fields.Float(related='rfq_line_id.product_qty', string='Quantity')
    uom_id = fields.Many2one(related='rfq_line_id.uom_id', string='Unit')
    company_id = fields.Many2one(related='bid_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='bid_id.currency_id')
    price_unit = fields.Float(string='Offered Unit Price', digits='Product Price')
    price_subtotal = fields.Monetary(
        string='Subtotal', compute='_compute_price_subtotal', store=True,
        currency_field='currency_id')

    @api.depends('price_unit', 'rfq_line_id.product_qty')
    def _compute_price_subtotal(self):
        for line in self:
            line.price_subtotal = line.price_unit * line.product_qty
