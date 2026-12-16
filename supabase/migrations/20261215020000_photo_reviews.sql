-- Coordinate web, desktop and worker reviews across API processes.
-- Hold no database locks during a model call. Only the process that
-- claimed a cache miss can complete the review. The previous queue API
-- reserves a credit at submission. Synchronous reviews pay at completion.
CREATE TABLE IF NOT EXISTS public.photo_review_claims (
    user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    image_hash varchar(64) NOT NULL,
    request_id uuid NOT NULL,
    prepaid boolean NOT NULL DEFAULT false,
    expires_at timestamptz NOT NULL DEFAULT (now() + interval '10 minutes'),
    PRIMARY KEY (user_id, image_hash)
);
ALTER TABLE public.photo_review_claims ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.photo_review_claims FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, DELETE ON public.photo_review_claims TO service_role;

-- Call first with no result to read the cache or claim a miss. Call again
-- with a validated result to commit all cache entries and the debit together.
CREATE OR REPLACE FUNCTION public.photo_review(
    p_user_id uuid, p_image_hash text, p_request_id uuid,
    p_metadata_only boolean DEFAULT false, p_result jsonb DEFAULT NULL,
    p_prepaid boolean DEFAULT false
) RETURNS jsonb
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE
    available integer;
    change jsonb;
    result jsonb;
    saved boolean := false;
BEGIN
    SELECT balance INTO available FROM public.credits WHERE user_id = p_user_id FOR UPDATE;
    available := coalesce(available, 0);

    IF p_result IS NOT NULL THEN
        DELETE FROM public.photo_review_claims
            WHERE user_id = p_user_id AND image_hash = p_image_hash AND request_id = p_request_id
                AND prepaid = p_prepaid;
        IF NOT FOUND THEN
            RETURN jsonb_build_object('state', 'stale');
        END IF;
        IF p_prepaid OR available > 0 THEN
            -- A desktop sync may have supplied the result during inference.
            INSERT INTO public.inference_cache (user_id, image_hash, attributes, critique, scored_at)
                VALUES (p_user_id, p_image_hash, p_result->'attributes', p_result->'critique', now())
                ON CONFLICT (user_id, image_hash) DO NOTHING;
            IF FOUND THEN
                INSERT INTO public.metadata_cache (user_id, image_hash, metadata)
                    VALUES (p_user_id, p_image_hash, p_result->'metadata')
                    ON CONFLICT (user_id, image_hash) DO NOTHING;
                INSERT INTO public.features_cache (user_id, image_hash, features)
                    VALUES (p_user_id, p_image_hash, p_result->'features')
                    ON CONFLICT (user_id, image_hash) DO NOTHING;
                IF NOT p_prepaid THEN
                    change := public.apply_credit_change(p_user_id, 'inference', 1);
                    IF NOT (change->>'applied')::boolean THEN
                        RAISE EXCEPTION 'Review debit failed';
                    END IF;
                    available := (change->>'balance')::integer;
                END IF;
                saved := true;
            END IF;
        END IF;
    END IF;

    SELECT jsonb_build_object(
        'state', CASE WHEN saved THEN 'saved' ELSE 'cached' END, 'balance', available,
        'attributes', i.attributes, 'critique', i.critique,
        'metadata', m.metadata, 'features', f.features
    ) INTO result
    FROM (SELECT p_user_id AS user_id, p_image_hash AS image_hash) AS key
    LEFT JOIN public.inference_cache i USING (user_id, image_hash)
    LEFT JOIN public.metadata_cache m USING (user_id, image_hash)
    LEFT JOIN public.features_cache f USING (user_id, image_hash)
    WHERE i.user_id IS NOT NULL OR (p_metadata_only AND m.user_id IS NOT NULL);
    IF FOUND THEN
        RETURN result;
    END IF;

    IF p_result IS NOT NULL OR (NOT p_prepaid AND available < 1) THEN
        RETURN jsonb_build_object('state', 'insufficient');
    END IF;
    DELETE FROM public.photo_review_claims WHERE user_id = p_user_id AND expires_at <= now();
    IF EXISTS (SELECT 1 FROM public.photo_review_claims
               WHERE user_id = p_user_id AND image_hash = p_image_hash) THEN
        RETURN jsonb_build_object('state', 'busy');
    END IF;
    IF NOT p_prepaid AND available <= (
        SELECT count(*) FROM public.photo_review_claims WHERE user_id = p_user_id AND NOT prepaid
    ) THEN
        RETURN jsonb_build_object('state', 'pending');
    END IF;
    INSERT INTO public.photo_review_claims (user_id, image_hash, request_id, prepaid)
        VALUES (p_user_id, p_image_hash, p_request_id, p_prepaid);
    RETURN jsonb_build_object('state', 'claimed');
END;
$$;

REVOKE EXECUTE ON FUNCTION public.photo_review(uuid, text, uuid, boolean, jsonb, boolean)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.photo_review(uuid, text, uuid, boolean, jsonb, boolean)
    TO service_role;
