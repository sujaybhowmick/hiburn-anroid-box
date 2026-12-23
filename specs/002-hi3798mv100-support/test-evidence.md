# Test-First Evidence (Constitution IV)

## Story 1

The tests were run twice before the wait loop was written. In the second run only the prompt and the
constructor arguments existed, so the failures show missing behaviour rather than missing arguments.
The two tests that passed in that run are the camera regression test (T011) and `--no-fetch` with the new prompt.

```text
FAILED tests/test_console.py::test_reaches_fastboot_prompt_after_box_startup
FAILED tests/test_console.py::test_prompt_variants_match[split] - fakes.Conso...
FAILED tests/test_console.py::test_prompt_variants_match[nulls] - fakes.Conso...
FAILED tests/test_console.py::test_prompt_variants_match[null-then-prompt] - ...
FAILED tests/test_console.py::test_prompt_variants_match[leftover-input] - fa...
FAILED tests/test_console.py::test_lookalikes_do_not_match[mid-line] - fakes....
FAILED tests/test_console.py::test_lookalikes_do_not_match[android-shell] - f...
FAILED tests/test_console.py::test_ctrl_c_is_sent_at_least_every_50_ms_until_the_prompt
FAILED tests/test_console.py::test_leftover_prompts_do_not_reach_the_next_command
FAILED tests/test_console.py::test_draining_is_bounded - fakes.ConsoleIdle: s...
FAILED tests/test_console.py::test_read_timeout_is_restored - fakes.ConsoleId...
FAILED tests/test_console.py::test_cli_printenv_after_power_cycle - fakes.Con...
FAILED tests/test_console.py::test_cli_extra_prompts_add_to_builtin_ones[myboard> ]
FAILED tests/test_console.py::test_cli_extra_prompts_add_to_builtin_ones[other$ ]
FAILED tests/test_console.py::test_cli_extra_prompts_add_to_builtin_ones[fastboot# ]
FAILED tests/test_console.py::test_cli_extra_prompts_add_to_builtin_ones[hisilicon # ]
FAILED tests/test_console.py::test_cli_extra_prompts_over_telnet - SystemExit: 2
FAILED tests/test_console.py::test_cli_empty_prompt_is_rejected[] - assert 'p...
FAILED tests/test_console.py::test_cli_empty_prompt_is_rejected[  ] - assert ...
19 failed, 2 passed in 0.05s
```

After implementation, `make test`: 60 passed.

## Story 2

Run with only the exception class and an ignored `timeout` argument in place:

```text
      1 E   assert 2 == 1
      4 E   assert 'argument --console-timeout' in "usage: hiburn [-h] [--verbose] (--serial V | -
      6 E   fakes.ConsoleIdle: still waiting after 120 fake seconds
      2 E   RuntimeError: echoed data '' doesn't match input 'printenv'
13 failed, 21 passed in 0.09s
```

After implementation, `make test`: 73 passed.

## Story 3

Run with only an empty `hiburn/devices.py`. The 2 passes are existing-behaviour guards:

```text
      3 E   argparse.ArgumentError: argument {printenv,ping,download,download_sf,upload,upload_y,b
      4 E   assert 2 == 1
      1 E   assert ('--device' in "usage: hiburn [-h] [--verbose] (--serial V | --serial-over-teln
     10 E   AttributeError: module 'hiburn.devices' has no attribute 'check_writes'
      3 E   AttributeError: module 'hiburn.devices' has no attribute 'DEVICES'
      4 E   Failed: DID NOT RAISE HiburnError
      2 E   Failed: DID NOT RAISE SystemExit
      1 E   fakes.ConsoleIdle: still waiting after 120 fake seconds
      3 E   SystemExit: 2
28 failed, 2 passed in 0.10s
```

After implementation, `make test`: 103 passed.

## Errors found on hardware

```text
FAILED tests/test_tftp.py::test_server_is_listening_once_entered - assert False
FAILED tests/test_tftp.py::test_port_in_use - Failed: entered without a server
FAILED tests/test_tftp.py::test_other_failures[13-sudo] - Failed: DID NOT RAI...
FAILED tests/test_tftp.py::test_other_failures[5-Input/output error] - Failed...
FAILED tests/test_tftp.py::test_missing_address_stops_upload_before_the_device_is_told
FAILED tests/test_console.py::test_running_operating_system_is_named_instead_of_suggesting_its_prompt
FAILED tests/test_console.py::test_shell_prompts_are_recognised[root@Hi3798MV100:/ # ]
FAILED tests/test_console.py::test_shell_prompts_are_recognised[^C130|root@Hi3798MV100:/ # ]
FAILED tests/test_console.py::test_shell_prompts_are_recognised[shell@box:/ $ ]
FAILED tests/test_console.py::test_shell_prompts_are_recognised[root@Hi3798MV100:/ # \r\nrtk_btusb: noise\r\n]
10 failed, 34 passed, 4 warnings in 0.14s
```

