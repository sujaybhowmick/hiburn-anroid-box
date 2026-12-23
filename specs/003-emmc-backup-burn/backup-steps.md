# Back up the box (T027 and T028, H2 and H3)

These steps only read from the box's eMMC. They need the serial adapter **and** the Ethernet cable between
the box and the PC, and about 2 GB of free disk space.

## Prepare

1. **Close `picocom`** if it's open: Ctrl-A, then Ctrl-X.

2. **Go to the project folder**, the one that contains `hiburn_app.py`:

   ```console
   cd path/to/hiburn
   ```

3. **Find the name of the PC's Ethernet port**, for example `enp0s31f6`, and set it:

   ```console
   ip -br link
   PORT=enp0s31f6
   ```

4. **Set up the network.** The PC loses any other connection on this port until step 13:

   ```console
   sudo systemctl stop tftpd-hpa
   sudo nmcli device set $PORT managed no
   sudo ip link set $PORT up
   sudo ip addr replace 192.168.10.2/24 dev $PORT
   ```

5. **Set the shortcut:**

   ```console
   H="sudo .venv/bin/python -B .venv/bin/hiburn --device hi3798mv100 --serial /dev/ttyUSB0:115200"
   ```

6. **Switch the box off**, run this, and switch the box on when asked. It should end with
   `Network is fine`:

   ```console
   $H ping
   ```

## T027: the same partition five times

7. **Leave the box on** and run:

   ```console
   mkdir -p ~/box-test
   for i in 1 2 3 4 5; do $H --no-fetch backup --dir ~/box-test/$i --partition logobak || break; done
   sha256sum ~/box-test/*/logobak.img
   ```

8. **Check** that there are 5 lines, and that the long code at the start is the same in all of them.

## T028: the full backup

9. **Run the backup.** `time` shows how long it takes:

   ```console
   time $H --no-fetch backup --dir ~/box-backup
   ```

   It should end with `Backup is complete and verified`. If it stops with an error, run it again: it
   continues with the partitions that are still missing.

10. **Verify it.** This doesn't use the box. It should end with `All saved partitions are intact`, and
    `Not in this backup` should list only `userdata, cache, sdcard`:

    ```console
    .venv/bin/python -B .venv/bin/hiburn --device hi3798mv100 verify_backup --dir ~/box-backup
    ```

11. **Copy the folder `~/box-backup` to a second place**, such as a USB drive, and verify the copy with the
    command of step 10 and its own path.

12. **Note the results:** whether the 5 codes were the same, the last lines of steps 9 and 10, and the time.

## Finish

13. **Put the network back:**

    ```console
    sudo ip addr del 192.168.10.2/24 dev $PORT
    sudo nmcli device set $PORT managed yes
    sudo systemctl start tftpd-hpa
    ```

14. Power cycle the box. Android starts as usual.

**Keep both copies private.** They contain the box's MAC address and may contain personal data. Never add
them to the git repository.

## If something goes wrong

| Message | What to do |
|---|---|
| "The console is not ready, retry without --no-fetch" | The box has restarted. Remove `--no-fetch`, switch the box off and run the command again |
| "port 69 is already in use" or "doesn't have the address" | Repeat step 4 |
| "was damaged on the way", or a transfer without progress | Check the cable and run the same command again |
| "failed to confirm that ... eMMC blocks" | Stop. The box could not read its storage; look into the message first |
| "already exists but isn't recorded" | Use another folder |
