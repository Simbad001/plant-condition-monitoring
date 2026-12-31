-- Plant monitor database for Supabase (Postgres). Run once in the SQL editor of a new or existing project.
-- All tables start with pm_, so they do not touch existing tables such as those of SIMBAD.
-- Read-only towards the plant: nothing here can control a machine.

create type pm_role as enum ('viewer','operator','technician','planner','manager','admin');
create type pm_status as enum ('new','acknowledged','ordered','closed');

create table pm_plants (
  id uuid primary key default gen_random_uuid(),
  name text not null check (length(name) between 1 and 120),
  plan jsonb not null default '{}',          -- the plan of the page: machines, areas, pipes, route
  rev int not null default 1,                -- rises with every save, so two people cannot overwrite each other
  safety_after_min int not null default 30 check (safety_after_min > 0),   -- priority 1 still not acknowledged: tell safety
  updated_at timestamptz not null default now()
);
create table pm_members (
  plant_id uuid not null references pm_plants on delete cascade,
  user_id uuid not null references auth.users on delete cascade,
  role pm_role not null default 'viewer',
  notify boolean not null default true,
  duty text not null default 'none' check (duty in ('none','shift manager','safety officer')),   -- extra messages, no extra rights
  primary key (plant_id, user_id)
);
create index on pm_members (user_id);
create table pm_invites (
  plant_id uuid not null references pm_plants on delete cascade,
  email text not null check (email = lower(email)),
  role pm_role not null default 'viewer',
  primary key (plant_id, email)
);
create table pm_signals (
  id uuid primary key default gen_random_uuid(),
  plant_id uuid not null references pm_plants on delete cascade,
  machine_id text not null,                  -- id of the machine inside the plan
  name text not null, unit text, role text not null default 'watch',
  source text not null check (source in ('fixed sensor','data logger','robot','manual','lab','file','simulation')),
  baseline jsonb,                            -- learned normal value and spread, with the healthy period used
  unique (plant_id, machine_id, name), unique (id, plant_id)
);
create table pm_readings (
  signal_id uuid not null, plant_id uuid not null,
  at timestamptz not null, value double precision,
  quality text not null default 'good' check (quality in ('good','uncertain','bad')),
  primary key (signal_id, at),
  foreign key (signal_id, plant_id) references pm_signals (id, plant_id) on delete cascade
);
-- days a case may wait before the next person is informed
create table pm_response_times (
  plant_id uuid not null references pm_plants on delete cascade,
  priority int not null check (priority between 1 and 3),
  ack_days numeric not null check (ack_days > 0), order_days numeric not null check (order_days > 0), repair_days numeric not null check (repair_days > 0),
  primary key (plant_id, priority)
);
create table pm_cases (
  id uuid primary key default gen_random_uuid(),
  plant_id uuid not null references pm_plants on delete cascade,
  machine_id text not null, tag text not null,
  priority int not null check (priority between 1 and 3),
  status pm_status not null default 'new',
  level int not null default 0 check (level between 0 and 3),   -- 0 operator, 1 technician, 2 planner, 3 manager
  diagnosis text not null, evidence jsonb not null default '{}',
  class text check (class in ('A','B','C')),                    -- safety class of the machine, from evidence.class
  p1_since timestamptz, safety_told boolean not null default false,   -- when it became priority 1; safety officer told
  not_informed text[] not null default '{}',   -- who could not be told: 'responder', 'shift manager', 'safety officer'
  opened_at timestamptz not null default now(), waiting_since timestamptz not null default now(),
  closed_at timestamptz, found text,
  check ((status = 'closed') = (closed_at is not null and found is not null)),
  unique (id, plant_id)
);
create unique index pm_one_open_case on pm_cases (plant_id, machine_id) where status <> 'closed';
create table pm_case_log (
  id bigint generated always as identity primary key,
  case_id uuid not null references pm_cases on delete cascade,
  at timestamptz not null default now(), user_id uuid, text text not null
);
create index on pm_case_log (case_id);
-- messages waiting to be sent by the email function
create table pm_outbox (
  id bigint generated always as identity primary key,
  case_id uuid not null references pm_cases on delete cascade,
  user_id uuid not null references auth.users on delete cascade,
  subject text not null, created_at timestamptz not null default now(), sent_at timestamptz,
  tries int not null default 0
);
create index on pm_outbox (created_at) where sent_at is null;
-- photos from route readings and alert snapshots: the picture lives in file storage (path), the row says what it shows
create table pm_photos (
  id uuid primary key default gen_random_uuid(),
  plant_id uuid not null references pm_plants on delete cascade,
  machine_id text not null,
  case_id uuid,                               -- optional: the case it belongs to, always of the same plant
  path text not null check (length(path) between 1 and 300),
  sha256 text not null check (sha256 ~ '^[0-9a-f]{16,64}$'),   -- fingerprint: the same picture is kept once
  bytes int not null check (bytes between 1 and 20000000),
  caption text not null default '' check (length(caption) <= 200),
  taken_at timestamptz not null default now(),
  user_id uuid default auth.uid() references auth.users on delete set null,
  unique (plant_id, sha256),
  foreign key (case_id, plant_id) references pm_cases (id, plant_id) on delete cascade
);
create index on pm_photos (plant_id, machine_id);

