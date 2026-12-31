-- Upgrade for EXISTING databases only (made with an older schema.sql). A new database needs only
-- schema.sql, which already contains all of this. Run once, after the old schema.sql.
-- Alarm path fixes (31 Dec 2026):
-- 1. safety_told only when a safety officer was really told; if nobody could be told, try again on every
--    escalation run, but write the log line only once.
-- 2. Every plant has response times: defaults for new plants, the missing ones added now (for example a
--    plant made by its first device message), and pm_escalate falls back to the defaults, so it never skips a plant.
-- 3. A case remembers who could not be told (not_informed), so a page can warn about it.

-- who could not be told about a case: 'responder' (nobody with a role to act on it), 'shift manager',
-- 'safety officer'. Empty = everyone needed was told.
alter table pm_cases add column not_informed text[] not null default '{}';

-- default response times in days, in one place (15/1440 days = 15 minutes)
create function pm_default_response_times() returns table (priority int, ack_days numeric, order_days numeric, repair_days numeric)
language sql immutable set search_path = '' as
$$ values (1, 15.0 / 1440, 1.0, 2.0), (2, 2.0, 3.0, 14.0), (3, 7.0, 14.0, 60.0) $$;

-- every new plant gets the defaults, however it was made (sign-in, first device message, table editor);
-- rows that exist are kept
create function pm_plant_defaults() returns trigger language plpgsql security definer set search_path = '' as $$
begin
  insert into public.pm_response_times (plant_id, priority, ack_days, order_days, repair_days)
    select new.id, d.priority, d.ack_days, d.order_days, d.repair_days from public.pm_default_response_times() d
    on conflict (plant_id, priority) do nothing;
  return new;
end $$;
create trigger pm_plant_defaults after insert on pm_plants for each row execute function pm_plant_defaults();

-- plants that have no or not all response times, such as a plant made by its first device message
insert into pm_response_times (plant_id, priority, ack_days, order_days, repair_days)
  select p.id, d.priority, d.ack_days, d.order_days, d.repair_days from pm_plants p cross join pm_default_response_times() d
  on conflict (plant_id, priority) do nothing;

-- the trigger now adds the response times
create or replace function pm_create_plant(plant_name text, first_plan jsonb default '{}') returns uuid language plpgsql security definer set search_path = '' as $$
declare p uuid;
begin
  if auth.uid() is null then raise exception 'Please sign in'; end if;
  insert into public.pm_plants (name, plan) values (plant_name, first_plan) returning id into p;
  insert into public.pm_members (plant_id, user_id, role) values (p, auth.uid(), 'admin');
  return p;
end $$;

-- extra messages by duty. Nobody gets the same case twice in one step.
-- Returns whether someone with the duty was told. If nobody has it, the case remembers that (not_informed)
-- and the log says so once: later tries stay silent until someone with the duty has been told.
drop function pm_tell_duty(uuid, text, text);
create function pm_tell_duty(c uuid, d text, reason text) returns boolean language plpgsql security definer set search_path = '' as $$
declare k public.pm_cases;
begin
  select * into k from public.pm_cases where id = c;
  if not exists (select 1 from public.pm_members where plant_id = k.plant_id and duty = d and notify) then
    if not (d = any (k.not_informed)) then
      insert into public.pm_case_log (case_id, text) values (c, format('%s: no %s to inform', reason, d));
      update public.pm_cases set not_informed = array_append(not_informed, d) where id = c;
    end if;
    return false;
  end if;
  insert into public.pm_outbox (case_id, user_id, subject)
    select c, m.user_id, format('Priority %s: %s, %s. %s', k.priority, k.tag, k.diagnosis, reason) from public.pm_members m
    where m.plant_id = k.plant_id and m.duty = d and m.notify
      and not exists (select 1 from public.pm_outbox o where o.case_id = c and o.user_id = m.user_id and o.created_at = now());
  insert into public.pm_case_log (case_id, text) values (c, format('%s: %s informed', reason, d));
  update public.pm_cases set not_informed = array_remove(not_informed, d) where id = c and d = any (not_informed);
  return true;
end $$;

