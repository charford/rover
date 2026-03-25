import React from 'react';
import { Box, Text } from 'ink';
import { MetricPanel, EnhancedGauge } from '../components/index.js';

interface LivePageProps {
  deviceStates: Record<string, any>;
  terminalWidth: number;
  colsPerRow: number;
  panelWidth: number;
}

interface ExtractedMetrics {
  deviceName: string;
  soc?: number;
  voltage?: number;
  current?: number;
  power?: number;
  autonomy?: number;
  solarPower?: number;
  solarEfficiency?: number;
  yieldToday?: number;
  solarCurrent?: number;
  remaining?: number;
  capacity?: number;
  cells?: number;
  cellMinV?: number;
  cellMaxV?: number;
  cellDelta?: number;
  cellTemp?: number;
  mosfetTemp?: number;
  cycles?: number;
  soh?: number;
}

export const LivePage: React.FC<LivePageProps> = ({
  deviceStates,
  terminalWidth,
  colsPerRow,
  panelWidth,
}) => {
  const getSOCColor = (soc: number): string => {
    if (soc >= 80) return 'green';
    if (soc >= 50) return 'cyan';
    if (soc >= 20) return 'yellow';
    return 'red';
  };

  const getPowerColor = (power: number): string => {
    if (Math.abs(power) < 1) return 'white';
    if (power > 0) return 'green';
    return 'yellow';
  };

  const getVoltageColor = (voltage: number): string => {
    if (voltage > 27) return 'green';
    if (voltage > 25.5) return 'cyan';
    if (voltage > 24) return 'yellow';
    return 'red';
  };

  const getCurrentColor = (current: number): string => {
    const abs = Math.abs(current);
    if (abs < 5) return 'cyan';
    if (abs < 20) return 'yellow';
    return 'red';
  };

  const formatPower = (power: number): string => {
    if (Math.abs(power) < 1) return 'Idle';
    if (power > 0) return `↑ ${Math.abs(power).toFixed(0)}W`;
    return `↓ ${Math.abs(power).toFixed(0)}W`;
  };

  const extractMetrics = (): ExtractedMetrics[] => {
    const allMetrics: ExtractedMetrics[] = [];

    Object.entries(deviceStates).forEach(([deviceName, dev]: [string, unknown]) => {
      const d = (dev as any)?.data ?? (dev as any);
      const metrics: ExtractedMetrics = { deviceName };

      metrics.soc = d.soc ?? d.pack_soc_pct;
      metrics.voltage = d.voltage ?? d.pack_voltage;
      metrics.current = d.current ?? d.pack_current;
      metrics.power = d.power ?? d.pack_power;

      metrics.autonomy = d.autonomy_hours;
      metrics.solarPower = d.solar_w;
      metrics.solarEfficiency = d.solar_efficiency_pct;
      metrics.yieldToday = d.yield_wh;
      metrics.solarCurrent = d.solar_i;

      metrics.remaining = d.remaining_ah;
      metrics.capacity = d.capacity_ah;
      metrics.cells = d.cell_count;
      metrics.cellMinV = d.cell_min_v;
      metrics.cellMaxV = d.cell_max_v;
      metrics.cellDelta = d.cell_delta_mv;
      metrics.cellTemp = d.cell_temp_c;
      metrics.mosfetTemp = d.mosfet_temp_c;
      metrics.cycles = d.cycles;
      metrics.soh = d.soh_pct;

      allMetrics.push(metrics);
    });

    return allMetrics;
  };

  const metrics = extractMetrics();

  if (metrics.length === 0) {
    return <Text color="dim">Waiting for device data...</Text>;
  }

  const panels: React.ReactNode[] = [];

  metrics.forEach((m) => {
    if (m.soc != null) {
      panels.push(
        <MetricPanel
          key={`${m.deviceName}-soc`}
          label={`${m.deviceName} - STATE OF CHARGE`}
          color={getSOCColor(m.soc)}
          width={panelWidth}
        >
          <EnhancedGauge
            label=""
            value={m.soc}
            max={100}
            unit="%"
            width={10}
          />
        </MetricPanel>
      );
    }

    if (m.voltage != null) {
      panels.push(
        <MetricPanel
          key={`${m.deviceName}-voltage`}
          label={`${m.deviceName} - VOLTAGE`}
          value={m.voltage.toFixed(1)}
          unit="V"
          color={getVoltageColor(m.voltage)}
          width={panelWidth}
        />
      );
    }

    if (m.current != null) {
      panels.push(
        <MetricPanel
          key={`${m.deviceName}-current`}
          label={`${m.deviceName} - CURRENT`}
          value={m.current.toFixed(2)}
          unit="A"
          color={getCurrentColor(m.current)}
          width={panelWidth}
        />
      );
    }

    if (m.power != null) {
      panels.push(
        <MetricPanel
          key={`${m.deviceName}-power`}
          label={`${m.deviceName} - POWER`}
          value={formatPower(m.power)}
          color={getPowerColor(m.power)}
          width={panelWidth}
        />
      );
    }

    if (m.autonomy != null) {
      panels.push(
        <MetricPanel
          key={`${m.deviceName}-autonomy`}
          label={`${m.deviceName} - AUTONOMY`}
          value={m.autonomy.toFixed(1)}
          unit="h"
          color="cyan"
          width={panelWidth}
        />
      );
    }

    if (m.solarPower != null) {
      panels.push(
        <MetricPanel
          key={`${m.deviceName}-solar-power`}
          label="SOLAR POWER"
          value={m.solarPower.toFixed(0)}
          unit="W"
          color="yellow"
          width={panelWidth}
        />
      );
    }

    if (m.solarEfficiency != null) {
      panels.push(
        <MetricPanel
          key={`${m.deviceName}-solar-eff`}
          label="SOLAR EFFICIENCY"
          value={m.solarEfficiency.toFixed(0)}
          unit="%"
          color="cyan"
          width={panelWidth}
        />
      );
    }

    if (m.yieldToday != null) {
      const kWh = (m.yieldToday / 1000).toFixed(2);
      panels.push(
        <MetricPanel
          key={`${m.deviceName}-yield`}
          label="YIELD TODAY"
          value={kWh}
          unit="kWh"
          color="green"
          width={panelWidth}
        />
      );
    }

    if (m.remaining != null && m.capacity != null) {
      panels.push(
        <MetricPanel
          key={`${m.deviceName}-remaining`}
          label={`${m.deviceName} - REMAINING`}
          value={m.remaining.toFixed(1)}
          unit={`Ah / ${m.capacity.toFixed(1)}Ah`}
          color="cyan"
          width={panelWidth}
        />
      );
    }

    if (m.cells != null) {
      const cellRange =
        m.cellMinV != null && m.cellMaxV != null
          ? `${m.cellMinV.toFixed(3)}–${m.cellMaxV.toFixed(3)}V`
          : '—';
      const cellDeltaStr =
        m.cellDelta != null ? `Δ${m.cellDelta.toFixed(1)}mV` : '';
      panels.push(
        <MetricPanel
          key={`${m.deviceName}-cells`}
          label={`${m.deviceName} - CELLS`}
          value={m.cells}
          subValue={`${cellRange} ${cellDeltaStr}`}
          color="cyan"
          width={panelWidth}
        />
      );
    }

    if (m.cellTemp != null || m.mosfetTemp != null) {
      const tempVal = m.cellTemp ?? 0;
      const mosfetStr =
        m.mosfetTemp != null ? `MOSFET ${m.mosfetTemp}°C` : '—';
      panels.push(
        <MetricPanel
          key={`${m.deviceName}-temp`}
          label={`${m.deviceName} - TEMPERATURE`}
          value={tempVal}
          unit="°C"
          subValue={mosfetStr}
          color={tempVal > 45 ? 'red' : tempVal > 35 ? 'yellow' : 'cyan'}
          width={panelWidth}
        />
      );
    }

    if (m.cycles != null || m.soh != null) {
      const sohStr = m.soh != null ? `SOH ${m.soh}%` : '—';
      panels.push(
        <MetricPanel
          key={`${m.deviceName}-cycles`}
          label={`${m.deviceName} - CYCLES`}
          value={m.cycles ?? '--'}
          subValue={sohStr}
          color="cyan"
          width={panelWidth}
        />
      );
    }
  });

  // Arrange in grid with dynamic column count
  if (colsPerRow === 1) {
    return <Box flexDirection="column">{panels}</Box>;
  }

  const rows = [];
  for (let i = 0; i < panels.length; i += colsPerRow) {
    const rowPanels = panels.slice(i, i + colsPerRow);
    rows.push(
      <Box key={`row-${i}`} marginBottom={1}>
        {rowPanels}
      </Box>
    );
  }
  return <>{rows}</>;
};
