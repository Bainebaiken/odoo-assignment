from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError


class PurchaseRequest(models.Model):
    _name = 'purchase.request'
    _description = 'Purchase Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'priority desc, date_request desc, id desc'

    name = fields.Char(
        string='Reference', required=True, readonly=True, copy=False, default='New')
    requested_by = fields.Many2one(
        'res.users', string='Requested By', required=True, index=True, tracking=True,
        default=lambda self: self.env.user)
    employee_id = fields.Many2one(
        'hr.employee', string='Employee', tracking=True,
        compute='_compute_employee_id', store=True, readonly=False)
    department_id = fields.Many2one(
        'hr.department', string='Department',
        compute='_compute_department_id', store=True, readonly=False)
    company_id = fields.Many2one(
        'res.company', required=True, index=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_request = fields.Date(
        string='Request Date', required=True, default=fields.Date.context_today)
    date_required = fields.Date(string='Required By', tracking=True)
    priority = fields.Selection(
        [('0', 'Normal'), ('1', 'Urgent')], default='0', string='Priority')
    description = fields.Html(string='Justification')
    line_ids = fields.One2many('purchase.request.line', 'request_id', string='Products', copy=True)
    amount_estimated = fields.Monetary(
        string='Estimated Total', compute='_compute_amount_estimated', store=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('rfq', 'RFQ in Progress'),
        ('done', 'Ordered'),
        ('rejected', 'Rejected'),
        ('cancel', 'Cancelled'),
    ], string='Status', default='draft', required=True, copy=False, tracking=True, index=True)
    approver_id = fields.Many2one('res.users', string='Processed By', readonly=True, copy=False, tracking=True)
    rejection_reason = fields.Text(copy=False, tracking=True)
    rfq_ids = fields.One2many('purchase.order', 'purchase_request_id', string='RFQs / Orders')
    rfq_count = fields.Integer(compute='_compute_rfq_count')

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends('requested_by', 'company_id')
    def _compute_employee_id(self):
        for request in self:
            request.employee_id = request.requested_by.with_company(request.company_id).employee_id

    @api.depends('employee_id')
    def _compute_department_id(self):
        for request in self:
            request.department_id = request.employee_id.sudo().department_id

    @api.depends('line_ids.estimated_subtotal')
    def _compute_amount_estimated(self):
        for request in self:
            request.amount_estimated = sum(request.line_ids.mapped('estimated_subtotal'))

    @api.depends('rfq_ids')
    def _compute_rfq_count(self):
        for request in self:
            request.rfq_count = len(request.rfq_ids)

    # ------------------------------------------------------------------
    # ORM
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('purchase.request') or 'New'
        return super().create(vals_list)

    def write(self, vals):
        # Once submitted, the requester can no longer change the request; only
        # Procurement can (e.g. to adjust quantities before preparing the RFQ).
        if not self._is_procurement_user() and set(vals) - {'message_main_attachment_id'}:
            if any(request.state != 'draft' for request in self):
                raise UserError(self.env._("Only draft purchase requests can be modified."))
        return super().write(vals)

    def unlink(self):
        if any(request.state not in ('draft', 'cancel') for request in self):
            raise UserError(self.env._("Only draft or cancelled purchase requests can be deleted."))
        return super().unlink()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _is_procurement_user(self):
        return self.env.su or self.env.user.has_group('purchase.group_purchase_user')

    def _check_procurement_user(self):
        if not self._is_procurement_user():
            raise AccessError(self.env._("Only the Procurement department can process purchase requests."))

    def _update_state_from_rfqs(self):
        """Called by purchase.order when linked RFQs are created / change state."""
        for request in self.filtered(lambda r: r.state in ('approved', 'rfq', 'done')):
            orders = request.rfq_ids.filtered(lambda o: o.state != 'cancel')
            if any(o.state == 'purchase' for o in orders):
                new_state = 'done'
            elif orders:
                new_state = 'rfq'
            else:
                new_state = 'approved'
            if request.state != new_state:
                request.state = new_state

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def action_submit(self):
        for request in self:
            if request.state != 'draft':
                raise UserError(self.env._("Only draft requests can be submitted."))
            if not request.line_ids:
                raise UserError(self.env._("Add at least one product to request %s.", request.name))
        # sudo: the requester may not be allowed to write after submission
        self.sudo().write({'state': 'submitted'})
        procurement = self.env.ref('purchase.group_purchase_manager', raise_if_not_found=False)
        for request in self:
            responsible = procurement and procurement.sudo().user_ids[:1]
            if responsible:
                request.sudo().activity_schedule(
                    'mail.mail_activity_data_todo',
                    summary=self.env._("Review purchase request"),
                    user_id=responsible.id)
        return True

    def action_approve(self):
        self._check_procurement_user()
        if any(request.state != 'submitted' for request in self):
            raise UserError(self.env._("Only submitted requests can be approved."))
        self.write({'state': 'approved', 'approver_id': self.env.user.id, 'rejection_reason': False})
        self.activity_feedback(['mail.mail_activity_data_todo'])
        return True

    def action_reject(self):
        self._check_procurement_user()
        if any(request.state != 'submitted' for request in self):
            raise UserError(self.env._("Only submitted requests can be rejected."))
        if any(not request.rejection_reason for request in self):
            raise UserError(self.env._("Please give a rejection reason so the requester knows why."))
        self.write({'state': 'rejected', 'approver_id': self.env.user.id})
        self.activity_unlink(['mail.mail_activity_data_todo'])
        for request in self:
            request.message_post(
                body=self.env._("Request rejected: %s", request.rejection_reason),
                partner_ids=request.requested_by.partner_id.ids)
        return True

    def action_cancel(self):
        for request in self:
            if request.state in ('rfq', 'done'):
                raise UserError(self.env._(
                    "Request %s already has RFQs; cancel them first.", request.name))
            if request.requested_by != self.env.user:
                request._check_procurement_user()
        self.sudo().write({'state': 'cancel'})
        self.sudo().activity_unlink(['mail.mail_activity_data_todo'])
        return True

    def action_draft(self):
        for request in self:
            if request.state not in ('rejected', 'cancel'):
                raise UserError(self.env._("Only rejected or cancelled requests can be reset to draft."))
            if request.requested_by != self.env.user:
                request._check_procurement_user()
        self.sudo().write({'state': 'draft', 'approver_id': False})
        return True

    def _prepare_rfq_vendors(self):
        """Vendors known for the requested products (product vendor pricelists)."""
        self.ensure_one()
        vendors = self.env['res.partner']
        for line in self.line_ids:
            vendors |= line.product_id.seller_ids.filtered(
                lambda s: not s.company_id or s.company_id == self.company_id
            ).partner_id
        return vendors

    def _prepare_rfq_line_commands(self):
        self.ensure_one()
        commands = []
        for line in self.line_ids:
            vals = {
                'product_id': line.product_id.id,
                'product_qty': line.product_qty,
                'uom_id': line.uom_id.id,
            }
            if line.name:
                vals['name'] = line.name
            if self.date_required:
                vals['date_planned'] = fields.Datetime.to_datetime(self.date_required)
            commands.append(Command.create(vals))
        return commands

    def action_create_rfq(self):
        """Open a new RFQ pre-filled from the request.

        Procurement then picks (or adjusts) the vendors to invite and saves it.
        """
        self.ensure_one()
        self._check_procurement_user()
        if self.state not in ('approved', 'rfq'):
            raise UserError(self.env._("The purchase request must be approved first."))
        vendors = self._prepare_rfq_vendors()
        context = {
            'default_purchase_request_id': self.id,
            'default_origin': self.name,
            'default_company_id': self.company_id.id,
            'default_vendor_ids': [Command.set(vendors.ids)],
            'default_order_line': self._prepare_rfq_line_commands(),
        }
        if vendors:
            context['default_partner_id'] = vendors[:1].id
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Request for Quotation"),
            'res_model': 'purchase.order',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
            'context': context,
        }

    def action_view_rfqs(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('purchase.purchase_rfq')
        action['domain'] = [('purchase_request_id', '=', self.id)]
        action['context'] = {'default_purchase_request_id': self.id, 'create': False}
        if len(self.rfq_ids) == 1:
            action['views'] = [(False, 'form')]
            action['res_id'] = self.rfq_ids.id
        return action


class PurchaseRequestLine(models.Model):
    _name = 'purchase.request.line'
    _description = 'Purchase Request Line'
    _order = 'request_id, sequence, id'

    request_id = fields.Many2one('purchase.request', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='request_id.currency_id')
    state = fields.Selection(related='request_id.state')
    product_id = fields.Many2one(
        'product.product', string='Product', required=True,
        domain=[('purchase_ok', '=', True)])
    name = fields.Char(string='Description')
    product_qty = fields.Float(string='Quantity', required=True, default=1.0, digits='Product Unit')
    uom_id = fields.Many2one(
        'uom.uom', string='Unit', compute='_compute_uom_id', store=True, readonly=False)
    estimated_price = fields.Float(
        string='Estimated Unit Cost', digits='Product Price',
        compute='_compute_estimated_price', store=True, readonly=False)
    estimated_subtotal = fields.Monetary(
        string='Estimated Subtotal', compute='_compute_estimated_subtotal', store=True)

    _positive_qty = models.Constraint('CHECK(product_qty > 0)', "Quantity must be positive.")

    @api.depends('product_id')
    def _compute_uom_id(self):
        for line in self:
            line.uom_id = line.product_id.uom_id

    @api.depends('product_id')
    def _compute_estimated_price(self):
        for line in self:
            line.estimated_price = line.product_id.standard_price

    @api.depends('product_qty', 'estimated_price')
    def _compute_estimated_subtotal(self):
        for line in self:
            line.estimated_subtotal = line.product_qty * line.estimated_price

    def write(self, vals):
        if not self.env['purchase.request']._is_procurement_user() \
                and any(line.request_id.state != 'draft' for line in self):
            raise UserError(self.env._("Only draft purchase requests can be modified."))
        return super().write(vals)
