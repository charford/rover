import React from 'react';
import { Text, Box } from 'ink';

interface EnhancedGaugeProps {
  label: string;
  value: number;
  max?: number;
  unit?: string;
  width?: number;
}

export const EnhancedGauge: React.FC<EnhancedGaugeProps> = ({
  label,
  value,
  max = 100,
  unit = '%',
  width = 14,
}) => {
  const percentage = Math.min(100, Math.max(0, (value / max) * 100));
  const filled = Math.round((percentage / 100) * width);
  const empty = width - filled;

  // Color based on percentage
  let barColor = 'white';
  let statusIcon = '◐';

  if (percentage >= 80) {
    barColor = 'green';
    statusIcon = '●';
  } else if (percentage >= 50) {
    barColor = 'cyan';
    statusIcon = '◐';
  } else if (percentage >= 20) {
    barColor = 'yellow';
    statusIcon = '◑';
  } else {
    barColor = 'red';
    statusIcon = '○';
  }

  const bar = '█'.repeat(filled) + '░'.repeat(empty);

  return (
    <Box flexDirection="column" marginBottom={1}>
      <Text dimColor>{label}</Text>
      <Box>
        <Text color={barColor}>{statusIcon}</Text>
        <Text color={barColor}> [{bar}] </Text>
        <Text color={barColor} bold>
          {percentage.toFixed(0)}
          {unit}
        </Text>
      </Box>
    </Box>
  );
};
