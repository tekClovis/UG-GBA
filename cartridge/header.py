"""GBA cartridge header: parsing, validation and generation (GBATEK layout)."""

from dataclasses import dataclass

HEADER_SIZE = 0xC0

ENTRY_OFF = 0x00
LOGO_OFF, LOGO_END = 0x04, 0xA0
TITLE_OFF, TITLE_END = 0xA0, 0xAC
CODE_OFF, CODE_END = 0xAC, 0xB0
MAKER_OFF, MAKER_END = 0xB0, 0xB2
FIXED_OFF = 0xB2
UNIT_OFF = 0xB3
DEVICE_OFF = 0xB4
RESERVED1_OFF, RESERVED1_END = 0xB5, 0xBC
VERSION_OFF = 0xBC
CHECKSUM_OFF = 0xBD
RESERVED2_OFF, RESERVED2_END = 0xBE, 0xC0

FIXED_VALUE = 0x96

# Byte of the logo area whose bits 2 and 7 toggle the debugging handler.
LOGO_DEBUG_OFF = 0x9C
DEBUG_MASK = 0x84

NINTENDO_LOGO = bytes.fromhex(
    "24ffae51699aa2213d84820a84e409ad11248b98c0817f21a352be199309ce20"
    "10464a4af82731ec58c7e83382e3cebf85f4df94ce4b09c194568ac01372a7fc"
    "9f844d73a3ca9a615897a327fc039876231dc7610304ae56bf38840040a70efd"
    "ff52fe036f9530f197fbc08560d68025a963be03014e38e2f9a234ffbb3e0344"
    "780090cb88113a9465c07c6387f03cafd625e48b380aac7221d4f807"
)

GAME_TYPES = {
    "A": "2001..2003 (old)",
    "B": "2003.. (new)",
    "C": "newer",
    "F": "Famicom/Classic NES series",
    "K": "Yoshi and Koro Koro Puzzle (acceleration sensor)",
    "P": "e-Reader (dot-code scanner)",
    "R": "Warioware Twisted (rumble and z-axis gyro sensor)",
    "U": "Boktai (RTC and solar sensor)",
    "V": "Drill Dozer (rumble)",
}

LANGUAGES = {
    "J": "Japan",
    "P": "Europe/Elsewhere",
    "F": "French",
    "S": "Spanish",
    "E": "USA/English",
    "D": "German",
    "I": "Italian",
}

MAKERS = {
    "01": "Nintendo",
    "08": "Capcom",
    "41": "Ubisoft",
    "52": "Activision",
    "69": "Electronic Arts",
    "78": "THQ",
    "A4": "Konami",
}


class HeaderError(ValueError):
    pass


def compute_checksum(header: bytes) -> int:
    """Complement check over 0xA0..0xBC, as verified by the BIOS."""
    total = sum(header[TITLE_OFF:CHECKSUM_OFF])
    return (-(total + 0x19)) & 0xFF


def decode_branch(word: int, address: int = 0) -> str | None:
    """Decode an ARM `b` (cond AL, no link) at `address`; None if not one."""
    if (word >> 24) != 0xEA:
        return None
    offset = word & 0x00FFFFFF
    if offset & 0x00800000:
        offset -= 1 << 24
    return f"b {address + 8 + (offset << 2):#x}"


def encode_branch(target: int, address: int = 0) -> int:
    offset = (target - address - 8) >> 2
    return 0xEA000000 | (offset & 0x00FFFFFF)


def _ascii(raw: bytes) -> str:
    # Keep printable ASCII only so a crafted ROM cannot inject terminal escapes.
    return "".join(
        chr(b) if 0x20 <= b <= 0x7E else "." for b in raw.split(b"\0", 1)[0]
    )


def _valid(ok: bool) -> str:
    return "valid" if ok else "invalid"


