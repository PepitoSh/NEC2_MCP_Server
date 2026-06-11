# load_model

Load an antenna model from a serialized format.

## Purpose

Parses serialized content and creates a new antenna model, replacing any existing model. For native format, simulation results are restored if present in the content. For NEC format, previous simulation results are cleared.

## Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `format` | string | Yes | — | `"native"` for JSON or `"nec"` for NEC2 card deck |
| `content` | string | Yes | — | The serialized model content to parse |

### Content Size Limits

| Format | Maximum Size |
|--------|-------------|
| `native` | 5,000,000 characters |
| `nec` | 1,000,000 characters |

## Preconditions

- None — can be called at any time. Replaces any existing model.

## Response

Success:
```json
{
  "success": true,
  "data": {
    "wire_count": 3,
    "source_count": 1,
    "load_count": 0,
    "ground_type": "free_space",
    "has_simulation_results": true
  }
}
```

Error:
```json
{
  "success": false,
  "error": "Invalid NEC format: missing EN card"
}
```

## Example Calls

Load native JSON:
```json
{
  "format": "native",
  "content": "{\"version\": \"1.0\", \"metadata\": {...}, \"model\": {...}}"
}
```

Load NEC card deck:
```json
{
  "format": "nec",
  "content": "CM Dipole\nCE\nGW 1 21 0 -0.5 10 0 0.5 10 0.001\nGE 0\nEX 0 1 11 0 1 0\nFR 0 1 0 0 146 0\nEN"
}
```

## Limitations

- Replaces any existing model and simulation results.
- NEC format parsing does not restore simulation results — a new `run_simulation` call is needed.
- Content must fit within the size limits or the call is rejected.
- NEC format parsing supports standard GW, GE, EX, LD, GN, FR, and EN cards. Non-standard extensions may not parse correctly.
