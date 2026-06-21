import type { MemoryRecallItem } from "../types";

export function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
}

export function asRecordArray(value: unknown): Array<Record<string, unknown>> {
  return Array.isArray(value) ? value.map(asRecord) : [];
}

export function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.map(String) : [];
}

export function numberText(value: unknown, digits = 2) {
  return typeof value === "number" ? value.toFixed(digits) : "n/a";
}

export function memoryItemId(item: MemoryRecallItem): string {
  return String(item.memory_id ?? item.node_id ?? "");
}

export function canGovernMemoryItem(item: MemoryRecallItem): boolean {
  const id = memoryItemId(item);
  return Boolean(id) && item.scope !== "working" && !id.startsWith("working_") && item.mock !== true;
}
