# Requirements Document

## Introduction

This feature adds analysis and visualization capabilities to the NEC2 MCP server (Phase 2 of the roadmap). It introduces five new tools:

- **`get_beamwidth`** — Computes -3dB (or configurable threshold) beamwidth in E-plane, H-plane, or both from existing radiation pattern data.
- **`plot_impedance`** — Generates SWR vs frequency, Smith chart, or impedance vs frequency plots as SVG (default) or PNG images.
- **`plot_radiation_pattern`** — Generates 2D polar/rectangular radiation pattern plots (SVG/PNG) and 3D interactive surface visualizations (self-contained HTML via Plotly).
- **`plot_geometry`** — Generates an interactive 3D visualization of the antenna wire structure, feed points, and ground plane (self-contained HTML via Plotly).
- **`optimize_antenna`** — Iteratively adjusts a single antenna parameter to minimize/maximize a target metric using golden section search.

All plotting is mediated through a `PlotRenderer` protocol (Python ABC). The tool layer never imports matplotlib or Plotly directly — it talks exclusively to the renderer interface. This allows swapping rendering backends without modifying tool logic.

## Glossary

- **Server**: The NEC2 MCP Server application that manages antenna models and simulation state.
- **Antenna_Model**: The internal representation of an antenna consisting of wires, excitation sources, optional loads, and optional ground configuration.
- **PlotRenderer**: A Python protocol (abstract base class) defining the interface for all plot generation. Concrete implementations wrap specific libraries (matplotlib, Plotly) but the tool layer depends only on this abstraction.
- **SVG_Renderer**: The default concrete implementation of PlotRenderer that produces SVG output for 2D plots using matplotlib.
- **PNG_Renderer**: An alternative concrete implementation of PlotRenderer that produces PNG output for 2D plots using matplotlib.
- **ThreeD_Renderer**: A concrete implementation of PlotRenderer for 3D surface plots that produces self-contained HTML using Plotly.
- **Beamwidth**: The angular width of the main lobe of an antenna's radiation pattern, measured between the points where gain drops by a specified threshold (typically 3 dB) from the peak gain.
- **E_Plane**: The plane containing the electric field vector and the direction of maximum radiation. For a horizontal dipole, this is the elevation cut at the azimuth of maximum gain.
- **H_Plane**: The plane containing the magnetic field vector and the direction of maximum radiation. For a horizontal dipole, this is the azimuth cut at the elevation of maximum gain.
- **Smith_Chart**: A graphical representation of complex impedance normalized to a reference impedance, plotted on a polar chart where constant-resistance and constant-reactance circles intersect.
- **SWR_Plot**: A Cartesian plot of Standing Wave Ratio versus frequency.
- **Impedance_Plot**: A Cartesian plot of resistance and reactance versus frequency.
- **Polar_Plot**: A circular plot where the radial axis represents gain (dBi) and the angular axis represents azimuth or elevation angle.
- **Rectangular_Plot**: A Cartesian plot where the X-axis is angle (degrees) and Y-axis is gain (dBi).
- **ThreeD_Surface_Plot**: A 3D radiation pattern visualization rendered as a surface whose radius from the origin is proportional to gain, colored by gain magnitude — similar to the "balloon" display in EZNEC.
- **Geometry_Plot**: A 3D visualization of the antenna wire structure showing wire elements as line segments, feed point markers at excitation sources, and an optional ground plane indicator.
- **Golden_Section_Search**: A derivative-free optimization algorithm that narrows a unimodal search interval by evaluating the objective function at two interior points chosen by the golden ratio.
- **Brent_Method**: A root-finding/minimization algorithm combining inverse quadratic interpolation with golden section search for robust convergence. (Not implemented in v0.3.0 — deferred to future release if needed.)
- **Base64_Encoding**: A binary-to-text encoding scheme used to embed image data (SVG or PNG) in JSON responses.
- **Watermark**: An optional subtle visual overlay (text or image) applied to all generated plot outputs at low opacity, configured at the server level for branding or provenance indication.

