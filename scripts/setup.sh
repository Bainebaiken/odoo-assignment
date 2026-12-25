#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
DB="${DB:-odoo}"

docker compose up -d db
until docker compose exec -T db pg_isready -U odoo >/dev/null 2>&1; do sleep 1; done

if ! docker compose exec -T db psql -U odoo -d postgres -tAc "select 1 from pg_database where datname = '$DB'" | grep -q 1; then
    echo "Creating database '$DB' (no demo data)..."
    docker compose run --rm odoo odoo -d "$DB" -i base --stop-after-init

    # company in Kampala, Uganda, in UGX: must be set before accounting is installed
    docker compose run --rm -T odoo odoo shell -d "$DB" --no-http <<'PY'
env.ref('base.UGX').active = True
env.company.write({'name': 'Kampala Trading Ltd', 'city': 'Kampala',
                   'country_id': env.ref('base.ug').id, 'currency_id': env.ref('base.UGX').id})
env.cr.commit()
PY

    echo "Installing the modules and the Uganda chart of accounts..."
    docker compose run --rm odoo odoo -d "$DB" -i purchase_request,l10n_ug --stop-after-init
fi

echo "Loading sample data..."
docker compose run --rm -T odoo odoo shell -d "$DB" --no-http < scripts/seed.py

docker compose up -d odoo
docker compose restart odoo >/dev/null
echo "Done: http://localhost:${ODOO_PORT:-8070}  (admin / admin, nakato / nakato)"
