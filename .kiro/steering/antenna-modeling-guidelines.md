---
inclusion: auto
---

# Antenna Modeling Guidelines

When creating antenna models with `create_antenna_model`, always follow these segmentation and geometry rules.

## Segmentation Rules

The segment length must be short enough relative to the wavelength for accurate results:

- **Minimum segments per wire**: `wire_length / (wavelength / 20)` rounded up to next odd integer
- **Conservative (recommended for EZNEC compatibility)**: `wire_length / (wavelength / 50)` rounded up to next odd integer
- **Wavelength formula**: `λ = 299.792 / frequency_mhz` (meters)
- **Always use odd segment count** so the center segment exists for feed point placement

### Quick Reference

| Frequency | Wavelength | Max segment (standard) | Max segment (conservative) |
|-----------|-----------|----------------------|--------------------------|
| 3.5 MHz   | 85.7 m    | 4.28 m               | 1.71 m                   |
| 7 MHz     | 42.8 m    | 2.14 m               | 0.86 m                   |
| 14 MHz    | 21.4 m    | 1.07 m               | 0.43 m                   |
| 21 MHz    | 14.3 m    | 0.71 m               | 0.29 m                   |
| 28 MHz    | 10.7 m    | 0.54 m               | 0.21 m                   |
| 50 MHz    | 6.0 m     | 0.30 m               | 0.12 m                   |
| 144 MHz   | 2.08 m    | 0.10 m               | 0.04 m                   |

### Segment Count Formula

```
wavelength = 299.792 / freq_mhz
max_seg_length = wavelength / 20       # standard
# max_seg_length = wavelength / 50     # conservative (use for EZNEC exports)
segments = ceil(wire_length / max_seg_length)
if segments % 2 == 0: segments += 1    # make odd
segments = max(segments, 11)           # minimum 11 for any wire
```

## Feed Point Placement

- Center-fed antennas: `segment_index = (segments + 1) // 2`
- Base-fed verticals: `segment_index = 1`
- The feed segment should not be at the very tip of the wire

## Wire Radius

- Typical amateur HF wire: 0.001 m (1mm radius = 2mm diameter, ~#12 AWG)
- Typical VHF/UHF elements: 0.003 m (6mm diameter aluminum tubing)
- The radius should be much smaller than segment length (ratio > 10:1)

## Ground Models

- **Free space**: Use for antennas far from ground (satellites, theoretical)
- **Perfect ground**: Use for initial monopole/vertical analysis
- **Real ground** (average): conductivity=0.005, dielectric_constant=13
- **Real ground** (good/rural): conductivity=0.03, dielectric_constant=20
- **Real ground** (poor/urban): conductivity=0.001, dielectric_constant=5
- Wires over real/perfect ground must have all z-coordinates > 0

## Common Antenna Dimensions

- Half-wave dipole length: `143 / freq_mhz` meters (total tip-to-tip)
- Quarter-wave vertical: `71.5 / freq_mhz` meters
- These are starting points; actual resonant length depends on wire diameter and height
