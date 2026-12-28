# How the three parts work together

| Part | Job | Is the master for |
|---|---|---|
| This repository | Shared, tested source | Logic, machine catalogue, layout format, database structure, tests |
| Contributors | Build, test, compare, propose changes as pull requests | Nothing. They propose, the owner decides |
| Lovable (PlantPulse Monitor) | The app people sign in to | Pages, logins, live database, emails |

## One way for each kind of change

1. **Logic, limits and catalogue** change here first, with a test. The app takes them over afterwards.
2. **Database structure** changes in `plan_monitor/database/schema.sql` first and passes its tests. Lovable then applies it as a migration.
3. **Pages and styling** change in Lovable.
4. **Plans** move between tools as the project file of `plant_layout` (`"format": "plant-cm-project"`).

## Rules

- Changes come as a pull request with test results. Nobody merges without the owner.
- A safety alert is never raised to hide false alarms. It gets a retest instead.
- Values from memory stay marked as example until they are checked against `docs/open-checks.md`.
- Simulated and real results are always reported separately.
- Nothing here may control or trip a machine.
- No passwords, keys, customer data or data without a clear licence in this repository. It is public.

## Open work, in order

1. Safety: `audit/fix-list.md` part A. Item A1 (crane brake alert) is already back at 10 mm in module 7.4, but the list still shows it as open. Next are the missing retest notes (A2, A3).
2. Module 1.1: rolling element damage and the cavitation mix-up (`real_data/README.md`).
3. One set of priorities and response times for `cm_engine`, the plan monitor and the database (see `plan_monitor/README.md`). The owner decides.
4. Lovable: apply `schema.sql`, then styling, sign-in and saved cases.
5. Plan monitor: models for the chapters that have none there yet.
6. Data from a real plant.
