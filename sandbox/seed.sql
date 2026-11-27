-- Idempotent SQL Seed for business schema
-- Customers, Orders, and Ledger entries

-- 1. Insert Customers
INSERT INTO business.customers (customer_id, name, email, tier, balance)
VALUES
    ('cust_001', 'Acme Corporation', 'billing@acme.com', 'enterprise', 15000.00),
    ('cust_002', 'Globex Industries', 'finance@globex.org', 'enterprise', 28500.00),
    ('cust_003', 'Initech Technologies', 'peter@initech.com', 'pro', 4200.00),
    ('cust_004', 'Wayne Enterprises', 'procurement@waynecorp.com', 'enterprise', 75000.00),
    ('cust_005', 'Stark Logistics', 'ops@starklogistics.io', 'pro', 12000.00),
    ('cust_006', 'Cyberdyne Systems', 'admin@cyberdyne.net', 'standard', 850.00),
    ('cust_007', 'Umbrella Biotech', 'rnd@umbrellacorp.com', 'enterprise', 32000.00),
    ('cust_008', 'Hooli Cloud', 'sales@hooli.xyz', 'standard', 150.00)
ON CONFLICT (customer_id) DO UPDATE SET
    name = EXCLUDED.name,
    email = EXCLUDED.email,
    tier = EXCLUDED.tier,
    balance = EXCLUDED.balance;

-- 2. Insert Orders
INSERT INTO business.orders (order_id, customer_id, status, total_amount, items)
VALUES
    ('ord_001', 'cust_001', 'completed', 4500.00, '[{"item_id": "srv_cloud_1y", "qty": 1, "unit_price": 4500.00, "name": "Annual Cloud Hosting"}]'::jsonb),
    ('ord_002', 'cust_001', 'shipped', 1200.00, '[{"item_id": "hw_switch_24p", "qty": 2, "unit_price": 600.00, "name": "24-Port Managed Switch"}]'::jsonb),
    ('ord_003', 'cust_002', 'completed', 15000.00, '[{"item_id": "srv_ent_support", "qty": 1, "unit_price": 15000.00, "name": "24/7 Enterprise Dedicated Support"}]'::jsonb),
    ('ord_004', 'cust_003', 'completed', 850.00, '[{"item_id": "lic_seat_pro", "qty": 5, "unit_price": 170.00, "name": "Pro User Seat (Annual)"}]'::jsonb),
    ('ord_005', 'cust_004', 'processing', 25000.00, '[{"item_id": "srv_custom_cluster", "qty": 1, "unit_price": 25000.00, "name": "Custom GPU Cluster Deployment"}]'::jsonb),
    ('ord_006', 'cust_005', 'pending', 3400.00, '[{"item_id": "hw_gateway_gw4", "qty": 4, "unit_price": 850.00, "name": "Secure Edge Gateway"}]'::jsonb),
    ('ord_007', 'cust_006', 'completed', 450.00, '[{"item_id": "srv_backup_storage", "qty": 1, "unit_price": 450.00, "name": "10TB Offsite Encrypted Backup"}]'::jsonb),
    ('ord_008', 'cust_007', 'shipped', 9800.00, '[{"item_id": "hw_sensor_array", "qty": 10, "unit_price": 980.00, "name": "High-Precision Sensor Array"}]'::jsonb),
    ('ord_009', 'cust_008', 'completed', 150.00, '[{"item_id": "lic_starter", "qty": 1, "unit_price": 150.00, "name": "Starter Tier Subscription"}]'::jsonb)
ON CONFLICT (order_id) DO UPDATE SET
    customer_id = EXCLUDED.customer_id,
    status = EXCLUDED.status,
    total_amount = EXCLUDED.total_amount,
    items = EXCLUDED.items;

-- 3. Insert Ledger Transactions
INSERT INTO business.ledger (entry_id, from_account, to_account, amount, currency, description)
VALUES
    ('tx_001', 'cust_001', 'acct_revenue', 4500.00, 'USD', 'Payment for Order ord_001'),
    ('tx_002', 'cust_001', 'acct_revenue', 1200.00, 'USD', 'Payment for Order ord_002'),
    ('tx_003', 'cust_002', 'acct_revenue', 15000.00, 'USD', 'Payment for Order ord_003'),
    ('tx_004', 'cust_003', 'acct_revenue', 850.00, 'USD', 'Payment for Order ord_004'),
    ('tx_005', 'acct_revenue', 'acct_cash_reserve', 18000.00, 'USD', 'Monthly revenue sweeping to reserve'),
    ('tx_006', 'acct_cash_reserve', 'acct_ops_payroll', 7500.00, 'USD', 'Operations payroll funding tranche A'),
    ('tx_007', 'cust_004', 'acct_escrow', 25000.00, 'USD', 'Escrow deposit for Order ord_005'),
    ('tx_008', 'cust_006', 'acct_revenue', 450.00, 'USD', 'Payment for Order ord_007'),
    ('tx_009', 'cust_007', 'acct_revenue', 9800.00, 'USD', 'Payment for Order ord_008'),
    ('tx_010', 'acct_revenue', 'acct_vendor_hardware', 3200.00, 'USD', 'Hardware supplier invoice settlement')
ON CONFLICT (entry_id) DO UPDATE SET
    from_account = EXCLUDED.from_account,
    to_account = EXCLUDED.to_account,
    amount = EXCLUDED.amount,
    currency = EXCLUDED.currency,
    description = EXCLUDED.description;
