import React from 'react';
import { Text, Box } from 'ink';

interface StatusHeaderProps {
  connected: boolean;
  lastUpdate: number;
  currentView: 'live' | 'trends';
  terminalWidth?: number;
}

export const StatusHeader: React.FC<StatusHeaderProps> = ({
  connected,
  lastUpdate,
  currentView,
  terminalWidth = 80,
}) => {
  const statusColor = connected ? 'green' : 'yellow';
  const statusIcon = connected ? '●' : '○';
  const statusText = connected ? 'CONNECTED' : 'CONNECTING';
  const updateTime = new Date(lastUpdate).toLocaleTimeString();

  return (
    <Box flexDirection="column" marginBottom={2}>
      <Box>
        <Text color={statusColor} bold>
          {statusIcon} {statusText}
        </Text>
        <Text dimColor> • Last update: {updateTime}</Text>
      </Box>
      <Box>
        <Text
          color={currentView === 'live' ? 'cyan' : 'dim'}
          bold={currentView === 'live'}
        >
          [L] LIVE
        </Text>
        <Text dimColor>  </Text>
        <Text
          color={currentView === 'trends' ? 'cyan' : 'dim'}
          bold={currentView === 'trends'}
        >
          [T] TRENDS
        </Text>
      </Box>
      <Box>
        <Text dimColor>{'─'.repeat(terminalWidth - 2)}</Text>
      </Box>
    </Box>
  );
};
