import React from 'react';
import { Text, Box, Spacer } from 'ink';

interface StatRowProps {
  label: string;
  value: string | number;
  unit?: string;
  color?: string;
}

export const StatRow: React.FC<StatRowProps> = ({
  label,
  value,
  unit = '',
  color = 'white',
}) => {
  return (
    <Box marginBottom={0}>
      <Text dimColor>{label}</Text>
      <Spacer />
      <Text color={color}>
        {value}
        {unit}
      </Text>
    </Box>
  );
};
