/**
 * ASCII line chart renderer for terminal displays
 */

interface ChartData {
  label: string;
  value: number;
}

export const createLineChart = (
  data: ChartData[],
  width: number = 50,
  height: number = 5
): string[] => {
  if (data.length === 0) return ['No data'];

  // Find min/max for scaling
  const values = data.map((d) => d.value).filter((v) => v != null);
  if (values.length === 0) return ['No data'];

  const minVal = Math.min(...values);
  const maxVal = Math.max(...values);
  const range = maxVal - minVal || 1;

  // Downsample data to fit width
  const step = Math.max(1, Math.ceil(data.length / width));
  const sampledData: ChartData[] = [];
  for (let i = 0; i < data.length; i += step) {
    sampledData.push(data[i]);
  }

  // Create normalized values (0-1)
  const normalized = sampledData.map((d) => {
    if (d.value == null) return 0;
    return (d.value - minVal) / range;
  });

  // Build chart lines
  const lines: string[] = [];

  for (let h = height - 1; h >= 0; h--) {
    const threshold = h / (height - 1);
    let line = '';

    for (let w = 0; w < normalized.length; w++) {
      const val = normalized[w];
      if (val >= threshold) {
        line += '█';
      } else if (val >= threshold - 0.33) {
        line += '▄';
      } else {
        line += ' ';
      }
    }

    lines.push(line);
  }

  // Add axis labels at bottom, left=min right=max
  const minStr = `min ${minVal.toFixed(1)}`;
  const maxStr = `max ${maxVal.toFixed(1)}`;
  lines.push(minStr + maxStr.padStart(width - minStr.length));

  return lines;
};

/**
 * Sparkline: compact single-line chart
 */
export const createSparkline = (data: number[]): string => {
  if (data.length === 0) return '—';

  const chars = ['▁', '▂', '▃', '▄', '▅', '▆', '▇', '█'];
  const minVal = Math.min(...data.filter((v) => v != null));
  const maxVal = Math.max(...data.filter((v) => v != null));
  const range = maxVal - minVal || 1;

  return data
    .map((v) => {
      if (v == null) return ' ';
      const normalized = (v - minVal) / range;
      const idx = Math.floor(normalized * (chars.length - 1));
      return chars[idx];
    })
    .join('');
};
