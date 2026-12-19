import React, { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Platform,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  useWindowDimensions,
  View,
} from "react-native";
import { useI18n } from "../i18n";
import type { TranslationKey } from "../i18n/translations";
import { AlertItem, Offer, OfferTexts, OfferUpdatePayload } from "../services/types";
import { CorrectionChange, diffCorrection, textDirection } from "../services/correctionUtils";
import { TokenEditor } from "./TokenEditor";

interface Props {
  offer: Offer;
  onSave: (payload: OfferUpdatePayload) => Promise<Offer | null>;
  onApprove: () => Promise<void>;
  onDelete: () => void;
  busy: boolean;
}

type Language = keyof OfferTexts;

const LANGUAGES: { key: Language; label: string; name: string }[] = [
  { key: "fr", label: "FR", name: "Français" },
  { key: "ar", label: "AR", name: "العربية" },
  { key: "derja", label: "TN", name: "الدارجة" },
];

const MISSING_KEYS: Record<string, TranslationKey> = {
  title: "det.missing.title",
  products: "det.missing.products",
  price_or_discount: "det.missing.price_or_discount",
  start_date: "det.missing.start_date",
  end_date: "det.missing.end_date",
};

const ALERT_STYLES: Record<AlertItem["severity"], { bg: string; border: string; icon: string; text: string }> = {
  high: { bg: "#FFF2EF", border: "#E8907F", icon: "#CE5B48", text: "#873A30" },
  medium: { bg: "#FFF8EB", border: "#E8BD67", icon: "#D3972F", text: "#76551E" },
  low: { bg: "#EFF7F4", border: "#81B8A8", icon: "#388876", text: "#2D6256" },
};