## Notes

- **Rendering abstraction:** The tool layer (tools.py) never imports matplotlib or plotly directly. All plot generation goes through the PlotRenderer protocol. This is a firm architectural constraint to enable backend swapping (e.g., replacing matplotlib with a lighter SVG library, or replacing Plotly with three.js).
- **SVG as default:** 2D plots (SWR, Smith chart, polar patterns, rectangular patterns) default to SVG output. SVG is resolution-independent, smaller than PNG for line art, and editable. PNG is available as a fallback for clients that cannot render SVG.
- **3D is always HTML:** The 3D radiation pattern surface plot always returns self-contained HTML with embedded Plotly.js. This is a fundamentally different output type from 2D plots and uses the ThreeD_Renderer exclusively.
- **No file I/O:** Consistent with the project's architecture, all tools return content (base64-encoded SVG/PNG, or HTML string) in the response envelope. No files are written to disk.
- **Optimizer scope:** The single-parameter optimizer adjusts ONE geometric parameter at a time (wire endpoint coordinate, wire length, height). It re-runs the full simulation at each iteration. Multi-parameter optimization is deferred to Phase 4.
- **Antenna templates are out of scope:** Predefined antenna templates (dipole, Yagi, etc.) belong to the consuming application (AntennaLab.app) which has its own database and knowledgebase. The AI agent computes wire coordinates from design formulas and calls `create_antenna_model`. See `ANTENNA_TEMPLATES_SPEC.md` for the template specification moved to that project.

## Requirements

### Requirement 1: Beamwidth Calculation

**User Story:** As an antenna designer, I want to compute the beamwidth of my antenna in principal planes, so that I can quantify the directivity and coverage area.

#### Acceptance Criteria

1. WHEN `get_beamwidth` is called with a frequency that exists in the simulation results and radiation pattern data is available for that frequency, THE Server SHALL compute the beamwidth by finding the angular width of the main lobe where gain drops below the peak gain minus the `threshold_db` value, interpolating between adjacent angle samples to locate threshold crossings.
2. THE Server SHALL support computing beamwidth in the E_Plane (elevation cut at the azimuth of maximum gain), the H_Plane (azimuth cut at the elevation of maximum gain), or both planes, controlled by a `plane` parameter accepting values `"E"`, `"H"`, or `"both"`, defaulting to `"both"` when omitted.
3. THE Server SHALL accept a `threshold_db` parameter (float greater than 0.0 and less than or equal to 40.0, default 3.0) specifying the gain drop in dB from peak used to define the beamwidth edges.
4. WHEN `get_beamwidth` succeeds, THE Server SHALL return a response containing for each requested plane: `beamwidth_deg` (the angular width between the threshold-crossing points as a float in degrees), `beam_center_deg` (the angle of maximum gain in that plane as a float in degrees), and `directivity_dbi` (the maximum gain value in that plane as a float in dBi).
5. IF no simulation results exist when `get_beamwidth` is called, THEN THE Server SHALL return an error response indicating that simulation must be run first.
6. IF simulation results exist but no radiation pattern data is available for the specified frequency (i.e., `get_radiation_pattern` has not been called for that frequency), THEN THE Server SHALL return an error response indicating that radiation pattern data must be generated first by calling `get_radiation_pattern`.
7. IF the radiation pattern does not have sufficient angular resolution to determine the beamwidth (the main lobe is narrower than the angular step between samples), THEN THE Server SHALL return the beamwidth as the angular step value and SHALL always include a warning indicating that resolution is insufficient for accurate measurement. WHEN resolution is sufficient, THE Server SHALL return the interpolated beamwidth value even if it is smaller than the angular step.
8. WHEN the plane parameter is `"both"`, THE Server SHALL return beamwidth data for both E_Plane and H_Plane in a single response.
9. IF the radiation pattern has no identifiable main lobe (gain is uniform or the threshold crossing cannot be found on both sides of the peak), THEN THE Server SHALL return an error response indicating that beamwidth cannot be determined.
10. IF the `plane` parameter is provided with a value other than `"E"`, `"H"`, or `"both"`, THEN THE Server SHALL return an error response indicating the accepted values.
11. IF the `threshold_db` parameter is provided with a value less than or equal to 0.0 or greater than 40.0, THEN THE Server SHALL return an error response indicating the accepted range.
12. THE Server SHALL validate input parameters (plane, threshold_db, frequency_mhz) before attempting beamwidth computation. Parameter validation errors take priority over resolution or main-lobe detection issues.

