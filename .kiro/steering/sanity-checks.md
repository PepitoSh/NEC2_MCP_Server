# Post-Simulation Sanity Checks

After running a simulation, perform these quick sanity checks before presenting results to the user. If any check fails, flag it immediately and propose corrections.

## Mandatory Checks

### 1. Resonance Within Band
- The frequency where reactance crosses zero (or is closest to zero) should fall within the target band.
- If resonance is outside the band, flag: "The antenna resonates at ~XX MHz, which is outside the target band of YY–ZZ MHz. The driven element length needs adjustment."

### 2. Feedpoint Impedance Reasonable
- For a Yagi driven element, expect R = 20–50Ω at resonance (depending on spacing).
- If R < 10Ω: flag as "too low — elements are too closely spaced or parasitic coupling is too strong."
- If R > 100Ω: flag as "unusually high — check element lengths and spacing."

### 3. SWR Achievable
- At least one frequency in the sweep should show SWR < 3:1 (preferably < 2:1).
- If minimum SWR > 3:1 across the entire band: flag as "no usable match found — design needs fundamental changes, not fine-tuning."

### 4. Gain Plausibility
- 3-element Yagi: expect 6–8 dBi free-space gain.
- 2-element Yagi: expect 4–6 dBi.
- Dipole: expect ~2.15 dBi.
- If gain is more than 2 dB outside expected range, flag it.

### 5. Element Length vs. Wavelength
Before even running the simulation, verify:
- Driven element total length should be 0.45–0.49λ at center frequency.
- Director should be 3–5% shorter than driven.
- Reflector should be 3–5% longer than driven.
- λ = 300 / f(MHz) meters.

If any element is outside these ranges, correct before simulating.

### 6. Spacing Sanity
- Reflector-to-driven spacing: typically 0.15–0.25λ.
- Driven-to-director spacing: typically 0.1–0.2λ (first director).
- If spacing < 0.08λ or > 0.4λ, flag as unusual.

## Behavior When a Check Fails

1. State clearly what failed and why.
2. Explain the likely cause.
3. Propose corrected values.
4. Ask the user: "Want me to rebuild with these corrections?"

Do NOT silently present bad results without commentary. The user trusts the agent to catch obvious problems.

## Example Flag

> ⚠️ Sanity check failed: minimum SWR is 4.3:1 — no usable match in the band.
> 
> Cause: element spacing is too tight (0.08–0.17λ). Feedpoint impedance is ~17Ω, far below the 50Ω target.
> 
> Suggested fix: increase reflector spacing to 0.2λ (1.15m) and director spacing to 0.15λ (0.86m).
> 
> Want me to rebuild with corrected spacing?
