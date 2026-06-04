"""Unit tests for optimize_antenna orchestration in model_manager.py."""

import math
from unittest.mock import patch, MagicMock

import pytest

from nec2_mcp_server.model_manager import (
    _modify_wire_property,
    optimize_antenna,
)
from nec2_mcp_server.models import (
    CreateAntennaModelInput,
    ExcitationSource,
    OptimizeAntennaInput,
    OptimizeAntennaParameterSpec,
    OptimizeAntennaTargetSpec,
    WireDefinition,
)
from nec2_mcp_server.state import ServerState


def _make_dipole_input() -> CreateAntennaModelInput:
    """Create a simple dipole model input for testing."""
    return CreateAntennaModelInput(
        wires=[
            WireDefinition(
                x1=-0.5, y1=0.0, z1=10.0,
                x2=0.5, y2=0.0, z2=10.0,
                segments=11,
                radius=0.001,
            ),
        ],
        sources=[
            ExcitationSource(wire_index=0, segment_index=6),
        ],
    )


class TestModifyWireProperty:
    """Tests for _modify_wire_property helper."""

    def test_modify_x1(self):
        """Direct coordinate modification: x1."""
        model = _make_dipole_input()
        modified = _modify_wire_property(model, 0, "x1", -1.0)
        assert modified.wires[0].x1 == -1.0
        # Original unchanged
        assert model.wires[0].x1 == -0.5

    def test_modify_x2(self):
        """Direct coordinate modification: x2."""
        model = _make_dipole_input()
        modified = _modify_wire_property(model, 0, "x2", 1.5)
        assert modified.wires[0].x2 == 1.5

    def test_modify_z1(self):
        """Direct coordinate modification: z1."""
        model = _make_dipole_input()
        modified = _modify_wire_property(model, 0, "z1", 5.0)
        assert modified.wires[0].z1 == 5.0

    def test_modify_length(self):
        """Length modification: symmetric scaling around midpoint."""
        model = _make_dipole_input()
        # Original length is 1.0 m (from x1=-0.5 to x2=0.5)
        modified = _modify_wire_property(model, 0, "length", 2.0)
        wire = modified.wires[0]
        # Midpoint should remain at (0, 0, 10)
        mid_x = (wire.x1 + wire.x2) / 2.0
        assert abs(mid_x) < 1e-10
        # New length should be 2.0
        length = math.sqrt(
            (wire.x2 - wire.x1) ** 2 +
            (wire.y2 - wire.y1) ** 2 +
            (wire.z2 - wire.z1) ** 2
        )
        assert abs(length - 2.0) < 1e-10

    def test_modify_height(self):
        """Height modification: shifts wire vertically."""
        model = _make_dipole_input()
        # Original height midpoint is z=10
        modified = _modify_wire_property(model, 0, "height", 15.0)
        wire = modified.wires[0]
        mid_z = (wire.z1 + wire.z2) / 2.0
        assert abs(mid_z - 15.0) < 1e-10

    def test_does_not_mutate_original(self):
        """Modification creates a new copy without altering the original."""
        model = _make_dipole_input()
        original_x1 = model.wires[0].x1
        _modify_wire_property(model, 0, "x1", 99.0)
        assert model.wires[0].x1 == original_x1


class TestOptimizeAntennaValidation:
    """Tests for optimize_antenna precondition checks."""

    def test_error_when_no_model(self):
        """Should error when no model exists."""
        state = ServerState()
        inp = OptimizeAntennaInput(
            parameter=OptimizeAntennaParameterSpec(
                wire_index=0, property="length", bounds=(0.4, 0.6)
            ),
            target=OptimizeAntennaTargetSpec(
                metric="min_swr", frequency_mhz=146.0
            ),
        )
        result = optimize_antenna(inp, state)
        assert result["success"] is False
        assert "No antenna model exists" in result["error"]

    def test_error_when_wire_index_out_of_range(self):
        """Should error when wire_index >= number of wires."""
        state = ServerState()
        state.context = MagicMock()  # Pretend model exists
        state.model_input = _make_dipole_input()

        inp = OptimizeAntennaInput(
            parameter=OptimizeAntennaParameterSpec(
                wire_index=5, property="length", bounds=(0.4, 0.6)
            ),
            target=OptimizeAntennaTargetSpec(
                metric="min_swr", frequency_mhz=146.0
            ),
        )
        result = optimize_antenna(inp, state)
        assert result["success"] is False
        assert "wire_index 5 is out of range" in result["error"]

    def test_error_when_model_input_none(self):
        """Should error when model_input is None (loaded from incomplete source)."""
        state = ServerState()
        state.context = MagicMock()
        state.model_input = None

        inp = OptimizeAntennaInput(
            parameter=OptimizeAntennaParameterSpec(
                wire_index=0, property="length", bounds=(0.4, 0.6)
            ),
            target=OptimizeAntennaTargetSpec(
                metric="min_swr", frequency_mhz=146.0
            ),
        )
        result = optimize_antenna(inp, state)
        assert result["success"] is False
        assert "No model input available" in result["error"]


