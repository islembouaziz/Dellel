export type TextDirection = "ltr" | "rtl";

export type CorrectionChange = {
  kind: "added" | "deleted" | "replaced" | "reordered";
  before: string;
  after: string;
};

export function textDirection(language: "fr" | "ar" | "derja", text: string): TextDirection {
  if (language === "fr") return "ltr";
  if (language === "ar") return "rtl";

  const arabic = text.match(/\p{Script=Arabic}/gu)?.length ?? 0;
  const latin = text.match(/\p{Script=Latin}/gu)?.length ?? 0;
  if (arabic === latin) {
    const firstStrong = text.search(/[\p{Script=Arabic}\p{Script=Latin}]/u);
    if (firstStrong >= 0 && /\p{Script=Arabic}/u.test(text[firstStrong])) return "rtl";
    return "ltr";
  }
  return arabic > latin ? "rtl" : "ltr";
}

function tokens(text: string): string[] {
  return text.match(/[\p{L}\p{M}\p{N}]+(?:['’][\p{L}\p{M}\p{N}]+)*|[^\s]/gu) ?? [];
}

/** Compute a compact token diff only when the merchant submits a correction. */
export function diffCorrection(original: string, corrected: string): CorrectionChange[] {
  const before = tokens(original);
  const after = tokens(corrected);
  const beforeCounts = new Map<string, number>();
  const afterCounts = new Map<string, number>();
  before.forEach((token) => beforeCounts.set(token, (beforeCounts.get(token) ?? 0) + 1));
  after.forEach((token) => afterCounts.set(token, (afterCounts.get(token) ?? 0) + 1));
  if (before.length === after.length
      && [...beforeCounts].every(([token, count]) => afterCounts.get(token) === count)
      && before.some((token, index) => token !== after[index])) {
    return [{ kind: "reordered", before: before.join(" "), after: after.join(" ") }];
  }
  const rows = before.length + 1;
  const cols = after.length + 1;
  const lcs = Array.from({ length: rows }, () => new Uint16Array(cols));

  for (let i = before.length - 1; i >= 0; i -= 1) {
    for (let j = after.length - 1; j >= 0; j -= 1) {
      lcs[i][j] = before[i] === after[j]
        ? lcs[i + 1][j + 1] + 1
        : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }

  const removed: string[] = [];
  const added: string[] = [];
  let i = 0;
  let j = 0;
  while (i < before.length || j < after.length) {
    if (i < before.length && j < after.length && before[i] === after[j]) {
      i += 1;
      j += 1;
    } else if (j < after.length && (i === before.length || lcs[i][j + 1] >= lcs[i + 1][j])) {
      added.push(after[j]);
      j += 1;
    } else {
      removed.push(before[i]);
      i += 1;
    }
  }

  if (!removed.length && !added.length) return [];
  if (removed.length === 1 && added.length === 1) {
    return [{ kind: "replaced", before: removed[0], after: added[0] }];
  }
  const changes: CorrectionChange[] = [];
  if (removed.length) changes.push({ kind: "deleted", before: removed.join(" "), after: "" });
  if (added.length) changes.push({ kind: "added", before: "", after: added.join(" ") });
  return changes;
}
