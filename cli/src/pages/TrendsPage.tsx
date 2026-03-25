import React, { useEffect, useState } from 'react';
import { Box, Text } from 'ink';
import { createLineChart, createSparkline } from '../utils/charts.js';

interface DailySummary {
  day: string;
  samples: number;
  min_v?: number;
  max_v?: number;
  avg_v?: number;
  soc_start?: number;
  soc_end?: number;
  max_sw?: number;
  min_temp_f?: number;
  max_temp_f?: number;
  avg_humidity?: number;
  [key: string]: any;
}

interface TodaySample {
  ts: number;
  src?: string;
  v?: number;
  i?: number;
  soc?: number;
  p?: number;
  temp_f?: number;
  humidity?: number;
  cell_temp_c?: number;
  mosfet_temp_c?: number;
  [key: string]: any;
}

interface TrendsPageProps {
  terminalWidth: number;
}

export const TrendsPage: React.FC<TrendsPageProps> = ({ terminalWidth }) => {
  const minChartWidth = 40;
  const colsPerRow = Math.max(1, Math.floor((terminalWidth - 4) / (minChartWidth + 2)));
  const chartWidth = Math.floor((terminalWidth - 4) / colsPerRow) - 2;
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [summaries, setSummaries] = useState<DailySummary[]>([]);
  const [todaySamples, setTodaySamples] = useState<TodaySample[]>([]);

  useEffect(() => {
    const loadTrends = async () => {
      try {
        setLoading(true);
        const [summRes, todayRes] = await Promise.all([
          fetch('http://localhost:8080/api/history?days=7'),
          fetch('http://localhost:8080/api/history/today?max_points=500'),
        ]);

        if (!summRes.ok || !todayRes.ok) throw new Error('API error');

        const summ = await summRes.json();
        const today = await todayRes.json();

        setSummaries(summ);
        setTodaySamples(today);
        setError(null);
      } catch (err) {
        setError(`Failed to load trends: ${err}`);
      } finally {
        setLoading(false);
      }
    };

    loadTrends();
    const interval = setInterval(loadTrends, 60_000);
    return () => clearInterval(interval);
  }, []);

  if (loading) {
    return <Text color="dim">Loading trends...</Text>;
  }

  if (error) {
    return <Text color="red">{error}</Text>;
  }

  if (summaries.length === 0 && todaySamples.length === 0) {
    return <Text color="dim">No history data available yet</Text>;
  }

  const chartHeight = 5;

  return (
    <Box flexDirection="column">
      {/* 7-Day History Table */}
      {summaries.length > 0 && (
        <>
          <Text color="cyan" bold>
            7-DAY HISTORY
          </Text>
          {renderHistoryTable(summaries, terminalWidth)}
          <Text>{''}</Text>
        </>
      )}

      {/* All Charts in Single Grid */}
      {todaySamples.length > 0 && (
        <>
          <Text color="cyan" bold>
            TRENDS
          </Text>
          {renderAllChartsGrid(todaySamples, chartWidth, chartHeight, colsPerRow)}
        </>
      )}
    </Box>
  );
};

function renderHistoryTable(summaries: DailySummary[], terminalWidth: number) {
  const hasSolarSummary = summaries.some((s) => s.max_sw != null);
  const hasTempSummary = summaries.some((s) => s.max_temp_f != null);

  // Variable-width columns: V MIN, V MAX, V AVG, SOC ST, SOC END + optional solar/temp
  const varColCount = 5 + (hasSolarSummary ? 1 : 0) + (hasTempSummary ? 2 : 0);
  // DAY col is fixed 5 chars, W (weather emoji) is ~3 chars wide
  const fixedWidth = 5 + 3;
  const colWidth = Math.floor((terminalWidth - fixedWidth) / varColCount);

  // Build header row as simple string-based layout
  const headerLine = [
    'DAY'.padEnd(5),
    'V MIN'.padEnd(colWidth),
    'V MAX'.padEnd(colWidth),
    'V AVG'.padEnd(colWidth),
    'SOC ST'.padEnd(colWidth),
    'SOC END'.padEnd(colWidth),
    ...(hasSolarSummary ? ['SOL MAX'.padEnd(colWidth)] : []),
    ...(hasTempSummary ? ['TEMP'.padEnd(colWidth), 'HUM'.padEnd(colWidth)] : []),
    'W'.padEnd(2)
  ].join('');

  const dividerLine = '─'.repeat(Math.min(headerLine.length, terminalWidth - 2));

  // Build data rows
  const dataLines = summaries.map((s) => {
    const weatherIcon = getWeatherIcon(s.max_sw);
    const tempRange =
      s.min_temp_f != null && s.max_temp_f != null
        ? `${s.min_temp_f.toFixed(0)}–${s.max_temp_f.toFixed(0)}°F`
        : '—';
    const humidity =
      s.avg_humidity != null ? `${s.avg_humidity.toFixed(0)}%` : '—';

    return [
      (s.day.slice(5) || '').padEnd(5),
      (s.min_v != null ? s.min_v.toFixed(2) : '—').padEnd(colWidth),
      (s.max_v != null ? s.max_v.toFixed(2) : '—').padEnd(colWidth),
      (s.avg_v != null ? s.avg_v.toFixed(2) : '—').padEnd(colWidth),
      (s.soc_start != null ? `${s.soc_start.toFixed(0)}%` : '—').padEnd(colWidth),
      (s.soc_end != null ? `${s.soc_end.toFixed(0)}%` : '—').padEnd(colWidth),
      ...(hasSolarSummary ? [(s.max_sw != null ? s.max_sw.toFixed(0) + 'W' : '—').padEnd(colWidth)] : []),
      ...(hasTempSummary ? [tempRange.padEnd(colWidth), humidity.padEnd(colWidth)] : []),
      weatherIcon
    ].join('');
  });

  return (
    <Box flexDirection="column">
      <Text bold>{headerLine}</Text>
      <Text dimColor>{dividerLine}</Text>
      {dataLines.map((line, idx) => (
        <Text key={idx}>{line}</Text>
      ))}
    </Box>
  );
}

