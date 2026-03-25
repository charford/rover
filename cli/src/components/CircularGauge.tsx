import React from 'react';
import { Text, Box } from 'ink';

interface CircularGaugeProps {
  label: string;
  value: number;
  max?: number;
  unit?: string;
  color?: string;
}

export const CircularGauge: React.FC<CircularGaugeProps> = ({
  label,
  value,
  max = 100,
  unit = '%',
  color = 'cyan',
}) => {
  const percentage = Math.min(100, Math.max(0, (value / max) * 100));

  // Determine color based on percentage
  let gaugeColor = color;
  if (percentage >= 80) gaugeColor = 'green';
  else if (percentage >= 50) gaugeColor = 'cyan';
  else if (percentage >= 20) gaugeColor = 'yellow';
  else gaugeColor = 'red';

  // Create a circular gauge using Unicode blocks
  // 8 segments for a rough circle
  const segments = ['⠀', '⠁', '⠃', '⠇', '⠋', '⠟', '⠿', '⡿'];
  const filledSegments = Math.round((percentage / 100) * 8);
  const gaugeChar = segments[filledSegments] || '⠿';

  const displayValue = percentage.toFixed(0);

  return (
    <Box flexDirection="column" marginBottom={1}>
      <Text dimColor>{label}</Text>
      <Box>
        <Text color={gaugeColor} bold>
          {gaugeChar} {displayValue}
          {unit}
        </Text>
      </Box>
    </Box>
  );
};
