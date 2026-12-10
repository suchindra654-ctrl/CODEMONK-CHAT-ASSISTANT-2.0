function cleanText(value) {
  return String(value ?? "")
    .replace(/₹/g, "INR ")
    .replace(/[“”]/g, '"')
    .replace(/[‘’]/g, "'")
    .replace(/[–—]/g, "-")
    .replace(/→/g, "->")
    .replace(/```(?:sql)?/gi, "")
    .replace(/\*\*/g, "")
    .replace(/`/g, "")
    .replace(/^#{1,6}\s*/gm, "")
    .replace(/\[([^\]]+)\]\([^\)]+\)/g, "$1")
    .replace(/^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*$/gm, "")
    .replace(/^\s*\|/gm, "")
    .replace(/\|\s*$/gm, "")
    .replace(/\s*\|\s*/g, "    |    ")
    .replace(/[^\x20-\x7E\n\r\t]/g, "");
}

function escapePdf(text) {
  return text.replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)");
}

function wrapLine(line, width = 94) {
  const words = line.split(/\s+/);
  const result = [];
  let current = "";
  for (const word of words) {
    if (!word) continue;
    if (current && `${current} ${word}`.length > width) {
      result.push(current);
      current = word;
    } else {
      current = current ? `${current} ${word}` : word;
    }
  }
  result.push(current);
  return result;
}

function messageLines(message) {
  const lines = [];
  const role = message.role === "user" ? "YOU" : "CODEMONK";
  const time = message.timestamp ? new Date(message.timestamp).toLocaleString() : "";
  lines.push(`${role}${time ? `  |  ${time}` : ""}`);
  const content = cleanText(message.content).replace(/\r/g, "");
  for (const line of content.split("\n")) lines.push(...wrapLine(line));
  for (const citation of message.citations || []) {
    if (citation.source) lines.push(...wrapLine(`Source: ${cleanText(citation.source)}`));
    if (citation.tables?.length) lines.push(...wrapLine(`Tables: ${citation.tables.join(", ")}`));
  }
  if (message.sql_query) {
    lines.push("SQL query:");
    for (const line of cleanText(message.sql_query).split("\n")) lines.push(...wrapLine(line, 90));
  }
  lines.push("");
  return lines;
}

function conversationPages(messages, chatId) {
  const firstPage = [
    "CODEMONK 2.0 - Conversation export",
    `Exported: ${new Date().toLocaleString()}`,
    `Conversation: ${chatId}`,
    "",
  ];
  const pages = [firstPage];
  let index = 0;
  while (index < messages.length) {
    const turn = [messages[index]];
    if (messages[index].role === "user" && messages[index + 1]?.role === "assistant") {
      turn.push(messages[index + 1]);
      index += 1;
    }
    const block = turn.flatMap(messageLines);
    const current = pages[pages.length - 1];
    if (current.length > 4 && current.length + block.length > 50) pages.push([]);
    pages[pages.length - 1].push(...block);
    index += 1;
  }
  return pages;
}

export function createConversationPdf(messages, chatId) {
  const pageLines = conversationPages(messages, chatId);
  if (!messages.length) pageLines[0].push("No messages to export.");

  const objectCount = 3 + pageLines.length * 2;
  const objects = new Array(objectCount + 1);
  objects[1] = "<< /Type /Catalog /Pages 2 0 R >>";
  const pageRefs = pageLines.map((_, index) => `${4 + index * 2} 0 R`).join(" ");
  objects[2] = `<< /Type /Pages /Kids [${pageRefs}] /Count ${pageLines.length} >>`;
  objects[3] = "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>";

  pageLines.forEach((lines, index) => {
    const pageObject = 4 + index * 2;
    const contentObject = pageObject + 1;
    const commands = ["BT", "/F1 9 Tf", "48 748 Td", "13 TL"];
    for (const line of lines) commands.push(`(${escapePdf(line)}) Tj`, "T*");
    commands.push("ET");
    const stream = commands.join("\n");
    objects[pageObject] = `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents ${contentObject} 0 R >>`;
    objects[contentObject] = `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`;
  });

  let pdf = "%PDF-1.4\n";
  const offsets = new Array(objectCount + 1).fill(0);
  for (let index = 1; index <= objectCount; index += 1) {
    offsets[index] = pdf.length;
    pdf += `${index} 0 obj\n${objects[index]}\nendobj\n`;
  }
  const xrefOffset = pdf.length;
  pdf += `xref\n0 ${objectCount + 1}\n0000000000 65535 f \n`;
  for (let index = 1; index <= objectCount; index += 1) {
    pdf += `${String(offsets[index]).padStart(10, "0")} 00000 n \n`;
  }
  pdf += `trailer\n<< /Size ${objectCount + 1} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF`;
  return new Blob([pdf], { type: "application/pdf" });
}
