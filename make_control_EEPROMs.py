from pathlib import Path

# An AT28C16 has 2,048 addresses.
# Each address stores one byte (8 bits).
ROM_SIZE = 2048


# ================================================================
# 1. DEFINE THE 16 CONTROL SIGNALS
# ================================================================
#
# The computer has two control EEPROMs. Each outputs 8 bits,
# giving us a 16-bit control word.
#
# A control word is a number in which each bit represents one
# control signal. For example, MI | CO means "activate MI (RAM memory in) and CO (Counter out, increment program counter)."
#
# ASSUMED OUTPUT WIRING:
#
#   High EEPROM: Q7=HLT, Q6=MI, ... Q1=AI, Q0=AO
#   Low EEPROM:  Q7=EO,  Q6=SU, ... Q1=J,  Q0=FI
#
# Check this against your physical wiring.

# High EEPROM: bits 15 through 8 of the control word.
HLT = 1 << 15
MI  = 1 << 14
RI  = 1 << 13
RO  = 1 << 12
IO  = 1 << 11
II  = 1 << 10
AI  = 1 << 9
AO  = 1 << 8

# Low EEPROM: bits 7 through 0 of the control word.
EO  = 1 << 7
SU  = 1 << 6
BI  = 1 << 5
OI  = 1 << 4
CE  = 1 << 3
CO  = 1 << 2
J   = 1 << 1
FI  = 1 << 0

# A bit set to 1 in our LOGICAL control word means "signal on."
#
# If a physical control input turns on when its EEPROM output
# is LOW, include that signal here. For example:
#
#     ACTIVE_LOW = MI | RI
#
# Zero means the program assumes every signal activates HIGH.
# Check your build: this is not guaranteed to match it.
ACTIVE_LOW = 0


# ================================================================
# 2. DESCRIBE THE MICROSTEPS
# ================================================================
#
# A tuple is an ordered collection written with parentheses.
# We use tuples here for sequences of instruction steps.
#
# Every instruction begins with these two fetch steps.
FETCH = (
    MI | CO,          # Step 0: PC -> bus -> memory address register
    RO | II | CE,     # Step 1: RAM -> instruction register; PC++
)

# INSTRUCTIONS is a dictionary.
#
# The key, such as 0x5, is an opcode.
# Its value is a tuple of steps that happen AFTER FETCH.
#
# The instruction byte has two halves:
#
#     upper 4 bits: opcode
#     lower 4 bits: operand
#
# The operand can mean different things for different instructions.
# For STA it is a RAM address; for LDI it is a value.

INSTRUCTIONS = {
    0x0: (),  # NOP: no execution steps after FETCH

    # LDA = "Load A from RAM"
    # The operand is a RAM address.
    # Step 2: Put the operand on the bus; load it into RAM memory register.
    # Step 3: Output what is stored at the RAM memory address onto the bus and load it into register A.
    0x1: (IO | MI, RO | AI),

    # ADD = "Add a RAM value to A"
    # The operand is a RAM address.
    # Load that RAM value into B, then use the ALU to update A
    # and the flags.
    0x2: (IO | MI, RO | BI, EO | AI | FI),

    # SUB = "Subtract a RAM value from A"
    # Like ADD, but SU selects subtraction in the ALU.
    0x3: (IO | MI, RO | BI, EO | AI | SU | FI),

    # STA = "Store A"
    #
    # The operand is a RAM ADDRESS, not a value to put into A.
    #
    # Step 2: IO puts the operand (address) on the bus.
    #         MI loads that address into MAR.
    #
    # Step 3: AO puts A's current value on the bus.
    #         RI writes that value into RAM at the address in MAR.
    #
    # Example: instruction 0x4A means STA address 0xA.
    # If A contains decimal 42, RAM address 0xA receives 42.
    # Register A still contains 42 afterward.
    0x4: (IO | MI, AO | RI),

    # LDI = "Load Immediate"
    #
    # The operand is the VALUE to load into A, not a RAM address.
    # "Immediate" means the value is inside the instruction itself.
    #
    # Step 2: IO puts the operand on the bus.
    #         AI loads it directly into register A.
    #
    # Example: instruction 0x5B means LDI value 0xB.
    # Afterward, A contains 0xB (decimal 11).
    # LDI does not read a value from RAM.
    #
    # The comma in (IO | AI,) makes it a one-item tuple.
    0x5: (IO | AI,),

    # JMP: put the operand (jump address) into the PC.
    0x6: (IO | J,),

    # JC and JZ: their jump steps are added by control_word()
    # only if the appropriate flag is set.
    0x7: (),  # JC: jump if carry
    0x8: (),  # JZ: jump if zero

    # OUT: copy A to the output register.
    0xE: (AO | OI,),

    # HLT: halt the computer.
    0xF: (HLT,),
}

