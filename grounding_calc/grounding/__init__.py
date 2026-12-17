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

from .design import (  # noqa: F401
    A03Result, DesignResult, DeepWellResistance, DeepWellSystem, FlatBar,
    GridLayout, Sections, VerticalResult,
    allowed_resistance, corrosion_loss, deep_well_depth, deep_well_resistance,
    deep_well_system, deep_well_options, best_deep_well, deep_wells_until,
    evaluate, grid_layout,
    min_sections, nearby_grid_parallel, place_deep_wells, resistance_a03,
    ion_vertical_electrodes, ion_replace_until_pass, IonReplaceResult, select_flat_bar,
    vertical_electrodes, vertical_rod_resistance, NearbyGridResult,
    physical_well_resistance, FLAT_BARS,
    LowVoltageCheck, low_voltage_backflash, GPR_LIMIT_DEFAULT_V,
    GPR_LIMIT_RAISED_V, LV_WITHSTAND_DEFAULT_V, effective_gpr_cap,
    station_layout, wall_margin, integer_spans, vertical_electrode_positions,
)
__all__ += [
    'allowed_resistance', 'min_sections', 'corrosion_loss', 'select_flat_bar',
    'grid_layout', 'resistance_a03', 'evaluate',
    'vertical_rod_resistance', 'vertical_electrodes',
    'deep_well_depth', 'deep_well_resistance', 'place_deep_wells', 'deep_well_system',
    'deep_well_options', 'best_deep_well', 'deep_wells_until',
    'nearby_grid_parallel', 'physical_well_resistance',
    'ion_vertical_electrodes', 'ion_replace_until_pass', 'IonReplaceResult',
    'Sections', 'FlatBar', 'GridLayout', 'A03Result', 'DesignResult',
    'VerticalResult', 'DeepWellResistance', 'DeepWellSystem', 'NearbyGridResult',
    'FLAT_BARS',
    'LowVoltageCheck', 'low_voltage_backflash', 'GPR_LIMIT_DEFAULT_V',
    'GPR_LIMIT_RAISED_V', 'LV_WITHSTAND_DEFAULT_V', 'effective_gpr_cap',
    'station_layout', 'wall_margin', 'integer_spans', 'vertical_electrode_positions',
]



from .touch_step import (  # noqa: F401
    TouchStepAllowable, TouchStepResult, allowable_touch_step, touch_step_calc,
    DEFAULT_SURFACE_RHO, DEFAULT_CS, SURFACE_METHODS,
    SURFACE_RHO_INSULATED, INSULATION_HINT, surface_attenuation,
    SURFACE_THICKNESS, FOOT_DISC_RADIUS,
)
__all__ += [
    'touch_step_calc', 'allowable_touch_step', 'TouchStepResult', 'TouchStepAllowable',
    'DEFAULT_SURFACE_RHO', 'DEFAULT_CS', 'SURFACE_METHODS',
    'SURFACE_RHO_INSULATED', 'INSULATION_HINT', 'surface_attenuation',
    'SURFACE_THICKNESS', 'FOOT_DISC_RADIUS',
]