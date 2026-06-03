# Requirements Document

## Introduction

This feature adds the ability to save and load antenna designs through two MCP tools: `save_model` and `load_model`. Each tool supports two formats via a `format` parameter:

- **`native`** (primary): A structured JSON format designed for database storage and RAG processing. Includes full model geometry, simulation results (when available), and user-provided metadata (name, description, tags). This is the format the consuming application uses for persistence.
- **`nec`** (secondary): The standard NEC2 card deck format (.nec files) for interoperability with external tools (EZNEC, 4nec2, xnec2c, cocoaNEC).

The MCP server produces serialized content on explicit request only. It does not persist anything to disk — the consuming application is responsible for storage.

## Glossary

- **Native_Format**: A JSON-based serialization of the antenna model, simulation results, and metadata, versioned by a schema identifier and designed for database storage and RAG indexing.
- **NEC_File_Parser**: The module responsible for reading .nec card deck text and converting it into the server's internal antenna model representation.
- **NEC_File_Formatter**: The module responsible for serializing the server's internal antenna model into valid NEC2 card deck text.
- **Card_Deck**: A text-based representation of a NEC2 model consisting of a sequence of fixed-format cards (lines), each identified by a two-character card type prefix (CM, CE, GW, GE, GN, EX, FR, RP, LD, etc.).
- **Server**: The NEC2 MCP Server application that manages antenna models and simulation state.
- **Antenna_Model**: The internal representation of an antenna consisting of wires, excitation sources, optional loads, and optional ground configuration.
- **GW_Card**: A geometry wire card specifying a wire's tag number, segment count, start coordinates, end coordinates, and radius.
- **GE_Card**: A geometry end card marking the end of the geometry section.
- **GN_Card**: A ground card specifying the ground model type and parameters.
- **EX_Card**: An excitation card specifying the voltage source placement.
- **LD_Card**: A loading card specifying impedance loads on wire segments.
- **CM_Card**: A comment card containing descriptive text.
- **CE_Card**: A comment end card marking the end of the comment section.
- **FR_Card**: A frequency card specifying simulation frequencies.
- **RP_Card**: A radiation pattern request card specifying the angular range and step size for far-field pattern computation.
- **EN_Card**: An end-of-input card that terminates the NEC2 card deck. Required by many NEC2 implementations (including EZNEC) to signal the end of the input file.

## Notes

