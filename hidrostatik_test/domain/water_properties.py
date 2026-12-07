from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from functools import cached_property
from math import isfinite
from pathlib import Path
from typing import Final, Literal, Protocol

from ..data.water_property_table import (
    DEFAULT_TABLE_CSV_PATH,
    DEFAULT_TABLE_METADATA_PATH,
    WaterPropertyTableGrid,
    load_water_property_table,
)

_HAS_NUMPY: bool
_HAS_SCIPY: bool
_HAS_COOLPROP: bool

try:
    import numpy as np

    _HAS_NUMPY = True
except ImportError:
    np = None  # type: ignore[assignment]
    _HAS_NUMPY = False

try:
    from scipy.interpolate import RegularGridInterpolator

    _HAS_SCIPY = True
except ImportError:
    RegularGridInterpolator = None
    _HAS_SCIPY = False

try:
    from CoolProp.CoolProp import PropsSI

    _HAS_COOLPROP = True
except ImportError:
    PropsSI = None
    _HAS_COOLPROP = False

MICRO_BAR_INVERSE_PER_PA_INVERSE: Final[float] = 1e11
MICRO_PER_C_INVERSE_PER_K_INVERSE: Final[float] = 1e6
ABSOLUTE_ZERO_C: Final[float] = -273.15
WATER_DENSITY_DEFAULT_KG_PER_M3: Final[float] = 999.1


class WaterPropertyError(ValueError):
    """Raised when a water-property backend cannot produce a valid value."""


@dataclass(frozen=True)
class WaterPropertyBackendInfo:
    key: str
    label: str
    distribution_ready: bool
    note: str


class WaterPropertyBackend(Protocol):
    @property
    def info(self) -> WaterPropertyBackendInfo: ...

    def calculate_water_compressibility_a(self, temp_c: float, pressure_bar: float) -> float: ...

    def calculate_water_thermal_expansion_beta(
        self, temp_c: float, pressure_bar: float
    ) -> float: ...

    def calculate_water_density(self, temp_c: float, pressure_bar: float) -> float: ...


BackendSpecifier = str | WaterPropertyBackend | None


def scale_isothermal_compressibility_pa_to_micro_per_bar(value_pa_inverse: float) -> float:
    if not isfinite(value_pa_inverse):
        raise WaterPropertyError("Izotermal sikistirilabilirlik sonlu bir sayi olmalidir.")
    if value_pa_inverse <= 0:
        raise WaterPropertyError("Izotermal sikistirilabilirlik pozitif olmalidir.")
    return value_pa_inverse * MICRO_BAR_INVERSE_PER_PA_INVERSE


def scale_expansion_coefficient_k_to_micro_per_c(value_k_inverse: float) -> float:
    if not isfinite(value_k_inverse):
        raise WaterPropertyError("Genlesme katsayisi sonlu bir sayi olmalidir.")
    return value_k_inverse * MICRO_PER_C_INVERSE_PER_K_INVERSE


def _validate_state_inputs(temp_c: float, pressure_bar: float) -> tuple[float, float]:
    if not isfinite(temp_c):
        raise WaterPropertyError("Sicaklik sonlu bir sayi olmalidir.")
    if not isfinite(pressure_bar):
        raise WaterPropertyError("Basinc sonlu bir sayi olmalidir.")
    if temp_c <= ABSOLUTE_ZERO_C:
        raise WaterPropertyError("Sicaklik mutlak sifirin altinda olamaz.")
    if pressure_bar <= 0:
        raise WaterPropertyError("Basinc sifirdan buyuk olmalidir.")
    return temp_c + 273.15, pressure_bar * 1e5