## Story 4

The camera regression test passed before `boot` was changed, as intended.

```text
FAILED tests/test_devices.py::test_box_boot - AssertionError: assert ['setenv...
FAILED tests/test_devices.py::test_box_boot_refuses_unsafe_places[over-u-boot-tftp]
FAILED tests/test_devices.py::test_box_boot_refuses_unsafe_places[over-u-boot-ymodem]
FAILED tests/test_devices.py::test_box_boot_refuses_unsafe_places[rootfs-past-end-tftp]
FAILED tests/test_devices.py::test_box_boot_refuses_unsafe_places[rootfs-past-end-ymodem]
FAILED tests/test_devices.py::test_box_boot_refuses_unsafe_places[camera-address-tftp]
FAILED tests/test_devices.py::test_box_boot_refuses_unsafe_places[camera-address-ymodem]
FAILED tests/test_devices.py::test_box_boot_refuses_unsafe_places[too-big-tftp]
FAILED tests/test_devices.py::test_box_boot_refuses_unsafe_places[too-big-ymodem]
FAILED tests/test_devices.py::test_box_boot_refuses_unsafe_places[initrd-past-end-tftp]
FAILED tests/test_devices.py::test_box_boot_refuses_unsafe_places[initrd-past-end-ymodem]
FAILED tests/test_devices.py::test_box_boot_checks_the_file_even_if_initrd_size_is_smaller
12 failed, 4 passed, 28 deselected in 0.07s
```

## Storage guard (T047)

Passed at once, as planned for a guard. Temporarily adding `saveenv` to `boot` made it fail.

## Analysis findings (T052-T054)

```text
FAILED tests/test_devices.py::test_misaligned_writes_are_refused[33554433] - ...
FAILED tests/test_devices.py::test_misaligned_writes_are_refused[33554436] - ...
FAILED tests/test_devices.py::test_misaligned_writes_are_refused[33554464] - ...
FAILED tests/test_transfer.py::test_failed_upload_is_an_error[silent] - Faile...
FAILED tests/test_transfer.py::test_failed_upload_is_an_error[aborted] - Fail...
FAILED tests/test_transfer.py::test_failed_upload_is_an_error[no-ethernet] - ...
FAILED tests/test_transfer.py::test_failed_upload_is_an_error[short] - Failed...
FAILED tests/test_transfer.py::test_failed_upload_stops_boot - Failed: DID NO...
FAILED tests/test_transfer.py::test_failed_upload_on_camera_is_an_error_too
FAILED tests/test_transfer.py::test_download_of_wrong_size_is_an_error[8K] - ...
FAILED tests/test_transfer.py::test_download_of_wrong_size_is_an_error[1K] - ...
FAILED tests/test_transfer.py::test_download_without_a_file_is_an_error - Fil...
FAILED tests/test_transfer.py::test_stuck_command_is_stopped[silence-ping] - ...
FAILED tests/test_transfer.py::test_stuck_command_is_stopped[silence-printenv]
FAILED tests/test_transfer.py::test_stuck_command_is_stopped[silence-setenv]
FAILED tests/test_transfer.py::test_stuck_command_is_stopped[endless-retries-ping]
FAILED tests/test_transfer.py::test_stuck_command_is_stopped[endless-retries-printenv]
FAILED tests/test_transfer.py::test_stuck_command_is_stopped[endless-retries-setenv]
FAILED tests/test_transfer.py::test_transfer_without_progress_is_stopped[silence]
FAILED tests/test_transfer.py::test_transfer_without_progress_is_stopped[timeouts]
FAILED tests/test_transfer.py::test_transfer_without_progress_is_stopped[endless-retries]
FAILED tests/test_transfer.py::test_tftp_error_is_reported_at_once - fakes.Co...
FAILED tests/test_transfer.py::test_prompt_split_between_reads_ends_the_reply
23 failed, 136 passed in 7.82s
```

After implementation: 159 passed.
