import pytest
from click.testing import CliRunner

from cartridge.cli import cli
from cartridge.header import (
    HEADER_SIZE,
    NINTENDO_LOGO,
    Header,
    HeaderError,
    build_header,
    compute_checksum,
    decode_branch,
    encode_branch,
)


def test_decode_branch_matches_subject_example():
    assert decode_branch(0xEA00002E) == "b 0xc0"


def test_decode_branch_rejects_non_branch():
    assert decode_branch(0x51AEFF24) is None


def test_decode_branch_negative_offset():
    assert decode_branch(0xEAFFFFFE, 0x100) == "b 0x100"


def test_encode_decode_roundtrip():
    assert decode_branch(encode_branch(0xC0)) == "b 0xc0"
    assert encode_branch(0xC0) == 0xEA00002E


def test_logo_length():
    assert len(NINTENDO_LOGO) == 156


def test_build_header_is_valid():
    hdr = Header.from_bytes(build_header("HELLO", "BHEF", "01", 3))
    assert len(hdr.raw) == HEADER_SIZE
    assert hdr.logo_valid()
    assert not hdr.debugging()
    assert hdr.title == "HELLO"
    assert hdr.game_code == "BHEF"
    assert hdr.maker_code == "01"
    assert hdr.raw[0xB2] == 0x96
    assert hdr.raw[0xBC] == 3
    assert hdr.reserved_valid()
    assert hdr.checksum == compute_checksum(hdr.raw)


def test_build_header_debug_keeps_logo_valid():
    hdr = Header.from_bytes(build_header("DBG", debug=True))
    assert hdr.debugging()
    assert hdr.logo_valid()


def test_corrupted_logo_is_invalid():
    raw = bytearray(build_header("X"))
    raw[0x10] ^= 0xFF
    assert not Header.from_bytes(bytes(raw)).logo_valid()


@pytest.mark.parametrize("kwargs", [
    {"title": "THIRTEENCHARS"},
    {"title": "OK", "game_code": "ABC"},
    {"title": "OK", "maker_code": "1"},
    {"title": "OK", "version": 256},
    {"title": "é"},
])
def test_build_header_rejects_bad_fields(kwargs):
    with pytest.raises(HeaderError):
        build_header(**kwargs)


def test_control_chars_in_text_fields_are_sanitized():
    raw = bytearray(build_header("X"))
    raw[0xA0:0xAC] = b"\x1b[2JEVIL\x07\xff\0\0"
    raw[0xAC:0xB0] = b"A\x1bBE"
    hdr = Header.from_bytes(bytes(raw))
    assert hdr.title == ".[2JEVIL.."
    assert hdr.game_code == "A.BE"


def test_too_small_raises():
    with pytest.raises(HeaderError):
        Header.from_bytes(b"\0" * 10)


def test_gen_then_dump(tmp_path):
    src = tmp_path / "payload.txt"
    src.write_bytes(b"hello world")
    out = tmp_path / "out.gba"
    runner = CliRunner()

    res = runner.invoke(cli, ["hdr", "gen", "-b", str(src), "-o", str(out)])
    assert res.exit_code == 0, res.output
    data = out.read_bytes()
    assert data[HEADER_SIZE:] == b"hello world"

    res = runner.invoke(cli, ["hdr", "dump", str(out)])
    assert res.exit_code == 0, res.output
    assert "game title: PAYLOAD" in res.output
    assert "invalid" not in res.output
    assert "opcode: b 0xc0" in res.output


def test_gen_custom_name(tmp_path):
    src = tmp_path / "a.bin"
    src.write_bytes(b"")
    out = tmp_path / "o.gba"
    res = CliRunner().invoke(cli, ["hdr", "gen", "-b", str(src), "-o", str(out), "-n", "my game"])
    assert res.exit_code == 0, res.output
    assert Header.from_bytes(out.read_bytes()).title == "MY GAME"


def test_gen_requires_binary_and_output():
    res = CliRunner().invoke(cli, ["hdr", "gen"])
    assert res.exit_code != 0


def test_dump_too_small_file(tmp_path):
    f = tmp_path / "small.gba"
    f.write_bytes(b"abc")
    res = CliRunner().invoke(cli, ["hdr", "dump", str(f)])
    assert res.exit_code == 1
