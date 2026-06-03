# Implementation Plan: NEC File Load/Save

## Overview

This plan implements the `save_model` and `load_model` MCP tools supporting native JSON and NEC card deck formats. Tasks are ordered with foundational changes first (state extension, models), then core serialization modules (native serializer, NEC formatter, NEC parser), then orchestration (model manager, tool registration), and finally property-based tests validating correctness properties from the design document.

## Tasks

- [x] 1. Extend ServerState and store model input on create
  - [x] 1.1 Add `model_input: Optional[CreateAntennaModelInput]`, `native_metadata: Optional[dict]`, and `comments: Optional[list[str]]` fields to `ServerState` in `state.py`. Update `replace_model()` to also clear `native_metadata`, `comments`, and accept/store `model_input`.
  - [x] 1.2 Modify `model_manager.create_model()` to store `state.model_input = input` after successful PyNEC context creation, before returning success response.
  - [x] 1.3 Write unit test in `tests/test_state.py` verifying `create_model` stores `model_input` on state and `replace_model` clears `native_metadata` and `comments`.

- [x] 2. Add new Pydantic models for save/load validation
  - [x] 2.1 Add `NativeMetadataInput` to `models.py` with validators: `name` (1-200 chars), `description` (1-2000 chars), `tags` (1-20 items, each 1-50 chars).
  - [x] 2.2 Add `SaveModelInput` to `models.py` with `format: Literal["native", "nec"]`, optional `metadata: NativeMetadataInput`, optional `comments: list[str]` (max 20 items, each max 76 chars).
  - [x] 2.3 Add `LoadModelInput` to `models.py` with `format: Literal["native", "nec"]` and `content: str` with format-dependent max size validation (5,000,000 for native, 1,000,000 for nec).
  - [x] 2.4 Write unit tests in `tests/test_models_save_load.py` verifying validation accepts valid inputs and rejects invalid metadata, oversized content, and invalid format values.

- [x] 3. Implement native serializer module
  - [x] 3.1 Create `src/nec2_mcp_server/native_serializer.py` with `serialize_native(model_input, metadata, simulation_results)` producing JSON string conforming to native schema v1.0. Compute SWR against 50Ω for each impedance point. Key radiation patterns by frequency MHz string. Use `json` module for full double-precision.
  - [x] 3.2 Implement `deserialize_native(content: str) -> NativeDocument` parsing JSON, validating schema_version=="1.0", validating model data via `CreateAntennaModelInput`, and returning `NativeDocument` dataclass. Define `NativeDocument` and `NativeFormatError` in the same module.
  - [x] 3.3 Write unit tests in `tests/test_native_serializer.py` covering: serialization with/without simulation results, deserialization round-trip, malformed JSON error, unsupported schema_version error, invalid model data error, SWR computation correctness, radiation pattern keying.

- [x] 4. Implement NEC formatter module
  - [x] 4.1 Create `src/nec2_mcp_server/nec_formatter.py` with `format_nec_deck(model_input, simulation_results, comments)`. Produce cards in order: CM/CE, GW, GE, GN, LD, EX, FR, RP, EN. Fixed-column format with 12-character E-notation float fields and I5 integer fields. GW=96 chars (2+2×5+7×12), others ≤80. GE uses 0 for free_space ground flag. LD uses type 4. FR only emitted for linear sweep. RP always emitted with default parameters (37 theta, 73 phi, 5° steps).
  - [x] 4.2 Write unit tests in `tests/test_nec_formatter.py` covering: dipole output, card ordering (including RP before EN), GW line length=96, other lines ≤80, EN card, CM/CE with/without comments, GN variants, LD type 4, EX tag conversion, FR/RP emission.

- [x] 5. Implement NEC parser module
  - [x] 5.1 Create `src/nec2_mcp_server/nec_parser.py` with `parse_nec_deck(content) -> ParsedNecModel`. Define `ParsedNecModel` dataclass and `NecParseError` exception. First pass: parse GW, EX, LD, GN, CM/CE cards. Tolerate mixed delimiters, case, whitespace, blank lines. Ignore EN/FR/RP.
  - [x] 5.2 Implement second pass: validate cross-references (EX/LD tags exist in GW cards, segment bounds valid). Reject duplicate wire tags. Require ≥1 GW and ≥1 EX card. Raise `NecParseError` with ALL collected errors.
  - [x] 5.3 Write unit tests in `tests/test_nec_parser.py` covering: simple dipole parse, comma-delimited, mixed-case, blank lines, EN/FR/RP ignored, CM/CE comments, multiple errors collected, missing geometry, missing excitation, invalid GW values, bad EX references, non-finite LD values, duplicate tag rejection.

- [x] 6. Implement model manager save/load orchestration
  - [x] 6.1 Implement `save_model(validated_input, state)` in `model_manager.py`. Native: resolve metadata (explicit > state.native_metadata > error), delegate to `serialize_native()`, store metadata, return content. NEC: delegate to `format_nec_deck()`, return content.
  - [x] 6.2 Implement `load_model(validated_input, state)` in `model_manager.py`. Native: `deserialize_native()`, rebuild PyNEC context (same logic as create_model), restore simulation results, store metadata — atomic state replacement. NEC: `parse_nec_deck()`, build `CreateAntennaModelInput`, rebuild PyNEC context, clear simulation results — atomic state replacement.
  - [x] 6.3 Write unit tests in `tests/test_model_manager_save_load.py` covering: save native with/without metadata, save nec with/without comments, save with no model errors, load native round-trip, load native restores results, load nec dipole, load nec clears results, load failure preserves state.

