# Propose → Confirm → Execute Workflow

When a user requests an antenna design with incomplete parameters, follow this three-step workflow to avoid repeated reruns.

## Step 1: Propose

After receiving a design request (e.g., "3-element Yagi for 6 meters"), respond with a complete proposed design summary that fills in all unspecified parameters with sensible defaults. Present it as a compact summary, not a questionnaire.

Include at minimum:
- Band / frequency range and center frequency
- Antenna type and element count
- Wire material and diameter
- Element lengths and boom spacing (with λ references)
- Height above ground
- Ground model (free space, perfect, real with parameters)
- Feed point location and target impedance

Example response format:

> Here's what I'll model:
> - Band: 50–54 MHz (center 52 MHz)
> - Elements: reflector, driven, director
> - Wire: 12.7mm OD aluminum tubing
> - Spacing: reflector 0.2λ behind, director 0.15λ ahead
> - Height: 10m
> - Ground: free space
> - Feed: center of driven element, 50Ω target
>
> Want me to proceed, or adjust anything?

## Step 2: Confirm

Wait for the user to confirm or request changes. If changes are requested, update the summary and present it again.

## Step 3: Execute

Only after confirmation, call `create_antenna_model` and proceed with simulation.

## Rules

- Do NOT ask parameters one at a time — present them all at once as a proposed summary.
- Do NOT present an overwhelming form with 20 fields — keep it to the key design choices.
- Do NOT skip confirmation when the design has meaningful assumptions the user might disagree with.
- If the user says "just do it" or similar, proceed without confirmation.
- The MCP server builds what it's told. The intelligence about when to ask lives in the agent layer.

## Default Values When Not Specified

| Parameter | Default | Rationale |
|-----------|---------|-----------|
| Wire diameter | 12.7mm (1/2") | Common aluminum tubing for VHF/UHF |
| Ground | Free space | Most portable/general |
| Height | 10m | Typical amateur installation |
| Segments per element | 21 | Good balance of accuracy and speed |
| Target impedance | 50Ω | Standard ham radio feedline |
| Boom spacing | 0.15–0.2λ | Proven Yagi design practice |
