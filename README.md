# moonboard-pi: Moonboard B, our home wall's LED controller
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

This is the program on the Raspberry Pi that lights the holds on the right side of our home
MoonBoard wall. It makes the Pi act like an official MoonBoard LED box called **Moonboard B**, so
phones can light problems on it with Bluetooth.

It's a fork of [e-sr/moonboard](https://github.com/e-sr/moonboard), which hasn't changed in years.
The original README, with the build guides for the wall and LEDs, is now
[doc/UPSTREAM-README.md](doc/UPSTREAM-README.md).

## Our wall

The wall has two MoonBoards side by side, each with its own LED controller:

| Side | Controller | Hold sets |
|---|---|---|
| Left: **Moonboard A** | The official MoonBoard LED box | 2024, with 2016 half a hold down and to the left |
| Right: **Moonboard B** | This program on a Raspberry Pi | 2017, with 2019 half a hold down and to the right |

On each side, the second set sits between the holes of the first, so one LED serves two holds.

Moonboard B has 198 LEDs, one per grid hole (11 columns × 18 rows). They're WS281x pixels on the
Pi's GPIO, driven with `PiWS281x`. The strip runs up and down the columns in a snake pattern
(`led/led_mapping_sequential.json`).

## Apps that work with it

- **The official MoonBoard app.** It connects to "Moonboard B" with no pairing needed.
- **Board Lights** ([jackalak/moonboard-lights](https://github.com/jackalak/moonboard-lights)):
  our own Android app for both boards, including problems that use both sides of the wall.
  The Pi offers it for download on its web page (see below).

Several phones can be connected at once.

## Colours

| Letter | Colour | Used for |
|---|---|---|
| `S` / `P` / `E` | green / blue / red | Standard MoonBoard start / hand / finish |
| `U` / `V` / `W` | light / full / dark blue | Start / hand / finish of the hold **above** the LED (2017) |
| `X` / `Y` / `Z` | light / full / dark green | Start / hand / finish of the hold **beside** the LED (2019) |

`U` to `Z` are used only by Board Lights. In Board Lights' mixed-wall mode, red means both holds
of one LED are in the problem. Sending `l##` clears the board.

## What runs on the Pi

The Pi runs Raspberry Pi OS 12 (bookworm), and the program lives in `/home/pi/moonboard`. There
are three systemd services:

| Service | What it does |
|---|---|
| `moonboard.service` | Drives the LEDs (`scripts/run.sh` → `run.py`); log in `/var/log/moonboard` |
| `com.moonboard.service` | The Bluetooth side: shows up as "Moonboard B" and passes problems to the LEDs |
| `boardlights-download.service` | A web page on port 80 for downloading the Board Lights app |

Network: Ethernet `192.168.0.10` and Wi-Fi `192.168.0.11`, both on the D-Link network. The app's
download page is <http://192.168.0.10> (use a phone on the D-Link Wi-Fi, in Chrome).

## Pi OS setup we had to do

The upstream install scripts (`install/`) were written for an older Raspbian. Apart from the code
changes, these are the changes we made to the OS so the Pi works the way we want. Before changing a
system file we saved a dated copy next to it (`*.bak-2026…`).

**1. Fixed IP addresses (NetworkManager).** Bookworm uses NetworkManager, not `dhcpcd`, so the
addresses are set on its connections:

```bash
sudo nmcli con modify "Wired connection 1" ipv4.method manual ipv4.addresses 192.168.0.10/24 \
    ipv4.gateway 192.168.0.1 ipv4.dns 192.168.0.1
sudo nmcli con modify dlink-8990 ipv4.method manual ipv4.addresses 192.168.0.11/24 \
    ipv4.gateway 192.168.0.1 ipv4.dns 192.168.0.1
sudo nmcli con up "Wired connection 1"; sudo nmcli con up dlink-8990
```

**2. Bluetooth with no pairing (`/etc/bluetooth/main.conf`).** The full file is in
`home-wall/etc-bluetooth/main.conf`. The settings that matter:

| Section | Setting | Why |
|---|---|---|
| `[GATT]` | `Channels = 1` | Turns off EATT (BlueZ 5.66 has it on by default). With EATT on, phones showed a pairing popup and then got dropped. This was the main fix for "any phone connects". |
| `[General]` | `AgentCapability = NoInputNoOutput`, `JustWorksRepairing = always` | If a phone does ask to pair, it goes through with no PIN. |
| `[General]` | `DiscoverableTimeout = 0`, `PairableTimeout = 0`, `AlwaysPairable = true` | The board stays visible all the time. |
| `[Policy]` | `AutoEnable=true` | Bluetooth turns on at boot. |

Then `sudo systemctl restart bluetooth`, followed by `com.moonboard` and `moonboard`.

**3. Old pairings removed.** Phones paired in the past made the connection flaky. We backed up
`/var/lib/bluetooth` to `/home/pi/bluetooth-pairings-backup-20261218` and removed the pairings
with `bluetoothctl remove <address>`. Nothing needs to be paired now. If a phone has trouble,
"forget" Moonboard B in the phone's Bluetooth settings and connect from the app again.

**4. The Bluetooth service reads `btmon`.** `com.moonboard` runs as root and starts `sudo btmon`
to read what phones write. `btmon` comes with BlueZ. The decoder expects BlueZ 5.66's output
(each write on one "Data:" line), so check it again after a big OS upgrade.

**5. `sudo` with no password for `pi`.** `scripts/run.sh` runs `run.py` with `sudo`, because the LED
driver needs root for the GPIO. Pi OS gives `pi` password-free `sudo` by default; keep it that way.

**6. Services start at boot.** `moonboard`, `com.moonboard` and `boardlights-download` are all
`systemctl enable`d. The unit files are in `home-wall/systemd/`.

**7. Reaching it from the main network.** The Pi sits on the D-Link's network (192.168.0.x). The
D-Link's WAN side is `192.168.1.83` on the main router, and it forwards only port 22 (SSH) to the
Pi. So from the main network you can SSH in, but the download page works only on the D-Link Wi-Fi.

**8. Power.** The Pi has lost power several times (unclean shutdowns), but it hasn't reported low
voltage (`vcgencmd get_throttled` is `0x0`). A dedicated outlet or small UPS would protect the SD
card.

## Changes from e-sr/moonboard

See [home-wall/README.md](home-wall/README.md) for:
- the full list of code changes (no-pairing Bluetooth, the new colour letters, clearing,
  reliability fixes);
- the system files that live outside the repo on the Pi (systemd units, `/etc/bluetooth/main.conf`,
  the download page) and where each one goes.

## Updating the Pi

The Pi's `/home/pi/moonboard` is a git checkout of the `home-wall` branch; this repo has it as the
`pi` remote. After changing code, copy it to the Pi, then restart the service:

```bash
sudo systemctl restart moonboard com.moonboard
```

After changing a service file, also run `sudo systemctl daemon-reload`.

## Licence

GPL-3.0, the same as upstream ([LICENCE](LICENCE)).
