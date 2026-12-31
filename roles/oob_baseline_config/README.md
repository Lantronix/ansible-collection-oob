# oob_baseline_config

Enforces baseline hostname, NTP, and syslog configuration across SLC9000 devices.

## Requirements

- `lantronix.oob.slc_system` module
- `lantronix.oob.slc_config` module
- SLC9000 connection configured in inventory (`ansible_network_os: lantronix.oob.slc9`)

## Role Variables

| Variable | Default | Description |
|---|---|---|
| `oob_baseline_config_hostname` | `""` | Hostname to set on the device. Skipped if empty. |
| `oob_baseline_config_ntp_servers` | `[]` | Up to 6 NTP server addresses. The role turns NTP on, polls these servers, and sets them as local servers 1 to 6 in order. Skipped if empty. |
| `oob_baseline_config_syslog_host` | `""` | Syslog server address, set as syslog server 1. Skipped if empty. |

## Example Playbook

```yaml
- hosts: slc_devices
  gather_facts: false
  roles:
    - role: lantronix.oob.oob_baseline_config
      vars:
        oob_baseline_config_hostname: dc1-slc9k-01
        oob_baseline_config_ntp_servers:
          - 192.0.2.10
          - 192.0.2.11
        oob_baseline_config_syslog_host: 192.0.2.50
```
