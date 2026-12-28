#!/usr/bin/env python3
"""Generate eeprom.bin for the AT28C16 used in the 8-bit decimal display."""

# Common-cathode 7-segment patterns for digits 0..9 (from the .ino)
# DIGITS = [0x81, 0xCF, 0x92, 0x86, 0xCC, 0xA4, 0xA0, 0x8F, 0x80, 0x84]
# Common-cathode alternative:
DIGITS = [0x7E, 0x30, 0x6D, 0x79, 0x33, 0x5B, 0x5F, 0x70, 0x7F, 0x7B]

EEPROM_SIZE = 2048
buf = bytearray(EEPROM_SIZE)

def put(addr, data):
    buf[addr & 0xFFF] = data & 0xFF

# ---- Unsigned sections (0..1023) -------------------------------------------
for v in range(256):
    put(0*256 + v, DIGITS[v % 10])           # ones
    put(1*256 + v, DIGITS[(v // 10) % 10])   # tens
    put(2*256 + v, DIGITS[(v // 100) % 10])  # hundreds
    put(3*256 + v, 0x00)                     # sign = off Common Cathode
 #   put(3*256 + v, 0xFF)                    # sign = off Common Anode

# ---- Two's-complement sections (1024..2047) --------------------------------
for v in range(-128, 128):
    b = v & 0xFF                             # mimics (byte)value in C
    put(4*256 + b, DIGITS[abs(v) % 10])
    put(5*256 + b, DIGITS[abs(v) // 10 % 10])
    put(6*256 + b, DIGITS[abs(v) // 100 % 10])
    put(7*256 + b, 0x01 if v < 0 else 0x00)  # '-' or off Common Cathode
#    put(7*256 + b, 0xFE if v < 0 else 0xFF)  # '-' or off Common Anode

with open("eeprom.bin", "wb") as f:
    f.write(buf)

# ---- Verify by mimicking the Arduino's printContents() ---------------------
for base in range(0, 256, 16):
    row = buf[base:base+16]
    print(f"{base:03x}:  " + " ".join(f"{b:02x}" for b in row))
print(f"\nWrote eeprom.bin ({len(buf)} bytes)")