function renderChart(
  label: string,
  samples: TodaySample[],
  key: string,
  unit: string,
  width: number,
  height: number
) {
  const values = samples
    .map((s: any) => s[key])
    .filter((v) => v != null);

  if (values.length === 0) return null;

  const minVal = Math.min(...values);
  const maxVal = Math.max(...values);

  const lines = createLineChart(
    samples
      .filter((s: any) => s[key] != null)
      .map((s: any) => ({ label: '', value: s[key] })),
    width,
    height
  );

  return (
    <Box flexDirection="column" marginBottom={1}>
      <Text dimColor>
        {label} ({minVal.toFixed(1)}-{maxVal.toFixed(1)}{unit})
      </Text>
      {lines.map((line, idx) => (
        <Text key={idx} color="cyan">
          {line}
        </Text>
      ))}
    </Box>
  );
}

function renderAllChartsGrid(
  samples: TodaySample[],
  chartWidth: number,
  chartHeight: number,
  colsPerRow: number
) {
  // Collect all unique chart definitions
  const allCharts: Array<{ label: string; key: string; unit: string }> = [];

  // Environment charts
  if (samples.some((s) => s.temp_f != null)) {
    allCharts.push({ label: 'ENVIRONMENT: TEMPERATURE', key: 'temp_f', unit: '°F' });
  }
  if (samples.some((s) => s.humidity != null)) {
    allCharts.push({ label: 'ENVIRONMENT: HUMIDITY', key: 'humidity', unit: '%' });
  }

  // Power system charts
  if (samples.some((s) => s.v != null)) {
    allCharts.push({ label: 'SYSTEM: VOLTAGE', key: 'v', unit: 'V' });
  }
  if (samples.some((s) => s.i != null)) {
    allCharts.push({ label: 'SYSTEM: CURRENT', key: 'i', unit: 'A' });
  }
  if (samples.some((s) => s.soc != null && !s.src?.includes('LiTime'))) {
    allCharts.push({ label: 'SYSTEM: STATE OF CHARGE', key: 'soc', unit: '%' });
  }
  if (samples.some((s) => s.sw != null)) {
    allCharts.push({ label: 'SYSTEM: SOLAR POWER', key: 'sw', unit: 'W' });
  }

  // Per-battery charts
  const sources = [
    ...new Set(
      samples
        .filter((s) => s.src && s.src.includes('LiTime'))
        .map((s) => s.src)
    ),
  ].sort((a: any, b: any) => {
    const numA = parseInt(a?.match?.(/LiTime Battery (\d+)/)?.[1] || '0', 10);
    const numB = parseInt(b?.match?.(/LiTime Battery (\d+)/)?.[1] || '0', 10);
    return numA - numB;
  });

  sources.forEach((src: any) => {
    const srcSamples = samples.filter((s) => s.src === src);
    const shortName = src.replace('LiTime Battery ', 'LITIME ').toUpperCase();

    if (srcSamples.some((s) => s.soc != null)) {
      allCharts.push({ label: `${shortName}: SOC`, key: 'soc', unit: '%' });
    }
    if (srcSamples.some((s) => s.v != null)) {
      allCharts.push({ label: `${shortName}: VOLTAGE`, key: 'v', unit: 'V' });
    }
    if (srcSamples.some((s) => s.cell_temp_c != null)) {
      allCharts.push({
        label: `${shortName}: CELL TEMP`,
        key: 'cell_temp_c',
        unit: '°C',
      });
    }
    if (srcSamples.some((s) => s.mosfet_temp_c != null)) {
      allCharts.push({
        label: `${shortName}: MOSFET TEMP`,
        key: 'mosfet_temp_c',
        unit: '°C',
      });
    }
  });

  // Render all charts in 2-column grid
  const validCharts = allCharts.filter((chart) =>
    samples.some((s: any) => s[chart.key] != null)
  );

  const rows = [];
  for (let i = 0; i < validCharts.length; i += colsPerRow) {
    const rowCharts = validCharts.slice(i, i + colsPerRow);
    rows.push(
      <Box key={`row-${i}`} marginBottom={1}>
        {rowCharts.map((chart, idx) => (
          <Box key={`${i}-${idx}`} width={chartWidth + 2} marginRight={2}>
            {renderChart(chart.label, samples, chart.key, chart.unit, chartWidth, chartHeight)}
          </Box>
        ))}
      </Box>
    );
  }
  return <>{rows}</>;
}


function getWeatherIcon(maxSolarWatts?: number): string {
  if (maxSolarWatts == null) return '❓';
  if (maxSolarWatts >= 800) return '☀️';
  if (maxSolarWatts >= 400) return '⛅';
  if (maxSolarWatts >= 100) return '☁️';
  return '🌧️';
}
