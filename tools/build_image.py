# Build docs/tally-sticks3.bin for the web installer.
#
# Before running:
#   1. Download the UiFlow2 StickS3 firmware .bin from
#      https://github.com/m5stack/uiflow-micropython/releases
#   2. Put the Stick in download mode (hold power until the green LED blinks) and flash it clean:
#        python3 -m esptool --chip esp32s3 --before no_reset --after no_reset write_flash --erase-all 0 <uiflow.bin>
#   3. Power-cycle the Stick (double-tap power, then press once), stop UiFlow with Ctrl-C in
#      `python3 -m mpremote`, then copy main.py ONLY (no wifi_config.py) and set it to run at boot:
#        python3 -m mpremote resume cp tally/main.py :/flash/main.py
#        python3 -m mpremote resume exec "import esp32; n = esp32.NVS('uiflow'); n.set_u8('boot_option', 0); n.commit()"
#
# Then:  python3 tools/build_image.py <uiflow.bin>
# Reads the Stick's nvs and vfs partitions over the REPL and splices them into the firmware image.
import base64, os, subprocess, sys, tempfile

DUMP = """
import esp32, binascii
for label in ('nvs', 'vfs'):
    p = esp32.Partition.find(esp32.Partition.TYPE_DATA, label=label)[0]
    info = p.info()
    print('PART', label, info[2], info[3])
    buf = bytearray(4096)
    for b in range(info[3] // 4096):
        p.readblocks(b, buf)
        print(binascii.b2a_base64(buf).decode().strip())
    print('END')
"""


def main(firmware):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(DUMP)
    out = subprocess.run([sys.executable, "-m", "mpremote", "resume", "run", f.name],
                         check=True, capture_output=True, text=True).stdout
    os.unlink(f.name)

    img = bytearray(open(firmware, "rb").read())
    cur = None
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("PART"):
            _, label, off, size = line.split()
            cur, data = (label, int(off), int(size)), bytearray()
        elif line == "END":
            label, off, size = cur
            assert len(data) == size and off + size <= len(img), (cur, len(data))
            img[off:off + size] = data
            print(label, hex(off), size)
            cur = None
        elif cur and line:
            data += base64.b64decode(line)

    # never publish someone's WiFi password
    assert b"PASSWORD = " not in img, "wifi_config.py found in image; start again from a freshly erased Stick"
    try:
        sys.path.insert(0, os.path.join(root, "tally"))
        from wifi_config import SSID, PASSWORD
        for secret in (SSID, PASSWORD):
            assert not secret or secret.encode() not in img, "WiFi details found in image; remove wifi_config.py from the Stick"
    except ImportError:
        pass
    assert b"/tally/onair" in img, "main.py not found in image"

    dest = os.path.join(root, "docs", "tally-sticks3.bin")
    open(dest, "wb").write(img)
    print("wrote", dest, len(img), "bytes")


if __name__ == "__main__":
    main(sys.argv[1])
