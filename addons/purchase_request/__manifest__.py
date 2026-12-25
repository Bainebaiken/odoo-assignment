{
    'name': 'Purchase Requests',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Purchase',
    'summary': 'Employees request goods/services; Procurement approves and turns them into multi-vendor RFQs',
    'description': """
Purchase Requests
=================

* Any employee can create a purchase request (products, quantities, estimated
  cost, required date, justification) and submit it to Procurement.
* The Procurement department (Purchase users) approves or rejects requests.
* From an approved request, Procurement prepares an RFQ (see
  ``purchase_rfq_multi_vendor``): product lines are copied and the known
  vendors of those products are pre-selected as RFQ vendors.
* The request follows the RFQ: it is marked *Ordered* once a Purchase Order is
  confirmed.
""",
    'depends': ['hr', 'purchase_rfq_multi_vendor'],
    'data': [
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'views/purchase_request_views.xml',
        'views/purchase_order_views.xml',
    ],
    'installable': True,
    'application': True,
    'author': 'Interview Assignment',
    'license': 'LGPL-3',
}
