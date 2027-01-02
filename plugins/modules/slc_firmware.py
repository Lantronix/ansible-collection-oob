#!/usr/bin/python
# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r"""
---
module: slc_firmware
short_description: Check firmware, start an update or choose the boot bank on SLC9000
version_added: "1.0.0"
author:
  - Lantronix Product Team (@lantronix)
description:
  - When C(state=check), returns current and alternate firmware versions, the
    result of the last update, and the status of an update in progress.
    Always C(changed=False).
  - When C(state=update), posts a firmware update request to the device. Always
    C(changed=True). The device downloads and installs the image asynchronously;
    poll C(state=check) to track progress.
  - When C(state=boot_bank), sets the bank that the device starts from at its next
    reboot. Use it to start a new version after an update, or to go back to the
    previous one. Always C(changed=True), because the device doesn't report which
    bank is set for the next reboot.
notes:
  - Firmware updates are non-idempotent. Running C(state=update) always triggers
    a new update job regardless of the currently installed version.
  - The device may reboot automatically after the update completes depending on
    firmware settings.
  - The device refuses an update while the next boot bank isn't the running one. After
    a successful update, the bank with the new version is the next boot bank.
options:
  state:
    description:
      - C(check) returns version and update status without making changes.
      - C(update) submits a firmware update request using C(url).
      - C(boot_bank) sets the next boot bank to O(boot_bank). Added in 1.9.0.
    type: str
    required: true
    choices: [check, update, boot_bank]
  boot_bank:
    description:
      - The bank to start from at the next reboot. Required when C(state=boot_bank).
      - C(current) is the running bank and C(alternate) the other one.
    type: str
    choices: ["1", "2", current, alternate]
    version_added: "1.9.0"
  gather_release:
    description:
      - Also look for a newer release on the Lantronix update site. The device needs internet access and DNS for this.
    type: bool
    default: false
    version_added: "1.9.0"
  gather_log:
    description: Also return the log of the last finished update.
    type: bool
    default: false
    version_added: "1.9.0"
  url:
    description: URL of the firmware image to install. Required when C(state=update).
    type: str
  md5_key:
    description: MD5 checksum string provided by Lantronix alongside the firmware download. Required when C(state=update).
    type: str
  reboot_after_update:
    description: Reboot the device automatically after the firmware image is written to the alternate bank.
    type: bool
    default: false
  description:
    description: Optional label stored in the firmware update job record.
    type: str
    default: ""
"""

EXAMPLES = r"""
- name: Check current firmware version
  lantronix.oob.slc_firmware:
    state: check
  register: result

- name: Show installed version
  debug:
    msg: "Firmware: {{ result.firmware.current_firmware_version }}"

- name: Trigger firmware update (no immediate reboot)
  lantronix.oob.slc_firmware:
    state: update
    url: "http://fileserver.example.com/firmware/slc9update-9.7.0.2R1.tgz"
    md5_key: "{{ vault_fw_md5_key }}"
    description: "Upgrade to 9.7.0.2R1"

- name: Start from the previous version at the next reboot
  lantronix.oob.slc_firmware:
    state: boot_bank
    boot_bank: alternate
"""

RETURN = r"""
firmware:
  description: Firmware version and update status information.
  returned: always
  type: dict
  contains:
    current_firmware_version:
      description: Version running on the active boot bank.
      type: str
      sample: 9.7.0.2R1
    alternate_firmware_version:
      description: Version installed on the alternate boot bank.
      type: str
      sample: 9.7.0.1R2
    active_bank:
      description: Which bank is currently active.
      type: str
      sample: bank1
    last_update_date:
      description: Date of the last firmware update (RFC 3339). Jan 1, 2000 when the firmware has never been updated.
      type: str
      sample: "2026-11-20T14:02:11Z"
      version_added: "1.7.0"
    last_update_result:
      description: Result of the last firmware update as the device reports it (for example C(SUCCESS) or C(error)), or C(null) when never updated.
      type: str
      sample: SUCCESS
      version_added: "1.7.0"
    update_status:
      description: Status of an update in progress (none, downloading, updating, completed, error, rebooting).
      type: str
      sample: none
    update_message:
      description: Messages the device reports for the update in progress.
      type: list
      elements: str
      version_added: "1.7.0"
    update_progress:
      description:
        - Update progress percentage. The device does not report progress, so this is C(0) unless a
          future firmware adds it. Kept for compatibility; use C(update_status).
      type: int
      sample: 0
