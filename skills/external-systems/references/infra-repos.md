# Terranix repos and infra clans

Two layers. **Every** org repo that manages infrastructure with
OpenTofu is a **terranix repo** (part 1): DNS, SaaS accounts, cloud
projects, with or without machines. An **infra clan** (part 2) is a
terranix repo that also runs a clan of NixOS machines on what it
creates; external-systems/infrastructure is the first, and its `AGENTS.md`
is the worked example.

Read this before creating such a repo, adding a provider or stack,
handing tofu values to a clan, or touching its secrets or state.

## Part 1: terranix repos

### The module

pkgs ships it; never copy its plumbing into a repo:

- `flakeModules.terranix` (inside `flakeModules.default`) turns every
  `infra/<stack>/default.nix` into a stack: `packages.tofu-<stack>`,
  `checks.tofu-validate-<stack>` (offline), `legacyPackages.infra.<stack>`,
  and `packages.state-check` for the `s3` backend.
- `org-pkgs/devenv/terranix` (in `devenv.yaml` `imports`) adds the
  scripts `plan`, `destroy`, `apply`, `up`, `down`, `teardown-check`,
  `facts`, `tofu`, `env-check`, `state-check`. Each is one call of the
  flake's `tofu-<stack>` wrapper: gates first, then **one** `varlock
  run` (one 1Password approval) for the whole verb. varlock is the
  org package (`org.terranix.varlock`), never `bunx`.
- Provider leftovers a destroy must not leave go in the flake:
  `infra.stacks.<stack>.teardownChecks = pkgs: { name = "command"; }`,
  read-only commands that print nothing when clean. `down` and
  `teardown-check` run them inside the stack's own `varlock run`, so
  they cost no extra approval.
- The repo declares **no terranix input** (pkgs pins it). Its own Nix:
  the stacks and an `infra.*` settings module in `flake-parts/`.
- Reference: pkgs' docs page "Terranix"
  (`documentation/docs/terranix.md` in external-systems/pkgs). A
  missing feature (a backend, a provider quirk) is a pkgs PR.

### Stacks

- One stack is one OpenTofu state: `infra/<purpose>-<env>/`
  (`clan-test`, `clan-prod`). A stack holds every provider its purpose
  needs (servers and their DNS names together), so it is never named
  after one provider. Split by purpose, environment and blast radius,
  never by file count.
- A stack is a terranix module. It gets the arg `stack`,
  `infra.extraArgs` (the repo's data) and its own `extraArgs`.
- Providers are inferred from its `terraform.required_providers`
  (nixpkgs `terraform-providers.<ns>_<name>`); override with
  `infra.stacks.<stack>.providers`. OpenTofu only, never Terraform.
- A stack never reaches inside an OS: no provisioners, no `local-exec`,
  no nixos-anywhere. In a production stack, objects others depend on
  (floating IPs, DNS zones, SSH key resources) carry `prevent_destroy`;
  a test stack has none, so one destroy tears it down whole.
- A machine stack makes its own machines' DNS records from its servers'
  addresses in the same run: no separate DNS stack, and a record never
  outlives its address (a reused address would inherit the name).

### State

- `infra.state.backend = "s3"`: **one versioned AWS S3 bucket for the
  whole org**, `external-systems-infra-tfstate` (`eu-central-1`), in
  the AWS account `tf-state`, which holds nothing else. Each repo sets
  `bucket`, `region` and `prefix` (the repo name): keys
  `<prefix>/<stack>/terraform.tfstate`, workspaces `<prefix>/env:`,
  OpenTofu's S3 lock file. `endpoint` is for another S3-compatible
  service only.
- One IAM user per repo (`tofu-state-<repo>`), limited to its prefix:
  list (with an `s3:prefix` condition), get, put and delete objects;
  read the bucket's versioning and location. No `DeleteObjectVersion`,
  no bucket changes. Its key is the 1Password item `aws-s3-tfstate` in
  the repo's vault. A new repo needs only this user and item (the
  owner makes both), never a new bucket.
- Bucket versioning is the history (old versions expire by lifecycle
  rule). Rollback: the owner copies an old version over the current
  object, nobody applying.
- `state-check` proves it with the repo's own key: versioning on, the
  prefix lists, a second create-only write is refused. Run it once per
  new repo and after a policy change.
- Encryption is on and enforced for state and plans
  (`TF_VAR_state_passphrase`). Losing the passphrase loses the state.
- `backend = null` (local state) is for experiments only.

### Facts

A stack that others consume sets `infra.facts`; it becomes one
non-sensitive output, and `facts <stack>` (run by `apply`) writes it to
`infra/<stack>/facts.json`, committed. tofu refuses to build it from a
secret. The repo owns the shape. Consumers read the committed file,
never state at evaluation time, and never a copy in another repo.

### Secrets

The org rule ([secrets.md](secrets.md)), plus:

- A **1Password vault per repo**, named like the repo, in the owner's
  personal account. `infra/.env.schema` holds `op://` references only
  (a stack may have its own `infra/<stack>/.env.schema`).
- Every tofu run happens inside `varlock run`: credentials exist only
  in that process and are redacted from its output.
- `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` belong to the state
  backend. A stack's AWS provider gets its own key
  (`TF_VAR_aws_access_key_id`, `TF_VAR_aws_secret_access_key`, set as
  `provider.aws.access_key`/`secret_key`); pkgs refuses to build a
  stack whose AWS provider has none. Workloads live in AWS member
  accounts of their own, never `tf-state`.
- A provider token is project-wide on Hetzner: a token a machine holds
  is its own token, in a project that holds only what it may touch.
- Items are named `<tool>-<purpose>`; the repo's bootstrap guide lists
  each item, type and field. Agents never create items.

### Gates

