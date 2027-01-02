# lantronix.oob Ansible Collection

Manage Lantronix Out-of-Band infrastructure from Ansible. The `lantronix.oob` collection provides 27 active modules covering SLC9000 device configuration and Percepxion fleet management, the only Ansible collection that automates the full OOB infrastructure stack, not just the appliance.

## Installation

Install the Red Hat certified collection from Red Hat Ansible Automation Hub. You need a Red Hat Ansible Automation Platform subscription.

1. Add Automation Hub to your `ansible.cfg`:

    ```ini
    [galaxy]
    server_list = automation_hub

    [galaxy_server.automation_hub]
    url = https://console.redhat.com/api/automation-hub/content/published/
    auth_url = https://sso.redhat.com/auth/realms/redhat-external/protocol/openid-connect/token
    ```

2. Load an API token from [Automation Hub](https://console.redhat.com/ansible/automation-hub/token) and set it in your environment:

    ```bash
    export ANSIBLE_GALAXY_SERVER_AUTOMATION_HUB_TOKEN=<your token>
    ```

3. Install the collection:

    ```bash
    ansible-galaxy collection install lantronix.oob
    ```

### With a requirements file

Add the collection to a `requirements.yml` file and run `ansible-galaxy collection install -r requirements.yml`:

```yaml
collections:
  - name: lantronix.oob
```

### Specific versions and upgrades

To install a specific version, or upgrade to the latest release:

```bash
ansible-galaxy collection install lantronix.oob:==1.9.1
ansible-galaxy collection install lantronix.oob --upgrade
```

## Requirements

- Python 3.9 or later
- Python `requests` library (declared in `requirements.txt`; execution environments built with `ansible-builder` include it automatically)
- `ansible.netcommon` >= 5.0.0 (installed automatically as a collection dependency)
- For SSH CLI access to SLC and EMG console managers (`lantronix.oob.slc`): the `paramiko` or `ansible-pylibssh` Python library on the controller, as for any `ansible.netcommon.network_cli` connection
- `netbox.netbox` >= 3.21.0 (installed automatically as a collection dependency; its Python requirements are needed only for the NetBox integration playbook)

The minimum supported `ansible-core` version is declared in `meta/runtime.yml`.

## Supported Platforms

| Platform | Connection Plugin | API |
|---|---|---|
| SLC9000 (firmware 9.7.0.2R1 or later) | `lantronix.oob.slc9` | REST API v2 (OpenAPI 3.1.0) |
| Percepxion 6.12+ | `lantronix.oob.percepxion` | OpenAPI 3.0.1 |
| SLC 8000, SLC9000, EMG (SSH CLI) | `lantronix.oob.slc` (with `ansible.netcommon.network_cli`) | CLI over SSH |

## Modules

### SLC9000 Device Modules

| Module | What it does |
|---|---|
| `lantronix.oob.slc_facts` | Gather hardware/firmware/status facts |
| `lantronix.oob.slc_users` | List local users and their rights, set the sysadmin password |
| `lantronix.oob.slc_network` | Set ethernet interfaces to DHCP or a static IPv4 address |
| `lantronix.oob.slc_system` | Set the hostname and description, reboot |
| `lantronix.oob.slc_device_ports` | Query serial console ports, their status and connections. `held_only`, for ports that wait for a discovery review, requires SLC9000 firmware 9.8.0.0 or later |
| `lantronix.oob.slc_firmware` | Check firmware version, trigger upgrades, choose the boot bank |
| `lantronix.oob.slc_settings` | Read and enforce settings: LDAP, RADIUS, TACACS+, SNMP, syslog, SSH, date and time, device ports. Saves only what differs |
| `lantronix.oob.slc_config` | Back up the running config, apply batch commands |
| `lantronix.oob.slc_managed_devices` | Query devices connected via serial ports |
| `lantronix.oob.slc_tpm_info` | Read security chip (TPM) health and encrypted storage state. Requires SLC9000 firmware 9.8.0.0 or later |
| `lantronix.oob.slc_sessions` | List web, web terminal and REST API sessions, and end them |
| `lantronix.oob.slc_groups` | Keep custom user groups (ports and rights for directory-mapped access) identical on SLC 8000, SLC9000 and EMG console managers over SSH, including delete |

### Percepxion Fleet Modules

| Module | What it does |
|---|---|
| `lantronix.oob.percepxion_facts` | Gather fleet summary and platform facts |
| `lantronix.oob.percepxion_devices` | Query device inventory |
| `lantronix.oob.percepxion_ports` | Find console ports across the fleet by discovery state, such as the ones that wait for a review. Requires Percepxion 6.13 or later. Port states require SLC9000 firmware 9.8.0.0 or later |
| `lantronix.oob.percepxion_projects` | Check a device's project, add it to an organization, or remove it from the project |
| `lantronix.oob.percepxion_smart_groups` | Create and manage device smart groups |
| `lantronix.oob.percepxion_firmware` | Fleet firmware compliance report and upgrade |
| `lantronix.oob.percepxion_config` | Upload, replace and delete configuration files and templates in the content library |
| `lantronix.oob.percepxion_jobs` | Send a CLI command to devices as a job, follow it per device, turn jobs on or off, delete them |
| `lantronix.oob.percepxion_audit_logs` | Security audit log query and device access log export |
| `lantronix.oob.percepxion_import_devices` | Bulk device import into your project and organization (Project Admin). Can turn on telemetry when the devices connect |
| `lantronix.oob.percepxion_telemetry` | Device telemetry stats and historical data, and turning telemetry on or off |
| `lantronix.oob.percepxion_event_rules` | Create, turn on or off, and delete event rules with email/SMS notification actions |
| `lantronix.oob.percepxion_device_tags` | Create device tags and assign or unassign them to devices |
| `lantronix.oob.percepxion_users` | List accounts, create (where the platform allows it), delete, suspend, and resume user accounts; bulk suspend/resume by username or email, allowlist lockdown mode |
| `lantronix.oob.percepxion_slc_groups` | Keep custom user groups (ports and rights for directory-mapped access) identical on SLC console managers across the fleet, through Percepxion |
| `lantronix.oob.percepxion_aoob_session` | *(Deprecated, removed in 2.0.0)* Connect/disconnect endpoints are device-token authenticated, not reachable with user credentials. Use the Percepxion web interface. |

## Example Roles

| Role | What it does |
|---|---|
| `lantronix.oob.oob_fleet_inventory` | Queries Percepxion and writes an Ansible inventory file |
| `lantronix.oob.oob_firmware_audit` | Checks fleet firmware compliance, optionally triggers upgrades |
| `lantronix.oob.oob_user_management` | Sets the sysadmin password across SLC9000 devices |
| `lantronix.oob.oob_baseline_config` | Enforces baseline hostname, NTP, and syslog config across SLC fleet |
| `lantronix.oob.oob_coverage_gate` | Stops a change when the devices it touches have no ready console path through an SLC (NetBox or Nautobot console coverage gate). Its default ready states require SLC9000 firmware 9.8.0.0 or later |
| `lantronix.oob.oob_slc_groups` | Keeps directory-mapped custom user groups identical on SLC and EMG console managers, over SSH or through Percepxion, chosen per host |

## Fleet Playbooks

These playbooks are in the collection's `playbooks` directory. The header of each one lists its settings.

| Playbook | What it does |
|---|---|
| `slc/slc_settings.yml` | Enforces one set of settings on all your SLC9000 devices. Add `--check` to see which devices differ |
| `slc/slc_firmware_upgrade.yml` | Upgrades SLC9000 firmware in batches, one device first. Backs up each device, checks it after the reboot, and goes back to the previous version when a check fails |
| `percepxion/percepxion_ports.yml` | Reports the console ports across the fleet that wait for a review |
| `combo/access_review.yml` | Writes accounts, rights, sign-in settings, sessions and audit logs from your SLCs and Percepxion to files for a periodic access review |
| `lockdown.yml` | Suspends Percepxion accounts and ends SLC sessions during an incident |

## NetBox Integration

`playbooks/combo/netbox_sync.yml` keeps NetBox current with your out-of-band estate:

- Creates a `lantronix_itmgos` platform (the slug matches the Netmiko device type for SLC and EMG), a `percepxion_device_id` custom field, and "Open console (SSH)" and "SLC web UI" links on console server ports.
- Publishes a config context with the `lantronix.oob` connection settings for SLC 9000 device types, so the `netbox.netbox.nb_inventory` plugin can serve NetBox as your inventory for this collection.
- Records each SLC 9000 in NetBox with its device type and serial number, and writes each serial port's configured name and attached device to the matching console server port (`Port-01`, `Port-02`, and so on).
- Records every SLC and EMG managed by Percepxion, with its serial number and Percepxion device ID. Existing NetBox devices keep their device type.
- Updates an existing NetBox device only when it is the same Lantronix unit (matching or empty serial number, `lantronix_itmgos` or no platform, in `netbox_site`). Name collisions with other devices are reported and left unchanged.

The playbook uses the `netbox.netbox` collection (installed automatically as a collection dependency) and its Python requirements on the control node, plus the Lantronix device types from the NetBox community device type library.

```bash
export NETBOX_URL=https://netbox.example.com NETBOX_TOKEN=<api token>
ansible-playbook -i inventory.yml playbooks/combo/netbox_sync.yml \
  -e "netbox_site=dc1 netbox_device_role=console-server netbox_mgmt_prefix_length=24"
```

Use `--tags setup`, `--tags slc` or `--tags percepxion` to run one part.

## Event-Driven Ansible

The `lantronix.oob.percepxion_events` event source polls Percepxion and emits an event when:

- a managed device's connection status changes (`percepxion.device.status_changed`, with `data.status`, `data.previous_status` and `data.up`)
- the device attached to an SLC console port appears, changes, or goes away (`percepxion.port.attached_changed`, with `data.port`, `data.change`, `data.state`, `data.attached_device` and `data.previous`)
- an SLC console port's discovery state changes, for example from `Managed` to `Disconnected` when a cable is pulled (`percepxion.port.state_changed`, with `data.port`, `data.state`, `data.previous_state` and `data.attached_device`). Watch `states` to get these; they require SLC9000 firmware 9.8.0.0 or later. The source skips the brief `Identifying` step and a port that retries into the state it already had, and a port with an attached-device change in the same poll gets only that event.

Each event carries the device's Percepxion ID, name, serial number and model in `event.device`, and a stable `event.id`. The first poll records a baseline and emits nothing unless `emit_initial: true`. Port changes are read from each connected SLC's telemetry, one request per SLC per poll; `port_devices` limits which devices are read.

The collection ships the `lantronix.oob.percepxion_console_events` rulebook, which runs `lantronix.oob.eda_device_offline` when a device goes offline and `lantronix.oob.eda_port_attached` when a console port changes. Both playbooks are read-only reports to extend with your own actions.

```bash
export PERCEPXION_USERNAME=<user> PERCEPXION_PASSWORD=<password>
ansible-rulebook -r lantronix.oob.percepxion_console_events -i inventory.yml \
  --vars rulebook_vars.yml   # percepxion_host: api.percepxion.ai
```

### Keep NetBox and Nautobot console cables current

The `lantronix.oob.percepxion_cable_sync` rulebook watches device status, attached devices and port states. When an SLC reports a change, it runs `lantronix.oob.eda_cable_sync` for that SLC, which:

- asks NetBox to sync only that console server (netbox-lantronix 0.10.0 or later, `POST /api/plugins/lantronix/sources/<id>/sync/`)
- starts the `Percepxion to Nautobot` job in Nautobot (nautobot-app-ssot-lantronix), unless a run is already queued or running

Changes on one SLC within 30 seconds of each other trigger one run. Set the NetBox variables, the Nautobot variables, or both:

```bash
export PERCEPXION_USERNAME=<user> PERCEPXION_PASSWORD=<password>
export NETBOX_URL=https://netbox.example.com NETBOX_TOKEN=<token> NETBOX_LANTRONIX_SOURCE_ID=1
export NAUTOBOT_URL=https://nautobot.example.com NAUTOBOT_TOKEN=<token>
ansible-rulebook -r lantronix.oob.percepxion_cable_sync -i inventory.yml \
  --vars rulebook_vars.yml   # percepxion_host: api.percepxion.ai
```

The NetBox token needs permission to sync the Percepxion source. The Nautobot token needs permission to run the job. In Ansible Automation Platform, pass the same values as extra variables (`cable_sync_netbox_url`, `cable_sync_netbox_token`, `cable_sync_netbox_source_id`, `cable_sync_nautobot_url`, `cable_sync_nautobot_token`) from a credential.

Or use the source in your own rulebook:

```yaml
sources:
  - lantronix.oob.percepxion_events:
      host: api.percepxion.ai
      interval: 60
      watch: [status, ports, states]
rules:
  - name: New device on a console port
    condition: event.type == "percepxion.port.attached_changed" and event.data.change == "attached"
    action:
      debug:
        msg: "{{ event.device.name }} port {{ event.data.port }}: {{ event.data.attached_device.hostname }}"
```

The event source needs no Python packages beyond the standard library.

## Quick Start

### SLC9000

```yaml
# inventory.yml
slc_devices:
  hosts:
    slc9k-datacenter:
      ansible_host: 192.0.2.100
  vars:
    ansible_network_os: lantronix.oob.slc9
    ansible_connection: ansible.netcommon.httpapi
    ansible_httpapi_use_ssl: true
    ansible_httpapi_validate_certs: true
    ansible_user: sysadmin
    ansible_password: "{{ vault_slc_password }}"
```

```yaml
# gather_facts.yml
- hosts: slc_devices
  gather_facts: false
  tasks:
    - name: Gather SLC facts
      lantronix.oob.slc_facts:
      register: result

    - name: Show firmware and model
      ansible.builtin.debug:
        msg: "{{ inventory_hostname }}, {{ result.slc_facts.model }} running {{ result.slc_facts.current_firmware_version }}"
```

### Percepxion

```yaml
# inventory.yml
percepxion_platform:
  hosts:
    percepxion:
      ansible_host: api.percepxion.ai
  vars:
    ansible_network_os: lantronix.oob.percepxion
    ansible_connection: ansible.netcommon.httpapi
    ansible_httpapi_use_ssl: true
    ansible_user: "{{ vault_percepxion_user }}"
    ansible_password: "{{ vault_percepxion_password }}"
    percepxion_project_tag: "MYSTQ_PT_<UUID>"   # optional, limits device lists to one project
    percepxion_tenant_id: "34f5c98e-..."             # optional, Project Admin only
```

```yaml
# firmware_audit.yml
- hosts: percepxion_platform
  gather_facts: false
  tasks:
    - name: Run firmware compliance report
      lantronix.oob.percepxion_firmware:
        state: check
        smart_group_id: "{{ smart_group_id }}"
        firmware_version: 9.8.0.0R19
      register: audit

    - name: Show non-compliant devices
      ansible.builtin.debug:
        msg: "Non-compliant: {{ audit.non_compliant_devices | map(attribute='device_name') | list }}"
```

## Connection Plugins

This collection includes two httpapi connection plugins:

- **`lantronix.oob.slc9`**, authenticates to SLC9000 REST API v2 via session token
- **`lantronix.oob.percepxion`**, authenticates to Percepxion API with Bearer token and CSRF token handling

Both plugins handle login, token management, and error translation automatically. They verify certificates by default. For an SLC or an on-premises Percepxion with a certificate from your own CA, set `ansible_httpapi_ca_path` to the CA file (`ansible.netcommon` 5.2.0 or later) instead of turning verification off. You do not call them directly; set `ansible_network_os` in your inventory.

For SSH CLI access, the collection also includes terminal and cliconf plugins named **`lantronix.oob.slc`** for SLC 8000, SLC9000 and EMG console managers. Use them with `ansible_connection: ansible.netcommon.network_cli` and `ansible_network_os: lantronix.oob.slc`, for example with `ansible.netcommon.cli_command`. Commands apply immediately on the console manager, and output paging must be off for the account Ansible uses (the factory default).

## Inventory From Percepxion

The `lantronix.oob.percepxion` inventory plugin builds hosts from the devices your Percepxion account can see. Each host gets its management address as `ansible_host` and its Percepxion details (`percepxion_device_id`, `percepxion_model`, `percepxion_family`, `percepxion_firmware`, `percepxion_status`) as variables. Console managers are grouped in `percepxion_console_managers` and by family (`percepxion_slc8000`, `percepxion_slc9000`, `percepxion_emg`).

```yaml
# inventory/fleet.percepxion.yml
plugin: lantronix.oob.percepxion
api_host: api.percepxion.ai
families: [slc8000, slc9000, emg]
connected_only: true
compose:
  ansible_network_os: "'lantronix.oob.slc'"
  ansible_connection: "'ansible.netcommon.network_cli'"
```

Host names come from Percepxion, and anyone who can rename a device there can give it the name of a host you have variables for. Set `hostname_source: device_id` if your inventory mixes this plugin with other hosts that have credentials of their own.

Set `LANTRONIX_PERCEPXION_USERNAME` and `LANTRONIX_PERCEPXION_PASSWORD` in the environment, and supply SSH credentials for the console managers through group or host variables (Ansible Vault recommended).

## Reach Devices Through Their Serial Consoles

The `lantronix.oob.console_path` inventory plugin builds hosts from the console cables in NetBox or Nautobot. Each host is a device on an SLC console port, and its address is that port's SSH port on the SLC. Your playbooks then reach the device's command line over its serial console, with no network path to the device.

It reads the console server details that [netbox-lantronix](https://github.com/Lantronix/netbox-lantronix) or [nautobot-app-ssot-lantronix](https://github.com/Lantronix/nautobot-app-ssot-lantronix) keeps current from Percepxion, so one of them must be installed.

```yaml
# console_path.yml, with NETBOX_URL and NETBOX_TOKEN in the environment
plugin: lantronix.oob.console_path
sites: [branch-12]
```

```yaml
# group_vars/console_paths.yml
ansible_user: "{{ vault_slc_user }}"                   # the SLC login
ansible_password: "{{ vault_slc_password }}"
console_path_username: "{{ vault_device_user }}"       # only if the device asks for a login
console_path_password: "{{ vault_device_password }}"
```

Before you use it:

- Turn on SSH for each console port on the SLC. It's off by default.
- Turn off **Show Lines on Connecting** for each console port, for example `set deviceport port 1-16 showlines disable`. With it on, the SLC replays recent console output to each new session, and an old error in that output stops the play.
- Use a device login that lands in privileged mode. If the device needs an enable password, also set `ansible_become: true`, `ansible_become_method: enable` and `ansible_become_password`.
- Record the SLC's SSH host keys for those ports and keep host key checking on, for example `ssh-keyscan -p 3014 slc-01.example.com`. Whoever can edit an SLC's address in NetBox or Nautobot decides where the SLC login is sent, and whoever can edit a console cable decides which device gets the `console_path` login. Limit who can edit both.
- Install the collection for each device's platform, such as `cisco.ios`.
- If the same devices are also in an inventory that reaches them over the network, set `host_name_suffix`, because this plugin sets `ansible_host` to the SLC.

Two playbooks use this inventory. Both run the console coverage gate first (see the `oob_coverage_gate` role):

| Playbook | What it does |
|---|---|
| `lantronix.oob.console_show_version` | Runs one `show` command on each device over its console. Reports and skips devices without a ready console path. Read only |
| `lantronix.oob.console_gated_change` | Changes devices one at a time over their consoles. Stops before any change if a device has no ready console path, or if the device that answers isn't the one the change is for. Verifies the change, and applies your rollback lines if the check fails |

```bash
ansible-playbook -i console_path.yml lantronix.oob.console_show_version -e target=edge-sw-01
ansible-playbook -i console_path.yml lantronix.oob.console_gated_change --check --diff -e @change.yml
```

The header of `playbooks/console_gated_change.yml` lists its settings and shows a complete `change.yml`. A serial line is slow: reading a large running configuration at 9600 baud takes minutes, so raise `ansible_command_timeout` (180 seconds by default here) if a device needs longer.

## Percepxion Project and Tenant Scoping

Percepxion takes the project from the account you sign in with. To work in several projects, use one inventory host per account. Two inventory variables narrow what the modules do:

```yaml
percepxion_tenant_id: "uuid-here"            # the organization; only for Project Admins
percepxion_project_tag: "MYSTQ_PT_<UUID>"    # limits percepxion_devices and percepxion_facts to one project
```

The project tag is the `project_tag` value that `percepxion_devices` returns for a device. The other modules don't use it.

## Contributing

Bug reports and pull requests welcome. Please open an issue before submitting a PR for significant changes.

See [CONTRIBUTING.md](https://github.com/Lantronix/ansible-collection-oob/blob/main/CONTRIBUTING.md) for development setup, coding standards, and commit conventions.

## Changelog

See [CHANGELOG.rst](https://github.com/Lantronix/ansible-collection-oob/blob/main/CHANGELOG.rst) for release history.

## Support

This collection is maintained by the Lantronix OOB product team.

**Red Hat Automation Hub users:** Open a support request via the [collection page on Automation Hub](https://console.redhat.com/ansible/automation-hub/repo/published/lantronix/oob) using the "Create issue" link. This ensures your request is routed through the appropriate Red Hat support channels.

**Community support:** Open an issue on [GitHub](https://github.com/Lantronix/ansible-collection-oob/issues). Pull requests are welcome, please open an issue before submitting a PR for significant changes.

**Product support:** Visit [https://www.lantronix.com/support/](https://www.lantronix.com/support/).

## License

Apache 2.0. See [LICENSE](https://github.com/Lantronix/ansible-collection-oob/blob/main/LICENSE) for details.
