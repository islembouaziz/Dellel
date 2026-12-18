import React, { useState } from "react";
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  useWindowDimensions,
  View,
} from "react-native";
import { CATEGORIES, CITIES, EXAMPLES, useI18n } from "../i18n";
import type { Commerce } from "../services/types";

interface Props {
  commerces: Commerce[];
  selectedCommerceId: number | null;
  onSelectCommerce: (id: number) => void;
  showNewCommerce: boolean;
  onToggleNewCommerce: () => void;
  cName: string;
  onChangeCName: (v: string) => void;
  cCategory: string;
  onChangeCCategory: (v: string) => void;
  cCity: string;
  onChangeCCity: (v: string) => void;
  onCreateCommerce: () => void;
  userText: string;
  onChangeUserText: (v: string) => void;
  refDate: string;
  onChangeRefDate: (v: string) => void;
  onGenerate: () => void;
  busy: boolean;
}

export const GenerateScreen: React.FC<Props> = (props) => {
  const { t, lang, categoryLabel, cityLabel } = useI18n();
  const { width } = useWindowDimensions();
  const wide = width >= 980;
  const selected = props.commerces.find((item) => item.id === props.selectedCommerceId);
  const [openSelect, setOpenSelect] = useState<"category" | "city" | null>(null);

  const selectField = (
    key: "category" | "city",
    label: string,
    value: string,
    placeholder: string,
    options: { value: string; label: string }[],
    onChange: (value: string) => void,
  ) => {
    const isOpen = openSelect === key;
    return (
      <View style={[styles.field, isOpen && styles.fieldOpen]}>
        <Text style={styles.label}>{label}</Text>
        <TouchableOpacity
          accessibilityRole="button"
          accessibilityLabel={`${label} : ${(value && options.find((o) => o.value === value)?.label) || placeholder}`}
          style={[styles.selectTrigger, isOpen && styles.selectTriggerOpen]}
          onPress={() => setOpenSelect(isOpen ? null : key)}
        >
          <Text style={[styles.selectValue, !value && styles.selectPlaceholder]} numberOfLines={1}>
            {(value && options.find((o) => o.value === value)?.label) || placeholder}
          </Text>
          <Text style={[styles.selectChevron, isOpen && styles.selectChevronOpen]}>⌄</Text>
        </TouchableOpacity>
        {isOpen && (
          <ScrollView style={styles.selectMenu} nestedScrollEnabled keyboardShouldPersistTaps="handled">
            {options.map((option) => {
              const active = option.value === value;
              return (
                <TouchableOpacity
                  key={option.value}
                  style={[styles.selectOption, active && styles.selectOptionActive]}
                  onPress={() => {
                    onChange(option.value);
                    setOpenSelect(null);
                  }}
                >
                  <Text style={[styles.selectOptionText, active && styles.selectOptionTextActive]}>{option.label}</Text>
                  {active && <Text style={styles.selectCheck}>✓</Text>}
                </TouchableOpacity>
              );
            })}
          </ScrollView>
        )}
      </View>
    );
  };

  const categoryOptions = CATEGORIES.map((c) => ({ value: c.value, label: lang === "ar" ? c.ar : c.value }));
  const cityOptions = CITIES.map((c) => ({ value: c.value, label: lang === "ar" ? c.ar : c.value }));

  return (
    <View style={styles.stack}>
      <View style={styles.hero}>
        <View style={styles.heroCopy}>
          <Text style={styles.heroEyebrow}>{t("gen.eyebrow")}</Text>
          <Text style={styles.heroTitle}>{t("gen.title")}</Text>
          <Text style={styles.heroText}>{t("gen.text")}</Text>
        </View>
        <View style={styles.heroBadge}>
          <Text style={styles.heroBadgeValue}>3</Text>
          <Text style={styles.heroBadgeLabel}>{t("gen.badge")}</Text>
        </View>
      </View>

      <View style={styles.steps}>
        <View style={styles.stepItem}><View style={styles.stepActive}><Text style={styles.stepActiveText}>1</Text></View><View><Text style={styles.stepLabelActive}>{t("gen.step1")}</Text><Text style={styles.stepHint}>{t("gen.step1Hint")}</Text></View></View>
        <View style={styles.stepLine} />
        <View style={styles.stepItem}><View style={styles.stepIdle}><Text style={styles.stepIdleText}>2</Text></View><View><Text style={styles.stepLabel}>{t("gen.step2")}</Text><Text style={styles.stepHint}>{t("gen.step2Hint")}</Text></View></View>
        <View style={styles.stepLine} />
        <View style={styles.stepItem}><View style={styles.stepIdle}><Text style={styles.stepIdleText}>3</Text></View><View><Text style={styles.stepLabel}>{t("gen.step3")}</Text><Text style={styles.stepHint}>{t("gen.step3Hint")}</Text></View></View>
      </View>

      <View style={[styles.columns, !wide && styles.columnsNarrow]}>
        <View style={[styles.primaryColumn, !wide && styles.fullColumn]}>
          <View style={styles.card}>
            <View style={styles.cardHeader}>
              <View>
                <Text style={styles.cardKicker}>{t("gen.card1Kicker")}</Text>
                <Text style={styles.cardTitle}>{t("gen.card1Title")}</Text>
              </View>
              <TouchableOpacity style={styles.textButton} onPress={props.onToggleNewCommerce}>
                <Text style={styles.textButtonLabel}>{props.showNewCommerce ? t("gen.close") : t("gen.add")}</Text>
              </TouchableOpacity>
            </View>

            {props.commerces.length > 0 && (
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.businessList}>
                {props.commerces.map((commerce) => {
                  const active = props.selectedCommerceId === commerce.id;
                  return (
                    <TouchableOpacity key={commerce.id} style={[styles.businessCard, active && styles.businessCardActive]} onPress={() => props.onSelectCommerce(commerce.id)}>
                      <View style={[styles.businessAvatar, active && styles.businessAvatarActive]}><Text style={[styles.businessAvatarText, active && styles.businessAvatarTextActive]}>{commerce.name.slice(0, 2).toUpperCase()}</Text></View>
                      <View>
                        <Text style={[styles.businessName, active && styles.businessNameActive]}>{commerce.name}</Text>
                        <Text style={styles.businessMeta}>{categoryLabel(commerce.category)} · {cityLabel(commerce.city)}</Text>
                      </View>
                      {active && <View style={styles.checkMark}><Text style={styles.checkMarkText}>✓</Text></View>}
                    </TouchableOpacity>
                  );
                })}
              </ScrollView>
            )}

            {(props.showNewCommerce || props.commerces.length === 0) && (
              <View style={styles.newBusiness}>
                <Text style={styles.formTitle}>{t("gen.newBusiness")}</Text>
                <View style={[styles.formRow, !wide && styles.formRowNarrow]}>
                  <View style={styles.field}><Text style={styles.label}>{t("gen.name")}</Text><TextInput style={styles.input} placeholder={t("gen.namePlaceholder")} placeholderTextColor="#9AA7A3" value={props.cName} onChangeText={props.onChangeCName} /></View>
                  {selectField("category", t("gen.category"), props.cCategory, t("gen.categoryPlaceholder"), categoryOptions, props.onChangeCCategory)}
                  {selectField("city", t("gen.city"), props.cCity, t("gen.cityPlaceholder"), cityOptions, props.onChangeCCity)}
                </View>
                <TouchableOpacity style={styles.saveBusiness} onPress={props.onCreateCommerce} disabled={props.busy}><Text style={styles.saveBusinessText}>{t("gen.saveBusiness")}</Text></TouchableOpacity>
              </View>
            )}
          </View>

          <View style={styles.card}>
            <Text style={styles.cardKicker}>{t("gen.card2Kicker")}</Text>
            <Text style={styles.cardTitle}>{t("gen.card2Title")}</Text>
            <Text style={styles.cardDescription}>{t("gen.card2Desc")}</Text>
            <View style={styles.composer}>
              <TextInput
                style={styles.composerInput}
                placeholder={t("gen.composerPlaceholder")}
                placeholderTextColor="#99A6A2"
                value={props.userText}
                onChangeText={props.onChangeUserText}
                multiline
                maxLength={600}
              />
              <View style={styles.composerFooter}>
                <Text style={styles.composerHint}>{t("gen.composerHint")}</Text>
                <Text style={styles.characterCount}>{props.userText.length}/600</Text>
              </View>
            </View>
            <Text style={styles.exampleLabel}>{t("gen.inspiration")}</Text>
            <View style={styles.examples}>
              {EXAMPLES[lang].map((example) => <TouchableOpacity key={example} style={styles.examplePill} onPress={() => props.onChangeUserText(example)}><Text style={styles.exampleText}>{example}</Text></TouchableOpacity>)}
            </View>
          </View>
        </View>

        <View style={[styles.sideColumn, !wide && styles.fullColumn]}>
          <View style={styles.summaryCard}>
            <Text style={styles.cardKicker}>{t("gen.summaryKicker")}</Text>
            <Text style={styles.summaryTitle}>{t("gen.summaryTitle")}</Text>
            <View style={styles.summaryRow}><Text style={styles.summaryLabel}>{t("gen.commerce")}</Text><Text style={styles.summaryValue}>{selected?.name || t("gen.toSelect")}</Text></View>
            <View style={styles.divider} />
            <View style={styles.summaryRow}><Text style={styles.summaryLabel}>{t("gen.languages")}</Text><Text style={styles.summaryValue}>{t("gen.threeVersions")}</Text></View>
            <View style={styles.divider} />
            <View style={styles.summaryRow}><Text style={styles.summaryLabel}>{t("gen.refDate")}</Text></View>
            <TextInput style={styles.dateInput} value={props.refDate} onChangeText={props.onChangeRefDate} placeholder={t("gen.datePlaceholder")} placeholderTextColor="#9AA7A3" />
            <View style={styles.safetyNote}><View style={styles.safetyIcon}><Text style={styles.safetyIconText}>✓</Text></View><Text style={styles.safetyText}>{t("gen.safety")}</Text></View>
            <TouchableOpacity style={[styles.generateButton, props.busy && styles.generateButtonBusy]} onPress={props.onGenerate} disabled={props.busy}>
              {props.busy ? <ActivityIndicator color="#FFFFFF" /> : <><Text style={styles.generateSpark}>✦</Text><Text style={styles.generateButtonText}>{t("gen.button")}</Text><Text style={styles.generateArrow}>{t("arrow")}</Text></>}
            </TouchableOpacity>
            <Text style={styles.privateNote}>{t("gen.private")}</Text>
          </View>
        </View>
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  stack: { gap: 16 },
  hero: { backgroundColor: "#153C34", borderRadius: 22, padding: 24, flexDirection: "row", alignItems: "center", overflow: "hidden" },
  heroCopy: { flex: 1, maxWidth: 670 },
  heroEyebrow: { color: "#8FD1BD", fontSize: 9, fontWeight: "900", letterSpacing: 1.2 },
  heroTitle: { color: "#FFFFFF", fontSize: 24, lineHeight: 31, fontWeight: "800", letterSpacing: -0.6, marginTop: 8 },
  heroText: { color: "#C5D7D1", fontSize: 12, lineHeight: 19, marginTop: 8 },
  heroBadge: { width: 110, height: 90, borderRadius: 22, backgroundColor: "#205247", marginStart: 20, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: "#32695D" },
  heroBadgeValue: { color: "#F0BE6A", fontSize: 27, fontWeight: "900" },
  heroBadgeLabel: { color: "#BFD4CD", fontSize: 8, fontWeight: "800", letterSpacing: 0.6, marginTop: 3 },
  steps: { backgroundColor: "#FFFFFF", borderWidth: 1, borderColor: "#E2E8E4", borderRadius: 17, padding: 15, flexDirection: "row", alignItems: "center" },
  stepItem: { flexDirection: "row", alignItems: "center", gap: 8 },
  stepActive: { width: 28, height: 28, borderRadius: 10, backgroundColor: "#116B5B", alignItems: "center", justifyContent: "center" },
  stepActiveText: { color: "#FFFFFF", fontSize: 11, fontWeight: "900" },
  stepIdle: { width: 28, height: 28, borderRadius: 10, backgroundColor: "#F0F3F1", alignItems: "center", justifyContent: "center" },
  stepIdleText: { color: "#8B9894", fontSize: 11, fontWeight: "900" },
  stepLabelActive: { color: "#185E52", fontSize: 11, fontWeight: "800" },
  stepLabel: { color: "#687772", fontSize: 11, fontWeight: "700" },
  stepHint: { color: "#9BA6A2", fontSize: 8, marginTop: 1 },
  stepLine: { flex: 1, height: 1, backgroundColor: "#E1E7E3", marginHorizontal: 12 },
  columns: { flexDirection: "row", gap: 16, alignItems: "flex-start" },
  columnsNarrow: { flexDirection: "column" },
  primaryColumn: { flex: 1, gap: 16 },
  sideColumn: { width: 300 },
  fullColumn: { width: "100%" },
  card: { backgroundColor: "#FFFFFF", borderWidth: 1, borderColor: "#E2E8E4", borderRadius: 19, padding: 19 },
  cardHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  cardKicker: { color: "#47907F", fontSize: 8, fontWeight: "900", letterSpacing: 1.1 },
  cardTitle: { color: "#1C342E", fontSize: 16, fontWeight: "800", marginTop: 5, letterSpacing: -0.2 },
  cardDescription: { color: "#74827E", fontSize: 11, lineHeight: 17, marginTop: 6, marginBottom: 14 },
  textButton: { backgroundColor: "#EDF5F2", borderRadius: 9, paddingHorizontal: 10, paddingVertical: 7 },
  textButtonLabel: { color: "#1C6C5C", fontSize: 10, fontWeight: "800" },
  businessList: { paddingTop: 14, paddingBottom: 2, gap: 9 },
  businessCard: { minWidth: 210, padding: 11, borderWidth: 1, borderColor: "#E2E7E4", borderRadius: 14, flexDirection: "row", alignItems: "center", gap: 9 },
  businessCardActive: { borderColor: "#2B8B76", backgroundColor: "#F3FAF7" },
  businessAvatar: { width: 36, height: 36, borderRadius: 11, backgroundColor: "#F1F3F1", alignItems: "center", justifyContent: "center" },
  businessAvatarActive: { backgroundColor: "#DDEFE8" },
  businessAvatarText: { color: "#75827E", fontSize: 10, fontWeight: "900" },
  businessAvatarTextActive: { color: "#196454" },
  businessName: { color: "#344742", fontSize: 11, fontWeight: "800" },
  businessNameActive: { color: "#174F44" },
  businessMeta: { color: "#8A9692", fontSize: 8, marginTop: 3 },
  checkMark: { marginStart: "auto", width: 20, height: 20, borderRadius: 10, backgroundColor: "#2B8B76", alignItems: "center", justifyContent: "center" },
  checkMarkText: { color: "#FFFFFF", fontSize: 10, fontWeight: "900" },
  newBusiness: { backgroundColor: "#F7F9F7", borderRadius: 14, padding: 14, marginTop: 14 },
  formTitle: { color: "#3E514C", fontSize: 10, fontWeight: "800", marginBottom: 10 },
  formRow: { flexDirection: "row", gap: 9 },
  formRowNarrow: { flexDirection: "column" },
  field: { flex: 1, gap: 5 },
  fieldOpen: { minWidth: 190 },
  label: { color: "#52635E", fontSize: 9, fontWeight: "700" },
  input: { height: 40, backgroundColor: "#FFFFFF", borderWidth: 1, borderColor: "#DCE3DF", borderRadius: 10, paddingHorizontal: 11, color: "#203A34", fontSize: 11 },
  selectTrigger: { height: 40, backgroundColor: "#FFFFFF", borderWidth: 1, borderColor: "#DCE3DF", borderRadius: 10, paddingHorizontal: 11, flexDirection: "row", alignItems: "center", gap: 8 },
  selectTriggerOpen: { borderColor: "#4B9B87", borderBottomLeftRadius: 7, borderBottomRightRadius: 7 },
  selectValue: { color: "#203A34", fontSize: 11, flex: 1 },
  selectPlaceholder: { color: "#9AA7A3" },
  selectChevron: { color: "#70807B", fontSize: 17, lineHeight: 17, transform: [{ rotate: "0deg" }] },
  selectChevronOpen: { transform: [{ rotate: "180deg" }] },
  selectMenu: { backgroundColor: "#FFFFFF", borderWidth: 1, borderColor: "#D6E2DD", borderRadius: 11, marginTop: 3, padding: 5, maxHeight: 250 },
  selectOption: { minHeight: 32, borderRadius: 7, paddingHorizontal: 9, paddingVertical: 7, flexDirection: "row", alignItems: "center", gap: 8 },
  selectOptionActive: { backgroundColor: "#EAF5F1" },
  selectOptionText: { color: "#52645F", fontSize: 10, flex: 1 },
  selectOptionTextActive: { color: "#1E6B5B", fontWeight: "800" },
  selectCheck: { color: "#23725F", fontSize: 10, fontWeight: "900" },
  saveBusiness: { alignSelf: "flex-start", marginTop: 11, backgroundColor: "#DDE9E4", borderRadius: 9, paddingHorizontal: 13, paddingVertical: 9 },
  saveBusinessText: { color: "#265A4F", fontSize: 10, fontWeight: "800" },
  composer: { borderWidth: 1, borderColor: "#D5DFDA", borderRadius: 14, backgroundColor: "#FAFBFA", overflow: "hidden" },
  composerInput: { minHeight: 120, padding: 14, color: "#1D342F", fontSize: 13, lineHeight: 20, textAlignVertical: "top" },
  composerFooter: { borderTopWidth: 1, borderTopColor: "#E7ECE9", paddingHorizontal: 13, paddingVertical: 9, flexDirection: "row", gap: 10 },
  composerHint: { color: "#8B9793", fontSize: 9, flex: 1 },
  characterCount: { color: "#95A09D", fontSize: 9, fontWeight: "700" },
  exampleLabel: { color: "#6E7C78", fontSize: 9, fontWeight: "700", marginTop: 13, marginBottom: 8 },
  examples: { flexDirection: "row", flexWrap: "wrap", gap: 7 },
  examplePill: { backgroundColor: "#F2F5F3", borderWidth: 1, borderColor: "#E1E7E3", paddingHorizontal: 10, paddingVertical: 7, borderRadius: 999 },
  exampleText: { color: "#65736F", fontSize: 9 },
  summaryCard: { backgroundColor: "#FFFFFF", borderWidth: 1, borderColor: "#E2E8E4", borderRadius: 19, padding: 19 },
  summaryTitle: { color: "#1C342E", fontSize: 15, fontWeight: "800", marginTop: 5, marginBottom: 17 },
  summaryRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 10 },
  summaryLabel: { color: "#7C8985", fontSize: 10 },
  summaryValue: { color: "#2C403B", fontSize: 10, fontWeight: "800", textAlign: "auto", flexShrink: 1 },
  divider: { height: 1, backgroundColor: "#ECF0ED", marginVertical: 12 },
  dateInput: { height: 40, borderWidth: 1, borderColor: "#DCE3DF", borderRadius: 10, paddingHorizontal: 11, color: "#2C403B", fontSize: 11, marginTop: 8 },
  safetyNote: { marginTop: 15, backgroundColor: "#F2F8F5", borderRadius: 12, padding: 11, flexDirection: "row", gap: 9, alignItems: "flex-start" },
  safetyIcon: { width: 20, height: 20, borderRadius: 7, backgroundColor: "#CFE9DE", alignItems: "center", justifyContent: "center" },
  safetyIconText: { color: "#23735F", fontSize: 10, fontWeight: "900" },
  safetyText: { color: "#56726A", fontSize: 9, lineHeight: 14, flex: 1 },
  generateButton: { height: 48, backgroundColor: "#116B5B", borderRadius: 13, marginTop: 16, flexDirection: "row", alignItems: "center", justifyContent: "center", paddingHorizontal: 15, gap: 9 },
  generateButtonBusy: { backgroundColor: "#56897E" },
  generateSpark: { color: "#F1C36F", fontSize: 14 },
  generateButtonText: { color: "#FFFFFF", fontSize: 12, fontWeight: "900" },
  generateArrow: { color: "#FFFFFF", fontSize: 16, marginStart: "auto" },
  privateNote: { color: "#909C98", fontSize: 8, textAlign: "center", marginTop: 10 },
});
