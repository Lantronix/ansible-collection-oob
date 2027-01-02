=========
Changelog
=========

.. contents:: Topics

v1.9.1
======

Release Summary
---------------

Packaging fix. Modules, roles and playbooks are the same as in 1.9.0.

Bugfixes
--------

- The sanity ignore files no longer list two test scripts that aren't in the
  package, so ``ansible-test sanity`` passes on the installed collection.

v1.9.0
======

Release Summary
---------------

A full check against SLC9000 firmware 9.8.0.0R19 and Percepxion 6.14, with a
security review. Several modules, roles and playbooks reported success without
doing what they said. Upgrade before you use ``slc_system``,
``percepxion_import_devices``, ``percepxion_firmware``, ``percepxion_jobs`` or
``lockdown.yml`` again.

New in this version: a module for SLC9000 settings such as LDAP, TACACS+, SNMPv3,
syslog and SSH, a search for held console ports across the fleet, a staged firmware
upgrade, and an access review.

New Playbooks
-------------

- ``slc/slc_firmware_upgrade.yml`` - Upgrade SLC9000 firmware in batches. Backs up
  each device, installs on the other boot bank, checks the device after the reboot
  and goes back to the previous version when a check fails.
- ``combo/access_review.yml`` - Write who has access to your SLCs and Percepxion to
  CSV files for a periodic review: accounts, rights, sign-in settings and sessions,
  with the audit logs for the period.
- ``slc/slc_settings.yml`` - Enforce one set of settings on your SLC9000 devices.
- ``percepxion/percepxion_ports.yml`` - Report the console ports that wait for a
  review.

Minor Changes
-------------

- ``lantronix.oob.slc_firmware``: ``state=boot_bank`` sets the bank for the next
  reboot. ``gather_release`` looks for a newer release, and ``gather_log`` returns
  the log of the last update.
- ``lantronix.oob.slc_users``: ``gather_local_users`` lists every local user with
  its group, rights and ports, without the password hashes.
- ``lantronix.oob.percepxion_users``: ``state=query`` lists the accounts.
- ``lantronix.oob.percepxion_import_devices``: ``telemetry`` waits for the devices to
  connect and turns on their telemetry, which Percepxion leaves off for a new device.
  The task fails, and says what to do, when a device doesn't connect. The module also
  warns when a device ends up in no organization, because an SLC then sends no
  telemetry.
- ``lantronix.oob.percepxion_telemetry``: ``state=enabled`` and ``state=disabled``
  choose the telemetry that Percepxion collects from a device, and ``interval`` how
  often.
- ``lantronix.oob.percepxion_jobs``: sends a CLI command to devices as a job
  (``command``, ``device_ids``, ``description``), and ``state=query`` returns the
  state and the output of the job on each device.
- ``lantronix.oob.percepxion_firmware``: refuses a downgrade, and returns
  ``unknown_devices``.
- ``lantronix.oob.percepxion_devices``: reads more than one page, and warns when
  more devices match than it returns.
- Modules sign in again when an SLC or Percepxion ended the session during a play.
- ``ansible_httpapi_ca_path`` is used for SLC and Percepxion connections.
- ``lockdown.yml``: checks its confirmation, allowlist and target groups before it
  changes anything, works with ``--check``, and still locks down the SLCs when
  Percepxion can't be reached. An SLC session that can't be ended no longer keeps
  the access methods on. The run still fails in both cases. Its notes now say that
  one run covers one Percepxion organization.

Upgrade Notes
-------------

- ``lantronix.oob.percepxion_jobs``: ``job_type`` takes only ``command``. No other
  value ever created a job.
- ``lantronix.oob.percepxion_config``: ``content_type`` takes ``config``,
  ``template``, ``certificate`` and ``other``. Percepxion never accepted ``script``,
  and the module can't upload a certificate.
- ``lantronix.oob.percepxion_projects``: fails when the device is in another project
  than ``project_tag``, instead of reporting a change that Percepxion can't make.
- ``lantronix.oob.percepxion_projects``: ``state=absent`` removes the device from its
  organization and the project. With an organization set, it used to remove the device
  from the organization only, and failed without one.
- ``lantronix.oob.percepxion_import_devices`` and ``lantronix.oob.percepxion_users``:
  return ``unchanged`` instead of ``skipped``. Ansible took that name for its own
  status, showed the whole task as skipped, and ran no handlers.
- ``lantronix.oob.slc_config``: fails for every command the SLC doesn't confirm. It
  used to recognize only some refusals.
- ``lockdown.yml``: targets the ``percepxion_platform`` group or host, as all other
  playbooks do.
- ``oob_fleet_inventory`` role: writes ``oob-inventory.yml`` next to the playbook,
  readable only by its owner, instead of ``/tmp/oob-inventory.yml``.
- ``slc/slc_network.yml``, ``slc/slc_system.yml`` and
  ``combo/day1_slc_onboarding.yml``: the address, hostname and description have no
  default values. Without your own values they used to set example values, and
  could cut off the device.

Security Fixes
--------------

- ``oob_fleet_inventory`` role: a device name or ID from Percepxion could carry a
  template that ran on the control node when the generated inventory was used.
- ``lantronix.oob.slc_groups`` and ``lantronix.oob.percepxion_slc_groups``: with
  ``state=absent``, an empty or refused answer from the SLC counted as "the group
  is gone", so access stayed in place. It's now an error.
- ``lantronix.oob.slc_groups``, ``lantronix.oob.percepxion_slc_groups`` and
  ``lantronix.oob.slc_network``: a value with a space or line break could add other
  settings to the command. Such values are refused.
- ``lantronix.oob.percepxion_users``: ``all_except`` read only the first 1,000
  accounts, and suspended the account it ran with when that account signed in with
  its email address.
- All connections refuse redirects, so a session token or password never goes to
  another host.
- ``lockdown.yml`` put the SLC session token into the task output and system log.
- ``lantronix.oob.percepxion_config``: ``data`` no longer appears in the output or log.
- ``examples/inventory.yml`` turned off certificate verification for the SLC.

Bugfixes
--------

- ``lantronix.oob.slc_system``: setting only the hostname erased the site tag and
  the other way round, and a change was reported as done when the SLC didn't save it.
- ``lantronix.oob`` SLC modules: an error that the SLC reports inside a successful
  answer counted as success. ``slc_config`` could return an empty backup, and
  ``slc_system`` a reboot that never happened.
- ``lantronix.oob.slc_network``: changing the address of the interface in use ended
  in a Python error.
- ``lantronix.oob.slc_managed_devices``: the device on the port with the highest
  number was missing.
- ``lantronix.oob.slc_device_ports``: ``held_only`` returned no ports, instead of an
  error, when discovery had no states to report and one port had discovery off.
- ``lantronix.oob.percepxion_import_devices``: devices were never imported. The
  module now imports a device the way the Import Device screen in Percepxion does.
  A device without ``serial_num`` was skipped as already registered, and so was a
  device whose serial number was part of another device's.
- ``lantronix.oob.percepxion_firmware``: reported every group as compliant and never
  started an update. It now compares the version each device reports, and rolls out
  the firmware file from your Percepxion content library.
- ``lantronix.oob.percepxion_jobs``: never found an existing job.
- ``lantronix.oob.percepxion_audit_logs``: ignored ``start_time`` and ``end_time``,
  and returned no user entries.
- ``lantronix.oob.percepxion_smart_groups``: a task with only a name replaced the
  group with an empty one, ``device_ids`` had no effect, and ``group_id`` was missing
  for a group that already existed.
- ``lantronix.oob.percepxion_projects``: reported a change for a device that stayed
  where it was, and success for a device that doesn't exist.
