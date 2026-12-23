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

## Wiring the lights to the Pi

The LEDs are 5 V **WS2811 / WS2812 ("NeoPixel")** pixels on one data line. The program drives them
with the `rpi_ws281x` library through BiblioPixel's `PiWS281X` driver, which uses **GPIO 18**.

![Wiring on the Pi header (from the upstream project)](doc/raspi_wiring.png)

**Pi header pins** (the same on every 40-pin Pi):

| LED strip wire (colours vary) | Pi pin |
|---|---|
| **Data** (often green) | **Pin 12 = GPIO 18** |
| **Ground** (often white or black) | **Pin 6 (GND)**, and to the power supply's **−** |
| **5 V** (often red) | The power supply's **+**, **not** the Pi |

```
 Pi 40-pin header (USB ports at the bottom)      5 V power supply
   pin 2  (5V)   o o  pin 1                         +  ──────────────┬──── 5 V into strip start
   pin 4  (5V)   o o                                                 └──── 5 V into strip end (and middle)
   pin 6  (GND)  o o  ──── GND ───────────────────  −  ───┬──────────────── GND into strip start
                 o o                                       └──────────────── GND into strip end
   pin 12 (GPIO18) o o
         │
         └──── DATA ── (330 Ω resistor, optional) ──── DATA IN at strip start (arrow side)
```

**Steps**
1. **Power off** the supply and the Pi.
2. **Find the strip's start**: WS281x strips only take data one way; the arrows on the strip point
   away from the input end. Connect data to the input end.
3. **Data:** Pi **pin 12 (GPIO 18)** → the strip's DATA IN. A 330 Ω resistor in the line, close to
   the strip, protects the first LED. If the first LEDs flicker or show wrong colours, add a
   3.3 V → 5 V level shifter (for example a 74AHCT125) between the Pi and the strip.
4. **Ground:** join the Pi's **pin 6 (GND)**, the power supply's **−** and the strip's GND. A shared
   ground is required, or the data signal won't work.
5. **5 V for the LEDs:** from the power supply straight to the strip, **at both ends** (and the
   middle on a long run). 198 LEDs can draw up to about 12 A at full white, which is far more than
   the Pi can pass, and long strips turn red/yellow at the far end without extra feeds. Use a
   5 V supply of at least 60 W (the upstream build used a Mean Well MDR-60-5).
6. **Powering the Pi:** either its own USB-C/micro-USB supply (simplest), or the same 5 V supply
   into pin 2 or 4. Pins 2 and 4 bypass the Pi's fuse, so only do that with a good, fused 5 V
   supply.
7. **Lay the strip** so LED 0 is at **A1** (bottom-left), then snake: up column A to A18, down
   column B from B18 to B1, up column C, and so on to K. That's 11 × 18 = 198 LEDs, matching
   `led/led_mapping_sequential.json`. A different path needs a different mapping file
   (`led/create_nth_led_layout.py` helps make one).

**Testing**
```bash
sudo systemctl stop moonboard.service
cd ~/moonboard/led
sudo python3 moonboard.py --driver_type PiWS281x --led_mapping led_mapping_sequential.json
sudo systemctl start moonboard.service
```
This runs the LED layout test for 10 seconds (`--duration` changes it), so you can check that the
LEDs light in order from A1. Or just connect with the MoonBoard app or Board Lights and light a problem.

**If the lights misbehave**
- **Nothing lights:** check data goes into the strip's input end, the grounds are joined, and
  `/var/log/moonboard` shows the `PiWS281x` driver starting (not the dummy driver).
- **Random colours / flicker:** shorten the data wire, add the resistor or a level shifter.
- **Pi 3 / Pi 4:** GPIO 18 uses the PWM hardware that also drives the headphone jack. If the LEDs
  glitch, turn the Pi's audio off: `dtparam=audio=off` in `/boot/firmware/config.txt`, then reboot.
