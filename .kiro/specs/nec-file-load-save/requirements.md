# Requirements Document

## Introduction

This feature adds the ability to download (export) and upload (import) antenna designs in the standard NEC2 card deck format (.nec files). This enables interoperability with external tools (EZNEC, 4nec2, xnec2c, cocoaNEC) and allows users to persist and share antenna models as portable text files. The feature exposes two new MCP tools: `export_nec_file` for serializing the current in-memory model to .nec format, and `import_nec_file` for loading a .nec card deck into the server as the active model.

## Glossary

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

## Notes

- **Upstream validation gap (from project_scrutiny_report.json, Finding #1):** `ExcitationSource.voltage_real/voltage_imag` and `LoadingElement.resistance/inductance/capacitance` currently accept NaN and Infinity values. This should be fixed separately by adding `@field_validator` checks for finiteness on those fields in `models.py`. The import requirements below include defensive validation to reject non-finite values at parse time regardless of whether the upstream fix is applied.

## Requirements

### Requirement 1: Export Antenna Model to NEC Format

**User Story:** As an antenna designer, I want to export my current antenna model as a .nec card deck file, so that I can share it with other NEC2-compatible tools or archive it for later use.

#### Acceptance Criteria

1. WHEN the `export_nec_file` tool is called and an Antenna_Model exists, THE Server SHALL return a text string containing a valid NEC2 Card_Deck representation of the current model.
2. THE NEC_File_Formatter SHALL produce GW_Card entries for each wire in the Antenna_Model, using 1-based sequential tag numbers corresponding to wire order, and preserving start coordinates, end coordinates, segment count, and radius with at least 6 significant figures of precision.
3. THE NEC_File_Formatter SHALL produce EX_Card entries for each excitation source in the Antenna_Model with excitation type 0 (voltage source), referencing the wire's 1-based tag number as assigned in the GW_Card output, and preserving segment index and voltage values (real and imaginary) with at least 6 significant figures.
4. WHEN the Antenna_Model contains loading elements, THE NEC_File_Formatter SHALL produce LD_Card entries referencing the wire's 1-based tag number as assigned in the GW_Card output, and preserving segment index, resistance, inductance, and capacitance values with at least 6 significant figures.
5. WHEN the Antenna_Model contains a ground configuration, THE NEC_File_Formatter SHALL produce a GN_Card entry with the type integer matching the ground type (0 for free_space, 1 for perfect, 2 for real/Sommerfeld-Norton) and including conductivity and dielectric constant parameters for real ground.
6. THE NEC_File_Formatter SHALL produce a GE_Card after all geometry cards and before excitation and loading cards, with the ground flag set to 1 if a ground plane (perfect or real) is present, or 0 if the model uses free-space.
7. IF no Antenna_Model exists when `export_nec_file` is called, THEN THE Server SHALL return an error response with the message "No antenna model exists".
8. WHEN the `export_nec_file` tool is called with a `comments` parameter containing one or more strings, THE NEC_File_Formatter SHALL produce CM_Card entries for each comment string followed by a CE_Card to terminate the comment section.
9. IF the `export_nec_file` tool is called without a `comments` parameter or with an empty comments list, THEN THE NEC_File_Formatter SHALL omit the CM_Card and CE_Card section entirely from the output.

### Requirement 2: Import Antenna Model from NEC Format

**User Story:** As an antenna designer, I want to import a .nec card deck file into the server, so that I can simulate and analyze antenna designs created in other tools.

#### Acceptance Criteria

1. WHEN the `import_nec_file` tool is called with valid Card_Deck text, THE Server SHALL parse the text and create a new Antenna_Model replacing any existing model.
2. THE NEC_File_Parser SHALL extract wire definitions from GW_Card entries, mapping tag number, segment count, start coordinates, end coordinates, and radius into WireDefinition objects.
3. THE NEC_File_Parser SHALL extract excitation sources from EX_Card entries, converting the wire tag number to a 0-based wire_index (position of that tag in the ordered list of parsed GW_Cards) and mapping segment index and voltage values into ExcitationSource objects.
4. WHEN the Card_Deck contains LD_Card entries, THE NEC_File_Parser SHALL extract loading elements, converting the wire tag number to a 0-based wire_index (position of that tag in the ordered list of parsed GW_Cards) and mapping segment index, resistance, inductance, and capacitance into LoadingElement objects.
5. WHEN the Card_Deck contains a GN_Card, THE NEC_File_Parser SHALL extract the ground configuration into a GroundModel object.
6. WHEN the Card_Deck contains CM_Card entries, THE NEC_File_Parser SHALL preserve comment text as model metadata.
7. IF the Card_Deck text is empty or contains no geometry cards, THEN THE Server SHALL return an error response indicating the input contains no valid antenna geometry.
8. IF a GW_Card contains invalid values (non-numeric fields, zero-length wire, non-positive radius, or segment count outside 1-2000), THEN THE Server SHALL return an error response identifying the invalid card and the specific validation failure.
9. IF an EX_Card references a wire tag that does not exist in the geometry section or a segment_index that exceeds the referenced wire's segment count, THEN THE Server SHALL return an error response identifying the invalid excitation reference and the reason (unknown tag or segment out of range).
10. IF an EX_Card contains non-finite numeric values (NaN or Infinity) for voltage fields, THEN THE Server SHALL return an error response identifying the invalid card and field.
11. IF an LD_Card contains non-finite numeric values (NaN or Infinity) for resistance, inductance, or capacitance fields, THEN THE Server SHALL return an error response identifying the invalid card and field.
12. WHEN import succeeds, THE Server SHALL clear any previous simulation results.
13. IF the Card_Deck contains geometry cards but no EX_Card entries, THEN THE Server SHALL return an error response indicating that at least one excitation source is required.

### Requirement 3: NEC Card Deck Format Compliance

**User Story:** As an antenna designer, I want the .nec file format to follow the standard NEC2 card conventions, so that files are compatible with all NEC2-based tools.

#### Acceptance Criteria

1. THE NEC_File_Formatter SHALL produce cards in the standard order: CM cards, CE card, GW cards, GE card, GN card (if present), LD cards (if present), EX cards, FR card (if frequency data exists), with each card on a separate line terminated by a newline character.
2. THE NEC_File_Formatter SHALL format each GW_Card as: `GW` followed by tag number (integer), segment count (integer), x1, y1, z1, x2, y2, z2, and radius (floating-point), with fields separated by commas.
3. THE NEC_File_Formatter SHALL format floating-point numeric values with at least 6 significant figures of decimal precision, and SHALL format integer fields (tag numbers, segment counts) without decimal points.
4. THE NEC_File_Formatter SHALL produce card lines not exceeding 80 characters in length.
5. THE NEC_File_Parser SHALL accept cards with fields separated by commas, spaces, tabs, or any combination thereof, treating multiple consecutive delimiters as a single separator.
6. THE NEC_File_Parser SHALL treat lines beginning with `CM` as comment cards and lines beginning with `CE` as comment-end cards.
7. THE NEC_File_Parser SHALL ignore blank lines, lines containing only whitespace, and lines that do not begin with a recognized card type prefix (CM, CE, GW, GE, GN, EX, FR, LD, RP).
8. THE NEC_File_Parser SHALL accept card type prefixes in uppercase, lowercase, or mixed case.
9. THE NEC_File_Parser SHALL strip leading and trailing whitespace from each line before identifying the card type prefix.

### Requirement 4: Round-Trip Fidelity

**User Story:** As an antenna designer, I want to export a model and re-import it without losing any data, so that I can trust the file format for archival purposes.

#### Acceptance Criteria

1. THE Server SHALL ensure that for any valid Antenna_Model, exporting to NEC format and then importing the result produces an Antenna_Model with equivalent wire definitions: coordinates within 1e-6 meters absolute difference, segment counts exactly equal, radii within 1e-9 meters absolute difference, and wire ordering preserved (the Nth wire in the original model corresponds to the Nth wire in the re-imported model).
2. THE Server SHALL ensure that for any valid Antenna_Model, exporting and re-importing preserves excitation source wire indices exactly, segment indices exactly, and voltage values (real and imaginary each within 1e-6 volts absolute difference).
3. THE Server SHALL ensure that for any valid Antenna_Model with loads, exporting and re-importing preserves load wire indices exactly, segment indices exactly, and load parameter values: resistance within 1e-9 ohms, inductance within 1e-9 henries, and capacitance within 1e-9 farads absolute difference.
4. THE Server SHALL ensure that for any valid Antenna_Model with ground configuration, exporting and re-importing preserves ground type exactly, conductivity within 1e-9 S/m absolute difference, and dielectric constant within 1e-9 absolute difference.
5. THE Server SHALL ensure that for any valid Antenna_Model with comment metadata, exporting and re-importing preserves all comment text strings in their original order.
6. THE Server SHALL ensure that for any valid Antenna_Model with frequency configuration, exporting and re-importing preserves the frequency value within 1e-6 MHz absolute difference.

### Requirement 5: Tool Integration

**User Story:** As an MCP client developer, I want the import and export tools to follow the same patterns as existing tools, so that integration is consistent and predictable.

#### Acceptance Criteria

1. THE Server SHALL register `export_nec_file` as an MCP tool accepting an optional `comments` parameter (list of up to 20 strings, each at most 80 characters) for CM_Card content.
2. THE Server SHALL register `import_nec_file` as an MCP tool accepting a required `nec_content` parameter (string, maximum 1,000,000 characters) containing the Card_Deck text.
3. WHEN `export_nec_file` succeeds, THE Server SHALL return a response envelope with `success: true` and a `data` field containing the Card_Deck text under a `nec_content` key.
4. WHEN `import_nec_file` succeeds, THE Server SHALL return a response envelope with `success: true` and a `data` field containing model metadata (wire count, source count, load count, ground type, total segments), replacing any existing Antenna_Model and discarding previous simulation results.
5. IF `import_nec_file` encounters a parsing or validation error, THEN THE Server SHALL return a response envelope with `success: false` and an `error` field containing a message that identifies the failing card type and the reason for rejection.
6. IF `import_nec_file` fails validation, THEN THE Server SHALL preserve the existing Antenna_Model and simulation results unchanged.
7. IF `export_nec_file` is called when no Antenna_Model exists, THEN THE Server SHALL return a response envelope with `success: false` and an `error` field indicating that no model is available.
8. IF `import_nec_file` receives `nec_content` that contains no GW (wire geometry) cards, THEN THE Server SHALL return a response envelope with `success: false` and an `error` field indicating that at least one wire definition is required.
