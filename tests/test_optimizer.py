"""Unit tests for the golden section search optimizer."""

import math

import pytest

from nec2_mcp_server.optimizer import OptimizationResult, golden_section_search


class TestGoldenSectionSearchBasic:
    """Basic convergence tests with known functions."""

    def test_finds_minimum_of_quadratic(self):
        """Should find the minimum of (x - 3)^2 near x=3."""
        result = golden_section_search(
            objective=lambda x: (x - 3.0) ** 2,
            a=0.0,
            b=6.0,
            tolerance=0.001,
            max_iterations=100,
        )
        assert abs(result.optimal_value - 3.0) < 0.001
        assert result.achieved_metric < 0.001
        assert result.converged is True
        assert result.warnings == []

    def test_finds_minimum_at_left_boundary(self):
        """Should find minimum near the left boundary for increasing function."""
        # f(x) = x is minimized at x=0 on [0, 10]
        result = golden_section_search(
            objective=lambda x: x,
            a=0.0,
            b=10.0,
            tolerance=0.01,
            max_iterations=100,
        )
        assert result.optimal_value < 0.01
        assert result.converged is True

    def test_finds_minimum_at_right_boundary(self):
        """Should find minimum near the right boundary for decreasing function."""
        # f(x) = -x is minimized at x=10 on [0, 10]
        result = golden_section_search(
            objective=lambda x: -x,
            a=0.0,
            b=10.0,
            tolerance=0.01,
            max_iterations=100,
        )
        assert result.optimal_value > 9.99
        assert result.converged is True

    def test_finds_minimum_of_cosine(self):
        """Should find minimum of cos(x) on [2, 4] which is near pi."""
        result = golden_section_search(
            objective=math.cos,
            a=2.0,
            b=4.0,
            tolerance=0.0001,
            max_iterations=100,
        )
        assert abs(result.optimal_value - math.pi) < 0.001
        assert abs(result.achieved_metric - (-1.0)) < 0.001
        assert result.converged is True


class TestGoldenSectionSearchConvergence:
    """Tests for convergence vs max_iterations behavior."""

    def test_converges_flag_true_when_interval_narrows(self):
        """converged should be True when (b-a) < tolerance."""
        result = golden_section_search(
            objective=lambda x: (x - 5.0) ** 2,
            a=0.0,
            b=10.0,
            tolerance=0.1,
            max_iterations=1000,
        )
        assert result.converged is True

    def test_converged_false_when_max_iterations_reached(self):
        """converged should be False when max_iterations hit before tolerance."""
        result = golden_section_search(
            objective=lambda x: (x - 5.0) ** 2,
            a=0.0,
            b=10.0,
            tolerance=1e-15,  # impossibly tight
            max_iterations=5,
        )
        assert result.converged is False
        assert result.iterations == 5

    def test_iterations_count_is_correct(self):
        """iterations should reflect total evaluations performed."""
        result = golden_section_search(
            objective=lambda x: (x - 2.0) ** 2,
            a=0.0,
            b=4.0,
            tolerance=0.5,
            max_iterations=100,
        )
        # At least 2 initial evaluations + some narrowing steps
        assert result.iterations >= 2
        assert result.converged is True


class TestGoldenSectionSearchPenalty:
    """Tests for exception handling and penalty values."""

    def test_records_warning_on_exception(self):
        """Should record a warning when objective raises."""
        call_count = 0

        def flaky_objective(x):
            nonlocal call_count
            call_count += 1
            if call_count == 3:
                raise RuntimeError("Solver failed")
            return (x - 2.0) ** 2

        result = golden_section_search(
            objective=flaky_objective,
            a=0.0,
            b=4.0,
            tolerance=0.01,
            max_iterations=100,
            penalty_value=999.0,
        )
        assert len(result.warnings) == 1
        assert "Simulation failed at iteration 3" in result.warnings[0]
        # Should still converge despite one failure
        assert result.converged is True

    def test_penalty_value_used_on_exception(self):
        """When objective always fails, result uses penalty values."""
        result = golden_section_search(
            objective=lambda x: (_ for _ in ()).throw(RuntimeError("fail")),
            a=0.0,
            b=1.0,
            tolerance=0.001,
            max_iterations=5,
            penalty_value=999.0,
        )
        assert result.achieved_metric == 999.0
        assert len(result.warnings) == 5

    def test_custom_penalty_value(self):
        """Should use the provided penalty_value."""
        result = golden_section_search(
            objective=lambda x: (_ for _ in ()).throw(ValueError("boom")),
            a=0.0,
            b=1.0,
            tolerance=0.001,
            max_iterations=3,
            penalty_value=999999.0,
        )
        assert result.achieved_metric == 999999.0


class TestGoldenSectionSearchBestTracking:
    """Tests for tracking best value across all evaluations."""

    def test_tracks_best_across_evaluations(self):
        """Should return the best value seen, not just the final midpoint."""
        # Use a function with some noise: the best might not be at convergence point
        evaluations = []

        def noisy_objective(x):
            evaluations.append(x)
            return (x - 3.0) ** 2

        result = golden_section_search(
            objective=noisy_objective,
            a=0.0,
            b=6.0,
            tolerance=0.01,
            max_iterations=100,
        )
        # The best value should be the one closest to 3.0
        assert result.optimal_value == min(evaluations, key=lambda x: (x - 3.0) ** 2)
        assert result.achieved_metric == (result.optimal_value - 3.0) ** 2


class TestOptimizationResultDataclass:
    """Tests for the OptimizationResult dataclass."""

    def test_default_warnings_empty_list(self):
        """warnings should default to an empty list."""
        result = OptimizationResult(
            optimal_value=1.0,
            achieved_metric=0.5,
            iterations=10,
            converged=True,
        )
        assert result.warnings == []

    def test_fields_are_accessible(self):
        """All fields should be properly accessible."""
        result = OptimizationResult(
            optimal_value=2.5,
            achieved_metric=1.1,
            iterations=25,
            converged=False,
            warnings=["warning 1"],
        )
        assert result.optimal_value == 2.5
        assert result.achieved_metric == 1.1
        assert result.iterations == 25
        assert result.converged is False
        assert result.warnings == ["warning 1"]
