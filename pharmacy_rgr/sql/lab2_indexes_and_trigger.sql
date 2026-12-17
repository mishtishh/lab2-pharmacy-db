-- Lab 2, variant 19: B-tree, BRIN; BEFORE INSERT OR DELETE.
-- Run against a TEST COPY of the RGR database, not a production database.
-- First generate >=100000 rows using menu item 5. No real tables are dropped.
-- Transaction-local benchmark copies disappear at COMMIT.
BEGIN;
CREATE TEMP TABLE lab2_inventory AS SELECT * FROM public.inventory;
CREATE TEMP TABLE lab2_inventory_ordered AS
SELECT * FROM public.inventory ORDER BY expiry_date;
ANALYZE lab2_inventory;
ANALYZE lab2_inventory_ordered;
SELECT count(*) AS benchmark_rows FROM lab2_inventory;
SELECT 'BEFORE indexes' AS phase;
-- Q1: selective equality and sorting (B-tree).
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM lab2_inventory WHERE retail_price = 42.50 ORDER BY product_id;
-- Q2: selective range and sorting (B-tree).
EXPLAIN (ANALYZE, BUFFERS)
SELECT product_id, retail_price FROM lab2_inventory
WHERE retail_price BETWEEN 42 AND 43 ORDER BY retail_price;
-- Q3: filtering and grouping (B-tree).
EXPLAIN (ANALYZE, BUFFERS)
SELECT pharmacy_id, count(*), sum(quantity * retail_price)
FROM lab2_inventory WHERE retail_price BETWEEN 42 AND 43 GROUP BY pharmacy_id;
-- Q4: date range, physically ordered table (BRIN).
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*), sum(quantity) FROM lab2_inventory_ordered
WHERE expiry_date BETWEEN DATE '2027-05-01' AND DATE '2027-05-07';
-- Q5: broad filter; an index need not improve execution.
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*), sum(quantity) FROM lab2_inventory WHERE retail_price >= 0;

CREATE INDEX idx_lab2_price_btree ON lab2_inventory USING btree (retail_price);
CREATE INDEX idx_lab2_expiry_brin ON lab2_inventory USING brin (expiry_date)
WITH (pages_per_range = 16);
CREATE INDEX idx_lab2_ordered_expiry_brin ON lab2_inventory_ordered USING brin (expiry_date)
WITH (pages_per_range = 16);
ANALYZE lab2_inventory;
ANALYZE lab2_inventory_ordered;
SELECT 'AFTER indexes: identical queries and data' AS phase;
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM lab2_inventory WHERE retail_price = 42.50 ORDER BY product_id;
EXPLAIN (ANALYZE, BUFFERS)
SELECT product_id, retail_price FROM lab2_inventory
WHERE retail_price BETWEEN 42 AND 43 ORDER BY retail_price;
EXPLAIN (ANALYZE, BUFFERS)
SELECT pharmacy_id, count(*), sum(quantity * retail_price)
FROM lab2_inventory WHERE retail_price BETWEEN 42 AND 43 GROUP BY pharmacy_id;
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*), sum(quantity) FROM lab2_inventory_ordered
WHERE expiry_date BETWEEN DATE '2027-05-01' AND DATE '2027-05-07';
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*), sum(quantity) FROM lab2_inventory WHERE retail_price >= 0;
-- Same BRIN filter on the randomly ordered table, for comparison.
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*), sum(quantity) FROM lab2_inventory
WHERE expiry_date BETWEEN DATE '2027-05-01' AND DATE '2027-05-07';
SELECT relname, pg_size_pretty(pg_relation_size(oid)) AS size
FROM pg_class
WHERE oid IN ('idx_lab2_price_btree'::regclass, 'idx_lab2_expiry_brin'::regclass,
              'idx_lab2_ordered_expiry_brin'::regclass);
COMMIT;

-- Production-schema indexes; do not remove existing RGR constraints/indexes.
CREATE INDEX IF NOT EXISTS idx_inventory_price_btree
ON public.inventory USING btree (retail_price);
CREATE INDEX IF NOT EXISTS idx_inventory_expiry_brin
ON public.inventory USING brin (expiry_date) WITH (pages_per_range = 16);
ANALYZE public.inventory;

CREATE TABLE IF NOT EXISTS public.inventory_audit_log (
    audit_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    operation VARCHAR(10) NOT NULL CHECK (operation IN ('INSERT', 'DELETE')),
    pharmacy_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    expiry_date DATE NOT NULL,
    old_quantity INTEGER,
    new_quantity INTEGER,
    old_retail_price NUMERIC(10, 2),
    new_retail_price NUMERIC(10, 2),
    changed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    changed_by TEXT NOT NULL DEFAULT current_user
);

CREATE OR REPLACE FUNCTION public.trg_inventory_before_mod_fn()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE
    v_pharmacy INTEGER;
    v_product INTEGER;
    v_expiry DATE;
    v_available BIGINT := 0;
    v_lot RECORD;
    v_lots CURSOR FOR
        SELECT quantity, expiry_date FROM public.inventory
        WHERE pharmacy_id = v_pharmacy AND product_id = v_product
          AND expiry_date <> v_expiry;