@dataclass(frozen=True)
class CoolPropWaterPropertyBackend:
    info: WaterPropertyBackendInfo = WaterPropertyBackendInfo(
        key="coolprop",
        label="CoolProp EOS",
        distribution_ready=True,
        note=(
            "Varsayilan backend. Dagitimda kullanilabilir; ikinci dogrulama icin "
            "GPL olmayan baska bir backend eklenebilir."
        ),
    )

    def calculate_water_compressibility_a(self, temp_c: float, pressure_bar: float) -> float:
        if not _HAS_COOLPROP:
            raise WaterPropertyError("CoolProp kutuphanesi yuklu degil.")
        kelvin, pascal = _validate_state_inputs(temp_c, pressure_bar)

        try:
            compressibility_pa_inverse = PropsSI(
                "ISOTHERMAL_COMPRESSIBILITY",
                "T",
                kelvin,
                "P",
                pascal,
                "Water",
            )
        except ValueError as exc:
            raise WaterPropertyError(f"A hesaplanamadi: {exc}") from exc

        return scale_isothermal_compressibility_pa_to_micro_per_bar(compressibility_pa_inverse)

    def calculate_water_thermal_expansion_beta(self, temp_c: float, pressure_bar: float) -> float:
        if not _HAS_COOLPROP:
            raise WaterPropertyError("CoolProp kutuphanesi yuklu degil.")
        kelvin, pascal = _validate_state_inputs(temp_c, pressure_bar)

        try:
            expansion_k_inverse = PropsSI(
                "ISOBARIC_EXPANSION_COEFFICIENT",
                "T",
                kelvin,
                "P",
                pascal,
                "Water",
            )
        except ValueError as exc:
            raise WaterPropertyError(f"Su genlesme katsayisi hesaplanamadi: {exc}") from exc

        return scale_expansion_coefficient_k_to_micro_per_c(expansion_k_inverse)

    def calculate_water_density(self, temp_c: float, pressure_bar: float) -> float:
        if not _HAS_COOLPROP:
            raise WaterPropertyError("CoolProp kutuphanesi yuklu degil.")
        kelvin, pascal = _validate_state_inputs(temp_c, pressure_bar)

        try:
            density_kg_per_m3 = PropsSI(
                "D",
                "T",
                kelvin,
                "P",
                pascal,
                "Water",
            )
        except ValueError as exc:
            raise WaterPropertyError(f"Yoğunluk hesaplanamadi: {exc}") from exc

        if not isfinite(density_kg_per_m3) or density_kg_per_m3 <= 0:
            raise WaterPropertyError("Yoğunluk sonlu ve pozitif olmalidir.")
        return density_kg_per_m3


class IAPWS95WaterPropertyBackend:
    """IAPWS-95 based backend via the 'iapws' library (GPLv3).

    Only available when the 'iapws' package is installed.
    Marked as distribution_ready=False for development-only use.
    """

    def __init__(self) -> None:
        self.info = WaterPropertyBackendInfo(
            key="iapws95_dev",
            label="IAPWS-95 (Gelistirme)",
            distribution_ready=False,
            note="GPLv3 lisansli iapws kutuphanesi. Sadece gelistirme ortaminda kullanilabilir.",
        )
        self._iapws = _import_iapws()

    def calculate_water_compressibility_a(self, temp_c: float, pressure_bar: float) -> float:
        kelvin, _ = _validate_state_inputs(temp_c, pressure_bar)
        try:
            steam = self._iapws.IAPWS95(T=kelvin, P=pressure_bar * 0.1)
            kappa = steam.kappa  # isothermal compressibility in 1/MPa
        except Exception as exc:
            raise WaterPropertyError(
                f"IAPWS-95 compressibility failed at T={temp_c}C, P={pressure_bar}bar: {exc}"
            ) from exc
        if kappa is None or not isfinite(kappa):
            raise WaterPropertyError("IAPWS-95 A degeri sonlu bir sayi olarak hesaplanamadi.")
        micro_per_bar = kappa * 1e5
        if not isfinite(micro_per_bar):
            raise WaterPropertyError("IAPWS-95 A degeri sonlu bir sayi olarak hesaplanamadi.")
        return micro_per_bar

    def calculate_water_thermal_expansion_beta(self, temp_c: float, pressure_bar: float) -> float:
        kelvin, _ = _validate_state_inputs(temp_c, pressure_bar)
        try:
            steam = self._iapws.IAPWS95(T=kelvin, P=pressure_bar * 0.1)
            alpha = steam.alfav  # thermal expansion coefficient in 1/K
        except Exception as exc:
            raise WaterPropertyError(
                f"IAPWS-95 thermal expansion failed at T={temp_c}C, P={pressure_bar}bar: {exc}"
            ) from exc
        if alpha is None or not isfinite(alpha):
            raise WaterPropertyError("IAPWS-95 beta degeri sonlu bir sayi olarak hesaplanamadi.")
        micro_per_c = alpha * 1e6
        if not isfinite(micro_per_c):
            raise WaterPropertyError("IAPWS-95 beta degeri sonlu bir sayi olarak hesaplanamadi.")
        return micro_per_c

    def calculate_water_density(self, temp_c: float, pressure_bar: float) -> float:
        kelvin, _ = _validate_state_inputs(temp_c, pressure_bar)
        try:
            steam = self._iapws.IAPWS95(T=kelvin, P=pressure_bar * 0.1)
            rho = steam.rho  # kg/m³
        except Exception as exc:
            raise WaterPropertyError(
                f"IAPWS-95 density failed at T={temp_c}C, P={pressure_bar}bar: {exc}"
            ) from exc
        if rho is None or not isfinite(rho) or rho <= 0:
            raise WaterPropertyError("IAPWS-95 yogunluk degeri sonlu ve pozitif olmalidir.")
        return float(rho)