- ``lantronix.oob.percepxion_config``: looked at the first 100 files only and could
  replace or delete a file of another type with the same name.
- ``lantronix.oob.percepxion_device_tags``: ``state=absent`` with an empty
  ``device_ids`` list deleted the tag. Assigning a tag failed when one of the
  devices already had it, and so did unassigning it from a device without it.
- ``lantronix.oob.percepxion_event_rules``: a new rule without a target was accepted,
  and a difference in the conditions or actions of an existing rule was not reported.
  Percepxion refused every notification action, which left a rule that notified no
  one. Run the task again to add the actions to such a rule. ``reminder_interval``
  takes 1 to 10000 minutes, as Percepxion does.
- ``lantronix.oob.percepxion_slc_groups``: one failed result check counted against
  every running job.
- ``project_tag`` had no effect. It now limits ``percepxion_devices`` and
  ``percepxion_facts``, and the other modules say that they don't use it.
- Percepxion modules could fail with "Invalid token" when the connection and the
  modules ran with different versions of the Python ``requests`` library.
- ``lantronix.oob.percepxion_events``: a device without an ID stopped the event
  source. The ``percepxion_console_events`` rulebook runs one playbook per port
  after a burst of changes.
- ``combo/new_device_fleet_onboarding.yml``: reported all devices on the target
  firmware without checking any, and made a smart group that matched no devices.
- ``combo/netbox_sync.yml``: wrote the text ``null`` as the description of ports
  without a device.
- ``combo/security_audit.yml`` skipped Percepxion with the README inventory.
  ``combo/fleet_health_snapshot.yml`` and ``percepxion/percepxion_facts.yml`` always
  showed 0 devices. ``combo/incident_response_oob.yml`` confirmed a console path with
  no device found. ``slc/slc_firmware.yml`` always showed ``unknown``. The list
  operations of ``percepxion_device_tags.yml`` and ``percepxion_event_rules.yml``
  showed the wrong result.

New Modules
-----------

- ``lantronix.oob.percepxion_ports`` - Find console ports across the fleet, with
  their discovery state. Requires Percepxion 6.13 or later.
- ``lantronix.oob.slc_sessions`` - List or end user sessions on an SLC9000.
- ``lantronix.oob.slc_settings`` - Read and enforce settings on an SLC9000.

v1.8.0
======

Release Summary
---------------

Reach and change devices through their SLC serial consoles, with the console
cables in NetBox or Nautobot as the inventory. Checked against SLC9000 firmware
9.8.0.0R19, with fixes for roles, playbooks and modules that did not do what they
reported.

New Plugins
-----------

Inventory
~~~~~~~~~

- ``lantronix.oob.console_path`` - Reach devices through their SLC console ports,
  from NetBox or Nautobot console cables.

New Modules
-----------

- ``lantronix.oob.slc_tpm_info`` - Read the security chip (TPM) state of an SLC9000.
  Requires SLC9000 firmware 9.8.0.0 or later.

New Playbooks
-------------

- ``lantronix.oob.console_show_version`` - Read a device's version, or run another
  show command, over its serial console.
- ``lantronix.oob.console_gated_change`` - Change a device over its serial console,
  only on a ready console path, with a check of the device's hostname, a verify
  step and a rollback.

Minor Changes
-------------

- ``lantronix.oob.oob_coverage_gate``: when NetBox refuses to start the gate
  script, the error now includes NetBox's reason.
- ``lantronix.oob.oob_coverage_gate``: the error and the documentation name the
  permission to view jobs, which NetBox 4.7.4 and later require to read the
  gate's result.
- ``lantronix.oob.slc_device_ports``: new ``held_only`` option returns the ports
  that serial discovery holds in Quarantine or Error. Requires SLC9000 firmware
  9.8.0.0 or later. The return values describe the discovery fields.
- ``lantronix.oob.slc_config``: ``action=batch`` now fails when the device refuses
  a command, and lists it in ``failed_commands``. Before, the module reported
  success, because the device does. The documentation says that ``action=save`` has
  no effect: the SLC stores each change as it is applied.
- README: the installation section covers the Red Hat Ansible Automation Hub server
  settings and API token.
- Documentation names SLC9000 firmware 9.7.0.2R1 as the minimum supported version.
- Documentation states that discovery states, used by the ``states`` watch of
  ``lantronix.oob.percepxion_events`` and by the default ready states of
  ``lantronix.oob.oob_coverage_gate``, require SLC9000 firmware 9.8.0.0 or later.

Bugfixes
--------

- ``lantronix.oob.oob_baseline_config`` role: NTP and syslog were never configured.
  The role sent commands the SLC does not have, and reported success. It now turns on
  NTP with up to 6 servers and sets syslog server 1. The
  ``combo/day1_slc_onboarding.yml``, ``slc/slc_config.yml`` and
  ``percepxion/percepxion_config.yml`` playbooks had the same commands.
- ``lantronix.oob.oob_user_management`` role: failed on every run, because it passed
  options that ``slc_users`` does not have. It now sets the ``sysadmin`` password, the
  only local account the REST API manages, and stops with a message for other users.
- ``lantronix.oob.lockdown`` playbook: ended no SLC sessions, because it read the
  session list under the wrong name, and its command to turn off the web UI did not
  exist. It now ends web, web terminal and REST API sessions, except those of
  allowlisted users and of the account that runs it. The web UI stays on unless you
  add ``admin web server disable``; the playbook explains the effect on the REST API.
- ``lantronix.oob.slc_device_ports``: ``port_id`` matched no port, and
  ``connections`` was always empty. The module also failed on firmware 9.8.0.0 while a
  port was in Quarantine, because the device then returns invalid JSON.
- ``lantronix.oob.percepxion_telemetry``: ``stats`` was always empty, and history for
  ``cpu``, ``memory`` and ``temperature`` had no values. The module now returns the values
  of the telemetry items turned on for the device, also by item name and per device port,
  and warns about a metric without a value. The ``percepxion/percepxion_telemetry.yml`` and
  ``combo/fleet_health_snapshot.yml`` playbooks showed no telemetry for the same reason.
- ``lantronix.oob.slc_firmware``: failed while a firmware update was running, and
  after it until the unit restarted, because the device returns invalid JSON then.
- README and guides: corrected examples that used options, return values and variables
  that do not exist.
- ``lantronix.oob.oob_coverage_gate``: reading the gate's report failed on
  ansible-core before 2.19.

v1.7.0
======

Release Summary
---------------

Fixes for current SLC9000 firmware and Percepxion SaaS, plus two deprecations.

Minor Changes
-------------

- ``lantronix.oob.slc_network``: reads the interface mode from the running
  configuration and applies changes as ``set network port`` commands, so a
  DHCP interface can be given a static address in one step and an interface
  can be returned to DHCP. Static mode now requires ``ipv4_address`` and
  ``netmask``. New return values ``previous`` and ``commands``.
- ``lantronix.oob.slc_config``: ``action=batch`` warns about lines that
  current SLC firmware rejects in a batch (anything other than ``set``
  commands and the ``admin banner``, ``events``, ``ftp``, ``site``,
  ``system``, ``web`` and ``connect global`` commands) and returns them in
  ``unsupported_commands``. The documentation describes the per-command output
  current firmware returns.
- ``lantronix.oob.slc_firmware``: new return values ``last_update_date``,
  ``last_update_result`` and ``update_message``.
- Module utilities: a 404 from the SLC or Percepxion API raises
  ``AnsibleLantronixNotFoundError``, a subclass of ``AnsibleLantronixError``,
  so existing error handling is unchanged.

Deprecated Features
-------------------

