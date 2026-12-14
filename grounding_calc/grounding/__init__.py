"""接地计算内核（GB/T 50065-2011）：入地电流 I_n → I_g → I_G → 允许接地电阻。"""

from .inflow import (  # noqa: F401
    LAYOUTS,
    VOLTAGE_LEVELS,
    WIRINGS,
    GroundCurrent,
    InflowResult,
    Transformer,
    avg_voltage,
    set_main_taps,
    TAP_KV,
    compute,
    explain,
    ground_current,
)

__all__ = [
    "Transformer",
    "InflowResult",
    "GroundCurrent",
    "compute",
    "ground_current",
    "explain",
    "WIRINGS",
    "LAYOUTS",
    "VOLTAGE_LEVELS",
    "avg_voltage",
    "set_main_taps",
    "TAP_KV",
]

from .three_winding import (  # noqa: F401
    SystemImpedance,
    ThreeSolveError,
    TripleTransformer,
    forward_currents,
    inflow_currents,
    inflow_currents_all,
    solve_auto,
    solve_system_impedance,
    star_branches,
)

__all__ += [
    "TripleTransformer",
    "SystemImpedance",
    "ThreeSolveError",
    "star_branches",
    "solve_system_impedance",
    "forward_currents",
    "inflow_currents",
    "inflow_currents_all",
    "solve_auto",
]





from .pns_network import (  # noqa: F401
    PositiveSolveError, solve_positive, solve_positive_auto, trafo_branches,
    theoretical_currents,
)
from .zero_network import (  # noqa: F401
    ZeroSolveError, solve_zero_network,
)
__all__ += [
    'PositiveSolveError', 'solve_positive', 'solve_positive_auto', 'trafo_branches',
    'theoretical_currents', 'ZeroSolveError', 'solve_zero_network',
]

