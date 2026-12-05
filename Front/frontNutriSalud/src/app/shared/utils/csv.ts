export type CsvValue = string | number | boolean | null | undefined;

export function serializeCsv(rows: readonly (readonly CsvValue[])[]): string {
  return rows
    .map((row) =>
      row
        .map((cell) => {
          let value = cell == null ? '' : String(cell);
          if (typeof cell === 'string' && /^[\t\r ]*[=+\-@]/.test(value)) {
            value = `'${value}`;
          }
          return `"${value.replaceAll('"', '""')}"`;
        })
        .join(','),
    )
    .join('\r\n');
}

export function downloadCsv(filename: string, rows: readonly (readonly CsvValue[])[]): void {
  const blob = new Blob([`\uFEFF${serializeCsv(rows)}`], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}