-- ---------- who may do what
create function pm_my_role(p uuid) returns pm_role language sql stable security definer set search_path = '' as
$$ select role from public.pm_members where plant_id = p and user_id = auth.uid() $$;

alter table pm_plants enable row level security;
alter table pm_members enable row level security;
alter table pm_invites enable row level security;
alter table pm_signals enable row level security;
alter table pm_readings enable row level security;
alter table pm_response_times enable row level security;
alter table pm_cases enable row level security;
alter table pm_case_log enable row level security;
alter table pm_outbox enable row level security;   -- no policy: only the email function can read it
alter table pm_photos enable row level security;

create policy r on pm_plants for select to authenticated using (pm_my_role(id) is not null);
create policy r on pm_members for select to authenticated using (pm_my_role(plant_id) is not null);
-- nobody is added directly: people join through an invitation to their confirmed email address
create policy u on pm_members for update to authenticated using (pm_my_role(plant_id) = 'admin') with check (pm_my_role(plant_id) = 'admin');
create policy d on pm_members for delete to authenticated using (pm_my_role(plant_id) = 'admin');
create function pm_keep_admin() returns trigger language plpgsql security definer set search_path = '' as $$
begin
  if old.role = 'admin' and (tg_op = 'DELETE' or new.role <> 'admin' or new.plant_id <> old.plant_id or new.user_id <> old.user_id)
     and exists (select 1 from public.pm_plants where id = old.plant_id for update)
     and not exists (select 1 from public.pm_members where plant_id = old.plant_id and role = 'admin' and user_id <> old.user_id) then
    raise exception 'A plant needs at least one admin';
  end if;
  if tg_op = 'DELETE' then return old; end if;
  return new;
end $$;
create trigger pm_keep_admin before update or delete on pm_members for each row execute function pm_keep_admin();
create policy a on pm_invites for all to authenticated using (pm_my_role(plant_id) = 'admin') with check (pm_my_role(plant_id) = 'admin');
create policy r on pm_signals for select to authenticated using (pm_my_role(plant_id) is not null);
create policy i on pm_signals for insert to authenticated with check (pm_my_role(plant_id) >= 'technician');
create policy u on pm_signals for update to authenticated using (pm_my_role(plant_id) >= 'technician') with check (pm_my_role(plant_id) >= 'technician');
create policy d on pm_signals for delete to authenticated using (pm_my_role(plant_id) = 'admin');   -- also deletes its readings
create policy r on pm_readings for select to authenticated using (pm_my_role(plant_id) is not null);
create policy w on pm_readings for insert to authenticated with check (pm_my_role(plant_id) >= 'operator');
create policy r on pm_response_times for select to authenticated using (pm_my_role(plant_id) is not null);
create policy a on pm_response_times for update to authenticated using (pm_my_role(plant_id) = 'admin') with check (pm_my_role(plant_id) = 'admin');
create policy r on pm_cases for select to authenticated using (pm_my_role(plant_id) is not null);
create policy r on pm_photos for select to authenticated using (pm_my_role(plant_id) is not null);
create policy i on pm_photos for insert to authenticated with check (pm_my_role(plant_id) >= 'operator' and user_id = auth.uid());
create policy d on pm_photos for delete to authenticated using (pm_my_role(plant_id) = 'admin');   -- photos are evidence: no editing
create policy r on pm_case_log for select to authenticated using (exists (select 1 from pm_cases c where c.id = case_id and pm_my_role(c.plant_id) is not null));

