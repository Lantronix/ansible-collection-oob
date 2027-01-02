.. _guide_slc9000:

SLC9000 Guide
==============

The ``lantronix.oob`` collection manages Lantronix SLC9000 console servers
via the device-local REST API v2 (firmware 9.7.0.2R1 or later).

.. contents::
   :local:
   :depth: 2

Connection Setup
----------------

SLC9000 modules use the ``ansible.netcommon.httpapi`` connection with the
``lantronix.oob.slc9`` network OS plugin. Configure this in your inventory:

.. code-block:: yaml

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

Authentication
--------------

The ``lantronix.oob.slc9`` plugin logs in via ``POST /api/v2/user/login`` and
sends the session token in the ``X-auth-token`` header for all subsequent
requests. You do not manage tokens directly; set ``ansible_user`` and
``ansible_password`` in your inventory.

Available Modules
-----------------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Module
     - Description
   * - :ref:`lantronix.oob.slc_facts <ansible_collections.lantronix.oob.slc_facts_module>`
     - Gather hardware, firmware, and status facts
   * - :ref:`lantronix.oob.slc_users <ansible_collections.lantronix.oob.slc_users_module>`
     - List local users and set the sysadmin password
   * - :ref:`lantronix.oob.slc_network <ansible_collections.lantronix.oob.slc_network_module>`
     - Configure Ethernet interfaces
   * - :ref:`lantronix.oob.slc_system <ansible_collections.lantronix.oob.slc_system_module>`
     - Set the hostname and description, reboot
   * - :ref:`lantronix.oob.slc_device_ports <ansible_collections.lantronix.oob.slc_device_ports_module>`
     - Query serial console ports, their status and connections
   * - :ref:`lantronix.oob.slc_firmware <ansible_collections.lantronix.oob.slc_firmware_module>`
     - Check firmware version, trigger upgrades and choose the boot bank
   * - :ref:`lantronix.oob.slc_settings <ansible_collections.lantronix.oob.slc_settings_module>`
     - Read and enforce settings such as LDAP, TACACS+, SNMP, syslog and SSH
   * - :ref:`lantronix.oob.slc_config <ansible_collections.lantronix.oob.slc_config_module>`
     - Back up the running configuration and apply batch commands
   * - :ref:`lantronix.oob.slc_managed_devices <ansible_collections.lantronix.oob.slc_managed_devices_module>`
     - Query devices connected via serial ports
   * - :ref:`lantronix.oob.slc_sessions <ansible_collections.lantronix.oob.slc_sessions_module>`
     - List web, web terminal and REST API sessions, and end them
   * - :ref:`lantronix.oob.slc_tpm_info <ansible_collections.lantronix.oob.slc_tpm_info_module>`
     - Read security chip (TPM) health. Requires SLC9000 firmware 9.8.0.0 or later

Quick Start
-----------

.. code-block:: yaml

   - hosts: slc_devices
     gather_facts: false
     tasks:
       - name: Gather SLC facts
         lantronix.oob.slc_facts:
         register: result

       - name: Show firmware version
         ansible.builtin.debug:
           msg: "{{ inventory_hostname }} running {{ result.slc_facts.current_firmware_version }}"

       - name: Set the hostname
         lantronix.oob.slc_system:
           hostname: slc9k-datacenter

       - name: Set the NTP server
         lantronix.oob.slc_config:
           action: batch
           commands:
             - set ntp state enable sync poll poll local localserver1 192.0.2.1

Firmware Requirements
---------------------

This collection supports SLC9000 firmware **9.7.0.2R1 or later**. The ``slc_tpm_info``
module, the ``held_only`` option of ``slc_device_ports``, and everything that uses
serial discovery states require firmware 9.8.0.0 or later.

Use a local SLC account in your inventory. On firmware 9.8.0.0, the REST API answers
every request from an account that signs in through RADIUS with a 403 error.

Check your firmware version:

.. code-block:: yaml

   - name: Check firmware
     lantronix.oob.slc_firmware:
       state: check
     register: fw

   - name: Warn if below minimum
     ansible.builtin.debug:
       msg: "WARNING: firmware 9.7.0.2R1 or later required"
     when: fw.firmware.current_firmware_version is version('9.7.0.2R1', '<')