@dataclass(frozen=True)
class TableInterpolationWaterPropertyBackend:
    csv_path: Path = DEFAULT_TABLE_CSV_PATH
    metadata_path: Path = DEFAULT_TABLE_METADATA_PATH
    interpolation_method: Literal["bilinear", "bicubic"] = "bilinear"
    info: WaterPropertyBackendInfo = WaterPropertyBackendInfo(
        key="table_v1",
        label="Table Interpolation v1",
        distribution_ready=True,
        note=(
            "Runtime'da yalnizca CSV grid ve metadata okur. Baslangic grid 0-40 degC ve "
            "1-150 bar araliginda 1x1 adimlarla uretilir. "
            "Interpolasyon: bilinear veya bicubic (scipy)."
        ),
    )

    def calculate_water_compressibility_a(self, temp_c: float, pressure_bar: float) -> float:
        _validate_state_inputs(temp_c, pressure_bar)
        return self._interpolate(temp_c, pressure_bar, use_beta=False)

    def calculate_water_thermal_expansion_beta(self, temp_c: float, pressure_bar: float) -> float:
        _validate_state_inputs(temp_c, pressure_bar)
        return self._interpolate(temp_c, pressure_bar, use_beta=True)

    def calculate_water_density(self, temp_c: float, pressure_bar: float) -> float:
        _validate_state_inputs(temp_c, pressure_bar)
        return self._interpolate_density(temp_c, pressure_bar)

    @cached_property
    def grid(self) -> WaterPropertyTableGrid:
        return load_water_property_table(self.csv_path, self.metadata_path)

    def _interpolate(self, temp_c: float, pressure_bar: float, use_beta: bool) -> float:
        grid = self.grid
        temperature_points = grid.temperature_points
        pressure_points = grid.pressure_points
        source_grid = grid.beta_grid if use_beta else grid.a_grid

        # Bicubic yol da dahil olmak uzere izgara disina sessizce ekstrapole etme.
        temperature_bounds = _axis_bounds(temp_c, temperature_points, "sicaklik")
        pressure_bounds = _axis_bounds(pressure_bar, pressure_points, "basinc")

        if self.interpolation_method == "bicubic":
            if _HAS_NUMPY and _HAS_SCIPY:
                import numpy as np
                from scipy.interpolate import RegularGridInterpolator

                temp_array = np.array(temperature_points)
                pressure_array = np.array(pressure_points)
                values_array = np.array(source_grid)

                interpolator = RegularGridInterpolator(
                    (temp_array, pressure_array),
                    values_array,
                    method="cubic",
                    bounds_error=True,
                )
                result = float(interpolator([[temp_c, pressure_bar]])[0])
            else:
                result = _bilinear_interpolate_table(
                    temperature_points, pressure_points, source_grid, temp_c, pressure_bar
                )
        else:
            t0_index, t1_index = temperature_bounds
            p0_index, p1_index = pressure_bounds
            t0 = temperature_points[t0_index]
            t1 = temperature_points[t1_index]
            p0 = pressure_points[p0_index]
            p1 = pressure_points[p1_index]

            q11 = source_grid[t0_index][p0_index]
            q21 = source_grid[t1_index][p0_index]
            q12 = source_grid[t0_index][p1_index]
            q22 = source_grid[t1_index][p1_index]

            result = _bilinear_interpolate(temp_c, pressure_bar, t0, t1, p0, p1, q11, q21, q12, q22)

        if not isfinite(result):
            label = "beta" if use_beta else "A"
            raise WaterPropertyError(
                f"Table backend {label} degeri sonlu bir sayi olarak hesaplanamadi."
            )
        return result

    def _interpolate_density(self, temp_c: float, pressure_bar: float) -> float:
        _validate_state_inputs(temp_c, pressure_bar)
        grid = self.grid
        _axis_bounds(temp_c, grid.temperature_points, "sicaklik")
        _axis_bounds(pressure_bar, grid.pressure_points, "basinc")
        if COOLPROP_WATER_PROPERTY_BACKEND is not None:
            try:
                return COOLPROP_WATER_PROPERTY_BACKEND.calculate_water_density(temp_c, pressure_bar)
            except WaterPropertyError:
                pass
        return WATER_DENSITY_DEFAULT_KG_PER_M3