On top of the org rules, stated in the repo's `AGENTS.md`:

- Agents may run `plan`, `facts`, `env-check`, `teardown-check`,
  `state-check` (it changes nothing lasting) and read-only `tofu`
  commands. `apply`, `destroy`, `import`, `state` changes and
  `force-unlock` are the owner's.
- **Test stacks** the repo's `AGENTS.md` names are the exception:
  agents bring them up and down in a test cycle (throwaway branch,
  `up <stack>`, test, `down <stack>`, which ends with the teardown
  check: two approvals). An agent that brings one up brings it down
  in the same session once its tests end, pass or fail. A test stack
  records the branch that applied it and refuses another branch's
  plan; `down` works from any branch. Every run still waits for the owner's
  1Password approval, the proof a human is at the keyboard.
- `apply` applies only the saved plan, and refuses on `main`, with
  uncommitted `.nix`/`infra/` changes, and with a plan of another
  generated config or older than 30 minutes. `up` keeps the first two
  gates.
- Flow: PR, `plan` summarised in the PR in plain words with the monthly
  cost change, the owner applies from the branch and commits
  `facts.json`, merge. A change that needs new facts never merges
  before its apply.
- CI stays the org `nix flake check` (`pages: false` on a private
  repo); no plan or apply in CI until a scoped 1Password service
  account exists.
- The docs keep a cost table; every infra PR updates it.

### Layout

```
infra/.env.schema          op:// references
infra/<stack>/default.nix  the stack
infra/<stack>/facts.json   facts, written by apply, committed
flake-parts/infra.nix      infra.state, infra.extraArgs, repo checks
.tofu/                     gitignored workdirs (config link, encrypted plan)
.gitignore                 .tofu/, .env, .env.*, !*.env.schema
```

## Part 2: infra clans

A terranix repo that also owns a clan: private, its own inventory,
`sops/`, `vars/` and sops admin age key. It never shares machines, vars
or a key with home.

### The split

| Layer | Owns | Never does |
|---|---|---|
| OpenTofu | Cloud objects: servers, addresses, firewalls, SSH key resources | Anything inside the OS |
| clan | Everything inside the OS: install (`clan machines install`), `facter.json`, services, vars | Creating or naming provider objects |

Servers boot the provider's stock image; the owner installs NixOS with
clan. Server resources ignore `image`, `user_data` and `ssh_keys`, so a
reinstall is never drift.

### Intent and facts

- **Intent, `fleet.nix`**, by hand, set as `infra.fleet` (schema in
  org-pkgs `flakeModules/terranix/fleet-schema.nix`): name, public
  names (`dns`), stacks, and per machine `stack`, `location`, `type`,
  `ipv4`, `tags`, `labels`, `publicPorts`; per entry address `stack`,
  `kind`, `family`. The clan's own fields (roles) extend the schema in
  `flake-parts/infra.nix` by declaring `infra.fleet.machines` again,
  and may set `labels`. Stacks create exactly this; the inventory takes
  names, tags and roles from it.
- **Facts, `infra/<stack>/facts.json`**, typed by org-pkgs
  `facts-schema.nix` with no free-form keys, the same shape for every
  provider:

  ```
  machines.<name> = { provider, providerId, location, ipv4?, ipv6,
                      ipv6Prefix, gateway6 }
  entries.<name>  = { kind, provider, providerId, prefix, holder? }
  ```

- **The join**: org-pkgs `infra.join` (the repo publishes it as
  `flake.lib.infra = config.infra.join;`), the stack arg `infra`; the
  fleet is the arg `fleet`. org-pkgs `checks.fleet` fails on unknown
  keys, machines the fleet lacks, and stack or provider mismatches.
- **Resources come from the org provider modules**, not the stack:
  `infra.hcloud.enable` (servers, floating IPs, firewalls with
  `firewall.extraRules`, the admin SSH key, facts) and
  `infra.dns.cloudflare.enable` (the machines' names). Each brings its
  teardown checks and its CLI (`cli <stack> hcloud|flarectl`). A stack
  is its modules and its ports; a provider without a module is a pkgs
  PR. Reference: pkgs' docs page "Terranix", "Fleet and provider
  modules".
- No values flake: an infra clan reads neither `secrets` nor
  `not-secrets`. What is not secret is in `fleet.nix` or facts.

### Clan secrets

| Secret | Home |
|---|---|
| The clan's sops admin age key | 1Password (the repo's vault), loaded for the `clan` command only through the root `.env.schema`; tofu never loads it |
| The admin SSH key | A 1Password SSH Key item served by the 1Password SSH agent; tofu uploads its public half |
| A machine secret a person provides (a provider token a service uses) | Source in 1Password; `vars-from-op` pipes `op read` into `clan vars set <machine> <generator>/<file>` (stdin, so no prompt) |
| A machine secret clan generates (join tokens, PKI, WireGuard keys) | clan vars only |

### Inputs and merge order

`org-pkgs`, `clan-core`, `clanServices` (following both). clan-core is
pinned to the rev clanServices tests against, and the two move in one
PR after the clanServices PR merges. Another clan (home) reaches an
infra clan's services only through public values (a URL) and a
credential carried through 1Password: never shared vars or imports.

A test-bed infra clan records field results in
`documentation/docs/field-checks.md` and sends each finding to
clanServices as a fix or `specs/evidence/<date>/`.

### Layout additions

```
fleet.nix                intent (infra.fleet); schemas and join are org-pkgs'
inventory.nix            machines and instances from fleet + facts
modules/<provider>/      NixOS modules a provider tag applies (disko, boot)
machines/<name>/         facter.json and rare overrides
.env.schema              the clan's own secrets (SOPS_AGE_KEY)
sops/, vars/             this clan's vars
```
