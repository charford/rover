#!/usr/bin/env node
/// <reference types="react" />

import React, { useEffect, useState } from 'react';
import { render, Text, Box, useInput } from 'ink';
import { StatusHeader } from './components/index.js';
import { LivePage } from './pages/LivePage.js';
import { TrendsPage } from './pages/TrendsPage.js';

interface RoverDashboardState {
  connected: boolean;
  deviceStates: Record<string, any>;
  lastUpdate: number;
  error?: string;
}

type View = 'live' | 'trends';

const App = () => {
  const [state, setState] = useState<RoverDashboardState>({
    connected: false,
    deviceStates: {},
    lastUpdate: Date.now(),
  });

  const [currentView, setCurrentView] = useState<View>('live');

  const [terminalWidth, setTerminalWidth] = useState(
    process.stdout.columns || 80
  );

  // ---- WebSocket connection -------------------------------------------------
  useEffect(() => {
    let ws: WebSocket;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let cancelled = false;

    const connect = () => {
      ws = new WebSocket('ws://localhost:8080/ws');

      ws.onopen = () => {
        setState((prev: RoverDashboardState) => ({
          ...prev,
          connected: true,
          error: undefined,
        }));
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.type === 'update') {
            setState((prev: RoverDashboardState) => ({
              ...prev,
              deviceStates: {
                ...prev.deviceStates,
                [data.device]: data.state,
              },
              lastUpdate: Date.now(),
            }));
          }
        } catch (e) {
          console.warn('Failed to parse WS message', e);
        }
      };

      ws.onerror = () => {
        setState((prev: RoverDashboardState) => ({
          ...prev,
          connected: false,
          error: 'WebSocket error',
        }));
      };

      ws.onclose = () => {
        setState((prev: RoverDashboardState) => ({
          ...prev,
          connected: false,
          error: undefined,
        }));
        if (!cancelled) {
          reconnectTimer = setTimeout(connect, 3000);
        }
      };
    };

    connect();

    return () => {
      cancelled = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      ws.close();
    };
  }, []);

  // Handle terminal resize
  useEffect(() => {
    const handleResize = () => {
      setTerminalWidth(process.stdout.columns || 80);
    };

    process.stdout.on('resize', handleResize);
    return () => {
      process.stdout.off('resize', handleResize);
    };
  }, []);

  // Handle keyboard input for view switching
  useInput((input) => {
    if (input === 'l' || input === 'L') {
      setCurrentView('live');
    } else if (input === 't' || input === 'T') {
      setCurrentView('trends');
    } else if (input === '1') {
      setCurrentView('live');
    } else if (input === '2') {
      setCurrentView('trends');
    }
  }, { isActive: true });

  // Calculate responsive grid
  const minPanelWidth = 38;
  const colsPerRow = Math.max(1, Math.floor((terminalWidth - 4) / (minPanelWidth + 2)));
  const panelWidth = Math.floor((terminalWidth - 4) / colsPerRow) - 2;

  // Render content based on view
  const renderContent = () => {
    if (state.error) {
      return (
        <Box flexDirection="column">
          <Text color="red">Connection Error: {state.error}</Text>
          <Text color="dim">Press Ctrl+C to exit</Text>
        </Box>
      );
    }

    if (currentView === 'live') {
      return (
        <LivePage
          deviceStates={state.deviceStates}
          terminalWidth={terminalWidth}
          colsPerRow={colsPerRow}
          panelWidth={panelWidth}
        />
      );
    } else {
      return <TrendsPage terminalWidth={terminalWidth} />;
    }
  };

  return (
    <Box flexDirection="column" paddingX={1} paddingY={0}>
      <StatusHeader
        connected={state.connected}
        lastUpdate={state.lastUpdate}
        currentView={currentView}
        terminalWidth={terminalWidth}
      />
      {renderContent()}
      <Text color="dim">Press Ctrl+C to exit • L/T to switch views</Text>
    </Box>
  );
};

// ---- Render the app --------------------------------------------------------
render(<App />);
