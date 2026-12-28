import type { ContractPreview } from "../types/task";

/** 合同工作表与内嵌印章；印章图片、所在单元格和尺寸均由后端从同一份 Excel 读取。 */
export function ContractSheet({ rows, stamp }: Pick<ContractPreview, "rows" | "stamp">) {
  return (
    <div className="it-contract-sheet" role="region" aria-label="合同工作表，可横向滚动">
      <table aria-label="采购合同正文">
        <tbody>
          {rows.map((cells, i) => (
            <tr key={i}>
              {cells.map((cell, j) => {
                const stamped = stamp?.row === i && stamp.cell === j;
                return (
                  <td
                    key={j}
                    rowSpan={cell.rowSpan}
                    colSpan={cell.colSpan}
                    className={stamped ? "it-contract-sheet__stamped" : undefined}
                  >
                    {cell.text}
                    {stamped && (
                      <img
                        src={stamp.image}
                        alt="需方印章"
                        width={stamp.width}
                        height={stamp.height}
                        style={{ left: stamp.left, top: stamp.top }}
                      />
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
