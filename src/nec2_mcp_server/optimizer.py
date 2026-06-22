"""Optimizer engine for single-parameter antenna optimization.

Implements golden section search for iteratively adjusting one antenna
parameter to minimize/maximize a target metric. No external optimization
library dependencies (no scipy).
"""

import math
import threading
from dataclasses import dataclass, field
from typing import Callable, Optional, Protocol


class ProgressCallback(Protocol):
    """Protocol for progress notification callbacks.

    Called after each iteration of the golden section search with
    current optimization state.
    """

    def __call__(
        self,
        *,
        iteration: int,
        max_iterations: int,
        current_best_value: float,
        current_parameter_value: float,
        convergence_gap: float,
    ) -> None: ...


@dataclass
class OptimizationResult:
    """Result of an optimization run."""

    optimal_value: float
    achieved_metric: float
    iterations: int
    converged: bool
    all_failed: bool = False
    early_stopped: bool = False
    warnings: list[str] = field(default_factory=list)


def golden_section_search(
    objective: Callable[[float], float],
    a: float,
    b: float,
    tolerance: float,
    max_iterations: int,
    penalty_value: float = 999.0,
    progress_callback: Optional[ProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
) -> OptimizationResult:
    """Golden section search over [a, b].

    Finds the value within [a, b] that minimizes the objective function.
    The objective function takes a parameter value and returns the metric
    value (lower is better — the caller negates for maximization goals).

    If the objective function raises an exception for a given value, a
    penalty_value is used instead and a warning is recorded.

    Convergence: stops when (b - a) < tolerance or max_iterations reached.
    Early stop: if cancel_event is set, the loop exits after the current
    iteration and returns results with early_stopped=True.

    Args:
        objective: Function mapping parameter value -> metric (lower is better).
        a: Lower bound of search interval.
        b: Upper bound of search interval.
        tolerance: Convergence criterion — stop when interval width < tolerance.
        max_iterations: Maximum number of objective evaluations allowed.
        penalty_value: Value assigned when objective raises an exception.
        progress_callback: Optional callback invoked after each iteration with
            current optimization state (iteration, max_iterations,
            current_best_value, current_parameter_value, convergence_gap).
        cancel_event: Optional threading.Event — when set, the optimizer stops
            after completing the current iteration and returns best result so far.

    Returns:
        OptimizationResult with the best value found, its metric, iteration
        count, convergence status, early_stopped flag, and any warnings.
    """
    # Golden ratio constants
    phi = (1.0 + math.sqrt(5.0)) / 2.0
    resphi = 2.0 - phi  # ≈ 0.381966...

    warnings: list[str] = []
    iterations = 0
    failure_count = 0

    # Track the best value seen across all evaluations
    best_value: float | None = None
    best_metric: float | None = None

    def _evaluate(x: float) -> float:
        """Evaluate objective, handling exceptions with penalty."""
        nonlocal best_value, best_metric, iterations, failure_count
        iterations += 1
        try:
            metric = objective(x)
        except Exception as e:
            warnings.append(f"Simulation failed at iteration {iterations}: {e}")
            metric = penalty_value
            failure_count += 1

        # Track the overall best
        if best_metric is None or metric < best_metric:
            best_metric = metric
            best_value = x

        # Emit progress notification after each evaluation
        if progress_callback is not None:
            progress_callback(
                iteration=iterations,
                max_iterations=max_iterations,
                current_best_value=best_metric,
                current_parameter_value=x,
                convergence_gap=b - a,
            )

        return metric

    # Initial interior points
    c = a + resphi * (b - a)
    d = b - resphi * (b - a)

    fc = _evaluate(c)
    fd = _evaluate(d)

    # Check for early stop after initial evaluations
    early_stopped = False
    if cancel_event is not None and cancel_event.is_set():
        early_stopped = True

    # Iterative narrowing
    if not early_stopped:
        while (b - a) >= tolerance and iterations < max_iterations:
            if fc < fd:
                # Minimum is in [a, d] — discard right portion
                b = d
                d = c
                fd = fc
                c = a + resphi * (b - a)
                fc = _evaluate(c)
            else:
                # Minimum is in [c, b] — discard left portion
                a = c
                c = d
                fc = fd
                d = b - resphi * (b - a)
                fd = _evaluate(d)

            # Check cancel after each iteration
            if cancel_event is not None and cancel_event.is_set():
                early_stopped = True
                break

    converged = (not early_stopped) and (b - a) < tolerance

    # The optimal value is the best seen across all evaluations
    # This handles noisy objectives where the final midpoint might not be best
    assert best_value is not None
    assert best_metric is not None

    # Determine if ALL evaluations failed (every one raised an exception)
    all_failed = (failure_count > 0 and failure_count == iterations)

    return OptimizationResult(
        optimal_value=best_value,
        achieved_metric=best_metric,
        iterations=iterations,
        converged=converged,
        all_failed=all_failed,
        early_stopped=early_stopped,
        warnings=warnings,
    )
