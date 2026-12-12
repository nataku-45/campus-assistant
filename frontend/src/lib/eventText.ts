/** Render imported VK mentions as plain text, keeping the author's label. */
export function eventText(text: string): string {
  return text.replace(/\[(?:https?:\/\/[^\s|\]]+|(?:club|id|public|event)\d+)\|([^\]\r\n]+)\]/gi, "$1");
}
