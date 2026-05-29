"""Property-based tests for model lifecycle state machine (Property 13).

Tests that ServerState correctly manages model replacement, result storage,
and result clearing transitions.
"""

from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, rule, invariant, initialize

from nec2_mcp_server.state import ServerState


# =============================================================================
# Property 13: Model lifecycle state machine
# **Validates: Requirements 5.5, 5.6, 5.7**
# =============================================================================


# Strategy for generating operation sequences
operations = st.sampled_from(["create_model", "store_results", "clear_results", "replace_model"])


@given(ops=st.lists(operations, min_size=1, max_size=30))
@settings(max_examples=100)
def test_state_machine_lifecycle(ops):
    """Property 13: Model lifecycle state machine.

    **Validates: Requirements 5.5, 5.6, 5.7**

    For any sequence of operations:
    - After replace_model, has_results() is False
    - Results are preserved when no replacement occurs
    - store_results makes has_results() True
    """
    state = ServerState()

    # Track expected state
    expect_has_model = False
    expect_has_results = False

    for op in ops:
        if op == "create_model":
            # First model creation
            state.replace_model(ctx="fake_context", metadata="fake_metadata")
            expect_has_model = True
            expect_has_results = False  # replace_model clears results

        elif op == "store_results":
            if expect_has_model:
                state.store_results(results="fake_results")
                expect_has_results = True

        elif op == "clear_results":
            state.clear_results()
            expect_has_results = False

        elif op == "replace_model":
            # Replacing model discards previous results
            state.replace_model(ctx="new_context", metadata="new_metadata")
            expect_has_model = True
            expect_has_results = False

        # Verify invariants after each operation
        assert state.has_model() == expect_has_model
        assert state.has_results() == expect_has_results


@given(
    n_stores=st.integers(min_value=1, max_value=10),
    n_queries=st.integers(min_value=1, max_value=10),
)
@settings(max_examples=100)
def test_results_preserved_without_replacement(n_stores, n_queries):
    """Property 13: Results preserved when no model replacement occurs.

    **Validates: Requirements 5.5, 5.6, 5.7**

    While no model replacement occurs, existing simulation results SHALL be
    preserved and remain queryable.
    """
    state = ServerState()

    # Create a model
    state.replace_model(ctx="context_1", metadata="metadata_1")
    assert state.has_model() is True
    assert state.has_results() is False

    # Store results
    state.store_results(results="results_1")
    assert state.has_results() is True

    # Query multiple times — results should persist
    for _ in range(n_queries):
        assert state.has_results() is True
        assert state.simulation_results == "results_1"

    # Store new results without replacing model — old results overwritten but results still present
    for i in range(n_stores):
        state.store_results(results=f"results_{i + 2}")
        assert state.has_results() is True
        assert state.simulation_results == f"results_{i + 2}"


@given(st.data())
@settings(max_examples=100)
def test_replace_model_always_clears_results(data):
    """Property 13: After replace_model, has_results() is always False.

    **Validates: Requirements 5.5, 5.6, 5.7**

    After create_antenna_model replaces an existing model, the previous
    simulation results SHALL be discarded.
    """
    state = ServerState()

    # Optionally set up initial state with results
    has_initial_model = data.draw(st.booleans())
    if has_initial_model:
        state.replace_model(ctx="old_ctx", metadata="old_meta")
        has_initial_results = data.draw(st.booleans())
        if has_initial_results:
            state.store_results(results="old_results")
            assert state.has_results() is True

    # Now replace the model
    state.replace_model(ctx="new_ctx", metadata="new_meta")

    # After replacement, results must be gone
    assert state.has_results() is False
    assert state.simulation_results is None
    # But model should exist
    assert state.has_model() is True
    assert state.context == "new_ctx"
    assert state.model_metadata == "new_meta"