# Signals that put a value ONTO the shared bus.
# Two enabled at once would cause a bus conflict.
BUS_OUTPUTS = (RO, IO, AO, EO, CO)


def control_word(opcode, step, carry, zero):
    """
    Return the LOGICAL 16-bit control word for one microstep.

    opcode: which instruction is running
    step:   which microstep is being selected
    carry:  0 or 1
    zero:   0 or 1
    """

    # list(...) makes a NEW, changeable list from a tuple.
    #
    # .get(opcode, ()) looks up the opcode in INSTRUCTIONS.
    # If the opcode is absent, it returns the empty tuple ().
    # Such an opcode gets FETCH but no execution steps.
    #
    # + joins two lists end-to-end. It does not add the
    # control-word numbers together.
    steps = list(FETCH) + list(INSTRUCTIONS.get(opcode, ()))

    # .append(...) adds one new item to the end of a list.
    if opcode == 0x7 and carry:  # JC with carry set
        steps.append(IO | J)

    if opcode == 0x8 and zero:   # JZ with zero set
        steps.append(IO | J)

    # steps[0] is the first fetch step.
    # If this instruction has no step at this position, return 0:
    # no LOGICAL control signals are active.
    if step < len(steps):
        return steps[step]
    else:
        return 0


def main():
    # Each bytearray initially contains 2,048 zero bytes.
    # We will replace its bytes one address at a time.
    high = bytearray(ROM_SIZE)
    low = bytearray(ROM_SIZE)

    # Python visits addresses 0, 1, 2, ... 2047.
    #
    # "address" advances here. "word" does NOT increment:
    # a new word is calculated for each address.
    for address in range(ROM_SIZE):

        # ASSUMED ADDRESS WIRING ON BOTH EEPROMS:
        #
        #   A0-A2  = microstep (3 bits)
        #   A3-A6  = opcode (4 bits)
        #   A7     = carry flag
        #   A8     = zero flag
        #   A9-A10 = LOW
        #
        # >> shifts bits right.
        # & selects particular bits using a mask.
        # 0b introduces a binary number.
        step   =  address       & 0b111
        opcode = (address >> 3) & 0b1111
        carry  = (address >> 7) & 1
        zero   = (address >> 8) & 1

        # A9 and A10 are assumed to be tied LOW.
        # Fill addresses with either bit HIGH with inactive
        # logical control words.
        if address & 0x600:
            word = 0
        else:
            word = control_word(opcode, step, carry, zero)

        # Check that no two devices try to put a value onto
        # the bus at the same time.
        number_of_bus_outputs = sum(
            bool(word & signal) for signal in BUS_OUTPUTS
        )

        if number_of_bus_outputs > 1:
            raise ValueError(
                f"Bus conflict at EEPROM address 0x{address:03X}"
            )

        # XOR flips bits corresponding to active-low signals.
        # This converts the logical control word to the actual
        # HIGH/LOW levels required at the EEPROM outputs.
        physical_word = word ^ ACTIVE_LOW

        # Divide the 16-bit word into two 8-bit bytes.
        # Both EEPROMs store their half at the SAME address.
        high[address] = (physical_word >> 8) & 0xFF
        low[address] = physical_word & 0xFF

    # Save the two bytearrays as binary files.
    Path("control_high.bin").write_bytes(high)
    Path("control_low.bin").write_bytes(low)

    print("Created control_high.bin and control_low.bin")
    print(f"Each file contains {ROM_SIZE} bytes.")

    # Example: opcode 5 (LDI), flags clear, steps 0 through 3.
    # With our assumed address wiring, its addresses are
    # 0x028, 0x029, 0x02A, and 0x02B.
    print("LDI example, with carry=0 and zero=0:")
    for address in (0x028, 0x029, 0x02A, 0x02B):
        step = address & 0b111
        print(
            f"  address 0x{address:03X}, step {step}: "
            f"high=0x{high[address]:02X}, "
            f"low=0x{low[address]:02X}"
        )


# Call main() when this file is run directly.
if __name__ == "__main__":
    main()
