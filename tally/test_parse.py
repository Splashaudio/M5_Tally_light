# Run on the Mac: python3 tally/test_parse.py
import struct, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from main import parse_osc


def pad(b):
    b += b"\0"
    return b + b"\0" * (-len(b) % 4)


def osc(addr, tag="", arg=b""):
    return pad(addr.encode()) + pad(("," + tag).encode()) + arg


assert parse_osc(osc("/tally", "i", struct.pack(">i", 1))) == ("/tally", 1)
assert parse_osc(osc("/tally", "i", struct.pack(">i", 0))) == ("/tally", 0)
assert parse_osc(osc("/tally", "f", struct.pack(">f", 1.0))) == ("/tally", 1.0)
assert parse_osc(osc("/tally", "T")) == ("/tally", 1)
assert parse_osc(osc("/tally", "F")) == ("/tally", 0)
assert parse_osc(osc("/abc")) == ("/abc", None)
assert parse_osc(b"junk") is None
print("ok")

from main import wrap
assert parse_osc(osc("/message", "s", pad(b"Hello there"))) == ("/message", "Hello there")
assert parse_osc(osc("/message", "s", pad(b""))) == ("/message", "")
w = lambda t: len(t) * 10  # 10 px per char
assert wrap("one two three four", 90, w) == ["one two", "three", "four"]
assert wrap("abcdefghijkl", 50, w) == ["abcde", "fghij", "kl"]
assert wrap("a\nb", 90, w) == ["a", "b"]
print("wrap ok")

from main import parse_form, config_text, esc, setup_page
assert parse_form("ssid=The+Tin&pw=a%26b%3Dc") == {"ssid": "The Tin", "pw": "a&b=c"}
assert parse_form("ssid=Caf%C3%A9&pw=") == {"ssid": "Café", "pw": ""}
assert parse_form("ssid=100%") == {"ssid": "100%"}  # stray % kept
ns = {}
exec(config_text('my "net"', "pa'ss\\word"), ns)
assert ns["SSID"] == 'my "net"' and ns["PASSWORD"] == "pa'ss\\word"
assert esc('<a href="x">&') == "&lt;a href=&quot;x&quot;&gt;&amp;"
assert '<option value="&lt;evil&gt;">' in setup_page(["<evil>"])
print("setup ok")
