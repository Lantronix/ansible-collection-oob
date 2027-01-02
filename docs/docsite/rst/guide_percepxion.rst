.. _guide_percepxion:

Percepxion Guide
================

The ``lantronix.oob`` collection manages Lantronix Percepxion 6.12+ fleet
infrastructure via the Percepxion cloud API.

.. contents::
   :local:
   :depth: 2

Connection Setup
----------------

Percepxion modules use the ``ansible.netcommon.httpapi`` connection with the
``lantronix.oob.percepxion`` network OS plugin. The API host is
``api.percepxion.ai`` for the Percepxion SaaS platform. Configure your
inventory:

.. code-block:: yaml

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
       percepxion_project_tag: "MYSTQ_PT_your-project-uuid-here"  # optional
       percepxion_tenant_id: "your-tenant-id-here"                # optional, Project Admin only

Authentication
--------------

The ``lantronix.oob.percepxion`` plugin logs in via ``POST /v2/user/login``
and caches both the ``x-mystq-token`` and ``x-csrf-token`` from the response.
Both tokens are injected on all subsequent requests. You do not manage tokens
directly.

When Percepxion ends the session, for example because the same account signed in
somewhere else, the modules sign in again and repeat the request once.

Project and Tenant Scoping
---------------------------

Percepxion takes the project from the account you sign in with. To work in
several projects, use one inventory host per account.

- ``percepxion_tenant_id`` names the organization. Only a Project Admin needs it.
- ``percepxion_project_tag`` limits ``percepxion_devices`` and ``percepxion_facts``
  to one project. The other modules don't use it.

The ``project_tag`` value is Percepxion's internal project identifier, format
is ``MYSTQ_PT_<UUID>`` (e.g. ``MYSTQ_PT_xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx``).
It is **not** a human-readable name. To find your project tag, inspect a device
already assigned to the project:

.. code-block:: yaml

   - name: Discover project_tag from an assigned device
     lantronix.oob.percepxion_devices:
       search_string: "my-device-name"
     register: result

   - debug:
       msg: "project_tag = {{ result.devices[0].project_tag }}"

Available Modules
-----------------

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - Module
     - Description
   * - :ref:`lantronix.oob.percepxion_facts <ansible_collections.lantronix.oob.percepxion_facts_module>`
     - Gather fleet summary and platform facts
   * - :ref:`lantronix.oob.percepxion_devices <ansible_collections.lantronix.oob.percepxion_devices_module>`
     - Query device inventory
   * - :ref:`lantronix.oob.percepxion_ports <ansible_collections.lantronix.oob.percepxion_ports_module>`
     - Find console ports across the fleet by discovery state
   * - :ref:`lantronix.oob.percepxion_projects <ansible_collections.lantronix.oob.percepxion_projects_module>`
     - Check a device's project, or remove it from the project
   * - :ref:`lantronix.oob.percepxion_users <ansible_collections.lantronix.oob.percepxion_users_module>`
     - Manage Percepxion users and roles
   * - :ref:`lantronix.oob.percepxion_smart_groups <ansible_collections.lantronix.oob.percepxion_smart_groups_module>`
     - Create and manage device smart groups
   * - :ref:`lantronix.oob.percepxion_firmware <ansible_collections.lantronix.oob.percepxion_firmware_module>`
     - Fleet firmware compliance report and upgrade
   * - :ref:`lantronix.oob.percepxion_config <ansible_collections.lantronix.oob.percepxion_config_module>`
     - Upload, replace and delete configuration files
   * - :ref:`lantronix.oob.percepxion_jobs <ansible_collections.lantronix.oob.percepxion_jobs_module>`
     - Send a CLI command to devices as a job, and manage jobs
   * - :ref:`lantronix.oob.percepxion_audit_logs <ansible_collections.lantronix.oob.percepxion_audit_logs_module>`
     - Security audit log query and device access log export
   * - :ref:`lantronix.oob.percepxion_aoob_session <ansible_collections.lantronix.oob.percepxion_aoob_session_module>`
     - Initiate and terminate OOB sessions
   * - :ref:`lantronix.oob.percepxion_import_devices <ansible_collections.lantronix.oob.percepxion_import_devices_module>`
     - Bulk device import into your project
   * - :ref:`lantronix.oob.percepxion_telemetry <ansible_collections.lantronix.oob.percepxion_telemetry_module>`
     - Device telemetry stats and historical data, and turning telemetry on or off

Quick Start
-----------

.. code-block:: yaml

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

Fleet Inventory Generation
---------------------------

The ``oob_fleet_inventory`` role queries Percepxion and writes a dynamic
Ansible inventory file:

.. code-block:: yaml

   - hosts: percepxion_platform
     gather_facts: false
     roles:
       - role: lantronix.oob.oob_fleet_inventory
         vars:
           oob_fleet_inventory_output_path: /etc/ansible/oob-inventory.yml
           oob_fleet_inventory_limit: 1000

Percepxion Version Requirements
--------------------------------

This collection requires **Percepxion 6.12 or later**. Earlier versions do not
support the v3 device API endpoints used by most Percepxion modules. The
``percepxion_ports`` module requires Percepxion 6.13 or later.