def _axis_bounds(value: float, points: tuple[float, ...], label: str) -> tuple[int, int]:
    if value < points[0] or value > points[-1]:
        raise WaterPropertyError(
            f"Table backend aralik disi {label} degeri aldi: {value}. "
            f"Izinli aralik {points[0]} - {points[-1]}."
        )

    insertion = bisect_left(points, value)
    if insertion < len(points) and points[insertion] == value:
        return insertion, insertion
    upper = insertion
    lower = insertion - 1
    return lower, upper


def _bilinear_interpolate(
    temp_c: float,
    pressure_bar: float,
    t0: float,
    t1: float,
    p0: float,
    p1: float,
    q11: float,
    q21: float,
    q12: float,
    q22: float,
) -> float:
    if t0 == t1 and p0 == p1:
        return q11
    if t0 == t1:
        return _linear_interpolate(pressure_bar, p0, p1, q11, q12)
    if p0 == p1:
        return _linear_interpolate(temp_c, t0, t1, q11, q21)

    t_ratio = (temp_c - t0) / (t1 - t0)
    p_ratio = (pressure_bar - p0) / (p1 - p0)
    low = q11 + (q21 - q11) * t_ratio
    high = q12 + (q22 - q12) * t_ratio
    return low + (high - low) * p_ratio


def _linear_interpolate(
    value: float, lower_x: float, upper_x: float, lower_y: float, upper_y: float
) -> float:
    if lower_x == upper_x:
        return lower_y
    ratio = (value - lower_x) / (upper_x - lower_x)
    return lower_y + (upper_y - lower_y) * ratio


def _bilinear_interpolate_table(
    temperature_points, pressure_points, source_grid, temp_c, pressure_bar
) -> float:
    t_bounds = _axis_bounds(temp_c, temperature_points, "sicaklik")
    p_bounds = _axis_bounds(pressure_bar, pressure_points, "basinc")
    t0_i, t1_i = t_bounds
    p0_i, p1_i = p_bounds
    t0 = temperature_points[t0_i]
    t1 = temperature_points[t1_i]
    p0 = pressure_points[p0_i]
    p1 = pressure_points[p1_i]
    q11 = source_grid[t0_i][p0_i]
    q21 = source_grid[t1_i][p0_i]
    q12 = source_grid[t0_i][p1_i]
    q22 = source_grid[t1_i][p1_i]
    return _bilinear_interpolate(temp_c, pressure_bar, t0, t1, p0, p1, q11, q21, q12, q22)


def _import_iapws():
    """Try to import iapws; return None if not available."""
    try:
        import iapws

        return iapws
    except ImportError:
        return None


def _build_iapws95_backend() -> IAPWS95WaterPropertyBackend | None:
    """Instantiate IAPWS-95 backend only if iapws is installed."""
    if _import_iapws() is not None:
        return IAPWS95WaterPropertyBackend()
    return None