### Requirement 2: SWR and Impedance Plotting

**User Story:** As an antenna designer, I want to generate visual plots of SWR, impedance, and Smith charts, so that I can quickly assess matching performance and identify resonant frequencies.

#### Acceptance Criteria

1. WHEN `plot_impedance` is called with simulation results available, THE Server SHALL generate a plot image based on the specified `plot_type` parameter.
2. THE Server SHALL support three plot types: `"swr_vs_freq"` (SWR versus frequency), `"smith_chart"` (normalized impedance on Smith chart), and `"z_vs_freq"` (resistance and reactance versus frequency).
3. THE Server SHALL accept a `format` parameter with values `"svg"` (default) or `"png"` to control the output image format.
4. THE Server SHALL accept a `reference_impedance` parameter (positive float, default 50.0 ohms) used for SWR calculation and Smith chart normalization.
5. WHEN the plot is generated successfully, THE Server SHALL return a response containing the base64-encoded image data, the MIME type (`"image/svg+xml"` for SVG, `"image/png"` for PNG), and the plot dimensions in pixels. THE default plot dimensions SHALL be 800 pixels wide by 600 pixels tall.
6. THE SWR_Plot SHALL use a linear scale for the Y-axis (SWR values starting at 1.0) and a linear scale for the X-axis (frequency in MHz). THE SWR_Plot SHALL include markers at: the minimum SWR point, the 2:1 SWR bandwidth edges (if they exist within the frequency range), and the frequency axis limits matching the simulated frequency range.
7. THE Smith_Chart SHALL plot all impedance points normalized to the reference impedance, with constant-resistance and constant-reactance circles drawn for reference, and the impedance locus connected in frequency order.
8. THE Impedance_Plot SHALL use a linear scale for the Y-axis (ohms) and a linear scale for the X-axis (frequency in MHz). THE Impedance_Plot SHALL plot resistance and reactance as separate traces versus frequency, using distinct line styles or colors for the two traces (such that they remain distinguishable when printed in grayscale), with axis labels indicating ohms and a legend identifying which trace is resistance and which is reactance.
9. IF no simulation results exist when `plot_impedance` is called, THEN THE Server SHALL return an error response indicating that simulation must be run first.
10. IF simulation results contain fewer than 2 frequency points, THEN THE Server SHALL return an error response indicating that at least 2 frequency points are required for plotting.
11. THE Server SHALL generate all 2D plots by calling the PlotRenderer interface, never importing matplotlib or plotly directly in the tool layer.

### Requirement 3: Radiation Pattern Plotting (2D)

**User Story:** As an antenna designer, I want to generate polar and rectangular plots of radiation patterns, so that I can visualize antenna gain characteristics for documentation and analysis.

#### Acceptance Criteria