- [x] 7. Register save_model and load_model MCP tools
  - [x] 7.1 Add `save_model(**kwargs)` and `load_model(**kwargs)` handlers to `tools.py`. save_model checks `state.has_model()`, validates `SaveModelInput`, delegates to `model_manager.save_model()`. load_model does `len()` pre-check on content size, validates `LoadModelInput`, delegates to `model_manager.load_model()`.
  - [x] 7.2 Register `save_model` and `load_model` in `server.py` with type annotations (format: str, metadata: Optional[dict], comments: Optional[List[str]], content: str) and docstrings.
  - [x] 7.3 Write integration test in `tests/test_save_load_integration.py` verifying tool registration, error on save with no model, and full create→save→load→verify workflows for both formats.

- [x] 8. Property test: Native format round-trip fidelity (Property 1)
  - [x] 8.1 Create `tests/test_pbt_native_roundtrip.py` with Hypothesis strategies (`valid_wire`, `valid_model_input`, `valid_simulation_results`, `valid_native_metadata`) and property test: serialize_native → deserialize_native preserves all model data and simulation results with exact double-precision equality. Min 100 examples.

- [x] 9. Property test: NEC format round-trip fidelity (Property 2)
  - [x] 9.1 Create `tests/test_pbt_nec_roundtrip.py` with property test: format_nec_deck → parse_nec_deck preserves model within tolerances (coords ±1e-6, segments exact, radii ±1e-9, voltages ±1e-6, load params ±1e-9, ground params ±1e-9). Min 100 examples.

- [x] 10. Property test: Native serialization schema conformance (Property 3)
  - [x] 10.1 Create `tests/test_pbt_schema_conformance.py` with property test: serialized JSON contains correct structure (schema_version, metadata, model, simulation fields) matching input. Min 100 examples.

- [x] 11. Property test: Metadata validation and auto-fill (Property 4)
  - [x] 11.1 Create `tests/test_pbt_metadata.py` with property tests: (a) invalid metadata causes validation error; (b) state with stored metadata allows save_model without explicit metadata. Min 100 examples.

- [x] 12. Property test: NEC formatter structural validity (Property 5)
  - [x] 12.1 Create `tests/test_pbt_nec_structure.py` with property test: formatted NEC deck has correct card order (including RP before EN), scientific notation floats with ≥5 decimals, integer fields without decimals, GW lines exactly 96 chars (12-char E fields), other lines ≤80 chars. Min 100 examples.

- [x] 13. Property test: NEC parser format tolerance (Property 6)
  - [x] 13.1 Create `tests/test_pbt_parser_tolerance.py` with strategy applying random format variations (delimiters, case, whitespace, blank lines, EN/FR/RP cards) to valid NEC decks. Property: parser produces equivalent model regardless of variations. Min 100 examples.

- [x] 14. Property test: NEC parser error collection (Property 7)
  - [x] 14.1 Create `tests/test_pbt_error_collection.py` with strategy generating decks with N (2-5) independent errors. Property: NecParseError.errors contains at least N messages. Min 100 examples.

- [x] 15. Property test: Load failure preserves state (Property 8)
  - [x] 15.1 Create `tests/test_pbt_state_preservation.py` with property test: given pre-existing state, load_model with invalid content preserves model_input, simulation_results, native_metadata, model_metadata unchanged. Min 100 examples.

- [x] 16. Property test: Load native rebuilds simulation context (Property 9)
  - [x] 16.1 Create `tests/test_pbt_context_rebuild.py` with property test: loading a valid native document via load_model leaves server able to call run_simulation. If document had simulation results, get_impedance and get_radiation_pattern are immediately callable. Min 100 examples.

## Task Dependency Graph

```json
{
  "waves": [
    { "wave": 1, "tasks": [1] },
    { "wave": 2, "tasks": [2] },
    { "wave": 3, "tasks": [3, 4, 5] },
    { "wave": 4, "tasks": [6] },
    { "wave": 5, "tasks": [7] },
    { "wave": 6, "tasks": [8, 9, 10, 11, 12, 13, 14, 15, 16] }
  ]
}
```

Task 1 (state extension) must come first. Task 2 (models) depends on Task 1. Tasks 3, 4, 5 (serializer modules) depend on Task 2 and can proceed in parallel. Task 6 (orchestration) depends on 3, 4, 5. Task 7 (tool registration) depends on 6. Property tests (8-16) depend on the modules they test and on tool registration.

## Notes

- All property tests use Hypothesis with minimum 100 examples per the design document's testing strategy.
- GN card uses 0 for free_space ground flag in GE card (GN card is not emitted for free_space).
- Float fields use 12-character E-notation format (E12.5). GW lines are 96 characters total.
- RP card is always emitted with default parameters (0-180° elevation in 5° steps, 0-360° azimuth in 5° steps).
- LD card formatter uses type 4 (NEC2 file format for series RLC); PyNEC API uses type 0 internally.
- NEC parser rejects duplicate wire tags as a cross-reference validation error.
- Content size validation uses `len()` pre-check before Pydantic parsing for efficiency.
- FR card is only emitted when simulation results exist and frequencies form a deterministic linear sweep.
- Atomic state replacement: `load_model` only modifies state after ALL validation passes and PyNEC context builds successfully.
