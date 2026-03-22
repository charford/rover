"""Derived metrics computed from raw device data.

Tier 1 metrics:
- Solar efficiency % (instantaneous panel utilization)
- Net energy balance (daily surplus/deficit)
- C-rate (charge/discharge rate relative to capacity)
- Autonomy estimate (hours until empty at current draw)
- Combined battery pack metrics (weighted SOC, imbalance)
"""

import os
from typing import Any, Optional


# ── Config ──────────────────────────────────────────────────────────
SOLAR_MAX_WATTS = int(os.environ.get("SSC_MAX_WATTS", "1200"))
BATTERY_CAPACITY_AH = float(os.environ.get("BATTERY_CAPACITY_AH", "210"))  # 2× 105Ah (actual capacity)
NUM_BATTERIES = int(os.environ.get("NUM_BATTERIES", "2"))

# Averaging window for consumption estimation (samples)
CONSUMPTION_WINDOW = 30


class MetricsEngine:
    """Computes derived metrics from device states and history."""

    def __init__(self):
        # Rolling window for consumption estimation
        self._consumption_samples: list[float] = []  # (power_w,) negative = load
        self._last_cell_deltas: dict[str, list[float]] = {}  # src -> [delta_mv, ...]

    def compute(
        self,
        smartshunt: Optional[dict],
        smartsolar: Optional[dict],
        litime_batteries: list[dict],
    ) -> dict[str, Any]:
        """Compute all Tier 1 metrics from current device states.

        Args:
            smartshunt: SmartShunt device state (with .data dict)
            smartsolar: SmartSolar device state (with .data dict)
            litime_batteries: List of LiTime device states

        Returns:
            Dict of computed metrics.
        """
        metrics = {}

        # ── SmartShunt data ──────────────────────────────────────────
        ss_data = (smartshunt or {}).get("data", {})
        ss_v = ss_data.get("voltage")
        ss_i = ss_data.get("current")
        ss_soc = ss_data.get("soc")
        ss_power = ss_data.get("power")
        ss_mins = ss_data.get("remaining_mins")
        ss_consumed_ah = ss_data.get("consumed_ah")

        # ── SmartSolar data ──────────────────────────────────────────
        sol_data = (smartsolar or {}).get("data", {})
        sol_w = sol_data.get("solar_w")
        sol_yield = sol_data.get("yield_wh")

        # ── LiTime data (per battery + combined) ─────────────────────
        litime_data = [lt.get("data", {}) for lt in litime_batteries]
        litime_connected = [lt.get("connected", False) for lt in litime_batteries]

        # ── 1. Solar Efficiency % ────────────────────────────────────
        if sol_w is not None:
            metrics["solar_efficiency_pct"] = round(
                (sol_w / SOLAR_MAX_WATTS) * 100, 1
            )
            metrics["solar_w_max"] = SOLAR_MAX_WATTS
        else:
            metrics["solar_efficiency_pct"] = None
            metrics["solar_w_max"] = SOLAR_MAX_WATTS

        # ── 2. Combined Battery Pack ─────────────────────────────────
        pack_metrics = self._compute_pack_metrics(litime_data, litime_connected)
        metrics.update(pack_metrics)

        # ── 3. C-rate ────────────────────────────────────────────────
        # Use SmartShunt current as system-wide current, against pack capacity
        if ss_i is not None and BATTERY_CAPACITY_AH > 0:
            c_rate = ss_i / BATTERY_CAPACITY_AH
            metrics["c_rate"] = round(c_rate, 3)
            if c_rate > 0.01:
                metrics["c_rate_direction"] = "charging"
                metrics["c_rate_label"] = f"+{abs(c_rate):.2f}C charge"
            elif c_rate < -0.01:
                metrics["c_rate_direction"] = "discharging"
                metrics["c_rate_label"] = f"{abs(c_rate):.2f}C discharge"
            else:
                metrics["c_rate_direction"] = "idle"
                metrics["c_rate_label"] = "idle"
        else:
            metrics["c_rate"] = None
            metrics["c_rate_direction"] = None
            metrics["c_rate_label"] = None

        # ── 4. Autonomy Estimate ─────────────────────────────────────
        # Track rolling consumption to estimate time-to-empty
        if ss_power is not None and ss_power < 0:
            # Discharging — track consumption
            self._consumption_samples.append(-ss_power)  # store as positive W
            if len(self._consumption_samples) > CONSUMPTION_WINDOW:
                self._consumption_samples = self._consumption_samples[-CONSUMPTION_WINDOW:]

        if (
            len(self._consumption_samples) >= 3
            and ss_soc is not None
            and ss_v is not None
        ):
            avg_consumption_w = sum(self._consumption_samples) / len(self._consumption_samples)
            metrics["avg_consumption_w"] = round(avg_consumption_w, 1)

            if avg_consumption_w > 0:
                # Remaining Wh based on SOC and current voltage
                remaining_wh = (ss_soc / 100.0) * BATTERY_CAPACITY_AH * ss_v
                hours_remaining = remaining_wh / avg_consumption_w
                metrics["autonomy_hours"] = round(hours_remaining, 1)

                h = int(hours_remaining)
                m = int((hours_remaining - h) * 60)
                metrics["autonomy_label"] = f"{h}h {m:02d}m"
            else:
                metrics["autonomy_hours"] = None
                metrics["autonomy_label"] = None
        else:
            metrics["avg_consumption_w"] = None
            metrics["autonomy_hours"] = None
            metrics["autonomy_label"] = None

        # ── 5. Net Energy Balance ────────────────────────────────────
        # Today's solar yield vs estimated consumption
        if sol_yield is not None and len(self._consumption_samples) >= 3:
            avg_consumption_w = sum(self._consumption_samples) / len(self._consumption_samples)
            # Rough estimate: consumption rate × active hours (assume ~12h active day)
            # This is a rough proxy; real consumption integration would be better
            metrics["daily_yield_wh"] = sol_yield
            metrics["net_balance_note"] = "consumption requires longer tracking"
        else:
            metrics["daily_yield_wh"] = sol_yield

        # ── 6. Cell Balance Score (per LiTime) ───────────────────────
        for i, (lt_data, connected) in enumerate(zip(litime_data, litime_connected)):
            battery_name = f"litime_{i}"
            delta = lt_data.get("cell_delta_mv")
            if delta is not None and connected:
                if battery_name not in self._last_cell_deltas:
                    self._last_cell_deltas[battery_name] = []
                self._last_cell_deltas[battery_name].append(delta)
                # Keep last 100 readings
                if len(self._last_cell_deltas[battery_name]) > 100:
                    self._last_cell_deltas[battery_name] = self._last_cell_deltas[battery_name][-100:]

                deltas = self._last_cell_deltas[battery_name]
                metrics[f"{battery_name}_cell_delta_avg_mv"] = round(
                    sum(deltas) / len(deltas), 1
                )
                metrics[f"{battery_name}_cell_delta_min_mv"] = round(min(deltas), 1)
                metrics[f"{battery_name}_cell_delta_max_mv"] = round(max(deltas), 1)

                # Balance health: <5mV = excellent, <15mV = good, <30mV = fair, >30mV = poor
                if delta < 5:
                    metrics[f"{battery_name}_balance_health"] = "excellent"
                elif delta < 15:
                    metrics[f"{battery_name}_balance_health"] = "good"
                elif delta < 30:
                    metrics[f"{battery_name}_balance_health"] = "fair"
                else:
                    metrics[f"{battery_name}_balance_health"] = "poor"

        return metrics

    def _compute_pack_metrics(
        self, litime_data: list[dict], connected: list[bool]
    ) -> dict:
        """Compute combined metrics across all LiTime batteries."""
        result = {}

        connected_data = [
            d for d, c in zip(litime_data, connected) if c and d
        ]

        if not connected_data:
            result["pack_soc_pct"] = None
            result["pack_voltage"] = None
            result["pack_current"] = None
            result["pack_power"] = None
            result["pack_remaining_ah"] = None
            result["pack_full_ah"] = None
            result["pack_imbalance_mv"] = None
            result["pack_batteries_connected"] = 0
            return result

        # Weighted average SOC by capacity
        total_full = sum(d.get("full_ah", 0) for d in connected_data)
        if total_full > 0:
            weighted_soc = sum(
                d.get("soc", 0) * d.get("full_ah", 0) for d in connected_data
            ) / total_full
            result["pack_soc_pct"] = round(weighted_soc, 1)
        else:
            socs = [d.get("soc") for d in connected_data if d.get("soc") is not None]
            result["pack_soc_pct"] = round(sum(socs) / len(socs), 1) if socs else None

        # Pack voltage (average — batteries are in parallel)
        voltages = [d.get("voltage") for d in connected_data if d.get("voltage") is not None]
        result["pack_voltage"] = round(sum(voltages) / len(voltages), 2) if voltages else None

        # Pack current (sum — parallel batteries)
        currents = [d.get("current") for d in connected_data if d.get("current") is not None]
        result["pack_current"] = round(sum(currents), 2) if currents else None

        # Pack power (sum)
        powers = [d.get("power") for d in connected_data if d.get("power") is not None]
        result["pack_power"] = round(sum(powers), 1) if powers else None

        # Pack capacity
        remaining = [d.get("remaining_ah") for d in connected_data if d.get("remaining_ah") is not None]
        full = [d.get("full_ah") for d in connected_data if d.get("full_ah") is not None]
        result["pack_remaining_ah"] = round(sum(remaining), 1) if remaining else None
        result["pack_full_ah"] = round(sum(full), 1) if full else None

        # Pack imbalance: max voltage difference between batteries (in mV)
        if len(voltages) >= 2:
            result["pack_imbalance_mv"] = round((max(voltages) - min(voltages)) * 1000, 1)
        else:
            result["pack_imbalance_mv"] = None

        result["pack_batteries_connected"] = len(connected_data)

        # Per-battery SOC spread
        socs = [d.get("soc") for d in connected_data if d.get("soc") is not None]
        if len(socs) >= 2:
            result["pack_soc_spread_pct"] = round(max(socs) - min(socs), 1)
        else:
            result["pack_soc_spread_pct"] = None

        return result