1. WHEN `plot_radiation_pattern` is called with `plot_type` of `"polar"` or `"rectangular"` and simulation results exist, THE Server SHALL generate a 2D plot of the radiation pattern.
2. THE Server SHALL accept a `plane` parameter with values `"E"`, `"H"`, or `"both"` to select which cut plane to plot.
3. THE Server SHALL accept a `frequency_mhz` parameter to select which frequency's pattern data to plot. WHEN omitted and only one frequency exists in results, THE Server SHALL use that frequency. IF omitted and multiple frequencies exist in results, THEN THE Server SHALL return an error response indicating that `frequency_mhz` is required and listing the available frequencies. IF `frequency_mhz` is omitted and no simulation results exist, THE Server SHALL return the "no simulation results" error (precondition failure takes priority over parameter selection).
4. THE Server SHALL accept a `format` parameter with values `"svg"` (default) or `"png"` to control the output image format.
5. THE Polar_Plot SHALL use a linear-in-dB radial scale (equal spacing per dB) with gain in dBi on the radial axis. THE angular axis SHALL represent the cut angle (azimuth for H_Plane, elevation for E_Plane), with the maximum gain direction at the top of the plot. THE radial axis SHALL span from the maximum gain value down to at least 40 dB below the maximum, padding the axis if the data's dynamic range is less than 40 dB.
6. THE Rectangular_Plot SHALL use a linear-in-dB scale for the Y-axis (gain in dBi) and a linear scale for the X-axis (angle in degrees, 0 to 360), with axis labels indicating units (dBi and degrees) and grid lines at regular intervals.
7. WHEN `plane` is `"both"`, THE Server SHALL generate a single plot containing both E_Plane and H_Plane traces with a legend distinguishing them.
8. WHEN the plot is generated successfully, THE Server SHALL return a response containing the base64-encoded image data, the MIME type (`"image/svg+xml"` for SVG, `"image/png"` for PNG), and the plot dimensions in pixels.
9. IF no simulation results exist when `plot_radiation_pattern` is called with a 2D plot_type, THEN THE Server SHALL return an error response indicating that simulation must be run first.
10. IF simulation results exist but no radiation pattern data is available for the specified frequency (i.e., `get_radiation_pattern` has not been called for that frequency), THEN THE Server SHALL return an error response indicating that radiation pattern data must be generated first.
11. IF the specified frequency does not exist in the simulation results, THEN THE Server SHALL return an error response identifying the requested frequency and listing available frequencies.
12. THE Server SHALL generate all 2D radiation pattern plots by calling the PlotRenderer interface, never importing matplotlib or plotly directly in the tool layer.

### Requirement 4: Radiation Pattern Plotting (3D Surface)