export const OfferDetail: React.FC<Props> = ({ offer, onSave, onApprove, onDelete, busy }) => {
  const { t, tn, alertMessage, formatDateTime } = useI18n();
  const { width } = useWindowDimensions();
  const wide = width >= 1040;
  const [title, setTitle] = useState(offer.title ?? "");
  const [productsText, setProductsText] = useState(offer.products.join(", "));
  const [priceText, setPriceText] = useState(offer.price !== null ? String(offer.price) : "");
  const [discount, setDiscount] = useState(offer.discount ?? "");
  const [startDate, setStartDate] = useState(offer.start_date ?? "");
  const [endDate, setEndDate] = useState(offer.end_date ?? "");
  const [conditions, setConditions] = useState(offer.conditions ?? "");
  const [textFr, setTextFr] = useState(offer.texts?.fr ?? "");
  const [textAr, setTextAr] = useState(offer.texts?.ar ?? "");
  const [textDerja, setTextDerja] = useState(offer.texts?.derja ?? "");
  const [language, setLanguage] = useState<Language>("fr");
  const [showOriginalRuleText, setShowOriginalRuleText] = useState(false);
  const [editMode, setEditMode] = useState<"words" | "text">("words");
  const [savedDiff, setSavedDiff] = useState<Array<CorrectionChange & { language: Language }> | null>(null);

  useEffect(() => {
    setTitle(offer.title ?? "");
    setProductsText(offer.products.join(", "));
    setPriceText(offer.price !== null ? String(offer.price) : "");
    setDiscount(offer.discount ?? "");
    setStartDate(offer.start_date ?? "");
    setEndDate(offer.end_date ?? "");
    setConditions(offer.conditions ?? "");
    setTextFr(offer.texts?.fr ?? "");
    setTextAr(offer.texts?.ar ?? "");
    setTextDerja(offer.texts?.derja ?? "");
    setShowOriginalRuleText(false);
  }, [offer]);

  const isApproved = offer.status === "approved";
  const isMissing = (field: string) => offer.missing_fields.includes(field);
  const canApprove = !isApproved && offer.missing_fields.length === 0 && !busy;
  const textsReady = offer.missing_fields.length === 0
  && offer.alerts.every((a) => a.severity !== "high")
  && (!offer.validation_result || offer.validation_result.status === "passed");
  const completion = Math.round(((5 - offer.missing_fields.length) / 5) * 100);

  const activeText = language === "fr" ? textFr : language === "ar" ? textAr : textDerja;
  const activeRuleApplications = (offer.latest_generation?.rule_applications ?? [])
    .filter((application) => application.language === language);
  const activeRuleAdjusted = activeRuleApplications.some((application) => application.outcome === "kept");
  const originalRuleText = activeRuleApplications.find((application) => application.outcome === "kept")?.pre_rule_text;
  const displayedText = showOriginalRuleText && originalRuleText ? originalRuleText : activeText;
  const activeDirection = textDirection(language, activeText);
  const textDirectionProps = Platform.OS === "web"
    ? { dir: language === "derja" ? "auto" as const : activeDirection }
    : {};
  const updateActiveText = (value: string) => {
    if (language === "fr") setTextFr(value);
    if (language === "ar") setTextAr(value);
    if (language === "derja") setTextDerja(value);
  };

  const handleSave = async () => {
    const parsedPrice = priceText.trim() ? Number(priceText.trim().replace(",", ".")) : null;
    await onSave({
      title: title.trim() || null,
      products: productsText.split(/[,،]/).map((item) => item.trim()).filter(Boolean),
      price: parsedPrice !== null && !Number.isNaN(parsedPrice) ? parsedPrice : null,
      discount: discount.trim() || null,
      start_date: startDate.trim() || null,
      end_date: endDate.trim() || null,
      conditions: conditions.trim() || null,
    });
  };

  const handleValidateCorrection = async () => {
    if (!offer.texts) return;
    const corrected: OfferTexts = { fr: textFr, ar: textAr, derja: textDerja };
    const changes = LANGUAGES.flatMap(({ key }) =>
      diffCorrection(offer.texts?.[key] ?? "", corrected[key]).map((change) => ({
        ...change,
        language: key,
      })),
    );
    const updated = await onSave({ texts: corrected, correction_submission: true });
    if (updated) setSavedDiff(changes);
  };

  const field = (
    label: string,
    value: string,
    onChangeText: (value: string) => void,
    placeholder: string,
    missing = false,
    numeric = false,
  ) => (
    <View style={styles.field}>
      <View style={styles.labelRow}>
        <Text style={styles.label}>{label}</Text>
        {missing && <Text style={styles.required}>{t("det.toComplete")}</Text>}
      </View>
      <TextInput
        style={[styles.input, missing && styles.inputMissing, isApproved && styles.inputLocked]}
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor="#9CA8A4"
        keyboardType={numeric ? "decimal-pad" : "default"}
        editable={!isApproved}
      />
    </View>
  );

  return (
    <View style={styles.stack}>
      <View style={styles.reviewHeader}>
        <View style={styles.reviewHeaderCopy}>
          <View style={styles.headerMeta}>
            <View style={[styles.statusPill, isApproved ? styles.approvedPill : styles.draftPill]}>
              <View style={[styles.statusDot, isApproved ? styles.approvedDot : styles.draftDot]} />
              <Text style={[styles.statusText, isApproved ? styles.approvedText : styles.draftText]}>{isApproved ? t("det.statusApproved") : t("det.statusDraft")}</Text>
            </View>
            <Text style={styles.offerId}>{t("det.offerNo", { id: offer.id })}</Text>
          </View>
          <Text style={styles.reviewTitle}>{offer.title || t("det.newOffer")}</Text>
          <Text style={styles.reviewSubtitle}>{isApproved ? t("det.subApproved") : t("det.subDraft")}</Text>
        </View>
        <View style={styles.completionBox}>
          <Text style={styles.completionValue}>{Math.max(0, completion)}%</Text>
          <Text style={styles.completionLabel}>{t("det.completed")}</Text>
        </View>
      </View>

      {!isApproved && offer.missing_fields.length > 0 && (
        <View style={styles.missingBanner}>
          <View style={styles.missingIcon}><Text style={styles.missingIconText}>!</Text></View>
          <View style={styles.missingCopy}>
            <Text style={styles.missingTitle}>{tn("det.missing", offer.missing_fields.length)}</Text>
            <Text style={styles.missingText}>{offer.missing_fields.map((item) => (MISSING_KEYS[item] ? t(MISSING_KEYS[item]) : item)).join(" · ")}</Text>
          </View>
          <Text style={styles.missingHint}>{t("det.saveAfter")}</Text>
        </View>
      )}

      <View style={[styles.columns, !wide && styles.columnsNarrow]}>
        <View style={[styles.mainColumn, !wide && styles.fullColumn]}>
          <View style={styles.card}>
            <View style={styles.sectionHeader}>
              <View><Text style={styles.sectionKicker}>{t("det.structured")}</Text><Text style={styles.sectionTitle}>{t("det.commercialInfo")}</Text></View>
              <View style={styles.editPill}><Text style={styles.editPillText}>{isApproved ? t("det.readOnly") : t("det.editable")}</Text></View>
            </View>
            <Text style={styles.sectionDescription}>{t("det.sourceNote")}</Text>

            {field(t("det.f.title"), title, setTitle, t("det.f.titlePh"), isMissing("title"))}
            {field(t("det.f.products"), productsText, setProductsText, t("det.f.productsPh"), isMissing("products"))}
            <View style={[styles.fieldRow, !wide && styles.fieldRowNarrow]}>
              {field(t("det.f.price"), priceText, setPriceText, t("det.f.pricePh"), isMissing("price_or_discount"), true)}
              {field(t("det.f.discount"), discount, setDiscount, t("det.f.discountPh"), isMissing("price_or_discount"))}
            </View>
            <View style={[styles.fieldRow, !wide && styles.fieldRowNarrow]}>
              {field(t("det.f.start"), startDate, setStartDate, t("det.f.datePh"), isMissing("start_date"))}
              {field(t("det.f.end"), endDate, setEndDate, t("det.f.datePh"), isMissing("end_date"))}
            </View>
            {field(t("det.f.conditions"), conditions, setConditions, t("det.f.conditionsPh"))}
          </View>

          {offer.texts && (
            <View style={styles.card}>
              <View style={styles.sectionHeader}>
                <View><Text style={styles.sectionKicker}>{textsReady ? t("det.readyKicker") : t("det.reviewKicker")}</Text><Text style={styles.sectionTitle}>{t("det.campaignTexts")}</Text></View>
                <Text style={styles.languageCount}>{t("det.threeLangs")}</Text>
              </View>
              <Text style={styles.sectionDescription}>{t("det.reviewTexts")}</Text>
              <View style={styles.languageTabs}>
                {LANGUAGES.map((item) => (
                  <TouchableOpacity key={item.key} style={[styles.languageTab, language === item.key && styles.languageTabActive]} onPress={() => setLanguage(item.key)}>
                    <Text style={[styles.languageCode, language === item.key && styles.languageCodeActive]}>{item.label}</Text>
                    <Text style={[styles.languageName, language === item.key && styles.languageNameActive]}>{item.name}</Text>
                  </TouchableOpacity>
                ))}
              </View>
              {!isApproved && (
  <View style={{ flexDirection: "row", gap: 8, marginBottom: 8 }}>
    <TouchableOpacity onPress={() => setEditMode("words")}>
      <Text style={{ fontSize: 10, fontWeight: "800", color: editMode === "words" ? "#116B5B" : "#899591" }}>Mots</Text>
    </TouchableOpacity>
    <TouchableOpacity onPress={() => setEditMode("text")}>
      <Text style={{ fontSize: 10, fontWeight: "800", color: editMode === "text" ? "#116B5B" : "#899591" }}>Texte libre</Text>
    </TouchableOpacity>
  </View>
)}
{editMode === "words" && !isApproved && !showOriginalRuleText ? (
  <TokenEditor
    key={language}
    value={displayedText}
    onChange={updateActiveText}
    direction={activeDirection}
  />
) : (
  <TextInput
    {...textDirectionProps}
    style={[styles.publicationInput, activeDirection === "rtl" ? styles.rtlInput : styles.ltrInput, isApproved && styles.inputLocked]}
    value={displayedText}
    onChangeText={updateActiveText}
    multiline
    editable={!isApproved && !showOriginalRuleText}
    textAlignVertical="top"
  />
)}
              {activeRuleAdjusted && originalRuleText && (
                <View style={styles.ruleNotice}>
                  <Text style={styles.ruleNoticeText}>{t("det.ruleAdjusted")}</Text>
                  <TouchableOpacity onPress={() => setShowOriginalRuleText((visible) => !visible)}>
                    <Text style={styles.ruleNoticeAction}>{t(showOriginalRuleText ? "det.hideOriginal" : "det.showOriginal")}</Text>
                  </TouchableOpacity>
                </View>
              )}
              <View style={styles.publicationFooter}>
                <Text style={styles.publicationHelp}>{t("det.version", { name: LANGUAGES.find((item) => item.key === language)?.name ?? "" })}</Text>
                <Text style={styles.publicationCount}>{t("det.chars", { n: displayedText.length })}</Text>
              </View>
              {!isApproved && (
                <TouchableOpacity style={styles.correctionButton} onPress={handleValidateCorrection} disabled={busy}>
                  {busy ? <ActivityIndicator color="#245B50" /> : <Text style={styles.correctionButtonText}>{t("det.validateCorrection")}</Text>}
                </TouchableOpacity>
              )}
              {savedDiff !== null && (
                <View style={styles.correctionResult}>
                  <Text style={styles.correctionResultTitle}>{t("det.correctionDiff")}</Text>
                  {savedDiff.length === 0 ? (
                    <Text style={styles.correctionResultText}>{t("det.noCorrectionChanges")}</Text>
                  ) : savedDiff.map((change, index) => (
                    <Text key={`${change.language}-${index}`} style={styles.correctionResultText}>
                      {change.language.toUpperCase()} · {t("det.diffChange", {
                        kind: t(`det.diff.${change.kind}` as TranslationKey),
                        before: change.before || "∅",
                        after: change.after || "∅",
                      })}
                    </Text>
                  ))}
                </View>
              )}
              {offer.validation_result && offer.validation_result.status !== "passed" && (
                <View style={styles.factWarning}>
                  <Text style={styles.factWarningTitle}>{t("det.factWarning", { status: offer.validation_result.status })}</Text>
                  {offer.validation_result.findings.map((finding, index) => (
                    <Text key={`finding-${index}`} style={styles.correctionResultText}>
                      {[finding.language, finding.scope, finding.type, finding.evidence || finding.fact]
                        .filter(Boolean).join(" · ")}
                    </Text>
                  ))}
                </View>
              )}
            </View>
          )}

          {offer.validation_logs.length > 0 && (
            <View style={styles.card}>
              <Text style={styles.sectionKicker}>{t("det.traceKicker")}</Text>
              <Text style={styles.sectionTitle}>{t("det.lastChanges")}</Text>
              <View style={styles.timeline}>
                {offer.validation_logs.slice(-5).reverse().map((log) => (
                  <View key={log.id} style={styles.logRow}>
                    <View style={styles.logDot} />
                    <View style={styles.logCopy}>
                      <Text style={styles.logTitle}>{log.action === "approve" ? t("det.logApproved") : t("det.logEdited", { field: log.field || t("det.logOffer") })}</Text>
                      <Text style={styles.logMeta}>{formatDateTime(log.action_date)}</Text>
                    </View>
                  </View>
                ))}
              </View>
            </View>
          )}
        </View>

        <View style={[styles.sideColumn, !wide && styles.fullColumn]}>
          <View style={styles.safetyCard}>
            <View style={styles.safetyHeader}>
              <View style={styles.shield}><Text style={styles.shieldText}>✓</Text></View>
              <View><Text style={styles.safetyTitle}>{t("det.reliability")}</Text><Text style={styles.safetySubtitle}>{t("det.analysisDone")}</Text></View>
            </View>
            {offer.alerts.length === 0 ? (
              <View style={styles.noAlert}>
                <View style={styles.noAlertDot} />
                <View style={styles.noAlertCopy}><Text style={styles.noAlertTitle}>{t("det.noAlert")}</Text><Text style={styles.noAlertText}>{t("det.noAlertText")}</Text></View>
              </View>
            ) : (
              <View style={styles.alertList}>
                {offer.alerts.map((alert, index) => {
                  const palette = ALERT_STYLES[alert.severity];
                  return (
                    <View key={`${alert.type}-${index}`} style={[styles.alertCard, { backgroundColor: palette.bg, borderColor: palette.border }]}>
                      <View style={[styles.alertIcon, { backgroundColor: palette.icon }]}><Text style={styles.alertIconText}>!</Text></View>
                      <View style={styles.alertCopy}>
                        <Text style={[styles.alertTitle, { color: palette.text }]}>{alertMessage(alert.message)}</Text>
                        {!!alert.evidence && <Text style={styles.alertEvidence}>{t("det.evidence", { e: alert.evidence })}</Text>}
                      </View>
                    </View>
                  );
                })}
              </View>
            )}
            {offer.latest_generation && (
              <View style={styles.modelMeta}>
                <Text style={styles.modelLabel}>{t("det.generation")}</Text>
                <Text style={styles.modelValue}>{t("det.generationValue", { s: offer.latest_generation.duration_s.toFixed(1), v: offer.latest_generation.prompt_version })}</Text>
              </View>
            )}
          </View>

          {!isApproved && (
            <View style={styles.actionCard}>
              <Text style={styles.actionKicker}>{t("det.humanKicker")}</Text>
              <Text style={styles.actionTitle}>{t("det.humanTitle")}</Text>
              <Text style={styles.actionText}>{t("det.humanText")}</Text>
              <TouchableOpacity style={styles.saveButton} onPress={handleSave} disabled={busy}>
                {busy ? <ActivityIndicator color="#245B50" /> : <Text style={styles.saveButtonText}>{t("det.save")}</Text>}
              </TouchableOpacity>
              <TouchableOpacity style={[styles.approveButton, !canApprove && styles.approveButtonDisabled]} onPress={onApprove} disabled={!canApprove}>
                <Text style={styles.approveIcon}>✓</Text><Text style={styles.approveButtonText}>{t("det.approve")}</Text>
              </TouchableOpacity>
              {offer.missing_fields.length > 0 && <Text style={styles.blockedText}>{t("det.blocked")}</Text>}
            </View>
          )}

          {isApproved && (
            <View style={styles.approvedCard}>
              <View style={styles.approvedIcon}><Text style={styles.approvedIconText}>✓</Text></View>
              <Text style={styles.approvedTitle}>{t("det.approvedTitle")}</Text>
              <Text style={styles.approvedCopy}>{t("det.approvedCopy")}</Text>
            </View>
          )}

          <TouchableOpacity
            accessibilityRole="button"
            style={styles.deleteButton}
            onPress={onDelete}
            disabled={busy}
          >
            <Text style={styles.deleteIcon}>🗑</Text>
            <Text style={styles.deleteText}>{t("det.delete")}</Text>
          </TouchableOpacity>
        </View>
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  stack: { gap: 15 },
  reviewHeader: { backgroundColor: "#173E35", borderRadius: 21, padding: 22, flexDirection: "row", alignItems: "center" },
  reviewHeaderCopy: { flex: 1 },
  headerMeta: { flexDirection: "row", alignItems: "center", gap: 9 },
  statusPill: { borderRadius: 999, paddingHorizontal: 9, paddingVertical: 5, flexDirection: "row", gap: 6, alignItems: "center" },
  draftPill: { backgroundColor: "#5A4930" },
  approvedPill: { backgroundColor: "#1F5A49" },
  statusDot: { width: 6, height: 6, borderRadius: 3 },
  draftDot: { backgroundColor: "#F2BD65" },
  approvedDot: { backgroundColor: "#7ED2AD" },
  statusText: { fontSize: 8, fontWeight: "900", letterSpacing: 0.6 },
  draftText: { color: "#F6D497" },
  approvedText: { color: "#B9EAD5" },
  offerId: { color: "#95B0A8", fontSize: 8, fontWeight: "800", letterSpacing: 0.8 },
  reviewTitle: { color: "#FFFFFF", fontSize: 23, fontWeight: "800", letterSpacing: -0.5, marginTop: 10 },
  reviewSubtitle: { color: "#BED1CB", fontSize: 11, lineHeight: 17, marginTop: 5 },
  completionBox: { width: 88, height: 72, borderRadius: 18, backgroundColor: "#225247", borderWidth: 1, borderColor: "#33685D", alignItems: "center", justifyContent: "center", marginStart: 14 },
  completionValue: { color: "#F0C06D", fontSize: 21, fontWeight: "900" },
  completionLabel: { color: "#AFC8C0", fontSize: 7, fontWeight: "800", letterSpacing: 0.6, marginTop: 2 },
  missingBanner: { backgroundColor: "#FFF8EC", borderWidth: 1, borderColor: "#E8C986", borderRadius: 15, padding: 12, flexDirection: "row", alignItems: "center", gap: 11 },
  missingIcon: { width: 30, height: 30, borderRadius: 10, backgroundColor: "#DDA444", alignItems: "center", justifyContent: "center" },
  missingIconText: { color: "#FFFFFF", fontSize: 14, fontWeight: "900" },
  missingCopy: { flex: 1 },
  missingTitle: { color: "#674C20", fontSize: 11, fontWeight: "800" },
  missingText: { color: "#886A35", fontSize: 9, marginTop: 3 },
  missingHint: { color: "#9A7A43", fontSize: 8, fontWeight: "700" },
  columns: { flexDirection: "row", gap: 15, alignItems: "flex-start" },
  columnsNarrow: { flexDirection: "column" },
  mainColumn: { flex: 1, gap: 15 },
  sideColumn: { width: 310, gap: 15 },
  fullColumn: { width: "100%" },
  card: { backgroundColor: "#FFFFFF", borderRadius: 18, borderWidth: 1, borderColor: "#E2E8E4", padding: 19 },
  sectionHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 12 },
  sectionKicker: { color: "#4C8F7F", fontSize: 8, fontWeight: "900", letterSpacing: 1.1 },
  sectionTitle: { color: "#203731", fontSize: 15, fontWeight: "800", marginTop: 4 },
  sectionDescription: { color: "#82908C", fontSize: 10, lineHeight: 15, marginTop: 5, marginBottom: 14 },
  editPill: { backgroundColor: "#F1F5F3", borderRadius: 999, paddingHorizontal: 9, paddingVertical: 6 },
  editPillText: { color: "#70807B", fontSize: 8, fontWeight: "700" },
  field: { flex: 1, marginTop: 11 },
  fieldRow: { flexDirection: "row", gap: 10 },
  fieldRowNarrow: { flexDirection: "column", gap: 0 },
  labelRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: 6 },
  label: { color: "#53645F", fontSize: 9, fontWeight: "700" },
  required: { color: "#B77B1F", fontSize: 7, fontWeight: "900", letterSpacing: 0.4 },
  input: { height: 41, borderWidth: 1, borderColor: "#D9E1DD", borderRadius: 10, backgroundColor: "#FBFCFB", paddingHorizontal: 11, color: "#203A34", fontSize: 11 },
  inputMissing: { borderColor: "#E1B45E", backgroundColor: "#FFFCF5" },
  inputLocked: { backgroundColor: "#F3F5F4", color: "#71807B" },
  languageCount: { color: "#4C8F7F", fontSize: 9, fontWeight: "800" },
  languageTabs: { flexDirection: "row", gap: 7, marginTop: 2, marginBottom: 11 },
  languageTab: { flex: 1, minHeight: 43, borderWidth: 1, borderColor: "#E0E6E2", borderRadius: 11, paddingHorizontal: 9, justifyContent: "center" },
  languageTabActive: { backgroundColor: "#EAF5F1", borderColor: "#4B9B87" },
  languageCode: { color: "#899591", fontSize: 8, fontWeight: "900" },
  languageCodeActive: { color: "#24715F" },
  languageName: { color: "#687772", fontSize: 9, fontWeight: "700", marginTop: 2 },
  languageNameActive: { color: "#1D5C4E" },
  publicationInput: { minHeight: 118, borderWidth: 1, borderColor: "#D9E1DD", borderRadius: 12, backgroundColor: "#FBFCFB", padding: 13, color: "#273C37", fontSize: 12, lineHeight: 19 },
  rtlInput: { textAlign: "right", writingDirection: "rtl" },
  ltrInput: { textAlign: "left", writingDirection: "ltr" },
  deleteButton: { height: 42, borderRadius: 11, borderWidth: 1, borderColor: "#F2C3BB", backgroundColor: "#FFF7F5", alignItems: "center", justifyContent: "center", flexDirection: "row", gap: 8 },
  deleteIcon: { fontSize: 12 },
  deleteText: { color: "#B24A3A", fontSize: 11, fontWeight: "800" },
  publicationFooter: { flexDirection: "row", justifyContent: "space-between", marginTop: 7 },
  publicationHelp: { color: "#899591", fontSize: 8 },
  publicationCount: { color: "#899591", fontSize: 8, fontWeight: "700" },
  correctionButton: { minHeight: 40, borderRadius: 10, backgroundColor: "#EAF5F1", borderWidth: 1, borderColor: "#8AB9AA", alignItems: "center", justifyContent: "center", marginTop: 12, paddingHorizontal: 12 },
  correctionButtonText: { color: "#246B59", fontSize: 10, fontWeight: "800" },
  ruleNotice: { borderRadius: 9, backgroundColor: "#F0F6E9", padding: 9, marginTop: 8, flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  ruleNoticeText: { color: "#52683D", fontSize: 9, flex: 1 },
  ruleNoticeAction: { color: "#356A53", fontSize: 9, fontWeight: "800" },
  correctionResult: { borderRadius: 10, backgroundColor: "#F5F8F6", padding: 10, marginTop: 10, gap: 5 },
  correctionResultTitle: { color: "#315C4F", fontSize: 9, fontWeight: "800" },
  correctionResultText: { color: "#52645E", fontSize: 9, lineHeight: 14 },
  factWarning: { borderRadius: 10, backgroundColor: "#FFF3EE", borderWidth: 1, borderColor: "#E8A494", padding: 10, marginTop: 10, gap: 5 },
  factWarningTitle: { color: "#873A30", fontSize: 9, fontWeight: "800" },
  timeline: { marginTop: 13, gap: 11 },
  logRow: { flexDirection: "row", gap: 10, alignItems: "flex-start" },
  logDot: { width: 8, height: 8, borderRadius: 4, backgroundColor: "#63A28F", marginTop: 4 },
  logCopy: { flex: 1 },
  logTitle: { color: "#40534E", fontSize: 10, fontWeight: "700" },
  logMeta: { color: "#96A19E", fontSize: 8, marginTop: 2 },
  safetyCard: { backgroundColor: "#FFFFFF", borderRadius: 18, borderWidth: 1, borderColor: "#E2E8E4", padding: 17 },
  safetyHeader: { flexDirection: "row", alignItems: "center", gap: 10 },
  shield: { width: 36, height: 36, borderRadius: 12, backgroundColor: "#E3F2EC", alignItems: "center", justifyContent: "center" },
  shieldText: { color: "#27725F", fontSize: 16, fontWeight: "900" },
  safetyTitle: { color: "#263E38", fontSize: 12, fontWeight: "800" },
  safetySubtitle: { color: "#899591", fontSize: 8, marginTop: 2 },
  noAlert: { backgroundColor: "#F2F8F5", borderRadius: 12, padding: 11, marginTop: 14, flexDirection: "row", gap: 9, alignItems: "center" },
  noAlertDot: { width: 8, height: 8, borderRadius: 4, backgroundColor: "#4A9A78" },
  noAlertCopy: { flex: 1 },
  noAlertTitle: { color: "#326652", fontSize: 9, fontWeight: "800" },
  noAlertText: { color: "#758B83", fontSize: 8, lineHeight: 12, marginTop: 2 },
  alertList: { gap: 8, marginTop: 14 },
  alertCard: { borderWidth: 1, borderRadius: 12, padding: 10, flexDirection: "row", gap: 8 },
  alertIcon: { width: 21, height: 21, borderRadius: 7, alignItems: "center", justifyContent: "center" },
  alertIconText: { color: "#FFFFFF", fontSize: 10, fontWeight: "900" },
  alertCopy: { flex: 1 },
  alertTitle: { fontSize: 9, fontWeight: "800", lineHeight: 13 },
  alertEvidence: { color: "#7F817D", fontSize: 8, marginTop: 3 },
  modelMeta: { borderTopWidth: 1, borderTopColor: "#E9EEEB", marginTop: 14, paddingTop: 11, flexDirection: "row", justifyContent: "space-between" },
  modelLabel: { color: "#929E9A", fontSize: 8 },
  modelValue: { color: "#687873", fontSize: 8, fontWeight: "700" },
  actionCard: { backgroundColor: "#FFFDF8", borderRadius: 18, borderWidth: 1, borderColor: "#E9DAB9", padding: 17 },
  actionKicker: { color: "#A77628", fontSize: 8, fontWeight: "900", letterSpacing: 1 },
  actionTitle: { color: "#4A3B24", fontSize: 14, fontWeight: "800", marginTop: 6 },
  actionText: { color: "#80735E", fontSize: 9, lineHeight: 14, marginTop: 6 },
  saveButton: { height: 42, borderRadius: 11, backgroundColor: "#E7EFEB", alignItems: "center", justifyContent: "center", marginTop: 14 },
  saveButtonText: { color: "#285D51", fontSize: 10, fontWeight: "800" },
  approveButton: { height: 45, borderRadius: 11, backgroundColor: "#116B5B", alignItems: "center", justifyContent: "center", flexDirection: "row", gap: 8, marginTop: 8 },
  approveButtonDisabled: { backgroundColor: "#AAB8B3" },
  approveIcon: { color: "#FFFFFF", fontSize: 13, fontWeight: "900" },
  approveButtonText: { color: "#FFFFFF", fontSize: 11, fontWeight: "900" },
  blockedText: { color: "#A17C3E", fontSize: 8, textAlign: "center", marginTop: 8 },
  approvedCard: { backgroundColor: "#ECF7F2", borderRadius: 18, borderWidth: 1, borderColor: "#B9DECD", padding: 20, alignItems: "center" },
  approvedIcon: { width: 43, height: 43, borderRadius: 15, backgroundColor: "#2E8465", alignItems: "center", justifyContent: "center" },
  approvedIconText: { color: "#FFFFFF", fontSize: 20, fontWeight: "900" },
  approvedTitle: { color: "#245E49", fontSize: 14, fontWeight: "900", marginTop: 11 },
  approvedCopy: { color: "#648071", fontSize: 9, lineHeight: 14, textAlign: "center", marginTop: 4 },
});
