# M5 StickS3 tally light (UiFlow2 MicroPython).
# Send OSC to <IP shown on screen>:8000. /tally/onair = on air (red);
# /tally/off or /tally/preview = off air (black). Arguments are ignored.
# Key1 (front button) shows WiFi, IP and battery for 5 s while off air.
# Hold Key1 for 3 s for WiFi setup: the Stick becomes hotspot "Tally-XXXX";
# join it and open 192.168.4.1. Setup also starts if there is no WiFi config
# or the Stick can't connect within 30 s of power-on.
# /message "text" shows text on screen (wrapped); /message "" clears it.
# /lost beeps and flashes the screen white for 5 s.
# /rick plays a short original jingle.
# /screen 0-100 sets screen brightness in percent (20% at startup).
import struct

try:
    from wifi_config import SSID, PASSWORD  # gitignored; copy wifi_config.example.py
except ImportError:
    SSID = PASSWORD = ""  # lets test_parse.py import this file on a fresh clone
PORT = 8000
ONAIR_ADDRESS = "/tally/onair"
OFF_ADDRESSES = ("/tally/off", "/tally/preview")
MSG_ADDRESS = "/message"
LOST_ADDRESS = "/lost"
LOST_MS = 5000
FLASH_MS = 250  # half-period of the /lost flash
RICK_ADDRESS = "/rick"
SCREEN_ADDRESS = "/screen"
DEFAULT_BRIGHTNESS = 20  # percent, at startup
# Original jingle: (frequency Hz, length ms); 0 Hz = rest.
C5, D5, E5, F5, G5, A5, B5, C6 = 523, 587, 659, 698, 784, 880, 988, 1047
JINGLE = [
    (C5, 150), (E5, 150), (G5, 150), (C6, 300), (0, 100),
    (A5, 150), (G5, 150), (E5, 300), (0, 100),
    (F5, 150), (A5, 150), (C6, 150), (B5, 300), (0, 100),
    (G5, 150), (D5, 150), (E5, 150), (C5, 450),
]
INFO_MS = 5000  # how long Key1 shows WiFi + IP
HOLD_MS = 3000  # hold Key1 this long to enter WiFi setup
BOOT_CONNECT_MS = 30000  # at power-on, go to WiFi setup if not connected by then
SETUP_TIMEOUT_MS = 300000  # setup reboots to retry the saved WiFi after this
CONFIG_PATH = "/flash/wifi_config.py"


def parse_osc(data):
    """Return (address, first_arg) or None. first_arg is None if no args."""
    end = data.find(b"\0")
    if end < 1 or data[0:1] != b"/":
        return None
    addr = data[:end].decode()
    i = (end + 4) & ~3  # skip null padding to 4-byte boundary
    if data[i:i + 1] != b",":
        return addr, None
    tend = data.find(b"\0", i)
    tags = data[i + 1:tend]
    j = (tend + 4) & ~3
    if not tags:
        return addr, None
    t = tags[0:1]
    if t == b"i":
        return addr, struct.unpack(">i", data[j:j + 4])[0]
    if t == b"f":
        return addr, struct.unpack(">f", data[j:j + 4])[0]
    if t == b"T":
        return addr, 1
    if t == b"F":
        return addr, 0
    if t == b"s":
        return addr, data[j:data.find(b"\0", j)].decode()
    return addr, None


def wrap(text, max_w, width):
    """Split text into lines no wider than max_w, using width(str) to measure."""
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split():
            while width(word) > max_w:  # hard-break words too long for one line
                k = len(word)
                while k > 1 and width(word[:k]) > max_w:
                    k -= 1
                if line:
                    lines.append(line)
                    line = ""
                lines.append(word[:k])
                word = word[k:]
            test = line + " " + word if line else word
            if width(test) <= max_w:
                line = test
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def unquote_plus(s):
    """Decode an application/x-www-form-urlencoded value."""
    s = s.replace("+", " ")
    out = bytearray()
    i = 0
    while i < len(s):
        if s[i] == "%" and i + 2 < len(s):
            try:
                out.append(int(s[i + 1:i + 3], 16))
                i += 3
                continue
            except ValueError:
                pass
        out.extend(s[i].encode())
        i += 1
    return bytes(out).decode()


def parse_form(body):
    form = {}
    for pair in body.split("&"):
        k, _, v = pair.partition("=")
        form[unquote_plus(k)] = unquote_plus(v)
    return form


