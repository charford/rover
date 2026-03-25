import React from 'react';
import { Box, Text } from 'ink';

interface MetricPanelProps {
  label: string;
  value?: string | number;
  unit?: string;
  subValue?: string;
  color?: string;
  width?: number;
  children?: React.ReactNode;
}

export const MetricPanel: React.FC<MetricPanelProps> = ({
  label,
  value,
  unit = '',
  subValue,
  color = 'white',
  width = 40,
  children,
}) => {
  return (
    <Box
      width={width}
      marginRight={2}
      marginBottom={1}
      flexDirection="column"
      borderStyle="round"
      borderColor="cyan"
      paddingX={1}
      paddingY={0}
    >
      <Text color="cyan" dimColor>
        {label}
      </Text>
      {children ? (
        children
      ) : (
        <Box>
          <Text color={color} bold>
            {value}
            {unit && <Text>{unit}</Text>}
          </Text>
          {subValue && <Text dimColor> {subValue}</Text>}
        </Box>
      )}
    </Box>
  );
};
