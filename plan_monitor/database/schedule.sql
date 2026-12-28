-- Run after schema.sql. First enable pg_cron in Supabase (Database > Extensions).
select cron.schedule('pm-escalate', '*/15 * * * *', 'select public.pm_escalate()');