def config_text(ssid, password):
    return "SSID = %r\nPASSWORD = %r\n" % (ssid, password)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def setup_page(nets, note=""):
    opts = "".join('<option value="%s">' % esc(n) for n in nets)
    return (
        '<!doctype html><meta name=viewport content="width=device-width">'
        "<title>Tally WiFi setup</title>"
        '<body style="font-family:sans-serif;max-width:24em;margin:2em auto;padding:0 1em">'
        "<h2>Tally WiFi setup</h2>%s"
        '<form method=post action="/">'
        "<p>Network<br><input name=ssid list=nets required style=width:100%%>"
        "<datalist id=nets>%s</datalist>"
        "<p>Password<br><input name=pw type=password style=width:100%%>"
        "<p><button>Save and restart</button></form>" % (note, opts)
    )


def wifi_setup(show):
    """Run a hotspot with a WiFi form; saves wifi_config.py and reboots. Never returns."""
    timeout_ms = SETUP_TIMEOUT_MS if SSID else None  # with a saved network, give up and retry it
    import network, socket, time, machine

    sta = network.WLAN(network.STA_IF)
    sta.active(True)
    try:
        sta.disconnect()
    except OSError:
        pass
    show(0x000000, "WiFi setup", "Scanning...")
    nets = []
    try:
        for n in sta.scan():
            try:
                name = n[0].decode()
            except Exception:
                continue
            if name and name not in nets:
                nets.append(name)
    except OSError:
        pass
    ap = network.WLAN(network.AP_IF)
    ap.active(True)
    name = "Tally-%02X%02X" % tuple(ap.config("mac")[-2:])
    ap.config(essid=name, authmode=network.AUTH_OPEN)
    ip = ap.ifconfig()[0]
    show(0x000000, "WiFi setup", "Join " + name, "Open " + ip)
    print("wifi setup: join", name, "open http://" + ip)

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", 80))
    srv.listen(2)
    srv.settimeout(1)
    start = time.ticks_ms()
    head_ok = b"HTTP/1.0 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n\r\n"
    while True:
        if timeout_ms and time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
            machine.reset()
        try:
            c, _ = srv.accept()
        except OSError:
            continue
        try:
            c.settimeout(5)
            req = c.recv(1024)  # shortcut: assumes headers arrive in the first 1 KB, fine for browsers
            k = req.find(b"\r\n\r\n")
            head, body = req[:k].decode(), req[k + 4:]
            if head.startswith("POST"):
                n = 0
                for line in head.lower().split("\r\n"):
                    if line.startswith("content-length:"):
                        n = int(line[15:])
                while len(body) < n:
                    more = c.recv(n - len(body))
                    if not more:
                        break
                    body += more
                form = parse_form(body.decode())
                if form.get("ssid"):
                    with open(CONFIG_PATH, "w") as f:
                        f.write(config_text(form["ssid"], form.get("pw", "")))
                    c.sendall(head_ok + (
                        "<!doctype html><meta name=viewport content=\"width=device-width\">"
                        "<body style=font-family:sans-serif><h2>Saved</h2>"
                        "<p>The tally is restarting and will join %s." % esc(form["ssid"])
                    ).encode())
                    c.close()
                    show(0x000000, "Saved", "Restarting...")
                    time.sleep(2)
                    machine.reset()
            c.sendall(head_ok + setup_page(nets).encode())
        except Exception as e:
            print("setup http error", e)
        finally:
            c.close()


