# Odoo 20 Purchase Customisations: Multi-Vendor RFQ, Bids and Purchase Requests

Two custom Odoo 20 Community modules for the Purchase app:

- [`purchase_rfq_multi_vendor`](addons/purchase_rfq_multi_vendor): assign an RFQ to several vendors, record their bids, and award the Purchase Order to the winning bid.
- [`purchase_request`](addons/purchase_request): employees send purchase requests to Procurement, who approve them and turn them into RFQs.

## Getting started

You need Docker (with Docker Compose).

**1. Start Odoo**

```bash
docker compose up -d
```

**2. Set up the database and load the sample data**

```bash
./scripts/setup.sh
```

On the first run, this creates the database for *Kampala Trading Ltd* (UGX), installs the modules, and adds sample Ugandan vendors, products and employees. Running it again only refreshes the sample data.

**3. Log in** at **http://localhost:8070**

| Login / password | Role |
|---|---|
| `admin` / `admin` | Procurement: approves requests, runs RFQs and bids |
| `nakato` / `nakato` | Employee (Nakato Sarah, ICT): raises purchase requests |

## Try it

1. As **nakato**: go to **Purchase Requests → New**, add products, then click **Submit to Procurement**.
2. As **admin**: go to **Purchase → Orders → Purchase Requests**, open the request, click **Approve**, then **Create RFQ** and save.
3. On the RFQ, click **Prepare Bids**. Enter each vendor's prices and click **Mark as Received**.
4. In **Vendor Bids**, click **Select as Winner**. The RFQ becomes that vendor's Purchase Order.
