"""NEC2 card deck parser.

Parses NEC2 card deck text into a structured ParsedNecModel,
supporting both free-format (comma/space/tab delimited) and
fixed-column (Fortran-style) card formats.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Optional

from .models import (
    ExcitationSource,
    GroundModel,
    LoadingElement,
    WireDefinition,
)


class NecParseError(Exception):
    """Raised when NEC card deck parsing fails.

    Collects all validation errors encountered during parsing
    so they can be reported together.
    """

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__(f"NEC parsing errors: {errors}")


@dataclass
class ParsedNecModel:
    """Result of parsing a NEC2 card deck."""

    wires: list[WireDefinition]
    sources: list[ExcitationSource]
    loads: list[LoadingElement]
    ground: Optional[GroundModel]
    comments: list[str]


# ---------------------------------------------------------------------------
# Fixed-column field widths per card type (after 2-char card identifier)
# ---------------------------------------------------------------------------

# GW: 2 int fields (5 chars each) + 7 float fields (10 chars each) = 80 after card type
_GW_INT_FIELDS = 2
_GW_FLOAT_FIELDS = 7

# EX: 4 int fields (5 chars each) + 2 float fields (10 chars each)
_EX_INT_FIELDS = 4
_EX_FLOAT_FIELDS = 2

# LD: 4 int fields (5 chars each) + 3 float fields (10 chars each)
_LD_INT_FIELDS = 4
_LD_FLOAT_FIELDS = 3

# GN: 4 int fields (5 chars each) + 2 float fields (10 chars each)
_GN_INT_FIELDS = 4
_GN_FLOAT_FIELDS = 2

# Delimiter pattern: one or more commas, spaces, or tabs
_DELIMITER_RE = re.compile(r"[,\s\t]+")


def _split_fields(remainder: str) -> list[str]:
    """Split card fields using free-format delimiters.

    Handles commas, spaces, tabs, and combinations thereof.
    Multiple consecutive delimiters are treated as one separator.
    Leading and trailing delimiters are stripped.
    """
    stripped = remainder.strip()
    if not stripped:
        return []
    # Strip leading delimiters (e.g., when card type is immediately followed by comma)
    stripped = re.sub(r"^[,\s\t]+", "", stripped)
    # Strip trailing delimiters
    stripped = re.sub(r"[,\s\t]+$", "", stripped)
    if not stripped:
        return []
    return _DELIMITER_RE.split(stripped)


def _parse_fixed_format(remainder: str, n_int: int, n_float: int) -> list[str]:
    """Parse fixed-column Fortran-style fields from remainder text.

    Integer fields are 5 characters wide. Float fields use a regex-based
    approach to handle variable-width scientific notation (which may overflow
    the nominal 10-char Fortran E10.5 field for negative values).
    """
    fields: list[str] = []
    pos = 0

    # Parse integer fields (reliable 5-char width)
    for _ in range(n_int):
        end = pos + 5
        if end > len(remainder):
            chunk = remainder[pos:]
        else:
            chunk = remainder[pos:end]
        stripped = chunk.strip()
        if stripped:
            fields.append(stripped)
        pos = end

    # Parse float fields from fixed-column NEC2 output.
    # The formatter produces E10.5 format: [±]D.DDDDDЕ±DD (11-12 chars each).
    # When fields run together without separators, we need careful boundary detection.
    # Strategy: scan character by character to find field starts (a sign or digit
    # that begins a new number after the end of a previous exponent).
    float_remainder = remainder[pos:]

    # Pattern: captures scientific notation with exactly 2-digit exponent,
    # anchored so each match starts at the beginning of a field.
    # We use finditer with a pattern that matches the NEC2 E10.5 output format.
    float_fields: list[str] = []
    scan_pos = 0
    while len(float_fields) < n_float and scan_pos < len(float_remainder):
        # Skip any whitespace at current position
        while scan_pos < len(float_remainder) and float_remainder[scan_pos] in ' \t':
            scan_pos += 1
        if scan_pos >= len(float_remainder):
            break

        # Try to match a scientific notation number at this position
        match = re.match(
            r'([+-]?\d+\.?\d*[eE][+-]?\d{2})',
            float_remainder[scan_pos:]
        )
        if match:
            float_fields.append(match.group(1))
            scan_pos += match.end()
        else:
            # Try decimal/integer patterns
            match = re.match(
                r'([+-]?\d+\.\d*|[+-]?\.\d+|[+-]?\d+)',
                float_remainder[scan_pos:]
            )
            if match:
                float_fields.append(match.group(1))
                scan_pos += match.end()
            else:
                # Skip unrecognized character
                scan_pos += 1

    fields.extend(float_fields)

    return fields


def _is_free_format(remainder: str) -> bool:
    """Determine if the card remainder uses free-format (comma-delimited).

    Free-format uses commas as delimiters. If no commas are present,
    we check if the remainder is long enough to plausibly be fixed-column.
    """
    return "," in remainder


def _get_fields(remainder: str, n_int: int, n_float: int) -> list[str]:
    """Get fields from card remainder, auto-detecting format.

    If commas are present, uses free-format (comma/space/tab) splitting.
    If no commas, tries space/tab splitting first (works for the vast majority
    of NEC2 files). If that yields fewer fields than expected, attempts
    fixed-column (Fortran-style) parsing as a fallback for files where
    numeric fields run together without spaces.
    """
    if _is_free_format(remainder):
        return _split_fields(remainder)

    # Space/tab separated (most common for non-comma files)
    space_fields = _split_fields(remainder)
    expected_count = n_int + n_float
    if len(space_fields) >= expected_count:
        return space_fields

    # Fallback: try fixed-column parsing for files where fields may run together
    fixed_fields = _parse_fixed_format(remainder, n_int, n_float)
    if len(fixed_fields) >= expected_count:
        return fixed_fields

    # Return whatever we got from space splitting (will trigger missing-fields error)
    return space_fields


def _parse_int(value: str, line_num: int, field_name: str, errors: list[str]) -> Optional[int]:
    """Parse a string as integer, recording error on failure."""
    try:
        return int(value)
    except (ValueError, TypeError):
        errors.append(f"Line {line_num}: {field_name} is not a valid integer: '{value}'")
        return None


def _parse_float(value: str, line_num: int, field_name: str, errors: list[str]) -> Optional[float]:
    """Parse a string as float, recording error on failure. Rejects NaN/Inf."""
    try:
        v = float(value)
    except (ValueError, TypeError):
        errors.append(f"Line {line_num}: {field_name} is not a valid number: '{value}'")
        return None

    if not math.isfinite(v):
        errors.append(f"Line {line_num}: {field_name} must be finite, got {v}")
        return None

    return v


# ---------------------------------------------------------------------------
# Per-card parsing functions
# ---------------------------------------------------------------------------


@dataclass
class _RawGW:
    """Raw parsed GW card data (before cross-reference validation)."""
    tag: int
    segments: int
    x1: float
    y1: float
    z1: float
    x2: float
    y2: float
    z2: float
    radius: float


@dataclass
class _RawEX:
    """Raw parsed EX card data (before cross-reference validation)."""
    ex_type: int
    tag: int
    segment: int
    voltage_real: float
    voltage_imag: float


@dataclass
class _RawLD:
    """Raw parsed LD card data (before cross-reference validation)."""
    ld_type: int
    tag: int
    seg_start: int
    seg_end: int
    resistance: float
    inductance: float
    capacitance: float


def _parse_gw_card(
    remainder: str, line_num: int, errors: list[str]
) -> Optional[_RawGW]:
    """Parse a GW (wire geometry) card."""
    fields = _get_fields(remainder, _GW_INT_FIELDS, _GW_FLOAT_FIELDS)

    if len(fields) < 9:
        errors.append(
            f"Line {line_num}: GW card requires 9 fields (tag, segments, x1, y1, z1, x2, y2, z2, radius), got {len(fields)}"
        )
        return None

    tag = _parse_int(fields[0], line_num, "GW tag", errors)
    segments = _parse_int(fields[1], line_num, "GW segments", errors)
    x1 = _parse_float(fields[2], line_num, "GW x1", errors)
    y1 = _parse_float(fields[3], line_num, "GW y1", errors)
    z1 = _parse_float(fields[4], line_num, "GW z1", errors)
    x2 = _parse_float(fields[5], line_num, "GW x2", errors)
    y2 = _parse_float(fields[6], line_num, "GW y2", errors)
    z2 = _parse_float(fields[7], line_num, "GW z2", errors)
    radius = _parse_float(fields[8], line_num, "GW radius", errors)

    # If any field failed to parse, we already recorded errors
    if any(v is None for v in [tag, segments, x1, y1, z1, x2, y2, z2, radius]):
        return None

    # Validate GW-specific constraints
    assert segments is not None
    assert radius is not None
    assert x1 is not None and y1 is not None and z1 is not None
    assert x2 is not None and y2 is not None and z2 is not None

    if segments < 1 or segments > 2000:
        errors.append(
            f"Line {line_num}: GW segments must be between 1 and 2000, got {segments}"
        )
        return None

    if radius <= 0:
        errors.append(
            f"Line {line_num}: GW radius must be positive, got {radius}"
        )
        return None

    # Check zero-length wire
    length = math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2 + (z2 - z1) ** 2)
    if length == 0.0:
        errors.append(
            f"Line {line_num}: GW wire has zero length (start and end points are identical)"
        )
        return None

    return _RawGW(
        tag=tag,  # type: ignore[arg-type]
        segments=segments,
        x1=x1,
        y1=y1,
        z1=z1,
        x2=x2,
        y2=y2,
        z2=z2,
        radius=radius,
    )


def _parse_ex_card(
    remainder: str, line_num: int, errors: list[str]
) -> Optional[_RawEX]:
    """Parse an EX (excitation) card."""
    fields = _get_fields(remainder, _EX_INT_FIELDS, _EX_FLOAT_FIELDS)

    if len(fields) < 4:
        errors.append(
            f"Line {line_num}: EX card requires at least 4 fields (type, tag, segment, reserved), got {len(fields)}"
        )
        return None

    ex_type = _parse_int(fields[0], line_num, "EX type", errors)
    tag = _parse_int(fields[1], line_num, "EX tag", errors)
    segment = _parse_int(fields[2], line_num, "EX segment", errors)
    # Field 3 is reserved, skip it

    # Voltage fields are optional (default to 1.0 + 0.0j)
    voltage_real = 1.0
    voltage_imag = 0.0

    if len(fields) >= 5:
        vr = _parse_float(fields[4], line_num, "EX voltage_real", errors)
        if vr is not None:
            voltage_real = vr
        else:
            return None

    if len(fields) >= 6:
        vi = _parse_float(fields[5], line_num, "EX voltage_imag", errors)
        if vi is not None:
            voltage_imag = vi
        else:
            return None

    if any(v is None for v in [ex_type, tag, segment]):
        return None

    # Only voltage source excitation (type 0) is supported
    if ex_type != 0:
        errors.append(
            f"Line {line_num}: Unsupported EX type {ex_type} (only type 0 voltage source is supported)"
        )
        return None

    return _RawEX(
        ex_type=ex_type,  # type: ignore[arg-type]
        tag=tag,  # type: ignore[arg-type]
        segment=segment,  # type: ignore[arg-type]
        voltage_real=voltage_real,
        voltage_imag=voltage_imag,
    )


def _parse_ld_card(
    remainder: str, line_num: int, errors: list[str]
) -> Optional[_RawLD]:
    """Parse an LD (loading) card."""
    fields = _get_fields(remainder, _LD_INT_FIELDS, _LD_FLOAT_FIELDS)

    if len(fields) < 4:
        errors.append(
            f"Line {line_num}: LD card requires at least 4 fields (type, tag, seg_start, seg_end), got {len(fields)}"
        )
        return None

    ld_type = _parse_int(fields[0], line_num, "LD type", errors)
    tag = _parse_int(fields[1], line_num, "LD tag", errors)
    seg_start = _parse_int(fields[2], line_num, "LD seg_start", errors)
    seg_end = _parse_int(fields[3], line_num, "LD seg_end", errors)

    resistance = 0.0
    inductance = 0.0
    capacitance = 0.0

    if len(fields) >= 5:
        r = _parse_float(fields[4], line_num, "LD resistance", errors)
        if r is not None:
            resistance = r
        else:
            return None

    if len(fields) >= 6:
        l_val = _parse_float(fields[5], line_num, "LD inductance", errors)
        if l_val is not None:
            inductance = l_val
        else:
            return None

    if len(fields) >= 7:
        c = _parse_float(fields[6], line_num, "LD capacitance", errors)
        if c is not None:
            capacitance = c
        else:
            return None

    if any(v is None for v in [ld_type, tag, seg_start, seg_end]):
        return None

    # Only series RLC impedance (type 4) is supported
    if ld_type != 4:
        errors.append(
            f"Line {line_num}: Unsupported LD type {ld_type} (only type 4 series RLC is supported)"
        )
        return None

    # Reject segment ranges — only single-segment loads are supported
    if seg_end != seg_start:
        errors.append(
            f"Line {line_num}: LD card segment range (seg_start={seg_start}, seg_end={seg_end}) "
            f"is not supported; only single-segment loads (seg_start == seg_end) are allowed"
        )
        return None

    return _RawLD(
        ld_type=ld_type,  # type: ignore[arg-type]
        tag=tag,  # type: ignore[arg-type]
        seg_start=seg_start,  # type: ignore[arg-type]
        seg_end=seg_end,  # type: ignore[arg-type]
        resistance=resistance,
        inductance=inductance,
        capacitance=capacitance,
    )


def _parse_gn_card(
    remainder: str, line_num: int, errors: list[str]
) -> Optional[GroundModel]:
    """Parse a GN (ground) card."""
    fields = _get_fields(remainder, _GN_INT_FIELDS, _GN_FLOAT_FIELDS)

    if len(fields) < 1:
        errors.append(f"Line {line_num}: GN card requires at least 1 field (type)")
        return None

    gn_type = _parse_int(fields[0], line_num, "GN type", errors)
    if gn_type is None:
        return None

    if gn_type == -1:
        return GroundModel(type="free_space")
    elif gn_type == 1:
        return GroundModel(type="perfect")
    elif gn_type == 2:
        # Real ground needs dielectric_constant and conductivity
        dielectric = None
        conductivity = None

        if len(fields) >= 5:
            dielectric = _parse_float(
                fields[4], line_num, "GN dielectric_constant", errors
            )
        if len(fields) >= 6:
            conductivity = _parse_float(
                fields[5], line_num, "GN conductivity", errors
            )

        if dielectric is None:
            errors.append(
                f"Line {line_num}: GN real ground requires dielectric_constant field"
            )
            return None
        if conductivity is None:
            errors.append(
                f"Line {line_num}: GN real ground requires conductivity field"
            )
            return None

        return GroundModel(
            type="real",
            conductivity=conductivity,
            dielectric_constant=dielectric,
        )
    elif gn_type == 0:
        # Type 0 is also free space in some implementations
        return GroundModel(type="free_space")
    else:
        errors.append(
            f"Line {line_num}: GN type must be -1, 0, 1, or 2, got {gn_type}"
        )
        return None


# ---------------------------------------------------------------------------
# Main parser entry point
# ---------------------------------------------------------------------------


def parse_nec_deck(content: str) -> ParsedNecModel:
    """Parse a NEC2 card deck string into a ParsedNecModel.

    Handles both free-format (comma/space/tab delimited) and
    fixed-column (Fortran-style) card formats.

    Tolerates mixed delimiters, case, whitespace, and blank lines.
    Silently ignores EN, FR, RP, GE, and unrecognized card types.

    Two-pass approach:
    1. First pass: Parse all cards line-by-line, collecting structural errors
       (bad field counts, non-numeric values, non-finite values, invalid GW
       constraints).
    2. Second pass: Validate cross-references — EX/LD tag existence in GW cards,
       segment bounds, and duplicate wire tags.

    All errors are collected and reported together in a single NecParseError.

    Args:
        content: NEC2 card deck text content.

    Returns:
        ParsedNecModel with parsed wires, sources, loads, ground, and comments.

    Raises:
        NecParseError: If any parsing or validation errors were encountered.
    """
    errors: list[str] = []
    raw_wires: list[_RawGW] = []
    raw_sources: list[_RawEX] = []
    raw_loads: list[_RawLD] = []
    ground: Optional[GroundModel] = None
    comments: list[str] = []
    in_comments = True  # CM cards are valid until CE is encountered

    lines = content.splitlines()

    for line_num_0, line in enumerate(lines):
        line_num = line_num_0 + 1  # 1-based line numbers for error messages
        stripped = line.strip()

        # Skip blank lines
        if not stripped:
            continue

        # Extract card type (first 2 characters, case-insensitive)
        if len(stripped) < 2:
            # Single-char lines are not valid card types — silently ignore
            continue

        card_type = stripped[:2].upper()
        remainder = stripped[2:]

        if card_type == "CM":
            # Comment card — everything after "CM" is the comment text
            # Strip one leading space if present (common formatting)
            if remainder.startswith(" "):
                comments.append(remainder[1:])
            else:
                comments.append(remainder)

        elif card_type == "CE":
            # Comment end — mark end of comment section
            in_comments = False

        elif card_type == "GW":
            raw_gw = _parse_gw_card(remainder, line_num, errors)
            if raw_gw is not None:
                raw_wires.append(raw_gw)

        elif card_type == "EX":
            raw_ex = _parse_ex_card(remainder, line_num, errors)
            if raw_ex is not None:
                raw_sources.append(raw_ex)

        elif card_type == "LD":
            raw_ld = _parse_ld_card(remainder, line_num, errors)
            if raw_ld is not None:
                raw_loads.append(raw_ld)

        elif card_type == "GN":
            parsed_ground = _parse_gn_card(remainder, line_num, errors)
            if parsed_ground is not None:
                ground = parsed_ground

        elif card_type in ("EN", "FR", "RP", "GE"):
            # Silently ignore control/output cards
            pass

        else:
            # Unrecognized card type — silently ignore
            pass

    # Structural validation: require at least 1 GW card
    if not raw_wires:
        errors.append("No valid antenna geometry found")
    elif not raw_sources:
        # Only check for EX cards if we have GW cards
        errors.append("At least one excitation source is required")

    # Build tag-to-index mapping for EX/LD resolution
    tag_to_index: dict[int, int] = {}
    for i, raw_gw in enumerate(raw_wires):
        tag_to_index[raw_gw.tag] = i

    # --- Second pass: cross-reference validation ---

    # Duplicate wire tag detection
    seen_tags: set[int] = set()
    for raw_gw in raw_wires:
        if raw_gw.tag in seen_tags:
            errors.append(f"Duplicate wire tag {raw_gw.tag} found")
        else:
            seen_tags.add(raw_gw.tag)

    # EX card tag and segment validation
    for raw_ex in raw_sources:
        if raw_ex.tag not in tag_to_index:
            errors.append(
                f"EX card references unknown wire tag {raw_ex.tag}"
            )
        else:
            wire_idx = tag_to_index[raw_ex.tag]
            wire_segments = raw_wires[wire_idx].segments
            if raw_ex.segment < 1 or raw_ex.segment > wire_segments:
                errors.append(
                    f"EX card segment {raw_ex.segment} exceeds wire tag {raw_ex.tag}'s segment count of {wire_segments}"
                )

    # LD card tag and segment validation
    for raw_ld in raw_loads:
        if raw_ld.tag not in tag_to_index:
            errors.append(
                f"LD card references unknown wire tag {raw_ld.tag}"
            )
        else:
            wire_idx = tag_to_index[raw_ld.tag]
            wire_segments = raw_wires[wire_idx].segments
            if raw_ld.seg_start < 1 or raw_ld.seg_start > wire_segments:
                errors.append(
                    f"LD card segment {raw_ld.seg_start} exceeds wire tag {raw_ld.tag}'s segment count of {wire_segments}"
                )

    # Convert raw data to model objects
    wires: list[WireDefinition] = []
    for raw_gw in raw_wires:
        wires.append(
            WireDefinition(
                x1=raw_gw.x1,
                y1=raw_gw.y1,
                z1=raw_gw.z1,
                x2=raw_gw.x2,
                y2=raw_gw.y2,
                z2=raw_gw.z2,
                segments=raw_gw.segments,
                radius=raw_gw.radius,
            )
        )

    # Build sources list — only include EX cards with valid tag references
    sources: list[ExcitationSource] = []
    for raw_ex in raw_sources:
        wire_index = tag_to_index.get(raw_ex.tag)
        if wire_index is not None:
            wire_segments = raw_wires[wire_index].segments
            if 1 <= raw_ex.segment <= wire_segments:
                sources.append(
                    ExcitationSource(
                        wire_index=wire_index,
                        segment_index=raw_ex.segment,
                        voltage_real=raw_ex.voltage_real,
                        voltage_imag=raw_ex.voltage_imag,
                    )
                )

    # Build loads list — only include LD cards with valid tag references
    loads: list[LoadingElement] = []
    for raw_ld in raw_loads:
        wire_index = tag_to_index.get(raw_ld.tag)
        if wire_index is not None:
            wire_segments = raw_wires[wire_index].segments
            if 1 <= raw_ld.seg_start <= wire_segments:
                loads.append(
                    LoadingElement(
                        wire_index=wire_index,
                        segment_index=raw_ld.seg_start,
                        resistance=raw_ld.resistance,
                        inductance=raw_ld.inductance,
                        capacitance=raw_ld.capacitance,
                    )
                )

    # If there were parsing errors, raise with all of them
    if errors:
        raise NecParseError(errors)

    return ParsedNecModel(
        wires=wires,
        sources=sources,
        loads=loads,
        ground=ground,
        comments=comments,
    )
