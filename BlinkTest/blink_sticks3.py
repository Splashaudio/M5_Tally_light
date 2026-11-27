# StickS3 (UiFlow2 MicroPython): flash the LCD white/black once a second.
# (M5.Power.setLed() is a no-op on StickS3 in this firmware, so the LED can't be used.)
import M5, time

M5.begin()
while True:
    M5.Lcd.fillScreen(0xFFFFFF)
    time.sleep(0.5)
    M5.Lcd.fillScreen(0x000000)
    time.sleep(0.5)
