# ns8-openseo

[OpenSEO](https://github.com/every-app/open-seo) module for [NethServer 8](https://github.com/NethServer/ns8-core):
an open source SEO tool (keyword research, rank tracking, competitor insights, backlinks, site
audits, AI visibility) with an MCP server for AI agents, running entirely inside your own cluster.

Each NS8 instance runs the upstream standalone stack in one pod, isolated under its own Linux user:
no external database service, no root, no exposed port other than the nginx frontend reached by
Traefik.

## Features

- **Rootless, multi-instance**: install or clone the module on any node; every instance has its own
  Podman storage, volumes, secrets and web port.
- **Upstream standalone stack**: RustFS (S3 storage), the celld runtime running the OpenSEO Worker
  code, a one-shot init container (secrets, deployment, migrations), the crawl gateway and nginx.
- **Traefik integration**: automatic HTTPS route with optional Let's Encrypt certificate.
- **Two sign-in modes**: email/password accounts (default) or no sign-in for private networks.
- **Secrets never in Redis**: API keys and storage credentials live in a 0600 file; the UI only
  reports whether a value is saved.
- **Consistent backups**: the app is stopped during the NS8 backup and started again afterward.
- **Optional provider integrations**: DataForSEO (or treg), OpenRouter, Google Search Console and
  Analytics, Context rendering, Google Maps, Cloro SERP.

## Requirements

- NethServer 8 core **3.20.1 or newer**, `amd64` or `arm64`.
- At least **4 GiB of RAM** free on the node (the runtime container is limited to 2 GiB, the whole
  stack typically uses 1-2 GiB).
- A kernel with **4 KiB memory pages** (`getconf PAGESIZE` must print 4096). Raspberry Pi 5's
  default 16 KiB kernel is not supported by celld; see the upstream troubleshooting notes.
- Outbound HTTPS access for DataForSEO, OpenRouter and Google when those features are used.

## Install

From the Software Center, search for **OpenSEO**, click **Install** and choose the node.
Repeat Install (or Clone) to run several instances in parallel.

From the CLI:

```bash
add-module ghcr.io/geniusdynamics/openseo:latest 1
```

## Configure

### UI

Open the instance **Settings** page and set:

- **Hostname**: the public FQDN (`seo.example.org`), used for the Traefik route and for sign-in links.
- **Let's Encrypt** and **Force HTTPS**.
- **Sign-in**: email/password accounts (recommended) or no sign-in (private networks only).
- Optional provider credentials (see below). Saved values are kept when the field is left empty;
  use **Remove the saved value** to delete one.

### CLI

```bash
api-cli run module/openseo1/configure-module --data '{
  "host": "seo.example.org",
  "http2https": true,
  "lets_encrypt": true,
  "auth_mode": "password",
  "dataforseo_api_key": "BASE64_OF_LOGIN:PASSWORD"
}'
```

Read back the non-secret configuration:

```bash
api-cli run module/openseo1/get-configuration --data '{}'
```

No API key is required to start: OpenSEO runs and the SEO data features stay disabled until a
DataForSEO key (or treg token) is saved.

## Provider credentials

| Setting | Purpose |
| :--- | :--- |
| DataForSEO API key | Base64 of `login:password` (`printf 'email:password' \| base64`), not the dashboard API key. Keyword, backlink, rank and audit data. |
| treg.to API token | Alternative to a DataForSEO account: the same data bought per call. |
| OpenRouter API key | Website research and AI prompt suggestions. |
| Google client ID / secret | Search Console and Analytics linking. Register your own OAuth app with redirect URLs `https://HOST/api/gsc/oauth/callback` and `https://HOST/api/ga4/oauth/callback`. |
| Context API key | JavaScript rendering for audits and web research. |
| Google Maps API key | Map for Local SEO. |
| Crawler access secret | At least 32 random characters; encrypts saved Shopify crawler signatures. |
| Cloro API key + SERP provider | Google organic SERP data (`serp_provider: cloro`). |

## Accounts

With the default sign-in mode, the **first visitor creates the administrator account** by opening the
web app. Registration then closes; teammates join from invitation links copied in Team settings
(there is no email delivery, send the link yourself).

Create a user or reset a password from a terminal on the node:

```bash
read -rs -p 'New password: ' password; echo
printf '%s\n' "$password" | runagent -m openseo1 podman exec -i openseo-runtime \
    node /opt/standalone/admin.mjs reset-password user@example.org
unset password
```

`create-user user@example.org 'Full Name'` works the same way (see
`node /opt/standalone/admin.mjs` for usage).

## MCP and agent skills

MCP clients connect to `https://HOST/mcp` and sign in with an OpenSEO account, or with an API key
created in Settings. See the upstream [MCP documentation](https://openseo.so/docs/mcp).

## Backup and restore

NS8 backups include:

- `state/passwords.env` (provider credentials and storage keys, 0600);
- the `openseo-storage` volume (the celld S3 bucket: database, files, projects, history);
- the `openseo-config` volume (generated app secrets in `secrets.json` and the deployed app).

The `openseo-runtime` and `openseo-web-config` volumes and the generated container env files are
not backed up: they are caches or are regenerated at start. The module stops the app before the
backup reads the volumes and starts it again afterward.

Restore from the Software Center backup page (or `cluster/restore-module`). Let's Encrypt is not
requested again automatically after a restore; re-enable it in Settings if needed.

## Update

Update from the Software Center, or:

```bash
api-cli run update-module --data '{"module_url":"ghcr.io/geniusdynamics/openseo:latest","instances":["openseo1"],"force":true}'
```

The update hook restarts the pod; the init container reapplies the deployment and pending
database migrations. Make a backup first: going back to an older image does not undo migrations.

## Operations

```bash
# service state of the pod and containers
runagent -m openseo1 systemctl --user status openseo.service

# logs: pod, init (migrations) and runtime
journalctl --user -u openseo.service -f
journalctl --user -u openseo-init.service -b

# health check
curl -fsS http://127.0.0.1:$(runagent -m openseo1 printenv TCP_PORT)/api/health

# remove the instance
remove-module --no-preserve openseo1
```

The first start can take a few minutes while the init container applies migrations.

## Security

- Use the default email/password mode whenever the app is reachable from the internet.
  `local_noauth` gives full administrator access to anyone who can reach the address; use it only on a
  private network or behind your own authenticating proxy.
- Credentials are stored in 0600 files on the node, never in Redis or in the UI. Backups contain them:
  protect the backup repository.
- Run the module on a trusted node; workflows and MCP clients inside OpenSEO run with the app's
  privileges.

## Development and testing

```bash
# unit tests of the settings model (stdlib only)
python3 -m unittest discover -s tests/unit -v

# Robot suite syntax
robot --dryrun --output NONE --report NONE --log NONE tests/*.robot

# local quality gate
node ../ns8-agent-skills/scripts/ns8-gate.mjs --root .
```

The QEMU CI suite installs the module, checks defaults and validation, configures it, waits for the
app health endpoint, verifies secret isolation, runs a backup/restore cycle and removes the module.

## License

GPL-3.0-or-later for this module. OpenSEO is MIT licensed and distributed in its own images.
