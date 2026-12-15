#!/usr/bin/env python3
"""Resolve region CLI arguments to generated region JSON files."""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

COUNTRY_CODES = {"DE", "AT", "CH"}
REGION_ALIASES = {
	"NW": ("DE", "NRW"),
}


@dataclass(frozen=True)
class ResolvedRegion:
	country: str
	code: str
	name: str
	path: Path
	cities: tuple[str, ...]


class RegionResolutionError(ValueError):
	pass


def resolve_regions(region_args: Iterable[str], regions_dir: Path = Path("regions")) -> list[ResolvedRegion]:
	"""Resolve country and region codes to region data.

	Accepted inputs:
	- Country codes: DE, AT, CH
	- Region codes: BY, NRW, ZH, BE_CH
	- Aliases: NW -> DE/NRW
	- Qualified codes for ambiguous names: DE:SH, CH:SH
	"""
	requested = [arg.strip().upper() for arg in region_args if arg.strip()]
	if not requested:
		raise RegionResolutionError("No regions provided.")

	index = build_region_index(regions_dir)
	selected: dict[tuple[str, str], ResolvedRegion] = {}

	for token in requested:
		for region in resolve_token(token, index, regions_dir):
			selected[(region.country, region.code)] = region

	return sorted(selected.values(), key=lambda region: (region.country, region.code))


def build_region_index(regions_dir: Path) -> dict[str, list[Path]]:
	if not regions_dir.exists():
		raise RegionResolutionError(f"Regions directory not found: {regions_dir}")

	index: dict[str, list[Path]] = {}
	for country_dir in sorted(path for path in regions_dir.iterdir() if path.is_dir()):
		for path in sorted(country_dir.glob("*.json")):
			index.setdefault(path.stem.upper(), []).append(path)
	return index


def resolve_token(
	token: str,
	index: dict[str, list[Path]],
	regions_dir: Path,
) -> list[ResolvedRegion]:
	if token in COUNTRY_CODES:
		return load_country(token, regions_dir)

	if ":" in token:
		country, code = token.split(":", 1)
		return [load_region_file(regions_dir / country / f"{code}.json")]

	if token in REGION_ALIASES:
		country, code = REGION_ALIASES[token]
		return [load_region_file(regions_dir / country / f"{code}.json")]

	matches = index.get(token, [])
	if not matches:
		raise RegionResolutionError(f"Unknown region code: {token}")
	if len(matches) > 1:
		choices = ", ".join(f"{path.parent.name}:{path.stem}" for path in matches)
		raise RegionResolutionError(f"Ambiguous region code {token}. Use one of: {choices}")
	return [load_region_file(matches[0])]


def load_country(country: str, regions_dir: Path) -> list[ResolvedRegion]:
	country_dir = regions_dir / country
	if not country_dir.exists():
		raise RegionResolutionError(f"Country directory not found: {country_dir}")
	paths = sorted(country_dir.glob("*.json"))
	if not paths:
		raise RegionResolutionError(f"No region files found for country: {country}")
	return [load_region_file(path) for path in paths]


def load_region_file(path: Path) -> ResolvedRegion:
	if not path.exists():
		raise RegionResolutionError(f"Region file not found: {path}")

	data = json.loads(path.read_text(encoding="utf-8"))
	try:
		country = str(data["land"]).upper()
		code = str(data["code"]).upper()
		name = str(data["name"])
		cities = tuple(str(city) for city in data["staedte"] if str(city).strip())
	except KeyError as exc:
		raise RegionResolutionError(f"Invalid region file {path}: missing {exc.args[0]}") from exc

	if not cities:
		raise RegionResolutionError(f"Invalid region file {path}: no cities")
	return ResolvedRegion(country=country, code=code, name=name, path=path, cities=cities)


def parse_args() -> argparse.Namespace:
	parser = argparse.ArgumentParser(description="Resolve region arguments against regions/*.json files.")
	parser.add_argument("regions", nargs="+", help="Region arguments, e.g. DE BY AT CH DE:SH CH:SH NW")
	parser.add_argument(
		"--regions-dir", default=Path("regions"), type=Path, help="Directory with generated regions."
	)
	return parser.parse_args()


def main() -> int:
	args = parse_args()
	try:
		regions = resolve_regions(args.regions, args.regions_dir)
	except RegionResolutionError as exc:
		print(f"Region resolution failed: {exc}")
		return 1

	total_cities = sum(len(region.cities) for region in regions)
	print(f"Resolved {len(regions)} regions with {total_cities} cities")
	for region in regions:
		print(f"{region.country}:{region.code} {region.name} ({len(region.cities)}) -> {region.path}")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
