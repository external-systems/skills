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
  `checks.tofu-validate-<stack>` (offline), `checks.tofu-env-<stack>`
  (the stack's `.env.schema` names every variable a run needs, no
  1Password read), `legacyPackages.infra.<stack>`,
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
- Reference: pkgs' docs pages "Terranix design" (the design and its
  reasons: read it before changing how stacks, facts, credentials or
  runners work) and "Terranix" (what is built), in
  `documentation/docs/` of external-systems/pkgs. A missing feature (a
  backend, a provider, a provider quirk) is a pkgs PR.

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
  no nixos-anywhere.
- **Environments.** `infra.stacks.<stack>.environment` (`test`,
  `mgmt`, `prod`): the stack's state lives under
  `<prefix>/<environment>/<stack>/` with that environment's IAM user
  and passphrase, its credentials in the vault
  `<repo>-<environment>`, its objects in a provider project of that
  environment. Nothing of `test` can reach another environment.
- **Two lifecycles.** Production machines set `addressStack` in the
  fleet: an address stack allocates primary IPs, floating IPs and DNS
  names once (protected, facts committed); a server stack attaches
  them by name and writes no facts, so replacing a server commits
  nothing. **Test stacks keep one lifecycle**: addresses come and go
  with the servers, a destroy leaves nothing, and their `facts.json`
  stays in the cycle's worktree, never on `main`. **Own addresses in
  one stack** (a small static production stack, hetzner-infrastructure):
  `addressStack` = the machine's own `stack`; the primary IPs stay
  objects of their own, `infra.hcloud.deleteProtection.enable` protects
  everything, and the apply plus its `facts.json` land on the change's
  own PR branch.
- **Order.** `infra.stacks.<stack>.dependsOn`; the address stack of a
  machine is added by itself. `plan-all`, `up-all` and `down-all`
  follow it.
- **A site's private network.** `infra.hcloud.privateNetwork` (a
  `range`, a /16 outside `10.0.0.0/8`) makes one Hetzner network per
  stack with every server attached; on AWS the VPC is it. Each
  machine's address on it is the fact `privateIpv4`. One lifecycle
  only so far.
- **One cluster per site.** A site is one provider plus one network
  zone or region (Hetzner `eu-central`; one AWS region). A cluster
  never spans sites; clusters are joined by Cilium Cluster Mesh over
  the fabric, and a Service is local unless marked global. A clan
  repo's fleet names each machine's cluster.
- **Edge entries.** Each cluster has one public entry. Hetzner: a
  floating IP. AWS: an IPv6 /80 of the borders' subnet under a subnet
  reservation (optionally an Elastic IP); AWS has no floating IPv6 and
  no BGP with instances. tofu creates an entry and never assigns it:
  floating-ip moves it. A fleet machine with `forwards = true` (a
  border) has AWS's source/destination check off.
- **Direction, not built yet** (pkgs docs, "Terranix design": "Sites
  and clusters", "Static and elastic nodes", "Autoscaling", "Phases").
  Built: edge nodes hold the only public IPv4 of a cluster and are its
  spines and borders; managers and workers are leaves with a public
  IPv6 only. Not built: the fabric over each site's private network,
  Cluster Mesh, elastic nodes (clanServices D105 to D117). Static nodes are clan machines. Elastic nodes are nameless
  leaves from one image, with no facts and no clan vars, made and
  removed by Karpenter inside the frame a stack built. Do not design
  against this: a new stack or provider module must fit it. Read each
  section's "Status" line before assuming a part exists.
- **Images.** Every server boots NixOS: on Hetzner the org image
  (`infra.hcloud.orgImage`, a snapshot per project from `image-upload
  <stack>`), on AWS the official NixOS AMI. See
  [images.md](images.md).

### State

- `infra.state.backend = "s3"`: **one versioned AWS S3 bucket for the
  whole org**, `external-systems-infra-tfstate` (`eu-central-1`), in
  the AWS account `tf-state`, which holds nothing else. Each repo sets
  `bucket`, `region` and `prefix` (the repo name): keys
  `<prefix>/<environment>/<stack>/terraform.tfstate` (without an
  environment: `<prefix>/<stack>/`), workspaces under the same scope,
  OpenTofu's S3 lock file. `endpoint` is for another S3-compatible
  service only.
- One IAM user per repo and environment (`tofu-state-<repo>-<env>`),
  limited to `<prefix>/<environment>/`:
  list (with an `s3:prefix` condition), get, put and delete objects;
  read the bucket's versioning and location. No `DeleteObjectVersion`,
  no bucket changes. Its key is the 1Password item `aws-s3-tfstate` in
  the repo's vault. A new repo needs only this user and item (the
  owner makes both), never a new bucket.
- Bucket versioning is the history (old versions expire by lifecycle
  rule). Rollback: the owner copies an old version over the current
  object, nobody applying.
