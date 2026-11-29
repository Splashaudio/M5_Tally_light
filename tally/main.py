# M5 StickS3 tally light (UiFlow2 MicroPython).
# Send OSC to <IP shown on screen>:8000. /tally/onair = on air (red);
# /tally/off or /tally/preview = off air (black). Arguments are ignored.
# Key1 (front button) shows WiFi, IP and battery for 5 s while off air.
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

    def connect():
        show(0x000000, "Connecting", SSID)
        t = None
        while not wlan.isconnected():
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

    sock, ip = connect()
    render()

    while True:
        if not wlan.isconnected():
            sock.close()
            sock, ip = connect()
            on_air = False  # tally state unknown after a drop; wait for the next message
            render()
            continue
        M5.update()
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