if _HAS_COOLPROP:
    COOLPROP_WATER_PROPERTY_BACKEND: WaterPropertyBackend | None = CoolPropWaterPropertyBackend()
else:
    COOLPROP_WATER_PROPERTY_BACKEND = None

TABLE_INTERPOLATION_WATER_PROPERTY_BACKEND = TableInterpolationWaterPropertyBackend()

if _HAS_NUMPY and _HAS_SCIPY:
    TABLE_INTERPOLATION_BICUBIC_WATER_PROPERTY_BACKEND: WaterPropertyBackend | None = (
        TableInterpolationWaterPropertyBackend(
            interpolation_method="bicubic",
            info=WaterPropertyBackendInfo(
                key="table_v1_bicubic",
                label="Table Interpolation v1 (Bicubic)",
                distribution_ready=True,
                note="Bicubic interpolasyon ile daha yuksek dogruluk (scipy).",
            ),
        )
    )
else:
    TABLE_INTERPOLATION_BICUBIC_WATER_PROPERTY_BACKEND = None

_WATER_PROPERTY_BACKENDS: dict[str, WaterPropertyBackend] = {
    TABLE_INTERPOLATION_WATER_PROPERTY_BACKEND.info.key: TABLE_INTERPOLATION_WATER_PROPERTY_BACKEND,
}

if COOLPROP_WATER_PROPERTY_BACKEND is not None:
    _WATER_PROPERTY_BACKENDS[COOLPROP_WATER_PROPERTY_BACKEND.info.key] = (
        COOLPROP_WATER_PROPERTY_BACKEND
    )

if TABLE_INTERPOLATION_BICUBIC_WATER_PROPERTY_BACKEND is not None:
    _WATER_PROPERTY_BACKENDS[TABLE_INTERPOLATION_BICUBIC_WATER_PROPERTY_BACKEND.info.key] = (
        TABLE_INTERPOLATION_BICUBIC_WATER_PROPERTY_BACKEND
    )

_iapws95_backend = _build_iapws95_backend()
if _iapws95_backend is not None:
    _WATER_PROPERTY_BACKENDS[_iapws95_backend.info.key] = _iapws95_backend


def get_available_water_property_backends(
    include_dev_backends: bool = False,
) -> tuple[WaterPropertyBackendInfo, ...]:
    backends = []
    for backend in _WATER_PROPERTY_BACKENDS.values():
        if backend.info.distribution_ready or include_dev_backends:
            backends.append(backend.info)
    return tuple(backends)


def get_default_water_property_backend() -> WaterPropertyBackend:
    if COOLPROP_WATER_PROPERTY_BACKEND is not None:
        return COOLPROP_WATER_PROPERTY_BACKEND
    return TABLE_INTERPOLATION_WATER_PROPERTY_BACKEND


def get_water_property_backend(backend_key: str) -> WaterPropertyBackend:
    normalized = backend_key.strip().lower()
    try:
        return _WATER_PROPERTY_BACKENDS[normalized]
    except KeyError as exc:
        raise WaterPropertyError(f"Bilinmeyen su ozelligi backend'i: {backend_key}") from exc


def resolve_water_property_backend(backend: BackendSpecifier = None) -> WaterPropertyBackend:
    if backend is None:
        return get_default_water_property_backend()
    if isinstance(backend, str):
        return get_water_property_backend(backend)
    return backend


def calculate_water_compressibility_a(
    temp_c: float, pressure_bar: float, backend: BackendSpecifier = None
) -> float:
    return resolve_water_property_backend(backend).calculate_water_compressibility_a(
        temp_c, pressure_bar
    )


def calculate_water_thermal_expansion_beta(
    temp_c: float, pressure_bar: float, backend: BackendSpecifier = None
) -> float:
    return resolve_water_property_backend(backend).calculate_water_thermal_expansion_beta(
        temp_c, pressure_bar
    )


def calculate_water_density(
    temp_c: float, pressure_bar: float, backend: BackendSpecifier = None
) -> float:
    return resolve_water_property_backend(backend).calculate_water_density(temp_c, pressure_bar)
