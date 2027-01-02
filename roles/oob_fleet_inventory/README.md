# oob_fleet_inventory

Queries Percepxion for all managed devices and writes an Ansible inventory file.

For an inventory that is always current, use the `lantronix.oob.percepxion` inventory plugin. Use this role when you need a file.

The file holds only devices whose name consists of letters, digits, dots, dashes and underscores. The role reports how many it left out.

## Requirements

- `lantronix.oob.percepxion_devices` module
- Percepxion connection configured in inventory (`ansible_network_os: lantronix.oob.percepxion`)

## Role Variables

| Variable | Default | Description |
|---|---|---|
| `oob_fleet_inventory_output_path` | `oob-inventory.yml` next to the playbook | Path to write the generated inventory file. Only its owner can read it |
| `oob_fleet_inventory_search_string` | `""` | Optional device name filter |
| `oob_fleet_inventory_limit` | `500` | Maximum devices to fetch |

## Example Playbook

```yaml
- hosts: percepxion_platform
  gather_facts: false
  roles:
    - role: lantronix.oob.oob_fleet_inventory
      vars:
        oob_fleet_inventory_output_path: /etc/ansible/oob-inventory.yml
        oob_fleet_inventory_limit: 1000
```
