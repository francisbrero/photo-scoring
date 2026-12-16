-- A bulk insert gives every row the same timestamp. Retain the supplied order
-- when generating contact sheets. Historical jobs fall back to their timestamps.
ALTER TABLE public.triage_photos ADD COLUMN IF NOT EXISTS input_index integer;
REVOKE INSERT, UPDATE, DELETE ON public.triage_jobs, public.triage_photos FROM PUBLIC, anon, authenticated;

-- Only a server-side reservation may create a prepaid job. Earlier installations
-- allowed direct inserts via a policy in packages/api/migrations/008_scoring_queue.sql.
DROP POLICY IF EXISTS "Users can insert own queue entries" ON public.scoring_queue;
REVOKE INSERT, UPDATE, DELETE ON public.scoring_queue FROM PUBLIC, anon, authenticated;

-- Preserve the existing queue contract. A debit and its pending job must either
-- both be recorded or both roll back. Serialize duplicate submissions by photo.
CREATE OR REPLACE FUNCTION public.enqueue_photo(p_user_id uuid, p_photo_id uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE
    score numeric;
    change jsonb;
    job public.scoring_queue;
BEGIN
    SELECT final_score INTO score FROM public.scored_photos
        WHERE id = p_photo_id AND user_id = p_user_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('state', 'missing');
    END IF;
    IF score IS NOT NULL THEN
        RETURN jsonb_build_object('state', 'scored');
    END IF;
    IF EXISTS (SELECT 1 FROM public.scoring_queue
               WHERE photo_id = p_photo_id AND status IN ('pending', 'processing')) THEN
        RETURN jsonb_build_object('state', 'busy');
    END IF;

    change := public.apply_credit_change(p_user_id, 'inference', 1);
    IF NOT (change->>'applied')::boolean THEN
        RETURN jsonb_build_object('state', 'insufficient');
    END IF;
    -- Re-insert a failed job so INSERT webhooks also run for a retry.
    DELETE FROM public.scoring_queue WHERE photo_id = p_photo_id;
    INSERT INTO public.scoring_queue (user_id, photo_id)
        VALUES (p_user_id, p_photo_id) RETURNING * INTO job;
    RETURN jsonb_build_object(
        'state', 'queued', 'id', job.id, 'created_at', job.created_at, 'balance', change->'balance'
    );
END;
$$;

-- Delivering a worker response twice must never refund the same job twice.
CREATE OR REPLACE FUNCTION public.finish_queued_photo(
    p_job_id uuid, p_error text DEFAULT NULL, p_cached boolean DEFAULT false
) RETURNS void LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE
    owner_id uuid;
BEGIN
    UPDATE public.scoring_queue
    SET status = CASE WHEN p_error IS NULL THEN 'completed' ELSE 'failed' END,
        completed_at = now(), error_message = p_error
    WHERE id = p_job_id AND status = 'processing'
    RETURNING user_id INTO owner_id;
    IF FOUND AND (p_error IS NOT NULL OR p_cached) THEN
        PERFORM public.apply_credit_change(owner_id, 'refund', 1);
    END IF;
END;
$$;

REVOKE EXECUTE ON FUNCTION public.enqueue_photo(uuid, uuid) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.finish_queued_photo(uuid, text, boolean) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.enqueue_photo(uuid, uuid) TO service_role;
GRANT EXECUTE ON FUNCTION public.finish_queued_photo(uuid, text, boolean) TO service_role;
