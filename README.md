# M5 Tally Light

A WiFi camera tally light for the **M5Stack StickS3**, controlled over OSC (UDP).
The screen turns red when the camera is on air and black when it is off air.

## Features

- Red **ON AIR** screen / black off-air screen
- Text messages on screen
- "Lost" mode: beeps and flashes the screen to find the unit
- Adjustable screen brightness (20% at startup)
- Key1 (front button) shows WiFi, IP address and battery level for 5 s
- WiFi setup from your phone: no computer needed to change networks
- Reconnects automatically if WiFi drops; reboots itself after a crash

## OSC commands

Send OSC messages to UDP port **8000** on the Stick's IP address (press Key1 to see it).

| Address | Argument | Effect |
|---|---|---|
| `/tally/onair` | none | On air (red screen) |
| `/tally/off` | none | Off air (black screen) |
| `/tally/preview` | none | Off air (black screen) |
| `/message` | string | Show text on screen (wrapped). An empty string clears it |
| `/lost` | none | Beep and flash for 5 s |
| `/screen` | 0–100 (int or float) | Screen brightness in percent. 0 turns the backlight off |
| `/rick` | none | Play a short jingle |

Any arguments sent with `/tally/...` are ignored. A message fits about 5 lines of roughly 20 characters.

## WiFi setup

Hold **Key1 for 3 s**. The Stick becomes an open WiFi hotspot called `Tally-XXXX`
and its screen shows the address to open.

1. On your phone, join the `Tally-XXXX` network (it has no internet; that's expected).
2. Open `http://192.168.4.1`.
3. Pick or type your network name, enter the password and tap **Save and restart**.

Setup also starts by itself when no WiFi is saved, or when the Stick can't connect
within 30 s of power-on. In that case it gives up after 5 minutes and retries the
saved network. A WiFi drop during a show never starts setup; the Stick just reconnects.

## Installation

### Easy way: install from your browser

Open the [web installer](https://splashaudio.github.io/M5_Tally_light/) in Chrome or Edge on a computer and follow the three steps:
put the Stick in download mode (hold power until the green LED blinks), click **Install**, then power-cycle it
(double-tap power to switch off, press once to switch on) and set up WiFi from your phone.

### Manual install

#### What you need

- M5Stack StickS3 and a USB-C data cable
- A computer with Python 3
- A 2.4 GHz WiFi network

#### 1. Flash UiFlow2 firmware

Install [M5Burner](https://docs.m5stack.com/en/download), pick the **UiFlow2** firmware for the StickS3 and burn it to the device.

#### 2. Get the code

```bash
git clone https://github.com/Splashaudio/M5_Tally_light.git
```

```bash
cd M5_Tally_light
```

#### 3. Set your WiFi details (optional)

You can skip this and use [WiFi setup](#wifi-setup) on the Stick instead.

```bash
cp tally/wifi_config.example.py tally/wifi_config.py
```

Edit `tally/wifi_config.py` and enter your network name and password. This file is gitignored, so your password is never committed.

#### 4. Install mpremote

```bash
pip3 install mpremote pyserial
```

#### 5. Stop the running program

UiFlow starts a program at boot, which blocks file uploads. Open the REPL, press **Ctrl-C** a few times until you see a `>>>` prompt, then exit with **Ctrl-]**:

```bash
python3 -m mpremote
```

#### 6. Copy the files to the Stick

```bash
python3 -m mpremote resume cp tally/main.py :/flash/main.py
```

If you made `wifi_config.py` in step 3:

```bash
python3 -m mpremote resume cp tally/wifi_config.py :/flash/wifi_config.py
```

#### 7. Run `main.py` at boot (skip the UiFlow menu)

```bash
python3 -m mpremote resume exec "import esp32; n = esp32.NVS('uiflow'); n.set_u8('boot_option', 0); n.commit()"
```

To get the UiFlow menu back later, hold **Key1 (BtnA)** while pressing reset.

#### 8. Restart

Press the reset button on the Stick. It shows **Connecting** and then goes black once it is on WiFi. Press Key1 to see its IP address. If you skipped step 3, it starts [WiFi setup](#wifi-setup) instead.

Tip: reserve the Stick's IP address in your router (DHCP reservation) so the address does not change.

## Testing

Send commands from any OSC tool (Companion, TouchOSC, QLab, etc.), or from Python:

```bash
pip3 install python-osc
```

```bash
python3 -c "from pythonosc.udp_client import SimpleUDPClient as C; C('192.168.0.50', 8000).send_message('/tally/onair', [])"
```

Replace `192.168.0.50` with the IP the Stick shows.

To run the parser tests on your computer:

```bash
python3 tally/test_parse.py
```

## Notes

- After a WiFi drop the tally returns to off air until the next command arrives.
- The UiFlow boot logo may appear at full brightness before the tally starts.
- To change the startup brightness, edit `DEFAULT_BRIGHTNESS` in `tally/main.py`.

## Building the installer image

`docs/tally-sticks3.bin` is UiFlow2 firmware with `main.py` already on it. To rebuild it after changing `main.py`,
follow the steps at the top of [tools/build_image.py](tools/build_image.py), then run:

```bash
python3 tools/build_image.py path/to/uiflow-...-sticks3-....bin
```

It refuses to write an image containing WiFi details, so build from a freshly erased Stick.

## Files

- `tally/main.py`: the tally firmware
- `tally/wifi_config.example.py`: template for your WiFi details
- `tally/test_parse.py`: tests for the OSC parser, text wrapping and setup form
- `docs/`: the web installer page and firmware image (served by GitHub Pages)
- `tools/build_image.py`: builds the installer image
- `BlinkTest/`: a simple screen-flash test sketch for the StickS3
