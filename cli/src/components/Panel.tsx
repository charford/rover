import React from 'react';
import { Box, Text } from 'ink';

interface PanelProps {
  title: string;
  children: React.ReactNode;
  width?: number;
}

export const Panel: React.FC<PanelProps> = ({ title, children, width = 40 }) => {
  // Simple border using text characters
  const innerWidth = width - 4; // Account for padding and borders
  const topBorder = '─'.repeat(innerWidth);
  const sideBorder = '│';

  return (
    <Box
      flexDirection="column"
      width={width}
      marginRight={2}
      marginBottom={1}
      borderStyle="round"
      borderColor="cyan"
      paddingX={1}
      paddingY={0}
    >
      <Box>
        <Text color="cyan">{title.toUpperCase()}</Text>
      </Box>
      <Box flexDirection="column">{children}</Box>
    </Box>
  );
};
