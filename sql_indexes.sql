-- Variant 19: B-tree and BRIN indexes for the pharmacy database from Lab 1.
-- Run against a disposable copy or after backing up the database.
CREATE INDEX IF NOT EXISTS ix_product_name_btree
    ON public.product USING btree (product_name);

CREATE INDEX IF NOT EXISTS ix_inventory_price_btree
    ON public.inventory USING btree (retail_price);

-- BRIN is most useful for large tables whose physical row order correlates
-- with the indexed value. Rebuild/CLUSTER the test table by expiry_date first
-- if you want a meaningful benchmark.
CREATE INDEX IF NOT EXISTS ix_inventory_expiry_brin
    ON public.inventory USING brin (expiry_date)
    WITH (pages_per_range = 32);

ANALYZE public.product;
ANALYZE public.inventory;

EXPLAIN (ANALYZE, BUFFERS)
SELECT product_id, product_name
FROM public.product
WHERE product_name = 'Парацетамол';

EXPLAIN (ANALYZE, BUFFERS)
SELECT pharmacy_id, product_id, expiry_date, quantity
FROM public.inventory
WHERE expiry_date BETWEEN DATE '2027-01-01' AND DATE '2028-12-31';
