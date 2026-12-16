# rspamd overrides

Mailu mounts this directory at `/overrides` (read-only). Files whose names are **not** already rendered from `/conf` are copied into `/etc/rspamd/local.d`.

## Edge relay trust (`192.168.3.0/24`)

Inbound mail that arrives via the NAS LAN / edge hop is seen by rspamd as `192.168.3.22`. If that network is missing from `local_networks`, external senders (e.g. 163) can get:

- `VIOLATED_DIRECT_SPF` / `R_SPF_FAIL`
- `HFILTER_HOSTNAME_UNKNOWN` / `RDNS_NONE`
- first-message `554 Spam message rejected`, later `security_review`

### Required Mailu env

In `/mailu/mailu.env`:

```bash
SUBNET=192.168.203.0/24
RELAYNETS=192.168.3.0/24
```

Stock `options.inc` already expands `RELAYNETS` into `local_networks`.

### Required compose mount

`local_subnet.map` from `/conf` does **not** include `RELAYNETS` in Mailu 2024.06. Mount this jinja template over `/conf/local_subnet.map`:

```yaml
antispam:
  volumes:
    - "/mailu/overrides/rspamd:/overrides:ro"
    - "/mailu/overrides/rspamd/local_subnet.map:/conf/local_subnet.map:ro"
```

Then recreate:

```bash
cd /mailu && docker compose up -d antispam
docker exec mailu-antispam-1 cat /etc/rspamd/local.d/options.inc
# expect: local_networks = [192.168.203.0/24, 192.168.3.0/24];
```

Do **not** whitelist sender domains (e.g. `163.com`) and do not disable antispam.