- ``lantronix.oob.slc_config``: ``action=compare`` is deprecated and will be
  removed in 2.0.0. SLC9000 firmware does not serve ``GET /config/compare``;
  the action now fails with a message saying so.
- ``lantronix.oob.slc_managed_devices``: ``filter_status`` is deprecated and
  will be removed in 2.0.0. Device records carry no status field, so the
  filter never matched; the module now warns when it is set.

Bugfixes
--------

- ``lantronix.oob.slc_config`` ``action=batch`` (and ``slc_network``, which
  uses it): on SLC9000 9.7.0.2 the request never returned and timed out,
  because the device read only the first part of a request whose headers and
  body arrived in separate writes. The batch request is now sent in a single
  write.
- ``lantronix.oob.slc_firmware``: ``state=check`` failed with a 404 on current
  firmware because it read ``/firmware/status``. It now reads
  ``/firmware/version`` and falls back to the old path only on a 404.
- ``lantronix.oob.slc_network``: setting a static address on an interface in
  DHCP mode failed, and ``dhcp: true`` did not switch an interface to DHCP.
  An interface's DHCP lease was also read as a static address.
- ``lantronix.oob.percepxion_users``: creating a user on Percepxion SaaS, which
  doesn't create accounts through the API, failed with a bare 404. It now
  fails with a message to invite the user from the Percepxion web UI.
- Documentation, examples and playbooks name ``api.percepxion.ai`` as the
  Percepxion host. ``playbooks/slc/slc_managed_devices.yml`` filters on device
  type instead of the deprecated ``filter_status``.

v1.6.0
======

Release Summary
---------------

Keeps NetBox and Nautobot console cables current from Percepxion events.

Minor Changes
-------------

- ``lantronix.oob.percepxion_events`` event source: new ``states`` watch emits
  ``percepxion.port.state_changed`` when an SLC console port's discovery state
  changes, with ``data.port``, ``data.state``, ``data.previous_state`` and
  ``data.attached_device``. Entering the short ``Identifying`` state is not
  reported, and neither is a return from it to the same ``Unidentified`` or
  ``Unknown`` state. A port with an attached-device change in the same poll
  gets only the ``percepxion.port.attached_changed`` event.
- New ``lantronix.oob.percepxion_cable_sync`` rulebook and
  ``lantronix.oob.eda_cable_sync`` playbook. When an SLC's status, attached
  devices or port states change, the playbook asks NetBox to sync only that
  console server (netbox-lantronix 0.10.0 or later) and starts the
  ``Percepxion to Nautobot`` job in Nautobot (nautobot-app-ssot-lantronix)
  unless a run is already queued or running. Changes on one SLC within 30
  seconds trigger one run.

v1.5.1
======

Release Summary
---------------

Documentation release for the console coverage gate role.

Minor Changes
-------------

- ``lantronix.oob.oob_coverage_gate`` role: the README now says where the
  console coverage gate comes from. It ships as the ``ConsoleCoverageGate``
  script in the netbox-lantronix NetBox plugin (0.7.0 and later) and as the
  ``AOOB console coverage gate`` job in the nautobot-app-ssot-lantronix
  Nautobot app (0.5.0 and later). It also lists the console cabling the gate
  reads.

v1.5.0
======

Release Summary
---------------

Adds fleet management of SLC custom user groups through Percepxion, and SSH CLI access to SLC 8000, SLC9000 and EMG console managers.

New Modules
-----------

- ``lantronix.oob.percepxion_slc_groups`` - Keep custom user groups identical
  on SLC console managers across the fleet through Percepxion. Sets ports and
  exact rights per group, works out what ``ALL`` means on each model, leaves
  out rights a model does not support, verifies the result, and revokes a group
  by removing its rights and renaming it. Waits for slow sites with a
  configurable per-step timeout.
- ``lantronix.oob.slc_groups`` - Same group management over an SSH CLI session to
  SLC 8000, SLC9000 and EMG console managers, using the new ``lantronix.oob.slc``
  connection plugins. Takes the same ``groups`` definition, deletes groups
  directly, and runs in seconds per console manager.

New Plugins
-----------

Cliconf
~~~~~~~

- ``lantronix.oob.slc`` - CLI interface for Lantronix SLC and EMG console managers over SSH.

Inventory
~~~~~~~~~

- ``lantronix.oob.percepxion`` - Build an inventory of Lantronix devices from Percepxion, grouped by console manager family.

Terminal
~~~~~~~~

- ``lantronix.oob.slc`` - Prompt and error detection for Lantronix SLC and EMG console managers over SSH.

New Roles
---------

- ``lantronix.oob.oob_slc_groups`` - Keep custom user groups identical on SLC and EMG console managers, choosing SSH or Percepxion per host.

Minor Changes
-------------

- Percepxion API client: requests can take a timeout, and connection errors are
  reported as module failures instead of tracebacks.

v1.4.3
======

Release Summary
---------------

Bugfix release for the Event-Driven Ansible event source.

Bugfixes
--------

- ``lantronix.oob.percepxion_events`` event source: a console port whose status
  is Disconnected now reports nothing attached, even while the SLC still keeps
  its managed device record. Pulling a console cable now emits
  ``percepxion.port.attached_changed`` with ``change: detached``, and
  reconnecting it emits ``change: attached``.

v1.4.2
======

Release Summary
---------------

Security release for the Event-Driven Ansible event source.

Security Fixes
--------------

