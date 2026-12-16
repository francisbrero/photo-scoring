-- Keep any existing bucket configuration. The API issues signed read URLs.
INSERT INTO storage.buckets (id, name, public)
VALUES ('photos', 'photos', false)
ON CONFLICT (id) DO NOTHING;

-- This routine enumerates paths across accounts. Only the cleanup service uses it.
ALTER FUNCTION public.get_expired_triage_jobs() SET search_path = public, pg_temp;
REVOKE EXECUTE ON FUNCTION public.get_expired_triage_jobs() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_expired_triage_jobs() TO service_role;