def main():
    import M5, network, socket, time

    M5.begin()
    M5.Speaker.setVolume(200)
    lcd = M5.Lcd
    lcd.setRotation(1)
    lcd.setBrightness(DEFAULT_BRIGHTNESS * 255 // 100)

    def show(colour, *lines):
        lcd.fillScreen(colour)
        lcd.setTextColor(0xFFFFFF, colour)
        lcd.setTextSize(1.5)
        h = lcd.fontHeight() + 2
        y = (lcd.height() - h * len(lines)) // 2
        for line in lines:
            lcd.drawCenterString(line, lcd.width() // 2, y)
            y += h

    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not SSID:
        wifi_setup(show)

    hold = [None]  # ticks_ms when Key1 went down

    def key1_held():
        """True once Key1 has been held for HOLD_MS. Call after M5.update()."""
        if not M5.BtnA.isPressed():
            hold[0] = None
            return False
        if hold[0] is None:
            hold[0] = time.ticks_ms()
        return time.ticks_diff(time.ticks_ms(), hold[0]) > HOLD_MS

    def connect(boot=False):
        show(0x000000, "Connecting", SSID, "Hold Key1: setup")
        t = None
        start = time.ticks_ms()
        while not wlan.isconnected():
            M5.update()
            if key1_held():
                wifi_setup(show)
            if boot and time.ticks_diff(time.ticks_ms(), start) > BOOT_CONNECT_MS:
                wifi_setup(show)  # wrong network? let the user fix it
            if t is None or time.ticks_diff(time.ticks_ms(), t) > 15000:  # (re)try a stuck attempt
                t = time.ticks_ms()
                try:
                    wlan.disconnect()
                    wlan.connect(SSID, PASSWORD)
                except OSError as e:  # radio can be busy just after boot
                    print("wifi connect error", e)
                    t = time.ticks_add(t, -12000)  # try again in ~3 s
            time.sleep_ms(200)
        ip = wlan.ifconfig()[0]
        print("tally listening on", ip, PORT)
        # fresh socket after every (re)connect, the IP may have changed
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("0.0.0.0", PORT))
        s.settimeout(0.05)  # short, so the button and WiFi are checked often
        return s, ip

    on_air = False
    message = ""
    info_until = 0  # ticks_ms when the Key1 info screen should go away
    lost_start = None  # ticks_ms when /lost arrived
    lost_phase = -1
    rick_start = None  # ticks_ms when /rick arrived
    rick_note = -1

    def render():
        if info_until and not on_air:
            bat = "Battery %d%%" % M5.Power.getBatteryLevel()
            if M5.Power.isCharging():
                bat += " chg"
            show(0x000000, "WiFi OK", SSID, ip, bat)
            return
        lines = wrap(message, lcd.width() - 8, lcd.textWidth) if message else []
        if on_air:
            show(0xFF0020, "ON AIR", *lines)  # touch of blue offsets the panel's orange cast
        else:
            show(0x000000, *lines)  # blank unless there's a message

    sock, ip = connect(boot=True)
    render()

    while True:
        if not wlan.isconnected():
            sock.close()
            sock, ip = connect()
            on_air = False  # tally state unknown after a drop; wait for the next message
            render()
            continue
        M5.update()
        if key1_held():
            sock.close()
            wifi_setup(show)
        if M5.BtnA.wasPressed() and not on_air:
            info_until = time.ticks_add(time.ticks_ms(), INFO_MS)
            render()
        if info_until and time.ticks_diff(time.ticks_ms(), info_until) > 0:
            info_until = 0
            render()
        if lost_start is not None:
            elapsed = time.ticks_diff(time.ticks_ms(), lost_start)
            if elapsed >= LOST_MS:
                lost_start = None
                render()
            elif elapsed // FLASH_MS != lost_phase:
                lost_phase = elapsed // FLASH_MS
                if lost_phase % 2 == 0:
                    lcd.fillScreen(0xFFFFFF)
                    M5.Speaker.tone(2000, FLASH_MS)
                else:
                    render()
        if rick_start is not None:
            elapsed = time.ticks_diff(time.ticks_ms(), rick_start)
            t, n = 0, 0
            while n < len(JINGLE) and t + JINGLE[n][1] <= elapsed:
                t += JINGLE[n][1]
                n += 1
            if n >= len(JINGLE):
                rick_start = None
                sock.settimeout(0.05)
            elif n != rick_note:
                rick_note = n
                freq, ms = JINGLE[n]
                if freq:
                    M5.Speaker.tone(freq, ms - 20)  # small gap between notes
        try:
            data, _ = sock.recvfrom(512)
        except OSError:
            continue  # timeout
        try:
            msg = parse_osc(data)
        except Exception:
            continue  # malformed packet
        if not msg:
            continue
        if msg[0] == ONAIR_ADDRESS:
            on_air = True
        elif msg[0] in OFF_ADDRESSES:
            on_air = False
        elif msg[0] == MSG_ADDRESS:
            message = msg[1] if isinstance(msg[1], str) else ""
        elif msg[0] == SCREEN_ADDRESS:
            if isinstance(msg[1], (int, float)):
                pct = min(100, max(0, msg[1]))
                lcd.setBrightness(int(pct * 255 / 100))
            continue
        elif msg[0] == RICK_ADDRESS:
            rick_start = time.ticks_ms()
            rick_note = -1
            sock.settimeout(0.01)  # tighter loop keeps note timing even
            continue
        elif msg[0] == LOST_ADDRESS:
            lost_start = time.ticks_ms()
            lost_phase = -1
            continue
        else:
            continue
        info_until = 0
        render()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise
    except Exception as e:  # never leave a frozen tally: log and reboot
        import sys, time, machine
        sys.print_exception(e)
        time.sleep(2)
        machine.reset()