BEGIN
    IF TG_OP = 'INSERT' THEN
        v_pharmacy := NEW.pharmacy_id;
        v_product := NEW.product_id;
        v_expiry := NEW.expiry_date;
    ELSE
        v_pharmacy := OLD.pharmacy_id;
        v_product := OLD.product_id;
        v_expiry := OLD.expiry_date;
    END IF;

    -- Serialise stock changes for this pharmacy, including concurrent inserts.
    PERFORM 1 FROM public.pharmacy WHERE pharmacy_id = v_pharmacy FOR UPDATE;
    OPEN v_lots;
    LOOP
        FETCH v_lots INTO v_lot;
        EXIT WHEN NOT FOUND;
        IF v_lot.expiry_date >= CURRENT_DATE THEN
            v_available := v_available + v_lot.quantity;
        END IF;
    END LOOP;
    CLOSE v_lots;

    IF TG_OP = 'INSERT' THEN
        IF NEW.expiry_date < CURRENT_DATE THEN
            RAISE EXCEPTION USING ERRCODE = 'P0001',
                MESSAGE = 'Не можна прийняти прострочену партію товару.';
        END IF;
        IF v_available + NEW.quantity > 1000000 THEN
            RAISE EXCEPTION USING ERRCODE = 'P0001',
                MESSAGE = 'Ліміт запасу одного товару в аптеці: 1000000 одиниць.';
        END IF;
        INSERT INTO public.inventory_audit_log
            (operation, pharmacy_id, product_id, expiry_date, new_quantity, new_retail_price)
        VALUES ('INSERT', NEW.pharmacy_id, NEW.product_id, NEW.expiry_date,
                NEW.quantity, NEW.retail_price);
        RETURN NEW;
    ELSE
        IF OLD.quantity > 0 AND OLD.expiry_date >= CURRENT_DATE AND v_available = 0 THEN
            RAISE EXCEPTION USING ERRCODE = 'P0001',
                MESSAGE = 'Не можна видалити останню придатну партію з ненульовим залишком.';
        END IF;
        INSERT INTO public.inventory_audit_log
            (operation, pharmacy_id, product_id, expiry_date, old_quantity, old_retail_price)
        VALUES ('DELETE', OLD.pharmacy_id, OLD.product_id, OLD.expiry_date,
                OLD.quantity, OLD.retail_price);
        RETURN OLD;
    END IF;
EXCEPTION
    WHEN SQLSTATE 'P0001' THEN
        -- Re-raise with a stable application-visible error code; no silent failure.
        RAISE EXCEPTION USING ERRCODE = 'P0001',
            MESSAGE = 'Правило обліку аптечних запасів: ' || SQLERRM;
END;
$$;

-- Remove only the obsolete Lab 2 trigger created by the previous implementation.
DROP TRIGGER IF EXISTS trg_inventory_audit_before_change ON public.inventory;
DROP TRIGGER IF EXISTS trg_inventory_before_insert_delete ON public.inventory;
CREATE TRIGGER trg_inventory_before_insert_delete
BEFORE INSERT OR DELETE ON public.inventory
FOR EACH ROW EXECUTE FUNCTION public.trg_inventory_before_mod_fn();

-- Four repeatable tests; all stock and audit changes are rolled back.
-- Requires Lab 1 seed pharmacy_id=1/product_id=1 and unused future test dates.
BEGIN;
DO $test$
DECLARE
    v_date DATE := CURRENT_DATE + 10000;
    v_error BOOLEAN := FALSE;
    v_product INTEGER;
BEGIN
    -- Test 1: successful receipt, NEW and INSERT audit.
    INSERT INTO public.inventory VALUES (1, 1, 0, 10, v_date);
    IF NOT EXISTS (SELECT 1 FROM public.inventory_audit_log
                   WHERE operation='INSERT' AND pharmacy_id=1 AND product_id=1
                     AND expiry_date=v_date AND new_quantity=0) THEN
        RAISE EXCEPTION 'Test 1 failed: no INSERT audit';
    END IF;
    RAISE NOTICE 'Test 1 PASS: INSERT and audit';
    -- Test 2: zero-quantity lot deletion, OLD and DELETE audit.
    DELETE FROM public.inventory WHERE pharmacy_id=1 AND product_id=1 AND expiry_date=v_date;
    IF NOT EXISTS (SELECT 1 FROM public.inventory_audit_log
                   WHERE operation='DELETE' AND pharmacy_id=1 AND product_id=1
                     AND expiry_date=v_date AND old_quantity=0) THEN
        RAISE EXCEPTION 'Test 2 failed: no DELETE audit';
    END IF;
    RAISE NOTICE 'Test 2 PASS: DELETE and audit';
    -- Test 3: expired receipt reaches the trigger EXCEPTION handler.
    BEGIN
        INSERT INTO public.inventory VALUES (1, 1, 1, 10, CURRENT_DATE-10000);
    EXCEPTION WHEN SQLSTATE 'P0001' THEN
        v_error := TRUE;
        RAISE NOTICE 'Test 3 PASS: expired receipt rejected: %', SQLERRM;
    END;
    IF NOT v_error THEN RAISE EXCEPTION 'Test 3 failed'; END IF;
    -- Test 4: cursor finds no other usable stock, DELETE is rejected.
    -- Use a temporary new product so results do not depend on existing lots.
    INSERT INTO public.product (category_id, manufacturer_id, product_name, dosage_form)
    SELECT category_id, manufacturer_id, 'Lab2 test ' || txid_current(), 'test'
    FROM public.product WHERE product_id=1 RETURNING product_id INTO STRICT v_product;
    INSERT INTO public.inventory VALUES (1, v_product, 5, 10, v_date);
    v_error := FALSE;
    BEGIN
        DELETE FROM public.inventory WHERE pharmacy_id=1 AND product_id=v_product;
    EXCEPTION WHEN SQLSTATE 'P0001' THEN
        v_error := TRUE;
        RAISE NOTICE 'Test 4 PASS: last usable lot protected: %', SQLERRM;
    END;
    IF NOT v_error THEN RAISE EXCEPTION 'Test 4 failed'; END IF;
END;
$test$;
ROLLBACK;
