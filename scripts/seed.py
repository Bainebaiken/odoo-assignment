# Seed data
# Employee login: nakato / nakato
# Usage: docker compose exec -T odoo odoo shell -d odoo --no-http < scripts/seed.py
from odoo import Command

VENDORS = {
    'Kampala Office Mart Ltd': ('Kampala', 'sales@kampalaoffice.example.ug'),
    'Jinja Furniture Works': ('Jinja', 'bids@jinjafurniture.example.ug'),
    'Mbarara General Traders': ('Mbarara', 'info@mbararatraders.example.ug'),
    'Gulu Hardware & Stationery': ('Gulu', 'orders@guluhardware.example.ug'),
}
# product: (cost in UGX, vendors that usually supply it)
PRODUCTS = {
    'Mahogany Office Desk': (1_200_000.0, ['Jinja Furniture Works', 'Kampala Office Mart Ltd']),
    'Ergonomic Office Chair': (550_000.0, ['Kampala Office Mart Ltd', 'Mbarara General Traders']),
    'A4 Paper Ream (Box of 5)': (95_000.0, ['Gulu Hardware & Stationery', 'Kampala Office Mart Ltd']),
}

uganda = env.ref('base.ug')
partners = {}
for name, (city, email) in VENDORS.items():
    partner = env['res.partner'].search([('name', '=', name)], limit=1) or env['res.partner'].create({
        'name': name, 'is_company': True, 'city': city, 'country_id': uganda.id, 'email': email,
    })
    partners[name] = partner

for name, (cost, vendor_names) in PRODUCTS.items():
    if not env['product.product'].search([('name', '=', name)], limit=1):
        env['product.product'].create({
            'name': name, 'purchase_ok': True, 'standard_price': cost,
            'seller_ids': [Command.create({'partner_id': partners[v].id, 'price': cost})
                           for v in vendor_names],
        })
# departments and employees: admin works in Procurement, Nakato Sarah is a plain
# employee (no Purchase rights) who raises purchase requests
Department = env['hr.department']
procurement = Department.search([('name', '=', 'Procurement')], limit=1) or Department.create({'name': 'Procurement'})
ict = Department.search([('name', '=', 'ICT')], limit=1) or Department.create({'name': 'ICT'})
admin = env.ref('base.user_admin')
if not admin.employee_id:
    env['hr.employee'].create({'name': admin.name, 'user_id': admin.id, 'department_id': procurement.id})
nakato = env['res.users'].search([('login', '=', 'nakato')], limit=1)
if not nakato:
    nakato = env['res.users'].create({
        'name': 'Nakato Sarah', 'login': 'nakato', 'password': 'nakato',
        'email': 'nakato.sarah@kampalatrading.example.ug',
        'group_ids': [Command.set([env.ref('base.group_user').id])],
    })
if not nakato.employee_id:
    env['hr.employee'].create({'name': nakato.name, 'user_id': nakato.id, 'department_id': ict.id})

env.cr.commit()
print("Seeded:", ", ".join(VENDORS), "|", ", ".join(PRODUCTS))