@dataclass
class Header:
    raw: bytes

    @classmethod
    def from_bytes(cls, data: bytes) -> "Header":
        if len(data) < HEADER_SIZE:
            raise HeaderError(
                f"file too small for a GBA header ({len(data)} < {HEADER_SIZE} bytes)"
            )
        return cls(bytes(data[:HEADER_SIZE]))

    @property
    def entry(self) -> int:
        return int.from_bytes(self.raw[ENTRY_OFF:ENTRY_OFF + 4], "little")

    @property
    def logo(self) -> bytes:
        return self.raw[LOGO_OFF:LOGO_END]

    def logo_valid(self) -> bool:
        # The BIOS ignores the two debug bits of 0x9C when comparing the logo.
        idx = LOGO_DEBUG_OFF - LOGO_OFF
        logo, ref = bytearray(self.logo), bytearray(NINTENDO_LOGO)
        logo[idx] &= ~DEBUG_MASK & 0xFF
        ref[idx] &= ~DEBUG_MASK & 0xFF
        return logo == ref

    def debugging(self) -> bool:
        return self.raw[LOGO_DEBUG_OFF] & DEBUG_MASK == DEBUG_MASK

    @property
    def title(self) -> str:
        return _ascii(self.raw[TITLE_OFF:TITLE_END])

    @property
    def game_code(self) -> str:
        return _ascii(self.raw[CODE_OFF:CODE_END])

    @property
    def maker_code(self) -> str:
        return _ascii(self.raw[MAKER_OFF:MAKER_END])

    @property
    def checksum(self) -> int:
        return self.raw[CHECKSUM_OFF]

    def reserved_valid(self) -> bool:
        return not any(self.raw[RESERVED1_OFF:RESERVED1_END]) and not any(
            self.raw[RESERVED2_OFF:RESERVED2_END]
        )

    def describe(self) -> list:
        """Tree of (label, value | children) used by the dump command."""
        opcode = decode_branch(self.entry)
        code = self.game_code
        fixed = self.raw[FIXED_OFF]
        ours = compute_checksum(self.raw)
        return [
            ("entry", [
                ("valid", _valid(opcode is not None)),
                ("raw", f"{self.entry:#010x}"),
                ("opcode", opcode or "??"),
            ]),
            ("nintendo logo", [
                ("status", _valid(self.logo_valid())),
                ("debugging", "enabled" if self.debugging() else "disabled"),
            ]),
            ("game title", self.title),
            ("game code", [
                ("code", code),
                ("date", GAME_TYPES.get(code[:1], "unknown")),
                ("language", LANGUAGES.get(code[3:4], "unknown")),
            ]),
            ("marker code", [
                ("id", self.maker_code),
                ("developer", MAKERS.get(self.maker_code, "unknown")),
            ]),
            ("fixed value", f"{_valid(fixed == FIXED_VALUE)} ({fixed:02x}h)"),
            ("unit code", f"{self.raw[UNIT_OFF]:02x}"),
            ("device type", f"{self.raw[DEVICE_OFF]:02x}h"),
            ("reserved", _valid(self.reserved_valid())),
            ("software_ver", f"{self.raw[VERSION_OFF]:02x}h"),
            ("checksum", [
                ("valid", _valid(self.checksum == ours)),
                ("rom", f"{self.checksum:02x}"),
                ("our", f"{ours:02x}"),
            ]),
        ]


def _fixed_ascii(value: str, size: int, field: str) -> bytes:
    try:
        raw = value.encode("ascii")
    except UnicodeEncodeError:
        raise HeaderError(f"{field} must be ASCII: {value!r}") from None
    if len(raw) > size:
        raise HeaderError(f"{field} longer than {size} characters: {value!r}")
    return raw.ljust(size, b"\0")


def build_header(
    title: str,
    game_code: str = "AXXE",
    maker_code: str = "01",
    version: int = 0,
    debug: bool = False,
) -> bytes:
    if len(game_code) != 4:
        raise HeaderError(f"game code must be 4 characters: {game_code!r}")
    if len(maker_code) != 2:
        raise HeaderError(f"maker code must be 2 characters: {maker_code!r}")
    if not 0 <= version <= 0xFF:
        raise HeaderError(f"software version must fit in a byte: {version}")

    hdr = bytearray(HEADER_SIZE)
    hdr[ENTRY_OFF:ENTRY_OFF + 4] = encode_branch(HEADER_SIZE).to_bytes(4, "little")
    hdr[LOGO_OFF:LOGO_END] = NINTENDO_LOGO
    if debug:
        hdr[LOGO_DEBUG_OFF] |= DEBUG_MASK
    hdr[TITLE_OFF:TITLE_END] = _fixed_ascii(title.upper(), TITLE_END - TITLE_OFF, "title")
    hdr[CODE_OFF:CODE_END] = _fixed_ascii(game_code.upper(), 4, "game code")
    hdr[MAKER_OFF:MAKER_END] = _fixed_ascii(maker_code.upper(), 2, "maker code")
    hdr[FIXED_OFF] = FIXED_VALUE
    hdr[VERSION_OFF] = version
    hdr[CHECKSUM_OFF] = compute_checksum(hdr)
    return bytes(hdr)
