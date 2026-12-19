export type Tok = { id: number; text: string; space: boolean };

let nextId = 1;

const TOKEN_SRC =
  "\\n|\\p{N}+(?:[.,]\\p{N}+)*(?![\\p{L}\\p{M}])|[\\p{L}\\p{M}\\p{N}]+(?:['’][\\p{L}\\p{M}\\p{N}]+)*|[^\\s]";
const NO_SPACE_BEFORE = /^[,.;:!?%)\]»…،؛؟]$/;

/** Split text into word/number/punctuation tokens, remembering the original spacing. */
export function parseTokens(text: string): Tok[] {
  const re = new RegExp(TOKEN_SRC, "gu");
  const result: Tok[] = [];
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    const prev = m.index > 0 ? text[m.index - 1] : "";
    result.push({ id: nextId++, text: m[0], space: m.index > 0 && /[^\S\n]/.test(prev) });
  }
  return result;
}

/** Rebuild the sentence, keeping the original spacing (e.g. French "offerte !"). */
export function joinTokens(toks: Tok[]): string {
  let out = "";
  toks.forEach((t, i) => {
    if (t.text === "\n") {
      out += "\n";
      return;
    }
    const prev = toks[i - 1];
    out += (i > 0 && prev.text !== "\n" && t.space ? " " : "") + t.text;
  });
  return out;
}

// If the old first word is no longer first, it needs a space before it.
function normalize(before: Tok[], after: Tok[]): Tok[] {
  const oldFirst = before[0];
  if (!oldFirst) return after;
  const idx = after.findIndex((t) => t.id === oldFirst.id);
  if (idx > 0 && !NO_SPACE_BEFORE.test(after[idx].text)) {
    after[idx] = { ...after[idx], space: true };
  }
  return after;
}

export function deleteToken(toks: Tok[], index: number): Tok[] {
  return toks.filter((_, i) => i !== index);
}

export function replaceToken(toks: Tok[], index: number, input: string): Tok[] {
  const added = parseTokens(input);
  if (!added.length) return deleteToken(toks, index);
  added[0] = { ...added[0], space: toks[index].space };
  return [...toks.slice(0, index), ...added, ...toks.slice(index + 1)];
}

/** Insert new words so that they start at position `index`. */
export function insertTokens(toks: Tok[], index: number, input: string): Tok[] {
  const added = parseTokens(input);
  if (!added.length) return toks;
  added[0] = { ...added[0], space: !NO_SPACE_BEFORE.test(added[0].text) };
  return normalize(toks, [...toks.slice(0, index), ...added, ...toks.slice(index)]);
}

export function moveToken(toks: Tok[], index: number, delta: number): Tok[] {
  const target = index + delta;
  if (target < 0 || target >= toks.length) return toks;
  const copy = [...toks];
  const [moved] = copy.splice(index, 1);
  copy.splice(target, 0, moved);
  return normalize(toks, copy);
}