- ``lantronix.oob.percepxion_events`` event source: break up Jinja delimiters
  (``{{``, ``{%``, ``{#`` and their closing pairs) in every string of an
  emitted event. Event data reaches triggered playbooks as extra vars, which
  Ansible templates, and some fields (for example the hostname of a
  console-attached device) come from text the device itself supplies.
  Upgrade if your rulebooks pass Percepxion events to playbooks.

v1.4.1
======

Release Summary
---------------

Maintenance release: code-quality fixes to the Event-Driven Ansible event source, no behavior changes.

Bugfixes
--------

- ``lantronix.oob.percepxion_events`` event source: chain the original
  exception when a request fails or returns non-JSON, log transient poll
  failures through Python logging instead of printing them, and add
  docstrings and type hints. Rulebook options and events are unchanged.

v1.4.0
======

Release Summary
---------------

Event-Driven Ansible: an event source that turns Percepxion device status and
console port changes into rulebook events, with an example rulebook. A
console coverage gate role that stops a change when the devices it touches
have no ready out-of-band console path.

Minor Changes
-------------

- New ``lantronix.oob.percepxion_events`` Event-Driven Ansible event source.
  Polls Percepxion and emits ``percepxion.device.status_changed`` when a
  managed device's connection status changes and
  ``percepxion.port.attached_changed`` when the device attached to an SLC
  console port appears, changes, or goes away. Options cover the poll
  interval, request pacing, device search, which changes to watch, which
  devices' ports to read, and whether to emit the initial state.
- New ``lantronix.oob.percepxion_console_events`` rulebook and the read-only
  ``lantronix.oob.eda_device_offline`` and ``lantronix.oob.eda_port_attached``
  playbooks it calls.
- New ``lantronix.oob.oob_coverage_gate`` role. Runs the console coverage
  gate (NetBox script or Nautobot job) for the hosts in a play and fails the
  play when any of them has no console cable to a Percepxion-managed SLC
  port in a ready state, or is not found in the source of truth. Runs once on
  the control node, changes nothing, and runs in check mode.

v1.3.0
======

Release Summary
---------------

NetBox integration: a reference playbook that keeps NetBox current with SLC 9000
devices, their console ports, and the SLC and EMG fleet managed by Percepxion.

Minor Changes
-------------

- New ``playbooks/combo/netbox_sync.yml`` reference playbook. Prepares NetBox
  with a ``lantronix_itmgos`` platform (matches the Netmiko device type), a
  config context carrying ``lantronix.oob`` connection settings for SLC 9000
  device types (for use with the ``netbox.netbox.nb_inventory`` plugin), a
  ``percepxion_device_id`` custom field, and SSH and web UI launch links on
  console server ports. Syncs SLC 9000 devices (device type derived from the
  installed I/O modules, serial number, optional primary IP) and writes each
  serial port's configured name and attached device to the matching NetBox
  console server port. Records Percepxion-managed SLC and EMG devices with
  their serial number and Percepxion device ID without changing the device
  type of existing NetBox records. ``netbox.netbox`` >= 3.21.0 is now a
  collection dependency; its Python requirements are needed only for this
  playbook.

v1.2.0
======

Release Summary
---------------

Bulk user suspend/resume and an incident-lockdown playbook, plus the
certification-hygiene changes requested in Red Hat's review of v1.1.0 and CI
hardening.

Minor Changes
-------------

- ``percepxion_users`` - new ``usernames`` option suspends or resumes a list
  of accounts with a single API call; entries may be usernames or email
  addresses. New ``all_except`` option suspends every account except an
  allowlist (the operator's own account is always protected). ``username`` is
  now optional; exactly one of ``username``, ``usernames``, or ``all_except``
  is required. Bulk calls return ``users`` (changed) and ``skipped`` (already in
  the requested state).
- ``playbooks/percepxion/lockdown.yml`` (per-user loop, added in 1.1.0) is replaced
  by ``playbooks/percepxion/percepxion_users.yml``, which uses the new bulk
  ``usernames`` option.
- New ``playbooks/lockdown.yml`` reference playbook: suspends Percepxion users
  outside an allowlist, then terminates non-allowlisted sessions and disables
  selected access methods on each SLC 9000. Requires explicit confirmation
  (``-e confirm_lockdown=LOCKDOWN``).
- README - Installation section now follows the Red Hat certified-collection
  template (install from Automation Hub, requirements file, version pinning,
  upgrade). Removed the ``pip install requests`` instruction; execution
  environments built with ``ansible-builder`` resolve ``requirements.txt``
  automatically.
- ``.ansible-lint`` - exclude only ``tests/integration`` and ``tests/unit``
  (previously all of ``tests/``) so sanity ignore files are linted; added
  ``no-log-password`` to ``warn_list`` per Red Hat guidance.
- ``tests/config.yml`` - declares ``python_requires`` (Python 3.9+).
- ``percepxion_aoob_session`` - shortened the deprecation message.
- ``slc_managed_devices`` - documentation sample IP now uses the RFC 5737
  documentation range.

v1.1.0
======

Release Summary
---------------

Adds event-rule and device-tag management, restores and extends user
management with suspend/resume, and corrects the ``percepxion_aoob_session``
deprecation rationale. All new request/response shapes were verified live
against Percepxion 6.13 on 2026-08-27.

Minor Changes
-------------

- ``percepxion_client``: added event rule, action, idle-connection, and
  device-tag methods; added ``set_users_enabled`` (bulk suspend/resume via
  ``PUT /v1/user``) and ``delete_users`` (bulk ``DELETE /v1/user``); fixed
  ``search_users`` to send the ``offset``/``sort``/``order`` fields that
  ``POST /v2/user/search`` requires in 6.13.
- ``percepxion_users``: removed the deprecation and added ``state: suspended``
  and ``state: enabled``, idempotent against each user's ``enabled`` flag.
  Delete now uses the bulk ``DELETE /v1/user`` endpoint.
- Added playbooks ``percepxion_event_rules.yml``, ``percepxion_device_tags.yml``,
  and ``lockdown.yml`` (bulk suspend/restore of user access).

New Modules
-----------

- ``percepxion_event_rules`` - create, update, delete, and list Percepxion
  event rules, and attach email/SMS notification actions.
- ``percepxion_device_tags`` - create and delete device tags and assign or
  unassign them to devices.

Bugfixes
--------

- ``percepxion_aoob_session``: corrected the deprecation rationale (module
  DOCUMENTATION, runtime ``deprecate()`` string, and ``meta/runtime.yml``).
  The connect/disconnect endpoints exist server-side but are device-token
  authenticated, so they return 401 with user credentials; the prior text
  said the endpoints were absent from the specification.
- ``galaxy.yml`` ``build_ignore``: the ``venv/`` entry (trailing slash) never
  matched, so a local ``venv/`` would be bundled into the built collection
  tarball (observed at ~54 MB). Replaced with ``venv`` + ``venv/*`` (and added
  ``.venv/*``, ``dist``, ``dist/*``); the tarball builds at ~130 KB.

v1.0.22
=======

Release Summary
---------------

Bugfix release: ``slc_config`` (action ``batch``) no longer reports a false
``changed: true`` when a command fails to apply and the connection happens to
drop for another reason. Also surfaces the raw API response from ``batch``
so command output reaches the playbook, and documents that ``batch``
commands are unfiltered by design.

Minor Changes
-------------

- ``slc_config`` - The ``batch`` action now returns the API response as a new
  ``result`` field instead of discarding it. ``result.message`` may include
  command output for commands the device returns text for (for example
  ``show`` commands).
- ``slc_config`` - Documented that ``commands`` passed to ``batch`` are not
  filtered or validated by this module, including disruptive commands such
  as ``reload``, ``factory-reset``, or ``erase startup-config``. This is
  deliberate: a playbook's ``commands`` list is already reviewed and
  version-controlled before it runs. Use ``--check`` to preview which tasks
  would run ``batch`` without applying anything.

Bugfixes
--------

- ``slc9_client`` - ``post_config_batch`` no longer assumes success whenever
  the connection drops after a ``POST /config/batch``. R21 legitimately drops
  the connection after commands that trigger a service restart, but the same
  symptom also occurs on a genuine failure or timeout. The client now
  re-fetches the running configuration via ``get_config_commands`` and
  confirms the submitted commands are present before reporting success;
  otherwise it raises so the task fails instead of silently reporting
  ``changed: true`` for a command that never applied.

v1.0.21
=======

Release Summary
---------------

R21 firmware compatibility fixes and a breaking rename in ``percepxion_import_devices``
to match the Percepxion v1 API field names. Minimum tested firmware: SLC9000 9.7.0.0R21.

Breaking Changes
----------------

- ``percepxion_import_devices`` - Parameters renamed to match Percepxion v1 API.
  ``device_id`` (previously: hardware serial number) is renamed to ``serial_num``.
  ``device_key`` (previously: 32-char Percepxion device ID) is renamed to ``device_id``.
  A new optional ``device_key`` parameter is added for the device callhome auth key
  (leave blank for manual imports; the device supplies this automatically).
  Update existing playbooks: change ``device_id: "SN123"`` to ``serial_num: "SN123"``
  and ``device_key: "abc..."`` to ``device_id: "abc..."``.

Bugfixes
--------

- ``common`` - Added ``AnsibleLantronixServerError`` as a subclass of
  ``AnsibleLantronixError`` for 5xx HTTP responses, enabling callers to tolerate
  partial endpoint failures without failing the entire play.
- ``slc_facts`` - Added ``_safe_get`` wrapper so individual endpoint 5xx errors emit
  a warning and return empty data rather than failing the play.
- ``slc9_client`` - ``post_config_batch`` now sends commands as a newline-separated
  string instead of a JSON array, fixing ``INVALID_JSON`` errors on SLC9000 R21.
- ``slc9_client`` - ``set_system_identity`` now fetches current identity before
  patching and includes required R21 fields (``rack_row``, ``rack_cluster``, ``rack``).
  Also detects HTTP 200 responses with body-embedded error status.
- ``slc9_client`` - Write operations now use ``requests.Session`` transport;
  ``_raw_write`` raw TLS socket workaround removed. Minimum tested firmware: R21.

v1.0.20
=======

Release Summary
---------------

Playbook correctness release. Removes two deprecated-module playbooks
(``percepxion_aoob_session.yml``, ``percepxion_users.yml``), strips deprecated
``percepxion_aoob_session`` calls from the incident response combo playbook,
corrects the device import field schema in the fleet onboarding combo playbook,
and fixes two runtime bugs where ``ansible.builtin.debug`` ``var:`` received a
Jinja2 expression instead of a plain variable name.

Bugfixes
--------

- ``playbooks/percepxion/percepxion_aoob_session.yml``: removed (entire file
  calls the ``percepxion_aoob_session`` module deprecated in v1.0.18).
- ``playbooks/percepxion/percepxion_users.yml``: removed (entire file calls
  the ``percepxion_users`` module deprecated in v1.0.18).
- ``playbooks/combo/incident_response_oob.yml``: removed Phase 2 (open
  session) and Phase 3 (close session) task blocks, which called the
  deprecated ``percepxion_aoob_session`` module. Playbook is now scoped to
  OOB path verification only; operators are directed to the Percepxion web UI
  for AOOB terminal sessions.
- ``playbooks/combo/new_device_fleet_onboarding.yml``: corrected the example
  ``devices`` list from pre-v1.0.18 field names (``serial``, ``mac``,
  ``model``) to the current schema (``device_id``, ``device_key``,
  ``device_name``, ``device_description``).
- ``playbooks/percepxion/percepxion_jobs.yml``: fixed ``ansible.builtin.debug``
  task using ``var:`` with a Jinja2 expression (``"{{ operation + '_result' }}"``).
  The ``var:`` parameter accepts a plain variable name only; replaced with
  ``msg: "{{ vars[operation + '_result'] | default({}) }}"``.
- ``playbooks/percepxion/percepxion_smart_groups.yml``: fixed
  ``ansible.builtin.debug`` task using ``var:`` with a Jinja2 ternary
  expression. Replaced with ``msg:`` using ``vars[...]`` dynamic lookup.

v1.0.19
=======

Release Summary
---------------

Lint cleanup release. Fixes ansible-lint ``name[template]`` violations across
11 task names in 7 playbooks, moves the example inventory template from
``playbooks/`` to ``examples/`` to resolve a false-positive syntax-check error
from ansible-lint, and updates the README module count and table to reflect
the two modules deprecated in v1.0.18.

Minor Changes
-------------

- ``examples/inventory.yml``: moved from ``playbooks/inventory.yml`` to
  eliminate an ansible-lint ``syntax-check`` false positive (ansible-lint
  treats all files in ``playbooks/`` as playbooks).
- Playbooks: fixed ``name[template]`` ansible-lint violations in
  ``day1_slc_onboarding.yml``, ``new_device_fleet_onboarding.yml``,
  ``percepxion_audit_logs.yml``, ``percepxion_import_devices.yml``,
  ``percepxion_projects.yml``, ``percepxion_smart_groups.yml``,
  ``slc_device_ports.yml``, and ``slc_managed_devices.yml``. Task names
  with Jinja2 templates now place the template at the end of the name string.
- ``README.md``: corrected module count from 20 to 18 active; marked
  ``percepxion_users`` and ``percepxion_aoob_session`` as deprecated in the
  module table.

v1.0.18
=======

Release Summary
---------------

Bugfix and deprecation release. Fixes the ``percepxion_import_devices`` device
field names introduced in v1.0.17, corrects the log download API field name in
``percepxion_audit_logs``, updates the unit test fixture for
``percepxion_import_devices`` to use correct field names, and deprecates
``percepxion_aoob_session`` and ``percepxion_users`` whose underlying API
endpoints are not present in the Percepxion 6.12 specification.

Bugfixes
--------

- ``lantronix.oob.percepxion_import_devices``: the module's
  ``argument_spec`` and ``DOCUMENTATION`` declared ``serial``, ``mac``, and
  ``model`` as the per-device suboption keys. The Percepxion
  ``DeviceRegisterRequest`` schema requires ``device_id`` (serial number),
  ``device_key`` (32-character device identifier), ``device_name``, and
  optionally ``device_description``. Any playbook that called
  ``register_device`` (not the idempotency skip path) would fail with an
  API 400. Fixed field names throughout the module, playbook, and unit test
  fixture.
- ``lantronix.oob.percepxion_audit_logs``: ``download_device_log`` sent
  ``log_type: "access"`` in the request body. The Percepxion 6.12
  ``DeviceLogDownloadRequest`` schema uses ``log_level`` (enum: ``info``).
  Fixed the client method signature, the caller in ``percepxion_audit_logs``,
  and the corresponding unit test assertion.

Deprecated Features
-------------------

- ``lantronix.oob.percepxion_aoob_session``: deprecated. The session
  management endpoints (``/v3/device/connect``, ``/v3/device/disconnect``)
  are not present in the Percepxion 6.12 API specification. The Percepxion
  Connect feature is browser-based and cannot be managed programmatically
  via these endpoints. The module will be removed in version 2.0.0. Use
  the Percepxion web interface to initiate AOOB terminal sessions.
- ``lantronix.oob.percepxion_users``: deprecated. The user management
  endpoints (``/v2/user/search``, ``/v2/user/create``, ``/v2/user/delete``)
  are not present in the Percepxion 6.12 API specification and returned 404
  during integration testing. The module will be removed in version 2.0.0.
  Use the Percepxion web interface to manage users.

v1.0.17
=======

Release Summary
---------------

Bugfix and cleanup release. Fixes a key name mismatch in ``slc_managed_devices``
where the module parsed ``managed_devices`` from the API response but the SLC9000
REST API v2 returns ``devices``. Fixes SLC9 httpapi raw socket session management
for mini_httpd compatibility. Excludes integration test config files from the
collection tarball. Removes internal identifiers from code comments.

Bugfixes
--------

- ``lantronix.oob.slc_managed_devices``: the module extracted ``managed_devices``
  from the ``/devices/managed`` API response, but the SLC9000 REST API v2 returns
  the list under the ``devices`` key. All ``slc_managed_devices`` tasks returned
  an empty list. Fixed response key to ``devices``.
- ``lantronix.oob.slc9`` httpapi plugin: raw socket session lifecycle (login,
  write, logout) refactored to bypass mini_httpd's split-header behaviour that
  caused connection failures when the SLC9000 web server processed HTTP headers
  across multiple TCP segments.
- ``galaxy.yml``: added ``tests/integration/integration_config.yml`` and
  ``tests/integration/integration_config.vault.yml`` to ``build_ignore`` so
  lab environment credentials are never bundled into the Automation Hub tarball.

Minor Changes
-------------

- Integration test targets: ``UNTESTED STATES`` blocks updated with
  post-reregistration findings for the AOOB session target; ``gen_inventory.py``
  now passes ``percepxion_project_tag`` to the write-lane Percepxion host.
- CI: added ``pytest`` and ``pytest-xdist`` to the unit test job dependencies.

v1.0.16
=======

Release Summary
---------------

Functional validation release. Adds a comprehensive four-tier integration
test system across all 20 modules. Tier 1/2 targets updated with explicit
``delegate_to:`` directives and ``UNTESTED STATES`` coverage documentation.
Four new SLC write-lane targets (``slc_system_write``, ``slc_users_write``,
``slc_config_write``, ``slc_network_write``) exercise full CRUD cycles against
the write lane. Five new Percepxion write-lane targets and three Tier 4
physical-device targets (``slc_device_ports_write``, ``slc_managed_devices_write``,
``percepxion_aoob_session_write``) validate managed-device and AOOB session
flows against a console-connected managed device. Bug regression tests B-1
(``percepxion_config`` name-only idempotency) and B-2 (``percepxion_smart_groups``
``query_string`` idempotency) added inline to existing targets.

Minor Changes
-------------

- All 20 integration test targets: added explicit ``delegate_to:`` on every
  module task. Four-host inventory (``slc9000``, ``slc9000-write``,
  ``percepxion-primary``, ``percepxion-write``) requires explicit delegation;
  implicit single-host resolution is unreliable with multiple hosts in play.
- All 20 integration test targets: added ``UNTESTED STATES`` comment blocks
  documenting known coverage gaps and deferred test scenarios.
- ``percepxion_audit_logs``, ``percepxion_devices``, ``percepxion_firmware``,
  ``percepxion_import_devices`` integration tests: replaced hardcoded internal
  hostnames and serial numbers with inventory variable references
  (``{{ slc_read_hostname }}``, ``{{ slc_read_serial }}``) so tests run without
  exposing lab device identifiers.
- New ``slc_system_write`` target: full write cycle, baseline read, check_mode,
  description set, idempotency, modify, revert, against the write lane.
- New ``slc_users_write`` target: password change cycle (check_mode → change →
  revert) using ``TestPass1234!`` as the intermediate value.
- New ``slc_config_write`` target: NTP server batch cycle (check_mode → add
  192.0.2.100 → idempotency → add 192.0.2.101 → remove both) using RFC 5737
  documentation-range IPs to avoid touching live NTP infrastructure.
- New ``slc_network_write`` target: MTU cycle on eth1 (check_mode mtu=1400 →
  set → idempotency → modify mtu=1350 → restore baseline).
- New ``percepxion_users_write`` target: role preflight via ``percepxion_facts``,
  check_mode create (role-constraint smoke test), absent idempotency on
  non-existent user.
- New ``percepxion_projects_write`` target: device lookup by write-lane hostname,
  check_mode project assignment.
- New ``percepxion_import_devices_write`` target: check_mode with synthetic
  serial ``CI-TEST-FAKE-SERIAL-001``; verifies check_mode reporting without
  touching device registry.
- New ``percepxion_jobs_write`` target: ``state: query`` smoke test asserting
  ``jobs`` key is iterable and ``changed=false``.
- New ``percepxion_firmware_write`` target: check_mode ``state: update`` and
  ``state: check`` compliance report against write lane.
- New ``slc_device_ports_write`` target (Tier 4): managed device reachability
  gate; structural comparison of port 1 (device connected) vs port 2 (empty).
- New ``slc_managed_devices_write`` target (Tier 4): asserts managed device
  appears in the managed device list on the expected port with required
  attributes (``port``, ``connection_state``).
- New ``percepxion_aoob_session_write`` target (Tier 4): full open/close AOOB
  session cycle; device_id looked up dynamically via ``percepxion_devices``;
  ``session_id`` verified on open and passed to close.
- ``percepxion_config`` integration test: added check_mode block and B-1
  regression block (name-only idempotency via ``percepxion-write`` lane).
- ``percepxion_smart_groups`` integration test: added check_mode block and B-2
  regression block (``query_string`` idempotency via ``percepxion-write`` lane).

v1.0.15
=======

Release Summary
---------------

Certification fix. Excludes ``.ansible/`` from the published collection tarball
via ``build_ignore`` in ``galaxy.yml`` and reverts inadvertent executable bits
set on module files in v1.0.14. No functional changes to modules, plugins,
or roles.

Bugfixes
--------

- ``galaxy.yml``: added ``.ansible/`` to ``build_ignore`` so
  ``ansible-test sanity`` output cached in the dev environment is not bundled
  into the Automation Hub tarball.
- ``plugins/modules/*.py``: reverted executable bit set in v1.0.14.
  Red Hat certification sanity requires module files to be non-executable
  (``shebang`` check enforces this).

v1.0.14
=======

Release Summary
---------------

Certification fix. Sets the executable bit on module files and expands
``build_ignore`` shebang entries to cover ansible-core 2.16 through 2.18.

Bugfixes
--------

- ``plugins/modules/*.py``: set executable bit so the ``shebang`` sanity
  check passes on the Red Hat certification pipeline (reverted in v1.0.15
  after discovering the check requires the opposite).
- ``galaxy.yml``: added ``build_ignore`` entries for sanity test output
  directories under ansible-core 2.16, 2.17, and 2.18 paths.

v1.0.13
=======

Release Summary
---------------

Sanity CI fix. Adds ``build_ignore`` entries for ansible-core 2.16, 2.17,
and 2.18 shebang ignore files so ``ansible-test sanity`` passes cleanly
across all targeted ansible-core versions.

Bugfixes
--------

- ``galaxy.yml``: added ``build_ignore`` entries for shebang ignore files
  generated under ansible-core 2.16, 2.17, and 2.18 test output paths.

v1.0.12
=======

Release Summary
---------------

Addresses Red Hat Automation Hub review findings from v1.0.11 certification.
Adds ``build_ignore`` to ``galaxy.yml`` to exclude development artifacts
(``.pytest_cache``, ``ansible.cfg``, ``validate/``, old tarballs, and
dev-environment files) from the published collection tarball. No functional
changes to modules, plugins, or roles.

v1.0.11
=======

Release Summary
---------------

Adds role metadata and updates README Support section per Red Hat certification
feedback. Adds ``meta/main.yml`` to all four roles so descriptions appear
correctly on Automation Hub. Updates Support section to list the Automation Hub
"Create issue" link as the primary support channel for Red Hat customers.

v1.0.10
=======

Release Summary
---------------

Strips executable bit from all collection files. WSL filesystem artifact caused
all files to appear executable, failing the ansible-test sanity ``shebang`` check
on the Red Hat certification pipeline.

v1.0.9
======

Release Summary
---------------

Adds missing ``README.md`` files to ``oob_baseline_config``, ``oob_firmware_audit``,
and ``oob_user_management`` roles. Required by Red Hat Automation Hub galaxy-importer.

v1.0.8
======

Release Summary
---------------

Red Hat certification compliance fixes. Adds missing ``LICENSE`` file (Apache 2.0),
``requirements.txt`` declaring the ``requests`` dependency, and ``.ansible-lint``
configuration for ``--profile=production`` CI validation. Bumps ``requires_ansible``
to ``>=2.16.0`` (ansible-core 2.14 is EOL). Fixes role variable naming to use full
role-name prefixes per ansible-lint production rules, replaces bare module names with
FQCN in role tasks, and corrects invalid Jinja2 syntax in ``oob_baseline_config``.

Minor Changes
-------------

- ``.ansible-lint`` - Added production profile config excluding ``tests/``, ``changelogs/``, ``validate/``, and ``.github/`` directories.
- ``LICENSE`` - Added Apache 2.0 license file at collection root (required by galaxy-importer).
- ``galaxy.yml`` - Fixed tag format: ``console-server`` and ``serial-console`` changed to ``console_server`` and ``serial_console`` (hyphens not allowed).
- ``meta/runtime.yml`` - Bumped ``requires_ansible`` from ``>=2.14.0`` to ``>=2.16.0``.
- ``requirements.txt`` - Added to declare ``requests`` as a Python dependency.
- Roles - Renamed all role variables to use the full ``<role_name>_`` prefix convention required by ansible-lint production profile.
- Roles - Replaced bare module names (``debug``, ``copy``) with FQCN (``ansible.builtin.debug``, ``ansible.builtin.copy``) in role tasks.
- ``roles/oob_baseline_config`` - Fixed invalid Jinja2 list comprehension syntax; replaced with ``map('regex_replace')`` filter.
- ``roles/oob_fleet_inventory`` - Added ``mode: "0644"`` to the inventory file write task.

v1.0.7
======

Release Summary
---------------

Integration test validation release. Fixes all 12 Percepxion integration test
targets against the Percepxion 6.12 demo environment. Adds Red Hat partner
certification workflow. Moves canonical repository to
``github.com/Lantronix/ansible-collection-oob``.

Bugfixes
--------

- All 12 Percepxion integration test targets: ``tenant_id`` must be passed
  explicitly in every task because ``connection.get_tenant_id()`` returns
  ``None`` in module context. Added ``tenant_id: "{{ percepxion_tenant_id }}"``
  to every Percepxion module task.
- ``percepxion_devices`` integration test: search string updated to match a
  device confirmed registered in the demo tenant.
- ``percepxion_smart_groups`` integration test: replaced ``criteria`` dict
  parameter (rejected by module) with ``query_string`` string parameter
  matching the module's ``argument_spec``.
- ``percepxion_firmware`` integration test: same ``criteria`` → ``query_string``
  fix applied to the embedded temporary smart group creation task.
- ``percepxion_import_devices`` integration test: corrected serial number to a
  device confirmed registered in the demo tenant for the idempotency (skip)
  path; added ``check_mode: true`` path for the would-register scenario.
- ``percepxion_jobs`` integration test: rewritten as read-only ``state: query``
  smoke test. The ``/v1/job/jobgroup/create`` endpoint requires a full
  operation payload (``type``, ``subtype``, ``op_code``, ``operation``,
  ``device_id``) not supported by the module's current create interface; full
  CRUD coverage lives in unit tests.
- ``percepxion_aoob_session`` integration test: rewritten as ``check_mode: true``
  smoke test. Live ``/v3/device/connect`` calls require the physical device to
  hold an active Percepxion device token; the lab SLC9000 devices were not
  actively registered, returning "Invalid device token size". Module decision
  logic and check_mode reporting are verified without a live connection.

Minor Changes
-------------

- ``galaxy.yml``: repository, documentation, and issues URLs updated from
  ``github.com/What-Is-Phase-Two`` to ``github.com/Lantronix``.
- ``.github/workflows/certification.yml``: added Red Hat partner certification
  checker workflow (``ansible-collections/partner-certification-checker@v1``).
  Runs on every push and pull request to ``main``.

v1.0.6
======

Release Summary
---------------

Bugfix release. Corrects ``slc_firmware`` module parameter declarations and
``SLC9Client`` API payload field names found during end-to-end firmware update
testing against the SLC9000 R9 lab device.

Bugfixes
--------

- ``lantronix.oob.slc_firmware``: module ``argument_spec`` was missing
  ``md5_key``, ``reboot_after_update``, and ``description`` parameters declared
  in the module's ``DOCUMENTATION``. Ansible rejected any playbook that passed
  these values with "Unsupported parameters" errors. Fixed by adding all three
  to the spec with correct types and defaults. Removed the unused ``bank``
  parameter. ``required_if`` now enforces that both ``url`` and ``md5_key`` are
  provided when ``state: update``.
- ``lantronix.oob.slc_firmware``: the firmware trigger call passed ``bank``
  (undeclared, ignored by the API) to ``trigger_firmware_update()``. Call now
  passes ``file_url``, ``md5_key``, ``reboot_after_update``, and ``description``
  matching the actual SLC9000 ``POST /firmware/update`` contract.
- ``SLC9Client.trigger_firmware_update()``: API payload used ``url`` and ``bank``
  keys. The SLC9000 REST API v2 requires ``file_url`` (URL to the ``.tgz``
  file server path) and ``key`` (MD5 checksum string). Fixed field names to
  match the OpenAPI spec; removed ``bank`` (firmware is always written to the
  alternate boot bank). Added ``reboot_after_update`` and ``description`` fields.
- ``SLC9Client._get()``: a non-JSON response body (device returning an HTML error
  page during firmware flash or reboot) raised an unhandled ``ValueError``. Added
  ``except ValueError`` with a message that includes the HTTP status code and the
  first 200 bytes of the body for easier diagnosis.

v1.0.5
======

Release Summary
---------------

Enhancement release. Adds ``percepxion_api_host`` inventory variable so the
Percepxion API URL hostname can differ from the TCP connection target
(``ansible_host``). Enables on-premises split-DNS deployments and switching
between ``api.percepxion.ai`` (production) and ``api.gopercepxion.ai``
(demo/sandbox) without changing the inventory host entry.

Minor Changes
-------------

- ``lantronix.oob.percepxion`` httpapi plugin: added ``percepxion_api_host``
  plugin option (``vars: - name: percepxion_api_host``). When set, this
  hostname is used to construct all Percepxion API URLs
  (``https://<percepxion_api_host>/api/...``) instead of ``ansible_host``.
  Added ``get_api_host()`` method on ``HttpApi`` used by ``login()`` and
  all 12 Percepxion modules.
- All 12 Percepxion modules: replaced ``connection.get_option("host")`` with
  ``connection.get_api_host()`` so the ``percepxion_api_host`` variable is
  honoured throughout the module lifecycle, not just at login.

v1.0.4
======

Release Summary
---------------

Bugfix release. Corrects API payload formats discovered during end-to-end
integration testing against the Percepxion 6.12 demo environment and the
SLC9000 R8 lab device. Fixes ``ansible-test sanity`` failures blocking
Red Hat certification submission.

Bugfixes
--------

- ``lantronix.oob.percepxion`` httpapi plugin: ``login()`` now uses
  ``requests`` directly instead of netcommon's ``send()``. When ``_auth``
  is ``None``, netcommon injects an ``Authorization: Basic`` header into
  every request including the login POST itself. Percepxion's API, when
  receiving login credentials with an extra Basic auth header, issues a
  token that is immediately invalid, causing all subsequent calls to fail
  with 401. Using ``requests`` in ``login()`` bypasses this injection.
- ``lantronix.oob.slc9`` httpapi plugin: same ``login()`` fix as Percepxion
  to maintain consistency and avoid future Basic-auth injection issues.
- All 12 Percepxion modules: ``connection.get_option("percepxion_project_tag")``
  and ``connection.get_option("percepxion_tenant_id")`` fail with "Internal
  error" because JSON-RPC proxying from modules only covers standard connection
  options. Fixed by reading these values from ``module.params`` instead and
  adding ``project_tag`` and ``tenant_id`` to each module's ``argument_spec``.
- ``percepxion_client.search_smart_groups()``: added required ``limit``
  parameter to request body (API returns 400 if ``limit`` is missing).
- ``percepxion_client.create_smart_group()``: changed from ``criteria`` dict
  format to ``query_string`` string format matching the actual API. Old format
  caused 400 "Must specify either query_string or array of device_id".
- ``percepxion_client.delete_smart_group()``: changed payload from
  ``{"group_id": id}`` to ``{"id": [id]}`` (array) to match the API.
- ``percepxion_client.search_job_groups()``: added required ``limit`` parameter.
- ``percepxion_client.create_content()``: the content API uses multipart/form-data
  upload (not JSON). Rewrote to use multipart with ``file`` and ``data`` fields,
  bypassing the session's ``Content-Type: application/json`` header.
- ``percepxion_client.search_content()``: added required ``limit`` parameter.
- ``percepxion_client.delete_content()``: changed from ``{"content_id": id}``
  to ``{"id": [id]}`` array format.
- ``percepxion_client.search_users()``: added ``limit`` parameter; corrected
  endpoint from ``/v3/user/search`` to ``/v2/user/search``.
- ``percepxion_client.create_user()``, ``delete_user()``: corrected endpoints
  from ``/v3/`` to ``/v2/`` prefix.
- ``percepxion_client.get_device()``: API requires ``device_id`` as a list
  (``[device_id]``) not a bare string; now returns ``result[0]`` for transparency.
- ``percepxion_client.unassign_device()``: ``device_id`` must be a list.
- Multiple Percepxion modules: fixed response key parsing, ``search_results``
  → ``result`` (content, users), ``search_result`` (smart groups),
  ``total_results`` is correct for device search; ``id`` instead of
  ``group_id`` / ``content_id`` in creation responses.
- ``lantronix.oob.slc_network``: fixed ``_find_interface()`` to parse SLC API's
  flat-key response format (``eth1_ipv4``, ``eth1_mask`` etc.) instead of
  expecting a list. Fixed write payload to use the same flat-key format.
- ``lantronix.oob.slc_firmware``: corrected API endpoint from
  ``/firmware/version`` (404) to ``/firmware/status``.
- ``plugins/httpapi/percepxion.py``, ``slc9.py``: wrapped ``import requests``
  in ``try/except ImportError`` with ``HAS_REQUESTS`` guard so
  ``ansible-test sanity --test import`` passes without ``requests`` installed.
- All unit tests: replaced ``unnecessary-lambda`` ``side_effect`` patterns
  with direct ``dict.get`` method references; renamed bare ``_`` unpack
  variables to ``mock_cls`` to satisfy ``pylint disallowed-name`` rule;
  fixed ``E501`` line-length violations in ``side_effect`` assignments.

v1.0.3
======

Release Summary
---------------

Bugfix release. Fixes a fundamental authentication timing issue where modules
always received a ``None`` token from the httpapi plugin.

Bugfixes
--------

- ``lantronix.oob.slc9`` and ``lantronix.oob.percepxion`` httpapi plugins: modules
  call ``get_token()`` before any ``send()`` has occurred, so the
  ``@ensure_connect`` decorator (which triggers ``_connect()`` and ``login()``)
  was never fired. All 20 modules silently received a ``None`` token and every
  API call failed with a 401 from the device. Fixed by having ``get_token()`` (and
  ``get_csrf_token()``) issue a lightweight ``send()`` call when ``_auth`` is
  ``None``, forcing the connection and login to complete before the token is
  returned
  (https://github.com/Lantronix/ansible-collection-oob/issues/3).

v1.0.2
======

Release Summary
---------------

Bugfix release. Corrects the SLC9000 authentication header name used for all
API calls after login.

Bugfixes
--------

- ``lantronix.oob.slc9`` httpapi plugin and ``SLC9Client``: changed authentication
  header from ``x-user-token`` to ``X-auth-token`` to match the SLC9000 REST API
  v2 security scheme. All SLC module tasks previously failed with
  "Invalid or expired authentication tokens" on every API call despite successful
  login, because the session token was sent under the wrong header name
  (https://github.com/Lantronix/ansible-collection-oob/issues/2).

v1.0.1
======

Release Summary
---------------

Bugfix release. Corrects SSL certificate validation behavior when
``ansible_httpapi_validate_certs: false`` is set in inventory.

Bugfixes
--------

- All 20 modules now correctly read the ``validate_certs`` connection option and
  pass it to the underlying ``requests.Session`` as ``verify_ssl``. Previously,
  the option was silently ignored and all modules defaulted to
  ``verify_ssl=True``, causing ``SSLError`` failures against devices with
  self-signed certificates even when ``ansible_httpapi_validate_certs: false``
  was set (https://github.com/Lantronix/ansible-collection-oob/issues/1).

v1.0.0
======

Release Summary
---------------

Initial release of the ``lantronix.oob`` Ansible collection. Provides 20 modules,
two httpapi connection plugins, and four example roles covering the full
Lantronix Out-of-Band infrastructure stack: SLC9000 console servers and the
Percepxion 6.12+ fleet management platform.

New Plugins
-----------

Connection
~~~~~~~~~~

- ``lantronix.oob.slc9`` - HttpApi plugin for SLC9000 REST API v2 (R8+).
  Handles session-token authentication against the device-local API.
- ``lantronix.oob.percepxion`` - HttpApi plugin for Percepxion REST API (6.12+).
  Handles Bearer token and CSRF token authentication against the cloud API.

New Modules
-----------

SLC9000 Device Modules
~~~~~~~~~~~~~~~~~~~~~~~

- ``lantronix.oob.slc_facts`` - Gather hardware, firmware, and status facts
  from a Lantronix SLC9000 device.
- ``lantronix.oob.slc_users`` - Manage local user accounts on an SLC9000.
- ``lantronix.oob.slc_network`` - Configure Ethernet interfaces on an SLC9000.
- ``lantronix.oob.slc_system`` - Manage hostname, NTP, timezone, and reboot
  an SLC9000.
- ``lantronix.oob.slc_device_ports`` - Query serial and console port
  configuration on an SLC9000.
- ``lantronix.oob.slc_firmware`` - Check firmware version and trigger firmware
  upgrades on an SLC9000.
- ``lantronix.oob.slc_config`` - Back up, compare, batch commands, and save
  configuration on an SLC9000.
- ``lantronix.oob.slc_managed_devices`` - Query devices connected via serial
  ports on an SLC9000.

Percepxion Fleet Modules
~~~~~~~~~~~~~~~~~~~~~~~~

- ``lantronix.oob.percepxion_facts`` - Gather fleet summary and platform facts
  from a Percepxion instance.
- ``lantronix.oob.percepxion_devices`` - Query and update device inventory in
  Percepxion.
- ``lantronix.oob.percepxion_projects`` - Manage device project assignments in
  Percepxion.
- ``lantronix.oob.percepxion_users`` - Manage Percepxion users and roles.
- ``lantronix.oob.percepxion_smart_groups`` - Create and manage device smart
  groups in Percepxion.
- ``lantronix.oob.percepxion_firmware`` - Generate fleet firmware compliance
  reports and trigger upgrades via Percepxion.
- ``lantronix.oob.percepxion_config`` - Back up, restore, and push
  configuration at fleet scale via Percepxion.
- ``lantronix.oob.percepxion_jobs`` - Manage job group lifecycle (create,
  schedule, monitor) in Percepxion.
- ``lantronix.oob.percepxion_audit_logs`` - Query security audit logs and
  export device access logs from Percepxion.
- ``lantronix.oob.percepxion_aoob_session`` - Initiate and terminate Out-of-Band
  terminal sessions via Percepxion.
- ``lantronix.oob.percepxion_import_devices`` - Bulk import devices and assign
  them to projects in Percepxion.
- ``lantronix.oob.percepxion_telemetry`` - Retrieve device telemetry statistics
  and historical data from Percepxion.

New Roles
---------

- ``lantronix.oob.oob_fleet_inventory`` - Query Percepxion and generate a
  dynamic Ansible inventory file.
- ``lantronix.oob.oob_firmware_audit`` - Check fleet firmware compliance and
  optionally trigger upgrades.
- ``lantronix.oob.oob_user_management`` - Bulk user management across all SLC
  devices in a Percepxion smart group.
- ``lantronix.oob.oob_baseline_config`` - Enforce baseline hostname, NTP, and
  syslog configuration across an SLC fleet.
