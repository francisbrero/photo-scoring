-- A fresh Supabase project needs these objects before the triage webhook.
-- Earlier installs may already have the tables from packages/api/migrations 005–010.
ALTER TABLE public.inference_cache ADD COLUMN IF NOT EXISTS critique JSONB;
ALTER TABLE public.scored_photos ADD COLUMN IF NOT EXISTS image_hash VARCHAR(64);
CREATE INDEX IF NOT EXISTS idx_scored_photos_user_hash
    ON public.scored_photos(user_id, image_hash);

CREATE TABLE IF NOT EXISTS public.features_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    image_hash VARCHAR(64) NOT NULL,
    features JSONB NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, image_hash)
);

CREATE TABLE IF NOT EXISTS public.scoring_queue (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    photo_id UUID NOT NULL UNIQUE REFERENCES public.scored_photos(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'processing', 'completed', 'failed')),
    priority INT DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    retry_count INT DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_scoring_queue_status_priority
    ON public.scoring_queue(status, priority DESC, created_at) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_scoring_queue_user ON public.scoring_queue(user_id);

CREATE OR REPLACE FUNCTION public.notify_scoring_queue_insert()
RETURNS TRIGGER AS $$
BEGIN
    PERFORM pg_notify('scoring_queue_insert', json_build_object(
        'id', NEW.id, 'user_id', NEW.user_id, 'photo_id', NEW.photo_id
    )::text);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SET search_path = '';

CREATE OR REPLACE TRIGGER scoring_queue_insert_trigger
    AFTER INSERT ON public.scoring_queue
    FOR EACH ROW EXECUTE FUNCTION public.notify_scoring_queue_insert();

CREATE TABLE IF NOT EXISTS public.triage_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','uploading','processing','completed','failed','cancelled')),
    target TEXT NOT NULL DEFAULT '10%',
    criteria TEXT NOT NULL DEFAULT 'standout',
    passes INT NOT NULL DEFAULT 2,
    phase TEXT DEFAULT 'uploading'
        CHECK (phase IN ('uploading','grid_generation','coarse_pass','fine_pass','complete')),
    current_step INT DEFAULT 0,
    total_steps INT DEFAULT 0,
    total_input INT DEFAULT 0,
    pass1_survivors INT DEFAULT 0,
    final_selected INT DEFAULT 0,
    grids_processed INT DEFAULT 0,
    api_calls INT DEFAULT 0,
    credits_deducted INT DEFAULT 0,
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ DEFAULT (NOW() + INTERVAL '24 hours')
);
CREATE INDEX IF NOT EXISTS idx_triage_jobs_user_id ON public.triage_jobs(user_id);
CREATE INDEX IF NOT EXISTS idx_triage_jobs_expires_at ON public.triage_jobs(expires_at);

CREATE TABLE IF NOT EXISTS public.triage_photos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id UUID NOT NULL REFERENCES public.triage_jobs(id) ON DELETE CASCADE,
    original_filename TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    image_hash TEXT,
    file_size INT,
    grid_index INT,
    grid_coord TEXT,
    selected_coarse BOOLEAN DEFAULT FALSE,
    selected_fine BOOLEAN DEFAULT FALSE,
    final_selected BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_triage_photos_job_id ON public.triage_photos(job_id);
CREATE INDEX IF NOT EXISTS idx_triage_photos_selected
    ON public.triage_photos(job_id, final_selected) WHERE final_selected = TRUE;

-- API services own the writes. A signed-in client may read its own results.
ALTER TABLE public.features_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.scoring_queue ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.triage_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.triage_photos ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Read own feature results" ON public.features_cache
    FOR SELECT TO authenticated USING (auth.uid() = user_id);
CREATE POLICY "Read own scoring progress" ON public.scoring_queue
    FOR SELECT TO authenticated USING (auth.uid() = user_id);
CREATE POLICY "Read own shortlist jobs" ON public.triage_jobs
    FOR SELECT TO authenticated USING (auth.uid() = user_id);
CREATE POLICY "Read own shortlist results" ON public.triage_photos
    FOR SELECT TO authenticated USING (
        EXISTS (SELECT 1 FROM public.triage_jobs j WHERE j.id = job_id AND j.user_id = auth.uid())
    );
