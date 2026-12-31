// Alarm path fixes (upgrade_alarm_path.sql) in a real Postgres engine (PGlite).
// Part 1 loads the schema.sql from before the fix (git commit d6128da, or a file given as the first argument),
// makes the situation an existing database can be in (a plant without response times, a wrongly marked case),
// runs upgrade_alarm_path.sql and checks it. Part 2 checks that a fresh schema.sql behaves the same.
// Run: cd database && npm install @electric-sql/pglite && node test_alarm_path.mjs [old-schema.sql]
import { PGlite } from '@electric-sql/pglite';
import fs from 'node:fs';
import { execSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const here = (f) => fileURLToPath(new URL(f, import.meta.url));
const oldSchema = process.argv[2] ? fs.readFileSync(process.argv[2], 'utf8')
  : execSync('git show d6128da:plan_monitor/database/schema.sql', { cwd: here('.'), encoding: 'utf8' });
let ok = 0, bad = 0;
const T = (name, pass) => { pass ? ok++ : bad++; console.log((pass ? 'ok   ' : 'FAIL ') + name); };

// a fresh engine with the stand-ins for what Supabase provides, then the given schema
async function engine(schema) {
  const db = new PGlite();
  await db.exec(`create role anon; create role service_role; create role authenticated; create schema auth;
    create table auth.users (id uuid primary key, email text, email_confirmed_at timestamptz);
    create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('t.uid', true), '')::uuid $$;
    grant usage on schema auth, public to anon, authenticated; grant execute on function auth.uid() to public;
    alter default privileges in schema public grant all on tables to anon, authenticated;
    alter default privileges in schema public grant execute on functions to anon, authenticated;`);
  await db.exec(schema);
  const U = {};
  for (const [i, n] of ['admin', 'op', 'boss', 'safety'].entries()) {
    U[n] = `00000000-0000-0000-0000-00000000000${i + 1}`;
    await db.query('insert into auth.users values ($1, $2, now())', [U[n], `${n}@example.com`]);
  }
  const q = async (sql, p = []) => (await db.query(sql, p)).rows;
  const as = async (u, sql, p = []) => {
    await db.exec(`set t.uid = '${U[u]}'; set role authenticated`);
    try { return (await db.query(sql, p)).rows; } catch (e) { return e.message; } finally { await db.exec('reset role'); }
  };
  return {
    db, U, q, as,
    member: (plant, user, role, duty = 'none') => q('insert into pm_members (plant_id, user_id, role, duty) values ($1, $2, $3, $4)', [plant, user, role, duty]),
    report: async (plant, machine, prio, cls) => (await q('select pm_report_server($1, $2, $3, $4, $5, $6) id', [plant, machine, machine.toUpperCase(), prio, 'bearing failure', JSON.stringify(cls ? { class: cls } : {})]))[0].id,
    esc: async (minutes) => (await q(`select pm_escalate(now() + interval '${minutes} minutes') n`))[0].n,
    kase: async (id) => (await q('select * from pm_cases where id = $1', [id]))[0],
    logs: async (id, like) => (await q('select text from pm_case_log where case_id = $1 and text like $2', [id, like])).map((r) => r.text),
    to: async (id) => (await q('select user_id from pm_outbox where case_id = $1', [id])).map((r) => r.user_id),
    times: async (plant) => (await q('select priority, ack_days::float8 a from pm_response_times where plant_id = $1 order by priority', [plant])),
  };
}

// ---------- part 1: an existing database, upgraded
let { db, U, q, as, member, report, esc, kase, logs, to, times } = await engine(oldSchema);

// ---- the situation before the upgrade
// a plant made directly in the table (for example by a first device message), so without response times
const OLD = '11111111-0000-4000-8000-000000000001';
await q(`insert into pm_plants (id, name) values ($1, 'Old plant')`, [OLD]);
await member(OLD, U.admin, 'admin');
await member(OLD, U.op, 'operator');
const OLDCASE = await report(OLD, 'old1', 1);
T('before: the old plant has no response times', (await times(OLD)).length === 0);
T('before: pm_escalate skips the old plant', (await esc(60)) === 0 && (await kase(OLDCASE)).level === 0);
// a plant whose admin changed priority 2 to 1 day; that change must survive
const KEEP = (await as('admin', `select pm_create_plant('Kept plant') id`))[0].id;
await q('update pm_response_times set ack_days = 1 where plant_id = $1 and priority = 2', [KEEP]);
await q('delete from pm_response_times where plant_id = $1 and priority = 3', [KEEP]);
// before the fix a class A case on a plant without a safety officer is wrongly marked as told
const BUG = (await as('admin', `select pm_create_plant('Bug plant') id`))[0].id;
await member(BUG, U.op, 'operator');
const BUGCASE = await report(BUG, 'bug1', 1, 'A');
T('before: safety_told is set although nobody was told (the bug)', (await kase(BUGCASE)).safety_told === true);

await db.exec(fs.readFileSync(here('upgrade_alarm_path.sql'), 'utf8'));
// ---- 2. response times
T('2: the old plant got the default response times', JSON.stringify((await times(OLD)).map((r) => r.priority)) === '[1,2,3]' && Math.abs((await times(OLD))[0].a - 15 / 1440) < 1e-12);
T('2: times an admin changed are kept', (await times(KEEP)).find((r) => r.priority === 2).a === 1);
T('2: a missing priority is added next to them', (await times(KEEP)).length === 3);
T('2: the old plant is escalated now (15 minutes for priority 1)', (await esc(16)) >= 1 && (await kase(OLDCASE)).level === 1);
const DEV = '22222222-0000-4000-8000-000000000002';
await q(`insert into pm_plants (id, name) values ($1, 'Device plant')`, [DEV]);
T('2: a plant made by a device message gets the defaults at once', (await times(DEV)).length === 3);
const NEW = (await as('admin', `select pm_create_plant('New plant') id`))[0].id;
T('2: pm_create_plant still works and gives three response times', typeof NEW === 'string' && (await times(NEW)).length === 3);
const GONE = (await as('admin', `select pm_create_plant('Plant without times') id`))[0].id;
await member(GONE, U.op, 'operator');
await q('delete from pm_response_times where plant_id = $1', [GONE]);
const GONECASE = await report(GONE, 'gone1', 2);
T('2: pm_escalate never skips a plant, even when its times are deleted (defaults: 2 days)', (await esc(60 * 24 * 2 + 1)) >= 1 && (await kase(GONECASE)).level === 1);

// ---- 1. safety officer
const P = (await as('admin', `select pm_create_plant('Safety plant') id`))[0].id;
await member(P, U.op, 'operator');
await member(P, U.boss, 'manager', 'shift manager');
const A = await report(P, 'a1', 1, 'A');
T('1: class A, no safety officer on the plant: safety_told stays false', (await kase(A)).safety_told === false);
T('1: the log says nobody could be told', (await logs(A, '%no safety officer to inform')).length === 1);
await esc(5); await esc(10); await esc(20);
// three runs, one of them also escalating the case (its own inform tries the safety officer once more)
T('1: tried again on every run, but the log line is written only once', (await logs(A, '%no safety officer to inform')).length === 1 && (await kase(A)).safety_told === false);
T('1: and no message went to anyone as "safety officer"', !(await logs(A, '%safety officer informed')).length);
const B = await report(P, 'b1', 1);
await esc(31); await esc(36); await esc(41);
T('1: 30-minute rule, no safety officer: not marked as told', (await kase(B)).safety_told === false);
T('1: and its log line is there once', (await logs(B, 'Priority 1 not acknowledged in 30 minutes: no safety officer to inform')).length === 1);
await member(P, U.safety, 'viewer', 'safety officer');
await esc(46);
T('1: once a safety officer exists, the next run tells him (class A case)', (await to(A)).includes(U.safety) && (await kase(A)).safety_told === true);
T('1: and the 30-minute case', (await to(B)).includes(U.safety) && (await kase(B)).safety_told === true);
await esc(50); await esc(55);
T('1: told once, not again on later runs', (await to(A)).filter((u) => u === U.safety).length === 1 && (await to(B)).filter((u) => u === U.safety).length === 1);
const C = await report(P, 'c1', 1, 'A');
T('1: with a safety officer, class A is told at once and marked', (await to(C)).includes(U.safety) && (await kase(C)).safety_told === true);
const D = await report(P, 'd1', 1);
await as('op', `select pm_case_step($1, 'acknowledge', null)`, [D]);
await esc(120);
T('1: acknowledged in time: the safety officer is not told', !(await to(D)).includes(U.safety));
T('1: an open case the old code wrongly marked is unmarked by the upgrade', (await kase(BUGCASE)).safety_told === false);
T('1: and tried again by the scheduler (the plant still has no safety officer)', (await kase(BUGCASE)).not_informed.includes('safety officer'));

// ---- 3. who could not be told
T('3: once the safety officer is told, the gap is cleared from the case', (await kase(B)).not_informed.length === 0 && (await logs(B, '%safety officer informed')).length === 1);
const Q = (await as('admin', `select pm_create_plant('Quiet plant') id`))[0].id;
await q('update pm_members set notify = false where plant_id = $1', [Q]);
const E = await report(Q, 'e1', 1);
T('3: nobody to inform: the case says responder and shift manager', (await kase(E)).not_informed.join() === 'responder,shift manager');
T('3: the log still says "nobody to inform"', (await logs(E, 'Case opened: nobody to inform')).length === 1);
await q('update pm_members set notify = true where plant_id = $1', [Q]);
await esc(31);
T('3: once someone is told, "responder" is cleared; the missing duties stay and the safety officer is added', (await kase(E)).not_informed.join() === 'shift manager,safety officer');
T('3: the warning is visible to plant members (column readable)', (await as('admin', 'select not_informed from pm_cases where id = $1', [E])).length === 1);

// ---- what users must still not do
const fail = (r) => typeof r === 'string';
T('users cannot send duty messages', fail(await as('admin', `select pm_tell_duty($1, 'safety officer', 'x')`, [E])));
T('users cannot run the new helpers', fail(await as('admin', 'select * from pm_default_response_times()')));
T('users cannot clear not_informed themselves', ((r) => fail(r) || r.length === 0)(await as('admin', `update pm_cases set not_informed = '{}' where id = $1 returning id`, [E])));

// ---------- part 2: a fresh database from the new schema.sql
({ db, U, q, as, member, report, esc, kase, logs, to, times } = await engine(fs.readFileSync(here('schema.sql'), 'utf8')));
const F = (await as('admin', `select pm_create_plant('Fresh plant') id`))[0].id;
T('fresh: pm_create_plant gives three response times', (await times(F)).length === 3);
const FD = '33333333-0000-4000-8000-000000000003';
await q(`insert into pm_plants (id, name) values ($1, 'Fresh device plant')`, [FD]);
T('fresh: a plant made directly in the table gets the defaults', (await times(FD)).length === 3);
await member(F, U.op, 'operator');
const FA = await report(F, 'fa1', 1, 'A');
T('fresh: class A without a safety officer stays not told', (await kase(FA)).safety_told === false && (await kase(FA)).not_informed.join() === 'shift manager,safety officer');
await esc(5); await esc(10);
T('fresh: the log line is written once', (await logs(FA, '%no safety officer to inform')).length === 1);
await member(F, U.safety, 'viewer', 'safety officer');
await esc(15);
T('fresh: told and marked once a safety officer exists', (await to(FA)).includes(U.safety) && (await kase(FA)).safety_told === true);
T('fresh: users cannot run the new helpers', typeof (await as('admin', 'select * from pm_default_response_times()')) === 'string');

console.log(`${ok} passed, ${bad} failed`);
process.exit(bad ? 1 : 0);