**User Story:** As an antenna designer, I want to generate an interactive 3D radiation pattern display (similar to EZNEC's "balloon" view), so that I can explore the full spatial gain distribution of my antenna.

#### Acceptance Criteria

1. WHEN `plot_radiation_pattern` is called with `plot_type="3d_surface"` and simulation results exist, THE Server SHALL generate a 3D surface plot of the full radiation pattern.
2. THE ThreeD_Surface_Plot SHALL render gain as a 3D surface where the distance from the origin in each (theta, phi) direction is proportional to the linear power gain (10^(gain_dbi/10)) in that direction, normalized to the maximum gain value so the peak radius equals 1.0. A minimum display radius of 0.01 SHALL be enforced for deep nulls to prevent the surface from collapsing to zero. This produces the characteristic "balloon" shape.
3. THE ThreeD_Surface_Plot SHALL color the surface by gain magnitude using a continuous colormap, with a color bar indicating dBi values.
4. THE Server SHALL return the 3D plot as a self-contained HTML string (with embedded Plotly.js) that can be rendered in any modern web browser without external CDN dependencies.
5. WHEN the 3D plot is generated successfully, THE Server SHALL return a response containing the HTML content under a `content` key, with a `content_type` field set to `"text/html"`.
6. THE Server SHALL accept a `frequency_mhz` parameter to select which frequency's pattern data to render. WHEN omitted and only one frequency exists in results, THE Server SHALL use that frequency. IF omitted and multiple frequencies exist in results, THEN THE Server SHALL return an error response indicating that `frequency_mhz` is required and listing the available frequencies. THE frequency selection error takes priority over frequency-not-found errors.
7. IF no simulation results exist when `plot_radiation_pattern` is called with `plot_type="3d_surface"`, THEN THE Server SHALL return an error response indicating that simulation must be run first. No HTML generation or plot rendering SHALL be attempted.
8. IF the specified frequency does not exist in the simulation results, THEN THE Server SHALL return an error response identifying the requested frequency and listing available frequencies.
9. THE Server SHALL generate 3D surface plots by calling the ThreeD_Renderer through the PlotRenderer interface, never importing plotly directly in the tool layer.
10. THE ThreeD_Surface_Plot SHALL include labeled X, Y, Z axes (in relative gain units) and an interactive camera that allows rotation, zoom, and pan.
11. IF the radiation pattern data at the selected frequency does not form a complete rectangular grid (i.e., at least 4 unique theta values × at least 4 unique phi values with gain data at every theta/phi combination), THEN THE Server SHALL return an error response indicating that a full spherical pattern is required for 3D rendering. A minimum of 16 points in a rectangular grid (e.g., 4×4) is required.

### Requirement 5: Plot Renderer Abstraction

**User Story:** As a developer maintaining this server, I want all plot generation to go through a well-defined interface, so that rendering backends can be swapped without modifying tool logic.

#### Acceptance Criteria

1. THE Server SHALL define a `PlotRenderer` protocol (Python ABC or Protocol class) with methods for each supported plot type: SWR plot, Smith chart, impedance plot, polar radiation pattern, rectangular radiation pattern, and 3D surface radiation pattern, where each method accepts the simulation data relevant to its plot type and an output format parameter.
2. THE PlotRenderer protocol SHALL define a consistent return type for 2D plots containing: the rendered image bytes, the MIME type string, and dimensions (width and height in pixels, each between 200 and 4096 inclusive).
3. THE PlotRenderer protocol SHALL define a return type for 3D plots containing: the HTML string content and the content type string.
4. THE Server SHALL provide a concrete `MatplotlibRenderer` class implementing the PlotRenderer protocol for all 2D plot types, supporting both SVG and PNG output formats.
5. THE Server SHALL provide a concrete `PlotlyRenderer` class implementing the PlotRenderer protocol for the 3D surface plot type.
6. THE tool layer (tools.py) SHALL obtain renderer instances through a factory or configuration mechanism that maps each plot type to its renderer class, never by directly instantiating `MatplotlibRenderer` or `PlotlyRenderer`. Renderer constructors SHALL be treated as private (prefixed with underscore or documented as internal) to enforce factory-only access in production code. Direct instantiation MAY be used in test code for isolation testing.
7. THE PlotRenderer implementations SHALL be stateless — each method call produces output from its input data without depending on previously rendered plots or shared mutable state.
8. WHEN a new rendering backend is added, THE Server SHALL require changes only to the renderer implementation module and the renderer factory/configuration, not to the tool layer or model manager.
9. IF a PlotRenderer method raises an exception during rendering, THEN THE Server SHALL return an error response indicating the plot type that failed and the nature of the failure, without terminating the server process.
10. THE factory or configuration mechanism SHALL select the renderer for a given plot type based on a mapping that associates each of the six plot types with exactly one renderer class, and SHALL raise an error if no renderer is registered for a requested plot type.

### Requirement 6: Single-Parameter Optimizer

**User Story:** As an antenna designer, I want to iteratively adjust one antenna parameter to meet a target (minimum SWR, maximum gain, target impedance), so that I can tune my design without manually running multiple simulations.

#### Acceptance Criteria

1. WHEN `optimize_antenna` is called with valid parameters and an Antenna_Model exists, THE Server SHALL iteratively modify the specified parameter within the given bounds, re-run the simulation at each step, evaluate the target metric, and return the parameter value that produces the best metric result.
2. THE Server SHALL accept a `parameter` specification identifying which geometric property to vary. THE parameter specification SHALL include: `wire_index` (integer, zero-based index identifying which wire to modify), `property` (one of `"length"`, `"height"`, `"x1"`, `"y1"`, `"z1"`, `"x2"`, `"y2"`, `"z2"`), and `bounds` (a two-element array `[min, max]` specifying the minimum and maximum values in meters for the search range, where min must be strictly less than max).
3. THE Server SHALL accept a `target` specification identifying the optimization goal. THE target specification SHALL include: `metric` (one of `"min_swr"`, `"max_gain"`, `"target_impedance"`), `frequency_mhz` (a positive float specifying the frequency at which to evaluate the metric), an optional `threshold` (goal satisfaction threshold with metric-specific validation: for `"min_swr"` must be > 1.0, for `"max_gain"` may be any finite float including negative dBi values, for `"target_impedance"` must be ≥ 0.0), and for `"target_impedance"`: `target_real` and `target_imag` (the desired resistance and reactance in ohms). For `"target_impedance"`, the metric value SHALL be computed as the Euclidean distance: sqrt((R_actual - target_real)² + (X_actual - target_imag)²), and the optimizer SHALL minimize this distance.
4. THE Server SHALL accept a `tolerance` parameter (positive float, default 0.001 meters) specifying the convergence criterion: optimization stops when the search interval for the parameter value is smaller than tolerance.
5. THE Server SHALL accept a `max_iterations` parameter (positive integer between 1 and 500, default 50) limiting the number of simulation evaluations.
6. THE Server SHALL use Golden_Section_Search for optimization, requiring no external optimization library dependencies (no scipy). NOTE: This algorithm assumes a unimodal objective within the search interval. For real antenna metrics (which may be multi-modal), the optimizer finds a local optimum within the bounds; the result depends on the initial bracket. The consuming AI agent should use domain knowledge to set appropriate bounds that bracket the expected optimum.
7. WHEN the optimizer converges (search interval narrower than tolerance before reaching max_iterations), THE Server SHALL return a response containing: `optimal_value` (the best parameter value found in meters), `achieved_metric` (the metric value at the optimum), `iterations` (the number of simulations performed), `converged` set to `true` (indicates algorithm bracket convergence, NOT goal satisfaction), and `goal_satisfied` (boolean, true only if a `threshold` was specified and the achieved_metric meets it: for `"min_swr"` achieved ≤ threshold, for `"max_gain"` achieved ≥ threshold, for `"target_impedance"` achieved ≤ threshold). WHEN no threshold is provided, `goal_satisfied` SHALL be `null`.
8. WHEN the optimizer reaches `max_iterations` without the search interval narrowing below tolerance, THE Server SHALL return the best result found so far with `converged` set to `false`.
9. IF no Antenna_Model exists when `optimize_antenna` is called, THEN THE Server SHALL return an error response indicating that an antenna model must be created first.
10. IF the specified `wire_index` is out of range for the current model (less than zero or greater than or equal to the number of wires), THEN THE Server SHALL return an error response identifying the invalid wire index and stating the valid range.
11. IF the `bounds` specify a range where the lower bound is greater than or equal to the upper bound, THEN THE Server SHALL return an error response indicating invalid bounds.
12. IF a simulation fails during optimization (solver error), THEN THE Server SHALL assign the worst possible metric value for that evaluation (SWR of 999.0 for `"min_swr"`, gain of -999.0 dBi for `"max_gain"`, or distance of 999999.0 ohms for `"target_impedance"`) and continue the search. THE Server SHALL include a `warnings` array in the response listing each iteration index where a simulation failure occurred.
13. WHEN optimization completes, THE Server SHALL leave the Antenna_Model in the state corresponding to the optimal parameter value found (the model is modified to the best result).
14. IF all simulation evaluations within the search fail (every iteration produces a solver error), THEN THE Server SHALL return an error response indicating that optimization could not be performed because no valid simulation results were obtained within the specified bounds.

### Requirement 7: Tool Integration and Response Format

**User Story:** As an MCP client developer, I want the new analysis and visualization tools to follow the same patterns as existing tools, so that integration is consistent and predictable.

#### Acceptance Criteria

1. THE Server SHALL register `get_beamwidth` as an MCP tool accepting: `frequency_mhz` (optional, positive float — auto-selects when only one frequency has pattern data available), `plane` (optional, enum `"E"` / `"H"` / `"both"`, default `"both"`), and `threshold_db` (optional, positive float, default 3.0). WHEN `frequency_mhz` is omitted and multiple frequencies have pattern data, THE Server SHALL return an error indicating that `frequency_mhz` is required.
2. THE Server SHALL register `plot_impedance` as an MCP tool accepting: `plot_type` (required, enum `"swr_vs_freq"` / `"smith_chart"` / `"z_vs_freq"`), `format` (optional, enum `"svg"` / `"png"`, default `"svg"`), and `reference_impedance` (optional, positive float, default 50.0).
3. THE Server SHALL register `plot_radiation_pattern` as an MCP tool accepting: `plot_type` (required, enum `"polar"` / `"rectangular"` / `"3d_surface"`), `frequency_mhz` (optional, positive float), `plane` (optional, enum `"E"` / `"H"` / `"both"`, default `"both"`, used only for 2D plot types), and `format` (optional, enum `"svg"` / `"png"`, default `"svg"`, used only for 2D plot types).
4. THE Server SHALL register `optimize_antenna` as an MCP tool accepting: `parameter` (required, object with `wire_index`, `property`, `bounds`), `target` (required, object with `metric`, `frequency_mhz`, optional `threshold`, and optional `target_real`/`target_imag`), `tolerance` (optional, positive float, default 0.001), and `max_iterations` (optional, positive integer between 1 and 500, default 50).
5. WHEN any tool succeeds, THE Server SHALL return a response envelope with `success: true` and a `data` field containing the tool-specific result.
6. WHEN any tool fails due to a domain error (missing simulation results, invalid wire index), THE Server SHALL return a response envelope with `success: false` and an `error` field containing a message identifying the failure reason.
7. IF Pydantic validation rejects the input parameters before tool logic executes, THEN THE Server SHALL return a response envelope with `success: false` and an `error` field identifying which parameter failed validation and why.
8. THE Server SHALL validate all input parameters using Pydantic models before executing tool logic, consistent with the existing validation approach used by `create_antenna_model`, `run_simulation`, `get_impedance`, and `get_radiation_pattern`.
9. WHEN a 2D plot tool (`plot_impedance` or `plot_radiation_pattern` with `plot_type` `"polar"` or `"rectangular"`) succeeds, THE Server SHALL include in the `data` field: `image_base64` (string, base64-encoded image), `mime_type` (string, `"image/svg+xml"` or `"image/png"`), and `dimensions` (object with `width_px` and `height_px` as positive integers).
10. WHEN `plot_radiation_pattern` with `plot_type="3d_surface"` succeeds, THE Server SHALL include in the `data` field: `content` (string, self-contained HTML), and `content_type` (string, `"text/html"`).
11. WHEN `get_beamwidth` succeeds, THE Server SHALL include in the `data` field plane-specific results, each with: `beamwidth_deg` (float, degrees), `beam_center_deg` (float, degrees), and `directivity_dbi` (float, dBi).
12. WHEN `optimize_antenna` succeeds, THE Server SHALL include in the `data` field: `optimal_value` (float, meters), `achieved_metric` (float), `iterations` (positive integer), `converged` (boolean — algorithm bracket convergence), `goal_satisfied` (boolean or null — whether threshold was met), and optionally `warnings` (array of strings for any solver failures encountered during search).


### Requirement 8: Plot Watermarking

**User Story:** As a service operator, I want to optionally add a subtle watermark (text or image) to all generated plots, so that I can brand output or indicate the generating system without degrading visual quality.

#### Acceptance Criteria

1. THE Server SHALL support an optional watermark configuration that applies to all generated plot images (both 2D SVG/PNG and 3D HTML).
2. THE watermark configuration SHALL accept either a `text` string (e.g., a product name or URL) or an `image_base64` string (a base64-encoded PNG image), but not both simultaneously. Only PNG format is supported for image watermarks; the configuration SHALL be validated at construction time to ensure the base64 content is decodable and begins with a valid PNG signature.
3. THE watermark SHALL be rendered at low opacity (default 0.15, configurable between 0.05 and 0.5) to remain subtle and non-distracting.
4. THE watermark SHALL be positioned in a configurable location: one of `"bottom_right"` (default), `"bottom_left"`, `"top_right"`, `"top_left"`, or `"center"`.
5. FOR text watermarks, THE Server SHALL render the text in a small font size (default 10px for 2D plots, scaled proportionally for 3D) using a neutral color (gray).
6. FOR image watermarks, THE Server SHALL scale the image to a maximum of 15% of the plot's smallest dimension, preserving aspect ratio.
7. THE watermark configuration SHALL be provided via a server-level configuration parameter passed to the FastMCP server constructor (e.g., as part of server initialization arguments or environment variables), applied consistently to all plot outputs when enabled. The configuration source SHALL be documented and validated at startup.
8. WHEN no watermark configuration is provided, THE Server SHALL generate plots without any watermark (watermarking is opt-in).
9. THE PlotRenderer interface SHALL include the watermark configuration as an optional parameter to all rendering methods, allowing each renderer implementation to apply it appropriately for its output format. ALL concrete renderer implementations SHALL support the watermark parameter; IF a renderer cannot apply the watermark for technical reasons, it SHALL return an error rather than silently ignoring the configuration.
10. FOR 3D HTML plots, THE watermark SHALL be rendered as a fixed-position overlay element within the HTML document, not as part of the 3D scene.

### Requirement 9: Antenna Geometry Visualization

**User Story:** As an antenna designer, I want to see a 3D visualization of the wire geometry (elements, feed points, ground plane), so that I can verify the physical layout of my design before and after simulation.

#### Acceptance Criteria

1. WHEN `plot_geometry` is called and an Antenna_Model exists, THE Server SHALL generate a 3D visualization of the antenna wire structure.
2. THE visualization SHALL render each wire as a 3D line segment between its start and end coordinates (x1,y1,z1 to x2,y2,z2), using the actual coordinates stored in the model.
3. THE visualization SHALL visually distinguish excitation source locations by rendering a distinct marker (e.g., colored dot or symbol) at the feed point segment position on each driven wire.
4. THE visualization SHALL include labeled X, Y, Z axes with tick marks in meters, providing spatial reference for the antenna dimensions.
5. WHEN the model includes a ground plane (type "perfect" or "real"), THE visualization SHALL render a semi-transparent horizontal plane at z=0 to indicate the ground surface.
6. THE Server SHALL return the geometry plot as a self-contained HTML string (with embedded Plotly.js) that can be rendered in any modern web browser without external CDN dependencies, consistent with the 3D radiation pattern output format.
7. WHEN the geometry plot is generated successfully, THE Server SHALL return a response containing the HTML content under a `content` key, with a `content_type` field set to `"text/html"`.
8. IF no Antenna_Model exists when `plot_geometry` is called, THEN THE Server SHALL return an error response indicating that an antenna model must be created first.
9. THE Server SHALL apply the server-level watermark configuration (if enabled) to the geometry plot as a fixed-position HTML overlay, consistent with 3D radiation pattern watermark behavior.
10. THE Server SHALL generate the geometry plot by calling the PlotRenderer interface through the renderer factory, never importing plotly directly in the tool layer.
11. THE Server SHALL register `plot_geometry` as an MCP tool accepting no required parameters. It operates on the current model state and requires no simulation results.