-- ---------- actions. Plans and cases change only through these functions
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

create function pm_create_plant(plant_name text, first_plan jsonb default '{}') returns uuid language plpgsql security definer set search_path = '' as $$
declare p uuid;
begin
  if auth.uid() is null then raise exception 'Please sign in'; end if;
  insert into public.pm_plants (name, plan) values (plant_name, first_plan) returning id into p;
  insert into public.pm_members (plant_id, user_id, role) values (p, auth.uid(), 'admin');
  return p;
end $$;

create function pm_save_plan(p uuid, new_plan jsonb, my_rev int) returns int language plpgsql security definer set search_path = '' as $$
declare r int;
begin
  if coalesce(public.pm_my_role(p) < 'planner', true) then raise exception 'Only planners, managers and admins can change the plan'; end if;
  update public.pm_plants set plan = new_plan, rev = rev + 1, updated_at = now() where id = p and rev = my_rev returning rev into r;
  if r is null then raise exception 'Someone else changed the plan. Load it again first.'; end if;
  return r;
end $$;

-- a confirmed email address turns its invitations into memberships
create function pm_accept_invites() returns int language plpgsql security definer set search_path = '' as $$
declare e text; n int;
begin
  select lower(email) into e from auth.users where id = auth.uid() and email_confirmed_at is not null;
  if e is null then return 0; end if;
  insert into public.pm_members (plant_id, user_id, role) select plant_id, auth.uid(), role from public.pm_invites where email = e
    on conflict (plant_id, user_id) do update set role = greatest(public.pm_members.role, excluded.role);
  get diagnostics n = row_count;
  delete from public.pm_invites where email = e;
  return n;
end $$;

-- extra messages by duty. Nobody gets the same case twice in one step.
-- Returns whether someone with the duty was told. If nobody has it, the case remembers that (not_informed)
-- and the log says so once: later tries stay silent until someone with the duty has been told.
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
create function pm_inform(c uuid, reason text) returns void language plpgsql security definer set search_path = '' as $$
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

create function pm_clean(t text) returns text language sql immutable set search_path = '' as
$$ select left(trim(regexp_replace(coalesce(t, ''), '[[:cntrl:]]+', ' ', 'g')), 200) $$;   -- one line, because tag and diagnosis become an email subject

-- opens a case, or updates the open one of this machine. For the server only; people use pm_report.
-- A less urgent finding never replaces a more urgent one. Every new diagnosis is logged and told once.
create function pm_report_server(p uuid, machine text, machine_tag text, prio int, diag text, proof jsonb default '{}') returns uuid language plpgsql security definer set search_path = '' as $$
declare k public.pm_cases; d text := public.pm_clean(diag); known boolean;
  cl text := case when proof->>'class' in ('A','B','C') then proof->>'class' end;
