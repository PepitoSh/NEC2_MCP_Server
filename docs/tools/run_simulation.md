# run_simulation

Run NEC2 electromagnetic simulation at specified frequencies.

## Purpose

Executes the NEC2 solver on the current antenna model to produce impedance data (and optionally radiation patterns if `get_radiation_pattern` is called afterward). Exactly one frequency specification must be provided.

## Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `single_mhz` | float | One of three | — | A single frequency in MHz |
| `list_mhz` | array of floats | One of three | — | A list of discrete frequencies |
| `sweep` | object | One of three | — | A linear frequency sweep |
| `reference_impedance_ohms` | float | No | 50.0 | Reference impedance in ohms for SWR calculation. Supports 75 for different coax types. |

Exactly one of `single_mhz`, `list_mhz`, or `sweep` must be provided. Providing zero or more than one is an error.

### Frequency Constraints

- All frequency values must be positive and finite.
- `list_mhz`: 1–1000 entries, all positive.

### Sweep Object Schema

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `start_mhz` | float | positive, finite | Start frequency |
| `stop_mhz` | float | positive, finite, >= start_mhz | Stop frequency |
| `step_mhz` | float | positive, finite | Step size between frequencies |

- The sweep must not produce more than 1000 frequency points.
- `start_mhz` must not exceed `stop_mhz`.

### Reference Impedance

The `reference_impedance_ohms` parameter controls SWR calculation in the response:

- Defaults to 50 ohms (standard 50Ω coax).
- Set to 75 for 75Ω coax systems.
- Must be positive and finite.
- The same reference impedance is echoed back in the response for clarity.

## Preconditions

- A model must exist (call `create_antenna_model` or `load_model` first).

## Response

Success:
```json
{
  "success": true,
  "data": {
    "message": "Simulation completed successfully.",
    "frequency_count": 5,
    "frequencies_mhz": [144.0, 145.0, 146.0, 147.0, 148.0],
    "reference_impedance_ohms": 50.0,
    "impedance": [
      {
        "frequency_mhz": 144.0,
        "resistance_ohms": 48.2,
        "reactance_ohms": -15.3,
        "swr": 1.42
      },
      {
        "frequency_mhz": 146.0,
        "resistance_ohms": 52.0,
        "reactance_ohms": 0.5,
        "swr": 1.04
      }
    ]
  }
}
```

Error:
```json
{
  "success": false,
  "error": "No antenna model exists. Call create_antenna_model first."
}
```

## Example Calls

Single frequency:
```json
{"single_mhz": 146.0}
```

Frequency list with 75Ω reference:
```json
{"list_mhz": [144.0, 145.0, 146.0, 147.0, 148.0], "reference_impedance_ohms": 75.0}
```

Frequency sweep:
```json
{"sweep": {"start_mhz": 144.0, "stop_mhz": 148.0, "step_mhz": 0.5}}
```

## Warnings

The response may include a `warnings` array if convergence issues are detected:
```json
{
  "warnings": [
    {
      "type": "convergence",
      "frequency_mhz": 144.0,
      "detail": "Negative resistance indicates possible convergence issue"
    }
  ]
}
```

## Limitations

- Maximum 1000 frequency points per simulation.
- Requires PyNEC to be installed on the server.
- Replaces any previous simulation results.
- Does not automatically compute radiation patterns; call `get_radiation_pattern` afterward.
