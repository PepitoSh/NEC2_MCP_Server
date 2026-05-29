"""Shared test fixtures and Hypothesis profiles for NEC2 MCP Server tests."""

import pytest
from hypothesis import settings

from nec2_mcp_server.models import (
    CreateAntennaModelInput,
    ExcitationSource,
    GroundModel,
    ModelMetadata,
    WireDefinition,
)
from nec2_mcp_server.state import ServerState

# Hypothesis profiles for different environments
settings.register_profile("ci", max_examples=200)
settings.register_profile("dev", max_examples=50)
settings.register_profile("default", max_examples=100)
settings.load_profile("default")


# =============================================================================
# Antenna model constants
# =============================================================================

# Speed of light in m/s
_C = 299.792458e6
# Design frequency in MHz
_FREQ_MHZ = 146.0
# Wavelength at 146 MHz in meters
_WAVELENGTH = _C / (_FREQ_MHZ * 1e6)  # ~2.054m
# Half-wave dipole length (meters)
_DIPOLE_LENGTH = _WAVELENGTH / 2  # ~1.027m
# Quarter-wave monopole length (meters)
_MONOPOLE_LENGTH = _WAVELENGTH / 4  # ~0.514m


# =============================================================================
# Antenna model input fixtures
# =============================================================================


@pytest.fixture
def dipole_model_input() -> CreateAntennaModelInput:
    """Return a CreateAntennaModelInput for a half-wave dipole at 146 MHz.

    The dipole is centered at the origin along the Z axis with:
    - Wire length ~1.03m (half wavelength at 146 MHz)
    - 11 segments
    - Radius 0.001m
    - Single voltage source at center segment (segment 6 of 11)
    - Free space (no ground)
    """
    half_length = _DIPOLE_LENGTH / 2
    return CreateAntennaModelInput(
        wires=[
            WireDefinition(
                x1=0.0,
                y1=0.0,
                z1=-half_length,
                x2=0.0,
                y2=0.0,
                z2=half_length,
                segments=11,
                radius=0.001,
            )
        ],
        sources=[
            ExcitationSource(
                wire_index=0,
                segment_index=6,  # center segment of 11
                voltage_real=1.0,
                voltage_imag=0.0,
            )
        ],
    )


@pytest.fixture
def monopole_model_input() -> CreateAntennaModelInput:
    """Return a CreateAntennaModelInput for a quarter-wave monopole at 146 MHz.

    The monopole is vertical from ground (along Z axis) with:
    - Wire length ~0.515m (quarter wavelength at 146 MHz)
    - 11 segments
    - Radius 0.001m
    - Single voltage source at base segment (segment 1)
    - Perfect ground plane
    """
    return CreateAntennaModelInput(
        wires=[
            WireDefinition(
                x1=0.0,
                y1=0.0,
                z1=0.0,
                x2=0.0,
                y2=0.0,
                z2=_MONOPOLE_LENGTH,
                segments=11,
                radius=0.001,
            )
        ],
        sources=[
            ExcitationSource(
                wire_index=0,
                segment_index=1,  # base segment
                voltage_real=1.0,
                voltage_imag=0.0,
            )
        ],
        ground=GroundModel(type="perfect"),
    )


@pytest.fixture
def initialized_state() -> ServerState:
    """Return a ServerState with a pre-built model (mock context).

    Since PyNEC may not be available in the test environment, this fixture
    uses a sentinel object as the context. The state has model metadata
    populated as if a half-wave dipole was created, but no simulation results.
    """
    state = ServerState()
    # Use a sentinel object as the PyNEC context placeholder
    mock_context = object()
    metadata = ModelMetadata(
        wire_count=1,
        source_count=1,
        load_count=0,
        ground_type="free_space",
        total_segments=11,
    )
    state.replace_model(mock_context, metadata)
    return state
