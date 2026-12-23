# Test Evidence: eMMC Backup and Image Burning

## Baseline (T001)

Unchanged branch in a clean copy: 159 passed. In the working folder 3 tests of `tests/test_release.py` failed,
because `__pycache__` folders made by running HiBurn with sudo belong to root and `make clean` cannot remove them.

## Story 1, before implementation (T007)

`tests/test_emmc.py` cannot be collected without the new module, so none of its tests ran.

```text
E   ImportError: cannot import name 'emmc' from 'hiburn' (hiburn/__init__.py)
ERROR tests/test_emmc.py
1 error in 0.09s
FAILED tests/test_console.py::test_mmc_info_returns_capacity - AttributeError...
FAILED tests/test_console.py::test_mmc_info_without_usable_storage_is_an_error[silent]
FAILED tests/test_console.py::test_mmc_info_without_usable_storage_is_an_error[no-card]
FAILED tests/test_console.py::test_mmc_info_without_usable_storage_is_an_error[zero]
FAILED tests/test_console.py::test_mmc_info_without_usable_storage_is_an_error[other-block-size]
5 failed, 39 passed in 0.13s
FAILED tests/test_devices.py::test_box_actions_send_only_ram_commands[partitions]
FAILED tests/test_devices.py::test_every_box_action_is_covered_above - Assert...
FAILED tests/test_devices.py::test_partitions_lists_the_box - SystemExit: 2
FAILED tests/test_devices.py::test_partitions_refused_for_camera_before_connecting
FAILED tests/test_devices.py::test_partitions_reports_bad_layout - assert 2 == 1
5 failed, 54 passed in 0.19s
```

After implementation (T012), in a clean copy: 196 passed.
