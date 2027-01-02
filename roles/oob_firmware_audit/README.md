# oob_firmware_audit

Checks firmware compliance across a Percepxion smart group and optionally triggers upgrades for non-compliant devices.

## Requirements

- `lantronix.oob.percepxion_firmware` module
- Percepxion connection configured in inventory (`ansible_network_os: lantronix.oob.percepxion`)

## Role Variables

| Variable | Default | Description |
|---|---|---|
| `oob_firmware_audit_smart_group_id` | `""` | Percepxion smart group ID to audit. Required. |
| `oob_firmware_audit_target_version` | `""` | Target firmware version string (e.g. `9.8.0.0R19`). Required. |
| `oob_firmware_audit_remediate` | `false` | Set to `true` to roll the firmware out to the group when a device needs it. The file must be in your Percepxion content library. |

## Example Playbook

```yaml
- hosts: percepxion_platform
  gather_facts: false
  roles:
    - role: lantronix.oob.oob_firmware_audit
      vars:
        oob_firmware_audit_smart_group_id: 9975753e-eec5-4cfd-8aca-550128fa1730
        oob_firmware_audit_target_version: 9.8.0.0R19
        oob_firmware_audit_remediate: false
```
