/**
 * Simple ASCII table renderer
 */

export interface TableColumn {
  key: string;
  label: string;
  width: number;
  align?: 'left' | 'right' | 'center';
}

export interface TableRow {
  [key: string]: string | number | null;
}

export const createTable = (columns: TableColumn[], rows: TableRow[]): string[] => {
  const lines: string[] = [];

  // Header
  let header = '';
  let divider = '';
  for (const col of columns) {
    const label = col.label.padEnd(col.width);
    header += label + ' ';
    divider += '─'.repeat(col.width) + ' ';
  }

  lines.push(header);
  lines.push(divider);

  // Rows
  for (const row of rows) {
    let line = '';
    for (const col of columns) {
      let val = row[col.key];
      if (val == null) val = '—';
      val = String(val);

      let aligned = val;
      if (col.align === 'right') {
        aligned = val.padStart(col.width);
      } else {
        aligned = val.padEnd(col.width);
      }
      line += aligned + ' ';
    }
    lines.push(line);
  }

  return lines;
};
