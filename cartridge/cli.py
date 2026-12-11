from pathlib import Path

import click

from .header import Header, HeaderError, build_header


@click.group()
def cli():
    """Cartridge SDK CLI entry"""


@cli.group()
def hdr():
    """Cartridge header interface"""


def render_tree(items, prefix=""):
    lines = []
    for i, (label, value) in enumerate(items):
        last = i == len(items) - 1
        branch = "└── " if last else "├── "
        if isinstance(value, list):
            lines.append(f"{prefix}{branch}{label}:")
            lines.extend(render_tree(value, prefix + ("    " if last else "│   ")))
        else:
            lines.append(f"{prefix}{branch}{label}: {value}")
    return lines


@hdr.command()
@click.argument("gba_files", nargs=-1, type=click.Path(exists=True, dir_okay=False, path_type=Path))
def dump(gba_files):
    """dump / display cartridge header information"""
    failed = False
    for path in gba_files:
        with path.open("rb") as f:
            data = f.read(0xC0)
        try:
            header = Header.from_bytes(data)
        except HeaderError as e:
            click.echo(f"{path}: error: {e}", err=True)
            failed = True
            continue
        click.echo(f"{path.name}:")
        for line in render_tree(header.describe()):
            click.echo(line)
    if failed:
        raise SystemExit(1)


@hdr.command()
@click.option("-b", "--binary", "binary", required=True,
              type=click.Path(exists=True, dir_okay=False, path_type=Path), help="input binary file")
@click.option("-o", "--output", "output", required=True,
              type=click.Path(dir_okay=False, path_type=Path), help="ouput filename")
@click.option("-n", "--name", default=None, help="internal cartridge name (default: filename)")
@click.option("-c", "--code", default="AXXE", show_default=True, help="4-char game code")
@click.option("-m", "--maker", default="01", show_default=True, help="2-char maker code")
@click.option("-v", "--version", "version", default=0, show_default=True, type=int, help="software version")
@click.option("--debug", is_flag=True, help="set the logo debugging bits")
def gen(binary, output, name, code, maker, version, debug):
    """header generation"""
    title = name if name is not None else binary.stem[:12]
    try:
        header = build_header(title, code, maker, version, debug)
    except HeaderError as e:
        raise click.BadParameter(str(e)) from None
    output.write_bytes(header + binary.read_bytes())
    click.echo(f"wrote {output}")


def main():
    cli()