- **Pi 5:** not supported by `rpi_ws281x`.
- **Colours swapped** (red shows as green): the strip uses a different colour order (GRB vs RGB);
  the channel order is set where `PiWS281X` is created in `led/moonboard.py`.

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
| `U` / `V` / `W` | blue | Start / hand / finish of the hold **above** the LED (2017) |
| `X` / `Y` / `Z` | green | Start / hand / finish of the hold **beside** the LED (2019) |

`U` to `Z` are used only by Board Lights. Start, hand and finish are lit the same, at full
brightness (lighter and darker shades were hard to tell apart on the wall); the app's picture
shows which is which. In Board Lights' mixed-wall mode, red means both holds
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

## Power cuts

Our wall's power is switched off between sessions, so the Pi loses power without being shut
down. To keep that from damaging the SD card the Pi runs with a read-only card: Raspberry Pi OS's
overlay file system. Everything written while the Pi is on (logs, Bluetooth state) lives in
memory and is gone at the next start; the card itself is never written.

Turn it on (once, with steady power: it rebuilds the start-up files, which takes a few minutes):

```bash
sudo raspi-config nonint enable_overlayfs   # the system: changes go to memory
sudo raspi-config nonint enable_bootro      # the boot partition: read-only
sudo reboot
```

`home-wall/etc-systemd/journald-moonboard.conf` goes to `/etc/systemd/journald.conf.d/` first, so
the log can't fill the memory.

**Updating a Pi in this mode.** A changed file is lost at the next start unless it is copied onto
the card. `home-wall/bin/moonboard-keep` (installed as `/usr/local/bin/moonboard-keep`) does that
for the files or folders you name. Restart the Pi afterwards, so it runs from the card's copy:

```bash
sudo moonboard-keep /home/pi/moonboard /home/pi/boardlights-download
sudo reboot
```

It takes its copy first and then writes it to the card file by file, and it never removes a
folder on the card. That matters: the running system sits on top of the card, and removing a
folder underneath it leaves that folder empty. Don't change files under `/media/root-ro` by hand
while the Pi is running. Files you deleted are not taken off the card by `moonboard-keep`.

For bigger changes (new packages, system settings) turn the mode off, restart, make the change,
and turn it on again: `sudo raspi-config nonint disable_overlayfs`, `disable_bootro`, `sudo reboot`.

Checked by cutting a Pi off mid-run (`echo b > /proc/sysrq-trigger`): it came back with every
service running, a kept file was still there and an unkept one was gone.

## A second Pi

Every Pi runs the same code. Two things keep them apart:

- **Name.** The board shows up as "Moonboard B" unless the Pi has a one-line file
  `/etc/moonboard-name` with another name (at most 29 plain characters), for example:

  ```bash
  echo "Moonboard A" | sudo tee /etc/moonboard-name
  sudo systemctl restart com.moonboard
  ```

- **Bluetooth address.** The board advertises from an address made from the Pi's own Bluetooth
  address with the top two bits set (`B8:27:EB:…` becomes `F8:27:EB:…`), so two Pis never share
  one and a phone that remembers one board doesn't connect to the other.

To set up another Pi: copy this branch to `/home/pi/moonboard`, install the packages and the
system files listed under "What runs on the Pi" and "Pi OS setup we had to do", give it its own
name file, and enable the services. A card copied from a working Pi also carries that Pi's SSH
host keys, paired phones and saved Wi-Fi: make new host keys (`sudo rm /etc/ssh/ssh_host_*` then
`sudo ssh-keygen -A`) and remove what it shouldn't keep.

## Updating the Pi

The Pi's `/home/pi/moonboard` holds the files of the `home-wall` branch (a plain copy, not a git
checkout). After changing code, copy it to the Pi, then restart the service:

```bash
sudo systemctl restart moonboard com.moonboard
```

After changing a service file, also run `sudo systemctl daemon-reload`.

## Licence

GPL-3.0, the same as upstream ([LICENCE](LICENCE)).