begin
  if d = '' or public.pm_clean(machine_tag) = '' or coalesce(machine, '') = '' then raise exception 'Machine, tag and diagnosis are needed'; end if;
  insert into public.pm_cases (plant_id, machine_id, tag, priority, diagnosis, evidence, class, p1_since)
    values (p, machine, public.pm_clean(machine_tag), prio, d, proof, cl, case when prio = 1 then now() end)
    on conflict (plant_id, machine_id) where status <> 'closed' do nothing returning * into k;
  if k.id is not null then perform public.pm_inform(k.id, 'Case opened'); return k.id; end if;
  select * into k from public.pm_cases where plant_id = p and machine_id = machine and status <> 'closed' for update;
  if k.id is null then raise exception 'The case was closed at the same moment. Report again.'; end if;
  if prio < k.priority then
    update public.pm_cases set priority = prio, diagnosis = d, evidence = proof, status = 'new', level = 0, waiting_since = now(),
      class = coalesce(cl, class), p1_since = case when prio = 1 then now() else p1_since end where id = k.id;
    if d <> k.diagnosis then insert into public.pm_case_log (case_id, text) values (k.id, 'Finding: ' || d); end if;
    perform public.pm_inform(k.id, 'Priority raised');
  elsif d = k.diagnosis then
    if prio = k.priority then update public.pm_cases set evidence = proof where id = k.id; end if;
  else
    known := exists (select 1 from public.pm_case_log where case_id = k.id and text = 'Finding: ' || d);
    if not known then
      insert into public.pm_case_log (case_id, text) values (k.id, 'Finding: ' || d);
      if prio = k.priority then
        update public.pm_cases set diagnosis = d, evidence = proof, status = 'new', level = 0, waiting_since = now() where id = k.id;
        perform public.pm_inform(k.id, 'New diagnosis');
      end if;
    end if;
  end if;
  return k.id;
end $$;

create function pm_report(p uuid, machine text, machine_tag text, prio int, diag text, proof jsonb default '{}') returns uuid language plpgsql security definer set search_path = '' as $$
begin
  if coalesce(public.pm_my_role(p) < 'operator', true) then raise exception 'You cannot report findings for this plant'; end if;
  return public.pm_report_server(p, machine, machine_tag, prio, diag, proof);
end $$;

create function pm_case_step(c uuid, step text, what_was_found text default null) returns void language plpgsql security definer set search_path = '' as $$
declare k public.pm_cases; r public.pm_role;
begin
  select * into k from public.pm_cases where id = c for update; r := public.pm_my_role(k.plant_id);
  if r is null or r < 'operator' then raise exception 'You cannot change this case'; end if;
  if step = 'acknowledge' and k.status = 'new' then update public.pm_cases set status = 'acknowledged', waiting_since = now() where id = c;
  elsif step = 'order' and k.status = 'acknowledged' and r >= 'technician' then update public.pm_cases set status = 'ordered', waiting_since = now() where id = c;
  elsif step = 'close' and k.status = 'ordered' and r >= 'technician' and length(trim(what_was_found)) > 0 then
    update public.pm_cases set status = 'closed', closed_at = now(), found = trim(what_was_found) where id = c;
  else raise exception 'This step is not possible now, or not with your role'; end if;
  insert into public.pm_case_log (case_id, user_id, text) values (c, auth.uid(), step || coalesce(': ' || what_was_found, ''));
end $$;

-- run by the scheduler, also when no page is open. One level per overdue case and run.
-- A plant without response times uses the defaults, so no plant is ever skipped.
create function pm_escalate(at timestamptz default now()) returns int language plpgsql security definer set search_path = '' as $$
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

revoke all on function pm_inform(uuid,text), pm_tell_duty(uuid,text,text), pm_escalate(timestamptz), pm_keep_admin(), pm_plant_defaults(), pm_default_response_times(), pm_report_server(uuid,text,text,int,text,jsonb) from public, anon, authenticated;
grant execute on function pm_report_server(uuid,text,text,int,text,jsonb) to service_role;
revoke all on function pm_create_plant(text,jsonb), pm_save_plan(uuid,jsonb,int), pm_accept_invites(), pm_report(uuid,text,text,int,text,jsonb), pm_case_step(uuid,text,text) from public, anon;
grant execute on function pm_create_plant(text,jsonb), pm_save_plan(uuid,jsonb,int), pm_accept_invites(), pm_report(uuid,text,text,int,text,jsonb), pm_case_step(uuid,text,text) to authenticated;