- `state-check <stack>` proves it with the key of that stack's
  environment: versioning on, the prefix lists, a second create-only
  write is refused. Run it once per new environment and after a policy
  change.
- Encryption is on and enforced for state and plans
  (`TF_VAR_state_passphrase`). Losing the passphrase loses the state.
- `backend = null` (local state) is for experiments only.

### Facts

A stack's `facts` are what a provider assigned and Nix needs at
evaluation: **addresses and prefixes only, no ids** (a service that
needs its own id reads the provider's metadata at run time). The
provider modules set them; they become one non-sensitive output, and
`facts <stack>` (run by `apply` and `up`) writes
`infra/<stack>/facts.json`. tofu refuses to build it from a secret.
Consumers read the file through the join, never state at evaluation
time, and never a copy in another repo. An address stack's facts are
committed through a PR; a test stack's never reach `main`. They cannot
be DNS names: clanServices renders them into WireGuard, firewall and
routing config and refuses hostnames.

### Secrets

The org rule ([secrets.md](secrets.md)), plus:

- A **1Password vault per repo and environment**,
  `<repo>-<environment>`, in the owner's personal account.
  `infra/_env/<environment>/.env.schema` holds that environment's
  state credentials; each `infra/<stack>/.env.schema` imports it and
  adds its provider credentials. `op://` references only.
- The 1Password plugin is org-pkgs' pinned one, named by path in the
  schema (`@plugin(../../../.devenv/state/varlock-plugins/1password-plugin)`),
  never the npm package ([secrets.md](secrets.md)).
- **One rule for every provider: a key or token in 1Password.** No IAM
  roles, no OIDC, no cloud identity on machines.
- One schema, two readers: `@initOp(token=$OP_TOKEN,
  allowAppAuth=true, ...)` with `OP_TOKEN` empty on a laptop (the
  desktop app approves each command) and set on a runner (a service
  account that reads one vault). A service account's vault access is
  fixed when it is made. The vault of a management cluster's own
  stacks is read from a dev machine only.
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
- Items are named `<tool>-<purpose>`. The repo declares them per
  environment in `infra.secrets.<environment>` (account, vault, items by
  kind: passphrase, password, age-key, prompt, secret-prompt,
  key-pair-prompt); the owner runs `op-bootstrap <environment>`, which
  makes the missing ones and prints no secret. Agents never create
  items and never run it.

### Gates

On top of the org rules, stated in the repo's `AGENTS.md`:

- Agents may run `plan`, `facts`, `env-check`, `teardown-check`,
  `state-check` (it changes nothing lasting) and read-only `tofu`
  commands. `apply`, `destroy`, `import`, `state` changes and
  `force-unlock` are the owner's.
- **The gates are code** (pkgs `tofu-stack.sh`), not only rules:
  `tofu <stack>` takes reading commands (`show`, `output`, `state
  list`, `state show`) and refuses the rest without the owner's
  `TERRANIX_OWNER=1`; never set it. On a stack that is no test stack,
  `apply` refuses a plan that destroys or replaces anything (it names
  each object) without `--allow-destroy`, and more than one resize at
  once without `--allow-parallel` (plan one with
  `-target=<address>`). Both flags are the owner's word: stop and
  show the plan. `plan` refuses when `facts.json` exists and the
  state is empty (a renamed stack, prefix or environment).
- **Test stacks** the repo's `AGENTS.md` names are the exception:
  agents bring them up and down in a test cycle (throwaway branch,
  `up <stack>`, test, `down <stack>`, which ends with the teardown
  check: two approvals). An agent that brings one up brings it down
  in the same session once its tests end, pass or fail. A test stack
  records the branch that applied it and refuses another branch's
  plan; `down` works from any branch. Every run still waits for the owner's
  1Password approval, the proof a human is at the keyboard.
- `apply` applies only the saved plan, and refuses on `main`, with
  uncommitted `.nix`, `infra/` or `flake.lock` changes, from a branch
  that lacks commits of `origin/main` (not on a test stack), and with
  a plan of another generated config or older than 30 minutes. `up`
  keeps the first two gates.
- Flow for a production stack: PR, `plan` summarised in the PR in
  plain words with the monthly cost change, merge, then the apply from
  `main` (`main` is the desired state). An address stack's new
  `facts.json` goes to `main` through its own PR; a runner never
  pushes to `main`. Flow for a test stack: a test cycle from the
  branch.
- Runners: the same command everywhere (`nix run .#tofu-<stack> --
  --<verb>`). Today a dev machine; later Argo Workflows on the
  management cluster (plans, applies, drift detection, test cycles)
  and tofu-controller only for stacks nothing reads facts from. GitHub
  Actions stays the org `nix flake check` (`pages: false` on a private
  repo). A management cluster never applies its own stacks.
- The docs keep a cost table; every infra PR updates it.

### Layout

```
infra/_env/<env>/.env.schema  the environment's state credentials
infra/<stack>/default.nix  the stack: which provider modules are on
infra/<stack>/.env.schema  imports its environment, adds provider credentials
infra/<stack>/facts.json   facts, written by apply (test stacks: never on main)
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

Servers boot NixOS from the first boot ([images.md](images.md)); clan
switches a machine in place (`clan machines update`). On a test
stack's machines agents run it themselves, while the stack is up in
their session; on every other machine it is the owner's command. Server resources ignore `image`, `user_data` and `ssh_keys`,
so a new image or key never replaces a running server.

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
  `infra.hcloud.enable` (servers, primary and floating IPs, firewalls
  attached by label: `nodes` with `firewall.extraRules`, named ones
  from the fleet's `stacks.<stack>.firewalls` that machines join with
  `firewalls`; the admin SSH key; `placementGroup.enable`;
  `deleteProtection.enable`; the fleet's `storageBoxes` with snapshot
  plan and sub-accounts, passwords from `TF_VAR_storage_box_*`; facts),
  `infra.aws.enable` (a VPC, spot or on-demand instances, security
  groups, the key pair, facts) and `infra.dns.cloudflare.enable` (the
  machines' names). Each machine names its `provider`. Each module
  brings its teardown checks and its CLI (`cli <stack>
  hcloud|aws|flarectl`). A stack
  is its modules and its ports; a provider without a module is a pkgs
  PR. A fleet object no enabled module creates (a typo in `provider`,
  a `kind` nothing makes, a module left off) fails the stack, and so
  does a machine label that replaces `clan`, `stack`, `machine` or
  `fw-*`. To remove one protected object, name it in
  `infra.hcloud.deleteProtection.except` and apply, then remove it;
  never turn protection off for the stack. A server's private address
  is pinned from its fact. Reference: pkgs' docs page "Terranix", "Fleet and provider
  modules".
- No values flake: an infra clan reads neither `secrets` nor
  `not-secrets`. What is not secret is in `fleet.nix` or facts.

### Clan secrets

| Secret | Home |
|---|---|
| The clan's sops admin age key | 1Password (the repo's vault), loaded for the `clan` command only through the root `.env.schema`; tofu never loads it |
| The admin SSH key | A 1Password SSH Key item served by the 1Password SSH agent; its public half is `keys/<environment>.pub`, set as `infra.adminKeys.<environment>`: the one source, which the stacks upload for new servers and the machines accept for root. No `TF_VAR_admin_ssh_public_key` in a repo that sets it |
| A machine secret a person provides (a provider token a service uses) | Source in 1Password; `vars-from-op` pipes `op read` into `clan vars set <machine> <generator>/<file>` (stdin, so no prompt) |
| A machine secret clan generates (join tokens, PKI, WireGuard keys) | clan vars only |

### Joining the org tailnet

An infra clan's machines join the org's Headscale (home runs it on
euc-hel-0, `https://hs.<org>`) with clanServices alone: the `headscale`
client role is self-contained (clanServices D125), no modules input.

- A client-only instance: `roles.client` with
  `settings.loginServer = "https://hs.<org>"` (the URL is a public
  value) and no `server` role. Its shared var
  `headscale-<instance>-authkey` holds the key.
- The key: reusable, ephemeral, tagged with the fleet's restricted tag
  (`tag:infra-test` for infrastructure's test machines), in 1Password
  (`op://infrastructure-test/headscale-authkey/credential`). Fill the
  var with `vars-from-op` (stdin), never by hand in a prompt.
- What the tag reaches is home's choice (`restrictedTags` on the
  server, clanServices D126): today the attic port (`tag:cache:8080`)
  and nothing else. The owner's own nodes reach every tagged machine.
- An ephemeral node offline for 30 min is deleted, and its machine joins
  again at the next boot: right for test machines that `down` destroys.
- attic holds only the `dev` cache, which only the dev machines read
  and push: an infra clan's machines do not pull from it.
- A new key (90 days): the owner makes it on euc-hel-0
  (`headscale preauthkeys create --reusable --ephemeral --tags
  tag:infra-test --expiration 2160h --user 1`) and stores it with a
  script that prints nothing (`references/secrets.md`).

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
keys/<environment>.pub   the admin SSH key per stack environment (public half)
modules/base.nix         optional: the repo's own base (infra.clan.machineModules)
machines/<name>/         rare overrides only
.env.schema              the clan's own secrets (SOPS_AGE_KEY)
sops/, vars/             this clan's vars
```

The clan itself comes from org-pkgs, never written per repo:
`flakeModules.infra-clan` builds the inventory and machines from the
fleet and facts (tags, deploy address naming the admin key, root's
SSH key from `infra.adminKeys`, the provider's NixOS module such
as `nixosModules.hcloud-machine`; it publishes `flake.lib.infra` and
adds `checks.clan-core-pin`: clan-core must be the one clanServices
locks), and
`org-pkgs/devenv/clan` brings `clan` and `deploy`. Deploys, keys and
the 1Password agent: [clan-repos.md](clan-repos.md).
