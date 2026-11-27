# M5 StickS3 tally light (UiFlow2 MicroPython).
# Send OSC to <IP shown on screen>:8000, address /tally, arg 1 = on air (red), 0 = off (black).
# Key1 (front button) shows WiFi + IP for 5 s while off air.
# Accepts int, float, or True/False OSC args.
# /message "text" shows text on screen (wrapped); /message "" clears it.
# /lost beeps and flashes the screen white for 5 s.
import struct

try:
    from wifi_config import SSID, PASSWORD  # gitignored; copy wifi_config.example.py
except ImportError:
    SSID = PASSWORD = ""  # lets test_parse.py import this file on a fresh clone
PORT = 8000
ADDRESS = "/tally"
MSG_ADDRESS = "/message"
LOST_ADDRESS = "/lost"
LOST_MS = 5000
FLASH_MS = 250  # half-period of the /lost flash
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
        if not wlan.isconnected():
            wlan.disconnect()
            wlan.connect(SSID, PASSWORD)
            t = time.ticks_ms()
            while not wlan.isconnected():
                if time.ticks_diff(time.ticks_ms(), t) > 15000:  # retry a stuck attempt
                    wlan.disconnect()
                    wlan.connect(SSID, PASSWORD)
                    t = time.ticks_ms()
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

    def render():
        if info_until and not on_air:
            show(0x000000, "WiFi OK", SSID, ip)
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
        if msg[0] == ADDRESS and msg[1] is not None:
            on_air = bool(msg[1])
        elif msg[0] == MSG_ADDRESS:
            message = msg[1] if isinstance(msg[1], str) else ""
        elif msg[0] == LOST_ADDRESS:
            lost_start = time.ticks_ms()
            lost_phase = -1
            continue
        else:
            continue
        info_until = 0
        render()

if __name__ == "__main__":
    main()
