import type { GraphNode } from "./types";

export function mapLink(type: GraphNode["node_type"], id: number) {
  return `/ecosystem?focusType=${type}&focusId=${id}`;
}

export function sharedLink(topic: string, other: string) {
  return `/topics/${encodeURIComponent(topic)}?shared=${encodeURIComponent(other)}`;
}

export function pageOffset(value: string | null) {
  const number = Number(value);
  return Number.isSafeInteger(number) && number > 0 ? number : 0;
}