-- informs everyone with the role of this level; if nobody has it, the next higher role.
-- Priority 1: the shift manager gets every message too; for a class A machine the safety officer at once.
create or replace function pm_inform(c uuid, reason text) returns void language plpgsql security definer set search_path = '' as $$
declare k public.pm_cases; r public.pm_role; names public.pm_role[] := array['operator','technician','planner','manager','admin']; told boolean := false;
begin
  select * into k from public.pm_cases where id = c;
  for i in k.level + 1 .. 5 loop
    r := names[i];
    if exists (select 1 from public.pm_members where plant_id = k.plant_id and role = r and notify) then
      insert into public.pm_outbox (case_id, user_id, subject)
        select c, user_id, format('Priority %s: %s, %s. %s', k.priority, k.tag, k.diagnosis, reason) from public.pm_members where plant_id = k.plant_id and role = r and notify;
      insert into public.pm_case_log (case_id, text) values (c, format('%s: %s informed', reason, r));
      told := true;
      exit;
    end if;
  end loop;
  if told then
    update public.pm_cases set not_informed = array_remove(not_informed, 'responder') where id = c and 'responder' = any (not_informed);
  else
    insert into public.pm_case_log (case_id, text) values (c, reason || ': nobody to inform');
    update public.pm_cases set not_informed = array_append(not_informed, 'responder') where id = c and not ('responder' = any (not_informed));
  end if;
  if k.priority = 1 then
    perform public.pm_tell_duty(c, 'shift manager', reason);
    if k.class = 'A' and not k.safety_told then   -- nested: SQL does not promise to stop at the first false
      if public.pm_tell_duty(c, 'safety officer', reason || ', class A machine') then
        update public.pm_cases set safety_told = true where id = c;
      end if;
    end if;
  end if;
end $$;

-- run by the scheduler, also when no page is open. One level per overdue case and run.
-- A plant without response times uses the defaults, so no plant is ever skipped.
create or replace function pm_escalate(at timestamptz default now()) returns int language plpgsql security definer set search_path = '' as $$
declare k record; n int := 0;
begin
  for k in select c.id, c.status from public.pm_cases c
      join public.pm_default_response_times() d on d.priority = c.priority
      left join public.pm_response_times t on t.plant_id = c.plant_id and t.priority = c.priority
    where c.level < 3 and c.status <> 'closed' and at - c.waiting_since >= make_interval(secs => 86400 * case c.status
      when 'new' then coalesce(t.ack_days, d.ack_days) when 'acknowledged' then coalesce(t.order_days, d.order_days) else coalesce(t.repair_days, d.repair_days) end)
    for update of c skip locked loop
    update public.pm_cases set level = level + 1, waiting_since = at where id = k.id;
    perform public.pm_inform(k.id, case k.status when 'new' then 'Not acknowledged in time' when 'acknowledged' then 'No work order in time' else 'Repair not finished in time' end);
    n := n + 1;
  end loop;
  -- the safety officer, once he is really told: priority 1 on a class A machine (at once, tried again here if
  -- nobody could be told when the case opened), or priority 1 still not acknowledged after the plant's safety time
  for k in select c.id, c.class, p.safety_after_min from public.pm_cases c join public.pm_plants p on p.id = c.plant_id
    where c.priority = 1 and c.status <> 'closed' and not c.safety_told and c.p1_since is not null
      and (c.class = 'A' or (c.status = 'new' and at - c.p1_since >= make_interval(mins => p.safety_after_min)))
    for update of c skip locked loop
    if public.pm_tell_duty(k.id, 'safety officer', case when k.class = 'A' then 'Priority 1, class A machine'
         else format('Priority 1 not acknowledged in %s minutes', k.safety_after_min) end) then
      update public.pm_cases set safety_told = true where id = k.id;
    end if;
  end loop;
  return n;
end $$;

revoke all on function pm_tell_duty(uuid,text,text), pm_plant_defaults(), pm_default_response_times() from public, anon, authenticated;

-- open cases the old code marked as told although no safety officer got a message (the log has no
-- "safety officer informed" line): unmark them, so the next escalation run tries again
update pm_cases c set safety_told = false
  where c.safety_told and c.status <> 'closed'
    and not exists (select 1 from pm_case_log l where l.case_id = c.id and l.text like '%: safety officer informed');
