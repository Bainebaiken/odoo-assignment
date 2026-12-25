{
    'name': 'RFQ: Multiple Vendors & Bidding',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Purchase',
    'summary': 'Assign an RFQ to several vendors, collect their bids and award the Purchase Order to the winner',
    'description': """
Extends the Purchase application:

* An RFQ can be assigned to several vendors (multi-select field on the RFQ form).
* Bids are received from those vendors against the RFQ (one RFQ -> many bids),
  each bid holding a unit price per RFQ line.
* Bids can be compared and a winning bid selected; the RFQ is then awarded to
  the winning vendor with the bid prices and confirmed as a Purchase Order.
""",
    'depends': ['purchase'],
    'data': [
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'views/purchase_rfq_bid_views.xml',
        'views/purchase_order_views.xml',
    ],
    'installable': True,
    'application': False,
    'author': 'Interview Assignment',
    'license': 'LGPL-3',
}
