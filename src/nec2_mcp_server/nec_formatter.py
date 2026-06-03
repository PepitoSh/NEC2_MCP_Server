"""NEC2 card deck formatter.

Produces Fortran-style fixed-column NEC2 card decks from antenna model data.
Card order: CM/CE, GW, GE, GN, LD, EX, FR, RP, EN.
"""

from typing import Optional

from .models import CreateAntennaModelInput, SimulationResults


def _format_float(value: float) -> str:
    """Format a float in NEC2 scientific notation for card decks.

    Produces the value in scientific notation with 5 decimal places in the
    mantissa, right-justified within a fixed 12-character field. This gives
    consistent column alignment with GW lines of 2 + 2×5 + 7×12 = 96
    characters. All NEC2 tools that accept free-format input (EZNEC Pro2+,
    4nec2, xnec2c, cocoaNEC) parse this correctly since fields are always
    separated by at least one space.

    Output examples: ' 0.00000E+00', '-5.00000E-01', ' 1.00000E+00'
    Field width: 12 characters (may exceed for extreme exponents > 2 digits,
    which don't occur in realistic antenna models).
    """
    formatted = f"{value:.5E}"
    # Right-justify in 12 chars; for typical values this is exact.
    # If formatted string is already >= 12 chars (3-digit exponent), return as-is.
    if len(formatted) >= 12:
        return formatted
    return f"{formatted:>12}"


def _format_int(value: int) -> str:
    """Format an integer as I5 right-justified in 5 chars."""
    return f"{value:5d}"


def _is_linear_sweep(frequencies: list[float]) -> bool:
    """Detect if frequencies form a linear sweep (uniform step size).

    Returns True if there are at least 2 frequencies and all steps
    are equal within 1e-9 tolerance.
    """
    if len(frequencies) < 2:
        return False
    step = frequencies[1] - frequencies[0]
    if step <= 0:
        return False
    for i in range(2, len(frequencies)):
        current_step = frequencies[i] - frequencies[i - 1]
        if abs(current_step - step) > 1e-9:
            return False
    return True


def format_nec_deck(
    model_input: CreateAntennaModelInput,
    simulation_results: Optional[SimulationResults] = None,
    comments: Optional[list[str]] = None,
) -> str:
    """Format an antenna model as a NEC2 card deck string.

    Args:
        model_input: The antenna model definition.
        simulation_results: Optional simulation results (used for FR card).
        comments: Optional list of comment strings for CM cards.

    Returns:
        A string containing the complete NEC2 card deck.
    """
    lines: list[str] = []

    # --- CM/CE cards (comments) ---
    if comments:
        for comment in comments:
            lines.append(f"CM{comment}\n")
        lines.append("CE\n")

    # --- GW cards (wire geometry) ---
    for i, wire in enumerate(model_input.wires):
        tag = i + 1  # 1-based sequential tags
        line = (
            "GW"
            + _format_int(tag)
            + _format_int(wire.segments)
            + _format_float(wire.x1)
            + _format_float(wire.y1)
            + _format_float(wire.z1)
            + _format_float(wire.x2)
            + _format_float(wire.y2)
            + _format_float(wire.z2)
            + _format_float(wire.radius)
        )
        lines.append(line + "\n")

    # --- GE card (geometry end) ---
    ground_present = (
        model_input.ground is not None
        and model_input.ground.type != "free_space"
    )
    ge_flag = 1 if ground_present else 0
    lines.append("GE" + _format_int(ge_flag) + "\n")

    # --- GN card (ground) ---
    if model_input.ground is not None:
        if model_input.ground.type == "free_space":
            # Explicit free_space: emit GN type 0 per Requirement 3.5
            gn_type = 0
            lines.append("GN" + _format_int(gn_type) + "\n")
        elif model_input.ground.type == "perfect":
            gn_type = 1
            lines.append("GN" + _format_int(gn_type) + "\n")
        elif model_input.ground.type == "real":
            gn_type = 2
            line = (
                "GN"
                + _format_int(gn_type)
                + _format_int(0)
                + _format_int(0)
                + _format_int(0)
                + _format_float(model_input.ground.dielectric_constant)
                + _format_float(model_input.ground.conductivity)
            )
            lines.append(line + "\n")

    # --- LD cards (loads) ---
    if model_input.loads:
        for load in model_input.loads:
            tag = load.wire_index + 1  # 1-based tag
            line = (
                "LD"
                + _format_int(4)  # type 4 = series RLC
                + _format_int(tag)
                + _format_int(load.segment_index)
                + _format_int(load.segment_index)
                + _format_float(load.resistance)
                + _format_float(load.inductance)
                + _format_float(load.capacitance)
            )
            lines.append(line + "\n")

    # --- EX cards (excitation sources) ---
    for source in model_input.sources:
        tag = source.wire_index + 1  # 1-based tag
        line = (
            "EX"
            + _format_int(0)  # type 0 = voltage source
            + _format_int(tag)
            + _format_int(source.segment_index)
            + _format_int(0)  # reserved
            + _format_float(source.voltage_real)
            + _format_float(source.voltage_imag)
        )
        lines.append(line + "\n")

    # --- FR card (frequency, only for linear sweep) ---
    # --- FR card (frequency) ---
    if simulation_results is not None:
        freqs = simulation_results.frequencies_mhz
        if len(freqs) == 1:
            # Single frequency: emit FR card at the design frequency
            # EZNEC uses this as the "base frequency" for analysis
            line = (
                "FR"
                + _format_int(0)  # linear sweep type
                + _format_int(1)  # 1 frequency point
                + _format_int(0)
                + _format_int(0)
                + _format_float(freqs[0])
                + _format_float(0.0)
            )
            lines.append(line + "\n")
        elif _is_linear_sweep(freqs):
            # Linear sweep: emit FR card with start and step
            start_freq = freqs[0]
            step_incr = freqs[1] - freqs[0]
            nsteps = len(freqs)
            line = (
                "FR"
                + _format_int(0)  # linear sweep
                + _format_int(nsteps)
                + _format_int(0)
                + _format_int(0)
                + _format_float(start_freq)
                + _format_float(step_incr)
            )
            lines.append(line + "\n")

    # --- RP card (radiation pattern request) ---
    # Default: 0-180° elevation in 5° steps, 0-360° azimuth in 5° steps
    # Required by EZNEC to compute/display radiation patterns on import
    rp_line = (
        "RP"
        + _format_int(0)     # mode: normal
        + _format_int(37)    # n_theta: (180-0)/5 + 1 = 37
        + _format_int(73)    # n_phi: (360-0)/5 + 1 = 73
        + _format_int(1000)  # output format: power gain
        + _format_float(0.0)   # theta start
        + _format_float(0.0)   # phi start
        + _format_float(5.0)   # theta step
        + _format_float(5.0)   # phi step
    )
    lines.append(rp_line + "\n")

    # --- EN card (end) ---
    lines.append("EN\n")

    return "".join(lines)
