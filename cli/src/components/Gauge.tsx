import React from 'react';
import { Text, Box } from 'ink';

interface GaugeProps {
  label: string;
  value: number;
  max?: number;
  unit?: string;
  width?: number;
  color?: string;
}

export const Gauge: React.FC<GaugeProps> = ({
  label,
  value,
  max = 100,
  unit = '%',
  width = 12,
  color = 'cyan',
}) => {
  const percentage = Math.min(100, Math.max(0, (value / max) * 100));
  const filled = Math.round((percentage / 100) * width);
  const empty = width - filled;

  // Color based on percentage
  let gaugeColor = color;
  if (percentage > 80) gaugeColor = 'green';
  else if (percentage > 50) gaugeColor = 'yellow';
  else if (percentage > 20) gaugeColor = 'yellow';
  else gaugeColor = 'red';

  const bar = '█'.repeat(filled) + '░'.repeat(empty);

  return (
    <Box flexDirection="column" marginBottom={1}>
      <Text dimColor>{label}</Text>
      <Box>
        <Text color={gaugeColor}>[{bar}]</Text>
        <Text color={gaugeColor}> {percentage.toFixed(0)}%</Text>
      </Box>
    </Box>
  );
};
