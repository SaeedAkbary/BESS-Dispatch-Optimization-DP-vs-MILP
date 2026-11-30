"""Offline package example: python examples/dispatch.py."""
from bess import Battery, replay, solve_dp, solve_milp

prices = [35, 20, -1.46, -5, 8, 42, 65, 25, -2, 50]
for solver in (solve_dp, solve_milp):
    result = solver(prices, [1]*10, Battery())
    print(solver.__name__, result.status,
          replay(prices, [1]*10, Battery(), 5, 5,
                 result.charge, result.discharge, result.energy))
