# oob_user_management

Sets the password of the `sysadmin` account across SLC9000 devices.

The SLC9000 REST API manages only the `sysadmin` account. The role stops with a message, and changes nothing, if the list holds another user. For access through a directory (LDAP, RADIUS or TACACS+), use the `lantronix.oob.oob_slc_groups` role to keep the matching groups the same on every console manager.

## Requirements

- `lantronix.oob.slc_users` module
- SLC9000 connection configured in inventory (`ansible_network_os: lantronix.oob.slc9`)

## Role Variables

| Variable | Default | Description |
|---|---|---|
| `oob_user_management_users` | `[]` | One entry with `username: sysadmin` and its new `password`. |
| `oob_user_management_target_group` | `""` | Optional label for the target device group. Informational only. |

The password change always reports `changed`, because the API can't tell whether the password is already set. Change `ansible_password` for these hosts afterwards.

## Example Playbook

```yaml
- hosts: slc_devices
  gather_facts: false
  roles:
    - role: lantronix.oob.oob_user_management
      vars:
        oob_user_management_users:
          - username: sysadmin
            password: "{{ vault_new_sysadmin_password }}"
```
