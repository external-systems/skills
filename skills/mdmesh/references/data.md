# Database, backup, restore

PostgreSQL, database and user `mdmesh`. The schema belongs to Liquibase:
the server applies `server/src/main/resources/liquibase/db.changelog.xml`,
`notification` and the plugins' changelogs at every start. Change data
through the API; it keeps caches, hashes and the audit log right. Use SQL
to read.

## Tables that matter

| Table | Holds |
|---|---|
| `settings` | One row per customer. None: not seeded |
| `configurations`, `configurationApplications` | The desired state. `mainAppId` and `applicationVersionId` point at `applicationVersions` |
| `configurationAppPermissions` | Per-app permission choices |
| `applications`, `applicationVersions` | The library. `latestVersion` is an `applicationVersions` id |
| `uploadedFiles` | Hosted files; the bytes are in `/opt/mdmesh/files` |
| `devices` | `number` is the public device id, `agentSecretHash`, `agentCapabilities`, `configurationId` |
| `device_state`, `device_event`, `device_location` | Last report, history, positions |
| `agentCommand` | The queue: `pending`, `delivered`, then the result |
| `agentEnrollmentToken`, `agentRollout`, `agentRolloutCanary` | QR tokens, agent updates |
| `users`, `userRoles`, `userRolePermissions` | Roles: 1 Super-Admin, 2 Admin (the seeded `admin`), 3 User, 100 Observer |
| `plugin_*`, `plugins`, `pluginsDisabled` | Plugins; `plugin_audit_log` is the audit trail |

PostgreSQL folds the names to lower case. `devices.info`, `infoJson`,
`pushMessages` and most of `plugin_deviceinfo_*` are left from Headwind.

```sql
-- what is waiting for a device
SELECT id, type, status, detail, payload, requirescapability FROM agentcommand
 WHERE devicenumber = '...' ORDER BY id DESC LIMIT 20;
```

## What a backup is

All of these, from the same moment, with the release version noted:

- `pg_dump -U mdmesh -Fc mdmesh`
- `/opt/mdmesh`: `files/`, `plugins/`, `jwt.secret`
- `DB_PASSWORD`, `HASH_SECRET` and any `JWT_SECRET`

A database without `files/` has apps that no device can download. Dumps
hold kiosk PINs, password hashes and locations: encrypt them.

`X` is how you reach a container: `podman exec -i mdmesh-`,
`kubectl -n mdmesh exec -i deploy/mdmesh-`, `docker compose exec -T `.

```sh
Xpostgres [--] pg_dump -U mdmesh -Fc mdmesh > mdmesh.dump
Xserver [-c server --] tar -C /opt/mdmesh -cf - files plugins jwt.secret > mdmesh-files.tar
pg_restore -l mdmesh.dump > /dev/null && echo readable
```

## Restore

Confirm with the owner first: it replaces everything since the backup.
Dump the current state before you start.

1. Stop the server (scale to 0, or stop its unit; on the clan service
   also `mdmesh-seed`). Leave PostgreSQL up.
2. Load the dump in **one transaction**. `pg_restore -c` is wrong here:
   it leaves newer tables behind and stops halfway.

   ```sh
   { echo 'BEGIN; DROP SCHEMA public CASCADE; CREATE SCHEMA public; GRANT ALL ON SCHEMA public TO PUBLIC;'
     Xpostgres [--] pg_restore -f - < mdmesh.dump && printf 'COMMIT;\n\\echo Restored.\n'
   } | Xpostgres [--] psql -U mdmesh -d mdmesh -X -q -v ON_ERROR_STOP=1
   ```

   Go on only when the last line is `Restored.`; otherwise nothing
   changed.
3. Unpack the files into `/opt/mdmesh`.
4. Start the server **of the release the dump came from**, or a newer one.
   An older server on a newer schema is not supported.
5. Check: sign in, count devices, download one APK, see one device check
   in.

Afterwards: commands under an hour old may run a second time, and devices
enrolled after the backup must enroll again. On 0.6.x, restart devices
before sending new commands (`docs/RECOVERY.md`, "Commands after a
restore": agents skip command ids they have seen).

PostgreSQL major versions: 0.6 upstream runs 14, 0.7 runs 18. The data
directory does not carry over; dump and restore does
(`docs/POSTGRESQL_18.md`). Our clan service and chart start on 18.

## A lost admin password

Console: another admin sets it. Otherwise `docs/OPERATIONS.md`, "Lost
passwords". New hashes are bcrypt; the seed's
`sha1(MD5UPPER(password) + "5YdSYHyg2U")` form is still accepted, and
`passwordreset = true` with a `passwordresettoken` forces a new one.
