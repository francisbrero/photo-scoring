import { createClient } from '@supabase/supabase-js';

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL;
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY;

// Only CloudApp is allowed to import this client, after both settings are present.
export const supabase = createClient(supabaseUrl, supabaseAnonKey);