- **Project scope:** This project develops the NEC2 MCP server only. It is the core simulation engine of a separate AI-driven online antenna designer/simulator. The MCP server serializes models on explicit request only and never auto-saves. Storage, persistence, library management, visibility/access control, and user authentication are concerns of the consuming application, not of this server.
- **Upstream validation gap (from project_scrutiny_report.json, Finding #1):** `ExcitationSource.voltage_real/voltage_imag` and `LoadingElement.resistance/inductance/capacitance` currently accept NaN and Infinity values. This should be fixed separately by adding `@field_validator` checks for finiteness on those fields in `models.py`. The import requirements below include defensive validation to reject non-finite values at parse time regardless of whether the upstream fix is applied.

## Requirements

### Requirement 1: Save Model (Native JSON Format)

**User Story:** As an AI antenna designer application, I want to serialize the current antenna model and its simulation results into a structured JSON document, so that I can store it in a database and make it available for RAG processing.

#### Acceptance Criteria

1. WHEN `save_model` is called with `format="native"` and an Antenna_Model exists, THE Server SHALL return a JSON document conforming to the Native_Format schema.
2. THE Native_Format document SHALL contain a `schema_version` field (string, initially `"1.0"`) to support future format evolution.
3. THE Native_Format document SHALL contain a `metadata` object with the following required fields: `name` (string, 1-200 characters), `description` (string, 1-2000 characters), and `tags` (array of 1-20 strings, each 1-50 characters). These values are provided by the caller and represent information extracted from user interaction by the consuming application.
4. THE Native_Format document SHALL contain a `model` object with the full antenna geometry: `wires` (array of wire definitions with all coordinates, segment counts, and radii), `sources` (array of excitation sources with wire_index, segment_index, voltage_real, voltage_imag), `loads` (array or null), and `ground` (object or null).
5. WHEN simulation results are available, THE Native_Format document SHALL contain a `simulation` object with: `frequencies_mhz` (array of frequencies used), `impedance` (array of objects with frequency_mhz, resistance_ohms, reactance_ohms, swr — where swr is computed against a 50-ohm reference impedance at save time), and `radiation_patterns` (object keyed by frequency in MHz, where each value contains `points` array of {azimuth_deg, elevation_deg, gain_dbi}, `max_gain_dbi`, `max_gain_azimuth_deg`, `max_gain_elevation_deg`, and optional `front_to_back_ratio_db`).
6. WHEN no simulation results are available, THE Native_Format document SHALL set the `simulation` field to `null`.
7. IF no Antenna_Model exists when `save_model` is called, THEN THE Server SHALL return an error response with the message "No antenna model exists".
8. IF `format="native"` and no metadata is stored in server state (from a previous `load_model` call) and the `metadata` parameter is missing or fails validation, THEN THE Server SHALL return an error response identifying the missing or invalid field. WHEN metadata is already stored in server state, the caller MAY omit the `metadata` parameter and the stored metadata SHALL be used.
9. THE Native_Format document SHALL preserve all numeric values with full double-precision fidelity (no lossy formatting), ensuring exact round-trip when loaded back.

### Requirement 2: Load Model (Native JSON Format)

**User Story:** As an AI antenna designer application, I want to load an antenna model from a previously saved JSON document, so that I can resume simulation and analysis on stored designs.

#### Acceptance Criteria

1. WHEN `load_model` is called with `format="native"` and valid Native_Format JSON content, THE Server SHALL parse the document, create a new Antenna_Model by rebuilding the PyNEC simulation context (using the same logic as `create_antenna_model`), and replace any existing model.
2. THE Server SHALL validate the `schema_version` field and reject documents with unsupported schema versions, returning an error identifying the version mismatch.
3. THE Server SHALL extract wire definitions, excitation sources, loads, and ground configuration from the `model` object, applying the same validation rules as `create_antenna_model` (segment count 1-2000, positive radius, valid wire_index and segment_index references, finite numeric values).
4. WHEN the Native_Format document contains a non-null `simulation` object, THE Server SHALL restore the simulation results into server state, making `get_impedance` and `get_radiation_pattern` immediately callable without re-running the simulation.
5. WHEN the Native_Format document contains `simulation: null`, THE Server SHALL clear any previous simulation results.
6. THE Server SHALL preserve the `metadata` fields in server state so they can be included in subsequent `save_model` calls without the caller re-providing them.
7. IF the JSON content is malformed, THEN THE Server SHALL return an error response identifying the JSON parsing failure without attempting model validation, and SHALL preserve the existing Antenna_Model and simulation results unchanged.
8. IF the JSON content is well-formed but fails schema validation or contains invalid model data, THEN THE Server SHALL return an error response identifying the validation failure, and SHALL preserve the existing Antenna_Model and simulation results unchanged.

### Requirement 3: Save Model (NEC Format)

**User Story:** As an antenna designer, I want to export my current antenna model as a .nec card deck, so that I can use it with external NEC2-compatible tools like EZNEC, 4nec2, or xnec2c.

#### Acceptance Criteria

1. WHEN `save_model` is called with `format="nec"` and an Antenna_Model exists, THE Server SHALL return a text string containing a valid NEC2 Card_Deck representation of the current model.
2. THE NEC_File_Formatter SHALL produce GW_Card entries for each wire in the Antenna_Model, using 1-based sequential tag numbers corresponding to wire order, and preserving start coordinates, end coordinates, segment count, and radius with at least 6 significant figures of precision.
3. THE NEC_File_Formatter SHALL produce EX_Card entries for each excitation source in the Antenna_Model with excitation type 0 (voltage source), referencing the wire's 1-based tag number as assigned in the GW_Card output, and preserving segment index and voltage values (real and imaginary) with at least 6 significant figures.
4. WHEN the Antenna_Model contains loading elements, THE NEC_File_Formatter SHALL produce LD_Card entries referencing the wire's 1-based tag number as assigned in the GW_Card output, and preserving segment index, resistance, inductance, and capacitance values with at least 6 significant figures.
5. WHEN the Antenna_Model contains a ground configuration, THE NEC_File_Formatter SHALL produce a GN_Card entry with the type integer matching the ground type (0 for free_space, 1 for perfect, 2 for real/Sommerfeld-Norton) and including conductivity and dielectric constant parameters for real ground.
6. THE NEC_File_Formatter SHALL produce a GE_Card after all geometry cards and before excitation and loading cards, with the ground flag set to 1 if a ground plane (perfect or real) is present, or 0 if the model uses free-space.
7. IF no Antenna_Model exists when `save_model` is called with `format="nec"`, THEN THE Server SHALL return an error response with the message "No antenna model exists".
8. WHEN `save_model` is called with `format="nec"` and a `comments` parameter containing one or more strings, THE NEC_File_Formatter SHALL produce CM_Card entries for each comment string followed by a CE_Card to terminate the comment section.
9. IF `save_model` is called with `format="nec"` without a `comments` parameter or with an empty comments list, THEN THE NEC_File_Formatter SHALL omit the CM_Card and CE_Card section entirely from the output.

### Requirement 4: Load Model (NEC Format)

**User Story:** As an antenna designer, I want to import a .nec card deck into the server, so that I can simulate and analyze antenna designs created in external tools.

#### Acceptance Criteria

1. WHEN `load_model` is called with `format="nec"` and valid Card_Deck text, THE Server SHALL parse the text and create a new Antenna_Model replacing any existing model.
2. THE NEC_File_Parser SHALL extract wire definitions from GW_Card entries, mapping tag number, segment count, start coordinates, end coordinates, and radius into WireDefinition objects.
3. THE NEC_File_Parser SHALL extract excitation sources from EX_Card entries, converting the wire tag number to a 0-based wire_index (position of that tag in the ordered list of parsed GW_Cards) and mapping segment index and voltage values into ExcitationSource objects.
4. WHEN the Card_Deck contains LD_Card entries, THE NEC_File_Parser SHALL extract loading elements, converting the wire tag number to a 0-based wire_index (position of that tag in the ordered list of parsed GW_Cards) and mapping segment index, resistance, inductance, and capacitance into LoadingElement objects.
5. WHEN the Card_Deck contains a GN_Card, THE NEC_File_Parser SHALL extract the ground configuration into a GroundModel object.
6. WHEN the Card_Deck contains CM_Card entries, THE NEC_File_Parser SHALL preserve comment text as model metadata.
7. IF the Card_Deck text is empty or contains no geometry cards, THEN THE Server SHALL return an error response indicating the input contains no valid antenna geometry.
8. IF a GW_Card contains invalid values (non-numeric fields, zero-length wire, non-positive radius, or segment count outside 1-2000), THEN THE Server SHALL continue parsing remaining cards, collect all validation errors, and return a single error response identifying all invalid cards and their specific validation failures.
9. IF an EX_Card references a wire tag that does not exist in the geometry section or a segment_index that exceeds the referenced wire's segment count, THEN THE Server SHALL include this in the collected validation errors identifying the invalid excitation reference and the reason (unknown tag or segment out of range). THE Server SHALL require at least one GW_Card to be present before processing EX_Card tag references.
10. IF an EX_Card contains non-finite numeric values (NaN or Infinity) for voltage fields, THEN THE Server SHALL include this in the collected validation errors identifying the invalid card and field.
11. IF an LD_Card contains non-finite numeric values (NaN or Infinity) for resistance, inductance, or capacitance fields, THEN THE Server SHALL include this in the collected validation errors identifying the invalid card and field.
12. WHEN import succeeds, THE Server SHALL clear any previous simulation results.
13. IF the Card_Deck contains geometry cards but no EX_Card entries, THEN THE Server SHALL return an error response indicating that at least one excitation source is required.

### Requirement 5: NEC Card Deck Format Compliance

**User Story:** As an antenna designer, I want the .nec file format to follow the standard NEC2 card conventions, so that files are compatible with all NEC2-based tools.

#### Acceptance Criteria

1. THE NEC_File_Formatter SHALL produce cards in the standard order: CM cards, CE card, GW cards, GE card, GN card (if present), LD cards (if present), EX cards, FR card (if frequency data exists), RP card, EN card, with each card on a separate line terminated by a newline character.
2. THE NEC_File_Formatter SHALL format each GW_Card using NEC2 Fortran-style fixed-column format as specified in Requirement 7.
3. THE NEC_File_Formatter SHALL format floating-point numeric values in scientific notation with at least 5 decimal places in the mantissa, right-justified within 12-character fields, and SHALL format integer fields (tag numbers, segment counts) as right-justified integers within 5-character fields without decimal points.
4. THE NEC_File_Formatter SHALL produce card lines not exceeding 80 characters in length, except for GW_Card lines which follow the NEC2 format of 2 (card type) + 2×5 (integer fields) + 7×12 (float fields) = 96 characters. This width uses fixed 12-character E-notation fields with 5 decimal places and is accepted by all NEC2 implementations including EZNEC Pro2+ which uses free-format (space-delimited) parsing.
5. THE NEC_File_Parser SHALL accept cards with fields separated by commas, spaces, tabs, or any combination thereof, treating multiple consecutive delimiters as a single separator.
6. THE NEC_File_Parser SHALL treat lines beginning with `CM` as comment cards and lines beginning with `CE` as comment-end cards.
7. THE NEC_File_Parser SHALL ignore blank lines, lines containing only whitespace, and lines that do not begin with a recognized card type prefix (CM, CE, GW, GE, GN, EX, FR, LD, RP, EN).
8. THE NEC_File_Parser SHALL accept card type prefixes in uppercase, lowercase, or mixed case.
9. THE NEC_File_Parser SHALL strip leading and trailing whitespace from each line before identifying the card type prefix.

### Requirement 6: Round-Trip Fidelity

**User Story:** As an antenna designer, I want to save a model and reload it without losing any data, so that I can trust both formats for archival and exchange purposes.

#### Acceptance Criteria

1. THE Server SHALL ensure that for any valid Antenna_Model, saving in native format and then loading the result produces an Antenna_Model with identical wire definitions (all coordinates, segment counts, and radii preserved exactly via double-precision JSON serialization).
2. THE Server SHALL ensure that for any valid Antenna_Model, saving in native format and loading preserves excitation source wire indices, segment indices, and voltage values exactly.
3. THE Server SHALL ensure that for any valid Antenna_Model with loads, saving in native format and loading preserves load wire indices, segment indices, and all load parameter values exactly.
4. THE Server SHALL ensure that for any valid Antenna_Model with ground configuration, saving in native format and loading preserves ground type, conductivity, and dielectric constant exactly.
5. THE Server SHALL ensure that for any valid Antenna_Model with simulation results, saving in native format and loading preserves all impedance and radiation pattern data exactly.
6. THE Server SHALL ensure that for any valid Antenna_Model, saving in NEC format and then loading the result produces an Antenna_Model with equivalent wire definitions: coordinates within 1e-6 meters absolute difference, segment counts exactly equal, radii within 1e-9 meters absolute difference, and wire ordering preserved.
7. THE Server SHALL ensure that for any valid Antenna_Model, NEC format round-trip preserves excitation source wire indices exactly, segment indices exactly, and voltage values (real and imaginary each within 1e-6 volts absolute difference).
8. THE Server SHALL ensure that for any valid Antenna_Model with loads, NEC format round-trip preserves load wire indices exactly, segment indices exactly, and load parameter values: resistance within 1e-9 ohms, inductance within 1e-9 henries, and capacitance within 1e-9 farads absolute difference.
9. THE Server SHALL ensure that for any valid Antenna_Model with ground configuration, NEC format round-trip preserves ground type exactly, conductivity within 1e-9 S/m absolute difference, and dielectric constant within 1e-9 absolute difference.

### Requirement 7: EZNEC Pro2+ v7.0 Compatibility

**User Story:** As an antenna designer using EZNEC Pro2+, I want the exported .nec files to open without errors in EZNEC Pro2+ v. 7.0, so that I can use EZNEC's visualization and analysis tools on models created through the MCP server.

#### Acceptance Criteria

1. THE NEC_File_Formatter SHALL terminate the card deck with an EN_Card (program termination card) as the final line of the output, formatted as `EN` followed by padding to produce a valid card line.
2. THE NEC_File_Formatter SHALL produce cards using NEC2 fixed-column format: card type identifier in columns 1-2, followed by integer fields (5 characters each, right-justified) and floating-point fields (12 characters each, scientific notation with 5 decimal places, right-justified). The specific column layout depends on card type: GW cards use 2 integer fields + 7 float fields (96 chars total); EX, LD, GN, GE, FR, RP, and EN cards use up to 4 integer fields + up to 6 float fields (80 chars or less).
3. THE NEC_File_Formatter SHALL format floating-point values in scientific notation (e.g., `0.00000E+00`, `1.00000E+00`, `-5.02300E+00`) with at least 5 decimal places in the mantissa, right-justified within each 12-character field.
4. THE NEC_File_Formatter SHALL format integer fields (tag numbers, segment counts, excitation type codes) as right-justified integers within their 5-character field width, with no decimal points.
5. THE NEC_File_Formatter SHALL include an FR_Card (frequency card) in the output when the model has been simulated with frequency data, formatted with type 0 (linear sweep), the number of frequency steps, start frequency, and step increment in the appropriate fields.
6. THE NEC_File_Formatter SHALL include an RP_Card (radiation pattern request card) with default parameters (all angles, 0-180° elevation in 5° steps, 0-360° azimuth in 5° steps) so that EZNEC can compute and display radiation patterns on import.
7. THE NEC_File_Formatter SHALL produce the complete card order expected by EZNEC: CM cards (if any), CE card (if comments present), GW cards, GE card, GN card (if ground present), LD cards (if loads present), EX cards, FR card (if frequency data present), RP card, EN card.
8. THE NEC_File_Formatter SHALL ensure each card line ends with a newline character (LF or CRLF) and that no line exceeds 80 characters, except for GW_Card lines which may be up to 96 characters per the NEC2 GW format using 12-character E-notation fields (2 + 2×5 + 7×12).
9. THE NEC_File_Parser SHALL recognize and ignore EN_Card entries when importing .nec files (since EN is a program control directive with no model data).
10. THE NEC_File_Parser SHALL recognize and ignore FR_Card and RP_Card entries when importing .nec files, since simulation parameters are specified separately through the `run_simulation` and `get_radiation_pattern` tools.
11. THE exported file SHALL be validated by manual testing: opening the generated .nec file in EZNEC Pro2+ v. 7.0 must produce no load errors, display the antenna geometry correctly, and allow simulation to run without format-related errors.

### Requirement 8: Tool Integration

**User Story:** As an MCP client developer, I want the save and load tools to follow the same patterns as existing tools, so that integration is consistent and predictable.

#### Acceptance Criteria

1. THE Server SHALL register `save_model` as an MCP tool accepting a required `format` parameter (enum: `"native"`, `"nec"`), an optional `metadata` parameter (object with `name`, `description`, `tags` — required when format is `"native"` unless metadata is already stored in server state from a previous `load_model`), and an optional `comments` parameter (list of up to 20 strings, each at most 76 characters — used only when format is `"nec"`).
2. THE Server SHALL register `load_model` as an MCP tool accepting a required `format` parameter (enum: `"native"`, `"nec"`) and a required `content` parameter (string, maximum 5,000,000 characters for native format, maximum 1,000,000 characters for NEC format).
3. WHEN `save_model` succeeds with `format="native"`, THE Server SHALL return a response envelope with `success: true` and a `data` field containing the JSON document as a string under a `content` key.
4. WHEN `save_model` succeeds with `format="nec"`, THE Server SHALL return a response envelope with `success: true` and a `data` field containing the Card_Deck text under a `content` key.
5. WHEN `load_model` succeeds, THE Server SHALL return a response envelope with `success: true` and a `data` field containing model metadata (wire count, source count, load count, ground type, total segments, and for native format: the restored metadata name/description/tags).
6. IF `load_model` encounters a parsing or validation error, THEN THE Server SHALL return a response envelope with `success: false` and an `error` field containing a message that identifies the failure reason, and SHALL preserve the existing Antenna_Model and simulation results unchanged.
7. IF `save_model` is called when no Antenna_Model exists, THEN THE Server SHALL return a response envelope with `success: false` and an `error` field indicating that no model is available.
8. IF `save_model` is called with `format="native"` but no metadata is available (neither provided as a parameter nor stored in server state from a previous load), THEN THE Server SHALL return a response envelope with `success: false` and an `error` field identifying the missing metadata. IF provided metadata fails validation, THE Server SHALL return a response envelope with `success: false` and an `error` field identifying the invalid field.
