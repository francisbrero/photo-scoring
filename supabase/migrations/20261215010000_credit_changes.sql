-- A single checkout can be delivered more than once, even concurrently.
-- Leave earlier transactions intact. Resolve duplicate purchases, if any,
-- before applying this index to a previously deployed project.
CREATE UNIQUE INDEX IF NOT EXISTS transactions_purchase_session
    ON public.transactions (stripe_payment_id)
    WHERE type = 'purchase' AND stripe_payment_id IS NOT NULL;

-- Serialize a user's changes and commit the balance with its ledger entry.
-- The API authenticates users. Clients cannot call this function directly.
CREATE OR REPLACE FUNCTION public.apply_credit_change(
    p_user_id uuid, p_kind text, p_amount integer, p_payment_id text DEFAULT NULL
) RETURNS jsonb
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE
    current_balance integer;
    delta integer;
    new_user boolean := false;
BEGIN
    IF p_kind IS NULL OR p_kind NOT IN ('trial', 'purchase', 'refund', 'inference')
        OR p_amount IS NULL OR p_amount <= 0
        OR (p_kind = 'purchase' AND coalesce(trim(p_payment_id), '') = '')
        OR (p_kind <> 'purchase' AND p_payment_id IS NOT NULL) THEN
        RAISE EXCEPTION 'Invalid credit change' USING ERRCODE = '22023';
    END IF;

    -- A failed attempt to spend credits must not consume the first-use trial.
    IF p_kind <> 'inference' THEN
        INSERT INTO public.credits (user_id, balance) VALUES (p_user_id, 0)
        ON CONFLICT (user_id) DO NOTHING;
        new_user := FOUND;
    END IF;
    SELECT balance INTO current_balance
    FROM public.credits WHERE user_id = p_user_id FOR UPDATE;

    IF (p_kind = 'trial' AND NOT new_user)
        OR (p_kind = 'inference' AND coalesce(current_balance, 0) < p_amount) THEN
        RETURN jsonb_build_object('applied', false, 'balance', coalesce(current_balance, 0));
    END IF;

    delta := CASE WHEN p_kind = 'inference' THEN -p_amount ELSE p_amount END;
    INSERT INTO public.transactions (user_id, amount, type, stripe_payment_id)
    VALUES (p_user_id, delta, p_kind, p_payment_id)
    ON CONFLICT (stripe_payment_id) WHERE type = 'purchase' AND stripe_payment_id IS NOT NULL
    DO NOTHING;
    IF NOT FOUND THEN
        -- Only an identical checkout is a successful retry.
        IF NOT EXISTS (
            SELECT 1 FROM public.transactions WHERE type = 'purchase'
                AND stripe_payment_id = p_payment_id AND user_id = p_user_id AND amount = delta
        ) THEN
            RAISE EXCEPTION 'Checkout details do not match' USING ERRCODE = '22023';
        END IF;
        RETURN jsonb_build_object('applied', false, 'balance', current_balance);
    END IF;

    UPDATE public.credits SET balance = balance + delta WHERE user_id = p_user_id
    RETURNING balance INTO STRICT current_balance;
    RETURN jsonb_build_object('applied', true, 'balance', current_balance);
END;
$$;

REVOKE EXECUTE ON FUNCTION public.apply_credit_change(uuid, text, integer, text)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.apply_credit_change(uuid, text, integer, text)
    TO service_role;
