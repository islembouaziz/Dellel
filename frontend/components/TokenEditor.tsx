import React, { useEffect, useState } from "react";
import { StyleSheet, Text, TextInput, TouchableOpacity, View } from "react-native";
import {
  Tok, deleteToken, insertTokens, joinTokens, moveToken, parseTokens, replaceToken,
} from "../services/tokenUtils";

interface Labels {
  replace: string; remove: string; before: string; after: string;
  word: string; newWord: string; hint: string; factNote: string;
}

const DEFAULT_LABELS: Labels = {
  replace: "Remplacer", remove: "Supprimer", before: "Insérer avant", after: "Insérer après",
  word: "Mot", newWord: "Nouveau mot", hint: "Touchez un mot pour le modifier, le déplacer ou le supprimer.",
  factNote: "Les mots en orange contiennent des chiffres : les modifier change l'offre.",
};

interface Props {
  value: string;
  onChange: (text: string) => void;
  direction: "ltr" | "rtl";
  labels?: Partial<Labels>;
}

export const TokenEditor: React.FC<Props> = ({ value, onChange, direction, labels }) => {
  const L = { ...DEFAULT_LABELS, ...labels };
  const rtl = direction === "rtl";
  const [tokens, setTokens] = useState<Tok[]>(() => parseTokens(value));
  const [selected, setSelected] = useState<number | null>(null);
  const [draft, setDraft] = useState("");
  const [newWord, setNewWord] = useState("");

  useEffect(() => {
    if (joinTokens(tokens) !== value) {
      setTokens(parseTokens(value));
      setSelected(null);
    }
  }, [value]);

  const apply = (next: Tok[], nextSelected: number | null) => {
    setTokens(next);
    setSelected(nextSelected);
    setNewWord("");
    onChange(joinTokens(next));
  };

  const pick = (index: number) => {
    if (selected === index) {
      setSelected(null);
      return;
    }
    setSelected(index);
    setDraft(tokens[index].text === "\n" ? "" : tokens[index].text);
    setNewWord("");
  };

  const earlier = rtl ? "→" : "←";
  const later = rtl ? "←" : "→";
  const inputStyle = [styles.input, { textAlign: rtl ? "right" as const : "left" as const }];

  if (tokens.length === 0) {
    return (
      <TextInput
        style={[styles.input, styles.emptyInput, ...inputStyle]}
        placeholder="…"
        value=""
        onChangeText={(text) => apply(parseTokens(text), null)}
        multiline
      />
    );
  }

  return (
    <View style={styles.wrap}>
      <View style={[styles.tokens, { direction }]}>
        {tokens.map((tok, index) => {
          const isNewline = tok.text === "\n";
          const hasDigit = /\p{N}/u.test(tok.text);
          return (
            <TouchableOpacity
              key={tok.id}
              onPress={() => pick(index)}
              style={[
                styles.chip,
                hasDigit && styles.chipFact,
                selected === index && styles.chipSelected,
                isNewline && styles.chipNewline,
              ]}
            >
              <Text style={[styles.chipText, { writingDirection: direction }]}>
                {isNewline ? "↵" : tok.text}
              </Text>
            </TouchableOpacity>
          );
        })}
      </View>

      {selected === null ? (
        <Text style={styles.hint}>{L.hint}</Text>
      ) : (
        <View style={styles.panel}>
          <View style={styles.row}>
            <TextInput
              style={[...inputStyle, styles.flex]}
              value={draft}
              onChangeText={setDraft}
              placeholder={L.word}
              onSubmitEditing={() => apply(replaceToken(tokens, selected, draft), null)}
            />
            <TouchableOpacity style={styles.btnPrimary} onPress={() => apply(replaceToken(tokens, selected, draft), null)}>
              <Text style={styles.btnPrimaryText}>{L.replace}</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.btnDanger} onPress={() => apply(deleteToken(tokens, selected), null)}>
              <Text style={styles.btnDangerText}>{L.remove}</Text>
            </TouchableOpacity>
          </View>
          <View style={styles.row}>
            <TextInput
              style={[...inputStyle, styles.flex]}
              value={newWord}
              onChangeText={setNewWord}
              placeholder={L.newWord}
            />
            <TouchableOpacity style={styles.btn} onPress={() => apply(insertTokens(tokens, selected, newWord), null)}>
              <Text style={styles.btnText}>{L.before}</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.btn} onPress={() => apply(insertTokens(tokens, selected + 1, newWord), null)}>
              <Text style={styles.btnText}>{L.after}</Text>
            </TouchableOpacity>
          </View>
          <View style={[styles.row, { direction }]}>
            <TouchableOpacity style={styles.btn} onPress={() => apply(moveToken(tokens, selected, -1), Math.max(0, selected - 1))}>
              <Text style={styles.btnText}>{earlier}</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.btn} onPress={() => apply(moveToken(tokens, selected, 1), Math.min(tokens.length - 1, selected + 1))}>
              <Text style={styles.btnText}>{later}</Text>
            </TouchableOpacity>
          </View>
        </View>
      )}
      <Text style={styles.factNote}>{L.factNote}</Text>
    </View>
  );
};

const styles = StyleSheet.create({
  wrap: { gap: 10 },
  tokens: { flexDirection: "row", flexWrap: "wrap", gap: 6, padding: 12, minHeight: 118, borderWidth: 1, borderColor: "#D9E1DD", borderRadius: 12, backgroundColor: "#FBFCFB" },
  chip: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 9, backgroundColor: "#EEF3F0", borderWidth: 1, borderColor: "#D3DDD8" },
  chipFact: { backgroundColor: "#FFF6E5", borderColor: "#E8C986" },
  chipSelected: { backgroundColor: "#CFE8DF", borderColor: "#27725F" },
  chipNewline: { backgroundColor: "#F3F5F4" },
  chipText: { color: "#273C37", fontSize: 13 },
  hint: { color: "#899591", fontSize: 10 },
  factNote: { color: "#A17C3E", fontSize: 9 },
  panel: { gap: 8, padding: 10, borderRadius: 12, backgroundColor: "#F5F8F6", borderWidth: 1, borderColor: "#DCE6E1" },
  row: { flexDirection: "row", gap: 6, alignItems: "center", flexWrap: "wrap" },
  flex: { flex: 1, minWidth: 120 },
  input: { height: 38, borderWidth: 1, borderColor: "#D9E1DD", borderRadius: 9, backgroundColor: "#FFFFFF", paddingHorizontal: 10, color: "#203A34", fontSize: 12 },
  emptyInput: { height: 118 },
  btn: { paddingHorizontal: 11, height: 38, borderRadius: 9, backgroundColor: "#E7EFEB", alignItems: "center", justifyContent: "center" },
  btnText: { color: "#285D51", fontSize: 10, fontWeight: "800" },
  btnPrimary: { paddingHorizontal: 11, height: 38, borderRadius: 9, backgroundColor: "#116B5B", alignItems: "center", justifyContent: "center" },
  btnPrimaryText: { color: "#FFFFFF", fontSize: 10, fontWeight: "800" },
  btnDanger: { paddingHorizontal: 11, height: 38, borderRadius: 9, backgroundColor: "#FFF2EF", borderWidth: 1, borderColor: "#F2C3BB", alignItems: "center", justifyContent: "center" },
  btnDangerText: { color: "#B24A3A", fontSize: 10, fontWeight: "800" },
});