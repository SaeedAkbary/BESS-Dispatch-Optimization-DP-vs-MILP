from itertools import product

import numpy as np
import pytest

from bess import Battery, replay, solve_dp, solve_milp


@pytest.mark.parametrize("solver", [solve_dp, solve_milp])
def test_analytic_arbitrage(solver):
    b = Battery(capacity=1, power=1, charge_efficiency=1, discharge_efficiency=1,
                hourly_loss=0, throughput_cost=0)
    result = solver([-10, 100], [1, 1], b, 0, 0)
    assert result.objective == pytest.approx(110)
    assert result.charge == pytest.approx([1, 0])
    replay([-10, 100], [1, 1], b, 0, 0, result.charge, result.discharge, result.energy)


@pytest.mark.parametrize("solver", [solve_dp, solve_milp])
def test_variable_duration_off_grid(solver):
    result = solver([-20, 40, 5], [.25, .5, 1.5], Battery(), 3.123, 4.567)
    assert result.energy[-1] == pytest.approx(4.567)
    assert result.energy[0] == pytest.approx(3.123)


@pytest.mark.parametrize("solver", [solve_dp, solve_milp])
def test_infeasible(solver):
    with pytest.raises(ValueError):
        solver([20], [.01], Battery(), 0, 10)


def test_brute_force_grid():
    b = Battery(capacity=2, power=1, charge_efficiency=1, discharge_efficiency=1,
                hourly_loss=0, throughput_cost=.1)
    prices = np.array([-5, 30, 10])
    profits = []
    for middle in product([0, 1, 2], repeat=2):
        delta = np.diff([1, *middle, 1])
        if np.max(abs(delta)) <= 1:
            profits.append(np.sum(-prices*delta-.1*abs(delta)))
    assert solve_dp(prices, [1]*3, b, 1, 1, states=3).objective == pytest.approx(max(profits))


def test_replay_rejects_rounded_trajectory():
    with pytest.raises(ValueError, match="Infeasible"):
        replay([0], [1], Battery(), 5, 5, [0], [0], [5, 5])


def test_replay_rejects_simultaneous():
    b = Battery(charge_efficiency=1, discharge_efficiency=1, hourly_loss=0)
    with pytest.raises(ValueError):
        replay([0], [1], b, 5, 5, [1], [1])


@pytest.mark.parametrize("prices,hours", [([float("nan")], [1]), ([1], [0]), ([], [])])
def test_invalid_inputs(prices, hours):
    with pytest.raises(ValueError):
        solve_dp(prices, hours, Battery())


def test_nested_grid_convergence():
    prices = [35, 20, -1.46, -5, 8, 42, 65, 25, -2, 50]
    values = [solve_dp(prices, [1]*10, Battery(), states=n).objective for n in [21, 41, 81]]
    assert np.all(np.diff(values) >= -1e-7)
    assert values[-1] <= solve_milp(prices, [1]*10, Battery()).objective+1e-6


@pytest.mark.parametrize("solver", [solve_dp, solve_milp])
def test_roundoff_at_empty_carried_state(solver):
    result = solver([20, 30], [1, 1], Battery(), -1e-14, 5)
    assert result.energy[-1] == pytest.approx(5)
