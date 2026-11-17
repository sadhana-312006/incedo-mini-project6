/** A structured table with optional highlighted (matched) rows. */
export default function TableView({ table, matchedRows = [], maxHeight = 320 }) {
  if (!table?.headers?.length) return null;
  const matched = new Set(matchedRows);
  return (
    <div className="table-wrap" style={{ maxHeight }}>
      <table className="data">
        <thead>
          <tr>{table.headers.map((h, i) => <th key={i}>{h}</th>)}</tr>
        </thead>
        <tbody>
          {table.rows.map((row, i) => (
            <tr key={i} className={matched.has(i) ? "marked" : ""}>
              {row.map((cell, j) => <td key={j}>{cell}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
