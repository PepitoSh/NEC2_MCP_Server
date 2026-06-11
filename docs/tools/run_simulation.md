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

## Preconditions

- A model must exist (call `create_antenna_model` or `load_model` first).

## Response

Success:
```json
{
  "success": true,
  "data": {
    "frequencies_mhz": [144.0, 145.0, 146.0, 147.0, 148.0],
    "impedance_data": [
      {"frequency_mhz": 144.0, "resistance_ohms": 48.2, "reactance_ohms": -15.3},
      ...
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

Frequency list:
```json
{"list_mhz": [144.0, 145.0, 146.0, 147.0, 148.0]}
```

Frequency sweep:
```json
{"sweep": {"start_mhz": 144.0, "stop_mhz": 148.0, "step_mhz": 0.5}}
```

## Limitations

- Maximum 1000 frequency points per simulation.
- Requires PyNEC to be installed on the server.
- Replaces any previous simulation results.
- Does not automatically compute radiation patterns; call `get_radiation_pattern` afterward.