-- how often each diagnosis was right
create view pm_diagnosis_quality with (security_invoker = true) as
  select plant_id, diagnosis, count(*) as cases, count(*) filter (where lower(found) = lower(diagnosis)) as confirmed from pm_cases where status = 'closed' group by plant_id, diagnosis;

-- indexes on foreign keys the database advisor flagged (same names as the live migration 0002, 29 Dec 2026)
create index pm_outbox_case_id_idx on pm_outbox (case_id);
create index pm_outbox_user_id_idx on pm_outbox (user_id);
create index pm_photos_case_id_plant_id_idx on pm_photos (case_id, plant_id);
create index pm_photos_user_id_idx on pm_photos (user_id);
create index pm_readings_signal_id_plant_id_idx on pm_readings (signal_id, plant_id);

-- bearing bank (30 Dec 2026): sizes, load ratings and defect-frequency factors, one row per bearing.
-- Columns match the bank CSV, so it loads with the table editor's CSV import. Catalogue values belong to the
-- makers: signed-in users may read, nobody may write through the API, visitors without login see nothing.
create table pm_bearings (
  bearing_id text primary key, designation text not null, base_designation text, manufacturer text, bearing_type text,
  series text, variant text, seal_shield text,
  d_mm float8, "D_mm" float8, "B_mm" float8, "T_mm" float8, r_min_mm float8, "C_kN" float8, "C0_kN" float8, "Pu_kN" float8,
  n_ref_rpm float8, n_lim_rpm float8, n_grease_rpm float8, n_oil_rpm float8, mass_kg float8,
  z int, dw_mm float8, dm_mm float8, contact_angle_deg float8, rows int,           -- z = rolling elements per row
  geometry_kind text, geometry_source text, geometry_uncertainty text,              -- published | published_factors | cross_ref | estimated
  ftf float8, bpfo float8, bpfi float8, bsf float8, bsf_2x float8, gamma float8,     -- multiples of shaft speed, outer ring fixed
  source text, publisher text, source_location text, source_url text, source_kind text, license text,
  redistribution_allowed boolean not null default false, verification_status text, notes text,
  check (d_mm is null or "D_mm" is null or d_mm < "D_mm"),
  check (z is null or z > 0)
);
create index pm_bearings_designation_idx on pm_bearings (upper(designation));
create index pm_bearings_base_idx on pm_bearings (upper(base_designation));
create index pm_bearings_size_idx on pm_bearings (d_mm, "D_mm");
alter table pm_bearings enable row level security;
revoke all on pm_bearings from anon;
create policy r on pm_bearings for select to authenticated using (true);

-- defect frequencies in Hz for a designation at a shaft speed; published geometry first
create function pm_bearing_frequencies(p_designation text, p_rpm float8)
returns table (bearing_id text, designation text, manufacturer text, geometry_kind text, geometry_uncertainty text,
  fr_hz float8, ftf_hz float8, bpfo_hz float8, bpfi_hz float8, bsf_hz float8, bsf_2x_hz float8, z int)
language sql stable security invoker set search_path = public as $$
  select b.bearing_id, b.designation, b.manufacturer, b.geometry_kind, b.geometry_uncertainty, p_rpm / 60,
         b.ftf * p_rpm / 60, b.bpfo * p_rpm / 60, b.bpfi * p_rpm / 60, b.bsf * p_rpm / 60, b.bsf_2x * p_rpm / 60, b.z
  from pm_bearings b
  where b.z is not null and p_rpm > 0
    and (upper(b.designation) = upper(trim(p_designation)) or upper(b.base_designation) = upper(trim(p_designation)))
  order by case b.geometry_kind when 'published' then 0 when 'published_factors' then 1 when 'cross_ref' then 2 else 3 end, b.manufacturer, b.bearing_id;
$$;
revoke all on function pm_bearing_frequencies(text, float8) from public, anon;
grant execute on function pm_bearing_frequencies(text, float8) to authenticated;
