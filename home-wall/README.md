# Home wall setup (Moonboard B)

This branch, `home-wall`, is the MoonBoard LED program from [e-sr/moonboard](https://github.com/e-sr/moonboard)
as it runs on our Raspberry Pi. That Pi is **Moonboard B**, the right side of the wall: 2017, with
2019 half a hold down and to the right. It's a Pi with Raspbian 12 (bookworm), and the program
lives in `/home/pi/moonboard`.

## Changes from upstream

**`ble/moonboard_BLE_service.py`**
- Any phone connects with no pairing: the official MoonBoard app and the Board Lights app.
- It advertises as "Moonboard B".
- Advertising restarts after every connect and disconnect, so the board stays visible to other
  phones and several devices can be connected at once.
- It only takes data from phones' writes in the btmon output, so other Bluetooth traffic can't
  garble a problem.

**`ble/moonboard_app_protocol.py`**
- `l##` clears the board.
- Bad or empty pieces are skipped.
- Flags (`~...*`) work whether they come on their own or in front of a problem.
- Extra colour letters for the Board Lights app:

  | Letters | Colour | Hold |
  |---|---|---|
  | `U`, `V`, `W` | light, full and dark blue | start, hand, finish of the hold above the LED (2017) |
  | `X`, `Y`, `Z` | light, full and dark green | start, hand, finish of the hold beside the LED (2019) |

**`led/moonboard.py`**
- Standard colours: start green, hand blue, finish red.
- The `START2/MOVES2/TOP2` and `START3/MOVES3/TOP3` colours for those letters.

**`run.py`**: uses `led_mapping_sequential.json`.

**`scripts/run.sh`**: just a line break, no change to what it runs.

## Files from outside the repo on the Pi (`home-wall/`)

| File | Where it goes on the Pi |
|---|---|
| `systemd/moonboard.service`, `systemd/com.moonboard.service` | `/lib/systemd/system/` (the LED and Bluetooth services) |
| `etc-bluetooth/main.conf` | `/etc/bluetooth/main.conf`. Pairing with no PIN (`NoInputNoOutput`, `JustWorksRepairing = always`), always pairable and discoverable |
| `systemd/boardlights-download.service`, `boardlights-download/index.html` | `/etc/systemd/system/` and `/home/pi/boardlights-download/`. A small web page on port 80 for downloading the Board Lights app; put `BoardLights.apk` next to `index.html` |
| `bin/moonboard-keep` | `/usr/local/bin/moonboard-keep` (executable). Copies changed files onto the read-only card; see "Power cuts" in the main README |
| `etc-systemd/journald-moonboard.conf` | `/etc/systemd/journald.conf.d/`. Keeps the log small, since it lives in memory when the card is read-only |

After copying service files: `sudo systemctl daemon-reload`, then restart the service you
changed.
