# List the partitions on the box (T013, H1)

These steps only read from the box. The Ethernet cable isn't needed.

1. **Close `picocom`** if it's open: press Ctrl-A, then Ctrl-X. Only one program can use the serial port at
   a time.

2. **Check the serial adapter.** It should be plugged into the PC and wired to the box. This should print
   `/dev/ttyUSB0`:

   ```console
   ls /dev/ttyUSB0
   ```

3. **Go to the project folder**, the one that contains `hiburn_app.py`:

   ```console
   cd path/to/hiburn
   ```

4. **Delete the cache folders owned by root.** They hold only temporary files, and come from running HiBurn
   with `sudo`:

   ```console
   sudo rm -rf hiburn/__pycache__ __pycache__
   ```

5. **Set the shortcut.** It lasts until the terminal is closed. `-B` stops the cache folders from coming
   back:

   ```console
   H="sudo .venv/bin/python -B .venv/bin/hiburn --device hi3798mv100 --serial /dev/ttyUSB0:115200"
   ```

6. **Switch the box off**, then run:

   ```console
   $H partitions
   ```

7. **When HiBurn asks for a power cycle, switch the box on.** Don't press any keys; HiBurn stops the startup
   itself.

8. **Check the list.** It should show 22 partitions, including these:

   ```text
   fastboot             0 MiB       1 MiB  never written
   kernel             150 MiB      40 MiB
   sdcard            3048 MiB    4408 MiB  not in default backup
   ```

9. **Save the output** to record the result. It doesn't include the box's MAC address, as long as `-v` isn't
   used.

When finished, power cycle the box. Android starts as usual.

## If something goes wrong

| Message | What to do |
|---|---|
| "The device is running Android or Linux" | Switch the box off and repeat steps 6 and 7 |
| "Nothing received from the device" | Check the box's power, the wiring and the adapter |
| The port is busy, or the output is garbled | Close `picocom` and anything else using the port |
| Anything about `blkdevparts` or a "bad partition layout" | Stop, and look into the message before going on |
