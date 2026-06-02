"""Unit tests for the ServerState module."""

from nec2_mcp_server.state import ServerState


class TestServerStateInitialization:
    """Tests for initial state."""

    def test_initial_state_has_no_model(self):
        state = ServerState()
        assert state.has_model() is False

    def test_initial_state_has_no_results(self):
        state = ServerState()
        assert state.has_results() is False

    def test_initial_fields_are_none(self):
        state = ServerState()
        assert state.context is None
        assert state.model_metadata is None
        assert state.simulation_results is None


class TestHasModel:
    """Tests for has_model() method."""

    def test_has_model_true_when_context_set(self):
        state = ServerState()
        state.context = "mock_context"
        assert state.has_model() is True

    def test_has_model_false_when_context_none(self):
        state = ServerState()
        state.context = None
        assert state.has_model() is False


class TestHasResults:
    """Tests for has_results() method."""

    def test_has_results_true_when_results_set(self):
        state = ServerState()
        state.simulation_results = "mock_results"
        assert state.has_results() is True

    def test_has_results_false_when_results_none(self):
        state = ServerState()
        state.simulation_results = None
        assert state.has_results() is False


class TestReplaceModel:
    """Tests for replace_model() method."""

    def test_replace_model_sets_context_and_metadata(self):
        state = ServerState()
        state.replace_model("new_ctx", "new_metadata")
        assert state.context == "new_ctx"
        assert state.model_metadata == "new_metadata"

    def test_replace_model_clears_simulation_results(self):
        state = ServerState()
        state.simulation_results = "old_results"
        state.replace_model("new_ctx", "new_metadata")
        assert state.simulation_results is None
        assert state.has_results() is False

    def test_replace_model_overwrites_existing_model(self):
        state = ServerState()
        state.replace_model("ctx_a", "meta_a")
        state.replace_model("ctx_b", "meta_b")
        assert state.context == "ctx_b"
        assert state.model_metadata == "meta_b"

    def test_replace_model_clears_results_even_when_replacing(self):
        """Requirement 5.6: replacing model discards previous simulation results."""
        state = ServerState()
        state.replace_model("ctx_a", "meta_a")
        state.simulation_results = "results_a"
        # Replace model - results must be cleared
        state.replace_model("ctx_b", "meta_b")
        assert state.has_results() is False


class TestStoreResults:
    """Tests for store_results() method."""

    def test_store_results_sets_simulation_results(self):
        state = ServerState()
        state.store_results("sim_results")
        assert state.simulation_results == "sim_results"
        assert state.has_results() is True

    def test_store_results_overwrites_previous(self):
        state = ServerState()
        state.store_results("results_1")
        state.store_results("results_2")
        assert state.simulation_results == "results_2"


class TestClearResults:
    """Tests for clear_results() method."""

    def test_clear_results_removes_simulation_results(self):
        state = ServerState()
        state.simulation_results = "some_results"
        state.clear_results()
        assert state.simulation_results is None
        assert state.has_results() is False

    def test_clear_results_preserves_model(self):
        state = ServerState()
        state.context = "my_context"
        state.model_metadata = "my_metadata"
        state.simulation_results = "my_results"
        state.clear_results()
        assert state.context == "my_context"
        assert state.model_metadata == "my_metadata"


class TestLifecycleScenarios:
    """Integration-style tests verifying requirement 5.5, 5.6, 5.7 lifecycle."""

    def test_full_lifecycle_create_simulate_query(self):
        """Normal flow: create model -> simulate -> results available."""
        state = ServerState()
        state.replace_model("ctx", "meta")
        assert state.has_model() is True
        assert state.has_results() is False

        state.store_results("results")
        assert state.has_results() is True

    def test_results_preserved_without_model_replacement(self):
        """Requirement 5.6: results preserved while no replacement occurs."""
        state = ServerState()
        state.replace_model("ctx", "meta")
        state.store_results("results")

        # No model replacement - results stay
        assert state.has_results() is True
        assert state.simulation_results == "results"

    def test_model_replacement_discards_results(self):
        """Requirement 5.6: replacing model discards results."""
        state = ServerState()
        state.replace_model("ctx_1", "meta_1")
        state.store_results("results_1")

        # Replace model
        state.replace_model("ctx_2", "meta_2")
        assert state.has_model() is True
        assert state.has_results() is False


class TestModelInputField:
    """Tests for model_input field on ServerState."""

    def test_model_input_defaults_to_none_on_fresh_state(self):
        state = ServerState()
        assert state.model_input is None

    def test_replace_model_stores_model_input(self):
        state = ServerState()
        mock_input = {"wires": [], "sources": []}
        state.replace_model("ctx", "meta", model_input=mock_input)
        assert state.model_input == mock_input

    def test_replace_model_without_model_input_sets_none(self):
        state = ServerState()
        state.model_input = "previous_input"
        state.replace_model("ctx", "meta")
        assert state.model_input is None


class TestNativeMetadataField:
    """Tests for native_metadata field on ServerState."""

    def test_native_metadata_defaults_to_none_on_fresh_state(self):
        state = ServerState()
        assert state.native_metadata is None

    def test_replace_model_clears_native_metadata(self):
        state = ServerState()
        state.native_metadata = {"name": "test", "description": "desc", "tags": ["a"]}
        state.replace_model("ctx", "meta")
        assert state.native_metadata is None


class TestCommentsField:
    """Tests for comments field on ServerState."""

    def test_comments_defaults_to_none_on_fresh_state(self):
        state = ServerState()
        assert state.comments is None

    def test_replace_model_clears_comments(self):
        state = ServerState()
        state.comments = ["CM comment line 1", "CM comment line 2"]
        state.replace_model("ctx", "meta")
        assert state.comments is None
