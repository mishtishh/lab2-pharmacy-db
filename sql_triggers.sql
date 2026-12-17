-- Variant 19: BEFORE DELETE and BEFORE UPDATE trigger on inventory.
-- The audit table stores the previous row values; all changes participate
-- in the same transaction as the operation that caused the trigger.
CREATE TABLE IF NOT EXISTS public.inventory_audit (
    audit_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    operation CHAR(1) NOT NULL CHECK (operation IN ('U', 'D')),
    changed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    pharmacy_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    expiry_date DATE NOT NULL,
    old_quantity INTEGER NOT NULL,
    old_retail_price NUMERIC(10, 2) NOT NULL
);

CREATE OR REPLACE FUNCTION public.audit_inventory_change()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    INSERT INTO public.inventory_audit
        (operation, pharmacy_id, product_id, expiry_date,
         old_quantity, old_retail_price)
    VALUES
        (CASE WHEN TG_OP = 'DELETE' THEN 'D' ELSE 'U' END,
         OLD.pharmacy_id, OLD.product_id, OLD.expiry_date,
         OLD.quantity, OLD.retail_price);

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_inventory_audit_before_change
    ON public.inventory;

CREATE TRIGGER trg_inventory_audit_before_change
BEFORE UPDATE OR DELETE ON public.inventory
FOR EACH ROW
EXECUTE FUNCTION public.audit_inventory_change();

-- Manual checks (use a transaction and ROLLBACK on a test database):
-- UPDATE public.inventory SET quantity = quantity + 1
-- WHERE pharmacy_id = 1 AND product_id = 1
--   AND expiry_date = DATE '2027-12-31';
-- DELETE FROM public.inventory
-- WHERE pharmacy_id = 1 AND product_id = 1
--   AND expiry_date = DATE '2027-12-31';
-- SELECT * FROM public.inventory_audit ORDER BY audit_id DESC;