release:
  description: The newest release on the Lantronix update site. The fields are empty when the device already runs it.
  returned: when O(gather_release) is true
  type: dict
  sample:
    up_to_date: false
    latest_version: 9.8.0.0R19
    latest_version_url: https://update.lantronix.com/SLC9000/released/slc9update-9.8.0.0R19.tgz
    latest_version_notes: https://update.lantronix.com/SLC9000/released/SLC9000_v9.8.0.0_relnotes.txt
log:
  description: Log of the last finished update.
  returned: when O(gather_log) is true
  type: str
next_boot_bank:
  description: The bank that the device starts from at its next reboot.
  returned: when O(state=boot_bank)
  type: str
  sample: bank1
"""

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import Connection
from ansible_collections.lantronix.oob.plugins.module_utils.slc9_client import SLC9Client
from ansible_collections.lantronix.oob.plugins.module_utils.common import AnsibleLantronixError


def main():
    module = AnsibleModule(
        argument_spec=dict(
            state=dict(type="str", required=True, choices=["check", "update", "boot_bank"]),
            boot_bank=dict(type="str", choices=["1", "2", "current", "alternate"]),
            gather_release=dict(type="bool", default=False),
            gather_log=dict(type="bool", default=False),
            url=dict(type="str"),
            md5_key=dict(type="str", no_log=True),
            reboot_after_update=dict(type="bool", default=False),
            description=dict(type="str", default=""),
        ),
        required_if=[("state", "update", ["url", "md5_key"]), ("state", "boot_bank", ["boot_bank"])],
        supports_check_mode=True,
    )

    connection = Connection(module._socket_path)
    client = SLC9Client(host=connection.get_option("host"), token=connection.get_token(),
                        verify_ssl=connection.get_verify(), renew=connection.renew_token)

    try:
        status = client.get_firmware_status()
        update_status = client.get_firmware_update_status()
        extra = {}
        if module.params["gather_release"]:
            extra["release"] = client.check_firmware_release()
        if module.params["gather_log"]:
            extra["log"] = client.get_firmware_log()
    except AnsibleLantronixError as exc:
        module.fail_json(msg=str(exc))

    message = update_status.get("message") or []
    if not isinstance(message, list):
        message = [str(message)]
    firmware_info = {
        "current_firmware_version": status.get("current_firmware_version", ""),
        "alternate_firmware_version": status.get("alternate_firmware_version", ""),
        "active_bank": "bank{0}".format(status.get("current_boot_bank", "")),
        "last_update_date": status.get("firmware_update_date", ""),
        "last_update_result": status.get("firmware_update_status", ""),
        "update_status": update_status.get("status", ""),
        "update_message": message,
        "update_progress": update_status.get("progress", 0),
    }

    if module.params["state"] == "check":
        module.exit_json(changed=False, firmware=firmware_info, **extra)
        return

    if module.params["state"] == "boot_bank":
        running = str(status.get("current_boot_bank") or "")
        bank = module.params["boot_bank"]
        if bank in ("current", "alternate"):
            if running not in ("1", "2"):
                module.fail_json(msg="The device doesn't report which bank it runs from. Set boot_bank to 1 or 2.")
            bank = running if bank == "current" else {"1": "2", "2": "1"}[running]
        if not module.check_mode:
            try:
                client.set_boot_bank(int(bank))
            except AnsibleLantronixError as exc:
                module.fail_json(msg=str(exc))
        module.exit_json(changed=True, firmware=firmware_info, next_boot_bank="bank{0}".format(bank), **extra)
        return

    if not module.check_mode:
        try:
            client.trigger_firmware_update(
                file_url=module.params["url"],
                md5_key=module.params["md5_key"],
                reboot_after_update=module.params["reboot_after_update"],
                description=module.params.get("description") or "",
            )
        except AnsibleLantronixError as exc:
            module.fail_json(msg=str(exc))

    module.exit_json(changed=True, firmware=firmware_info, **extra)


if __name__ == "__main__":
    main()