class TestOptimizeAntennaGoalSatisfied:
    """Tests for goal_satisfied computation logic."""

    def _run_optimization_with_mock(self, metric, threshold, achieved_value):
        """Helper to test goal_satisfied by mocking the optimizer call."""
        from nec2_mcp_server.optimizer import OptimizationResult

        state = ServerState()
        state.context = MagicMock()
        state.model_input = _make_dipole_input()

        target_kwargs = {"metric": metric, "frequency_mhz": 146.0}
        if threshold is not None:
            target_kwargs["threshold"] = threshold
        if metric == "target_impedance":
            target_kwargs["target_real"] = 50.0
            target_kwargs["target_imag"] = 0.0

        inp = OptimizeAntennaInput(
            parameter=OptimizeAntennaParameterSpec(
                wire_index=0, property="length", bounds=(0.4, 0.6)
            ),
            target=OptimizeAntennaTargetSpec(**target_kwargs),
        )

        # Mock the golden_section_search and _rebuild_context_and_simulate
        mock_result = OptimizationResult(
            optimal_value=0.5,
            achieved_metric=achieved_value if metric != "max_gain" else -achieved_value,
            iterations=10,
            converged=True,
            warnings=[],
        )

        with patch(
            "nec2_mcp_server.model_manager.golden_section_search",
            return_value=mock_result,
        ), patch(
            "nec2_mcp_server.model_manager._rebuild_context_and_simulate"
        ):
            return optimize_antenna(inp, state)

    def test_min_swr_goal_satisfied_true(self):
        """min_swr: goal satisfied when achieved <= threshold."""
        result = self._run_optimization_with_mock("min_swr", 2.0, 1.5)
        assert result["success"] is True
        assert result["data"]["goal_satisfied"] is True

    def test_min_swr_goal_satisfied_false(self):
        """min_swr: goal not satisfied when achieved > threshold."""
        result = self._run_optimization_with_mock("min_swr", 1.5, 2.0)
        assert result["success"] is True
        assert result["data"]["goal_satisfied"] is False

    def test_max_gain_goal_satisfied_true(self):
        """max_gain: goal satisfied when achieved >= threshold."""
        result = self._run_optimization_with_mock("max_gain", 6.0, 7.0)
        assert result["success"] is True
        assert result["data"]["goal_satisfied"] is True

    def test_max_gain_goal_satisfied_false(self):
        """max_gain: goal not satisfied when achieved < threshold."""
        result = self._run_optimization_with_mock("max_gain", 8.0, 6.0)
        assert result["success"] is True
        assert result["data"]["goal_satisfied"] is False

    def test_target_impedance_goal_satisfied_true(self):
        """target_impedance: goal satisfied when distance <= threshold."""
        result = self._run_optimization_with_mock("target_impedance", 10.0, 5.0)
        assert result["success"] is True
        assert result["data"]["goal_satisfied"] is True

    def test_target_impedance_goal_satisfied_false(self):
        """target_impedance: goal not satisfied when distance > threshold."""
        result = self._run_optimization_with_mock("target_impedance", 5.0, 10.0)
        assert result["success"] is True
        assert result["data"]["goal_satisfied"] is False

    def test_goal_satisfied_none_when_no_threshold(self):
        """goal_satisfied should be None when no threshold provided."""
        result = self._run_optimization_with_mock("min_swr", None, 1.5)
        assert result["success"] is True
        assert result["data"]["goal_satisfied"] is None

    def test_response_has_expected_fields(self):
        """Response should include all required fields."""
        result = self._run_optimization_with_mock("min_swr", 2.0, 1.5)
        assert result["success"] is True
        data = result["data"]
        assert "optimal_value" in data
        assert "achieved_metric" in data
        assert "iterations" in data
        assert "converged" in data
        assert "goal_satisfied" in data

    def test_max_gain_un_negates_metric(self):
        """For max_gain, achieved_metric should be the actual positive gain."""
        result = self._run_optimization_with_mock("max_gain", None, 7.5)
        assert result["success"] is True
        # achieved_metric should be positive (the actual gain value)
        assert result["data"]["achieved_metric"] == 7.5
