import React, { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View } from "react-native";
import { useI18n } from "../i18n";
import { api } from "../services/api";
import type { CorrectionAnalytics, CorrectionRateRow, RuleAnalytics } from "../services/types";

function percent(value: number): string { return `${(value * 100).toFixed(1)}%`; }

export const AnalyticsScreen: React.FC = () => {
  const { t } = useI18n();
  const [corrections, setCorrections] = useState<CorrectionAnalytics | null>(null);
  const [rules, setRules] = useState<RuleAnalytics | null>(null);
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    setError(null);
    try {
      const [correctionMetrics, ruleMetrics] = await Promise.all([
        api.getCorrectionAnalytics(), api.getRuleAnalytics(),
      ]);
      setCorrections(correctionMetrics);
      setRules(ruleMetrics);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("analytics.loadError"));
    }
  }, [t]);

  useEffect(() => { void reload(); }, [reload]);

  const review = async (id: number, action: "approve" | "reject" | "disable") => {
    setBusy(true);
    setError(null);
    try {
      await api.reviewRuleCandidate(id, action, token.trim());
      await reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("analytics.actionError"));
    } finally {
      setBusy(false);
    }
  };

  const section = (title: string, children: React.ReactNode) => (
    <View style={styles.card}><Text style={styles.title}>{title}</Text>{children}</View>
  );
  const rateRows = (rows: CorrectionRateRow[], label: (row: CorrectionRateRow) => string) => rows.length
    ? rows.map((row, index) => (
      <View key={`${label(row)}-${row.language}-${index}`} style={styles.row}>
        <Text style={styles.cellLabel} numberOfLines={1}>{label(row)} · {row.language.toUpperCase()}</Text>
        <Text style={styles.cellValue}>{percent(row.correction_rate)} ({row.corrected_generations}/{row.total_generations})</Text>
      </View>
    )) : <Text style={styles.muted}>{t("analytics.noData")}</Text>;

  if (!corrections || !rules) {
    return <View style={styles.loading}>{error ? <Text style={styles.error}>{error}</Text> : <ActivityIndicator color="#27725F" />}</View>;
  }

  const application = rules.rule_applications;
  return (
    <ScrollView contentContainerStyle={styles.screen}>
      <Text style={styles.subtitle}>{corrections.definition}</Text>
      {error && <Text style={styles.error}>{error}</Text>}
      {section(t("analytics.languageRates"), rateRows(corrections.correction_rate.by_language, (row) => row.language))}
      {section(t("analytics.derjaScripts"), rateRows(corrections.correction_rate.by_derja_script, (row) => row.derja_script ?? "unknown"))}
      {section(t("analytics.categories"), rateRows(corrections.correction_rate.by_category, (row) => row.category ?? "—"))}
      {section(t("analytics.merchants"), rateRows(corrections.correction_rate.by_merchant, (row) => `#${row.merchant_id}`))}
      {section(t("analytics.factStatus"), corrections.fact_status_share.overall.map((item) => (
        <View key={item.fact_status} style={styles.row}><Text style={styles.cellLabel}>{item.fact_status}</Text><Text style={styles.cellValue}>{item.count} · {percent(item.share)}</Text></View>
      )))}
      {section(t("analytics.expressions"), corrections.most_corrected_expressions.length
        ? corrections.most_corrected_expressions.map((item, index) => (
          <View key={`${item.language}-${item.original_expr}-${index}`} style={styles.row}>
            <Text style={styles.cellLabel} numberOfLines={2}>{item.language.toUpperCase()} · {item.original_expr} → {item.corrected_expr}</Text>
            <Text style={styles.cellValue}>{item.count}</Text>
          </View>
        )) : <Text style={styles.muted}>{t("analytics.noData")}</Text>)}
      {section(t("analytics.factChangesOverTime"), corrections.fact_change_flags_over_time.length
        ? corrections.fact_change_flags_over_time.map((item) => (
          <View key={item.date} style={styles.row}><Text style={styles.cellLabel}>{item.date}</Text><Text style={styles.cellValue}>{item.fact_change_flags} · {t("analytics.changed")}: {item.changed}, {t("analytics.uncertain")}: {item.uncertain}</Text></View>
        )) : <Text style={styles.muted}>{t("analytics.noData")}</Text>)}
      {section(t("analytics.ruleFunnel"), rules.candidate_funnel.map((item) => (
        <View key={item.status} style={styles.row}><Text style={styles.cellLabel}>{item.status}</Text><Text style={styles.cellValue}>{item.count}</Text></View>
      )))}
      {section(t("analytics.ruleApplications"), <>
        <View style={styles.row}><Text style={styles.cellLabel}>{t("analytics.hitRate")}</Text><Text style={styles.cellValue}>{percent(application.hit_rate)}</Text></View>
        <View style={styles.row}><Text style={styles.cellLabel}>{t("analytics.revertRate")}</Text><Text style={styles.cellValue}>{percent(application.revert_rate)}</Text></View>
        <Text style={styles.muted}>{t("analytics.revertReasons")}: {application.revert_reasons.map((item) => `${item.reason} (${item.count})`).join(", ") || t("analytics.noData")}</Text>
      </>)}
      {section(t("analytics.reviewQueue"), <>
        <Text style={styles.muted}>{t("analytics.thresholds", rules.thresholds)}</Text>
        <TextInput value={token} onChangeText={setToken} secureTextEntry placeholder={t("analytics.adminToken")} style={styles.tokenInput} autoCapitalize="none" />
        {rules.candidates.length ? rules.candidates.map((item) => (
          <View key={item.id} style={styles.candidate}>
            <Text style={styles.cellLabel}>#{item.id} · {item.language.toUpperCase()}{item.derja_script ? `/${item.derja_script}` : ""} · {item.scope} · {item.category}</Text>
            <Text style={styles.expression}>{item.original_expr} → {item.corrected_expr}</Text>
            <Text style={item.below_threshold ? styles.warning : styles.muted}>
              {item.below_threshold ? t("analytics.belowThreshold") : t("analytics.support", { count: item.occurrence_count, merchants: item.distinct_merchants })}
              {` · ${item.status} · #${item.merchant_id ?? "—"}`}
            </Text>
            <View style={styles.actions}>
              <Action label={t("analytics.approve")} disabled={!token.trim() || busy || item.below_threshold || item.status === "contradicted"} onPress={() => void review(item.id, "approve")} />
              <Action label={t("analytics.reject")} disabled={!token.trim() || busy} onPress={() => void review(item.id, "reject")} />
              <Action label={t("analytics.disable")} disabled={!token.trim() || busy} onPress={() => void review(item.id, "disable")} />
            </View>
          </View>
        )) : <Text style={styles.muted}>{t("analytics.noData")}</Text>}
      </>)}
    </ScrollView>
  );
};

const Action: React.FC<{ label: string; disabled: boolean; onPress: () => void }> = ({ label, disabled, onPress }) => (
  <TouchableOpacity style={[styles.actionButton, disabled && styles.actionDisabled]} disabled={disabled} onPress={onPress}>
    <Text style={styles.actionText}>{label}</Text>
  </TouchableOpacity>
);

const styles = StyleSheet.create({
  screen: { padding: 16, gap: 12 }, loading: { flex: 1, alignItems: "center", justifyContent: "center", padding: 30 },
  subtitle: { color: "#667671", fontSize: 11, lineHeight: 17 },
  card: { backgroundColor: "#FFF", borderWidth: 1, borderColor: "#E2E8E4", borderRadius: 14, padding: 13, gap: 8 },
  title: { color: "#263E38", fontSize: 13, fontWeight: "800" },
  row: { flexDirection: "row", justifyContent: "space-between", gap: 8, borderTopWidth: 1, borderTopColor: "#F0F3F1", paddingTop: 7 },
  cellLabel: { color: "#40534E", fontSize: 10, flex: 1 }, cellValue: { color: "#52645E", fontSize: 10, fontWeight: "700" },
  muted: { color: "#87938F", fontSize: 9, lineHeight: 14 }, error: { color: "#A13D32", fontSize: 10, padding: 10 },
  tokenInput: { borderWidth: 1, borderColor: "#D9E1DD", borderRadius: 8, padding: 9, color: "#273C37", fontSize: 11 },
  candidate: { borderTopWidth: 1, borderTopColor: "#E8EEEA", paddingTop: 10, gap: 6 },
  expression: { color: "#284F45", fontSize: 12, fontWeight: "700" }, warning: { color: "#A4671C", fontSize: 9, fontWeight: "800" },
  actions: { flexDirection: "row", gap: 6, flexWrap: "wrap" }, actionButton: { backgroundColor: "#EAF5F1", borderRadius: 7, paddingHorizontal: 9, paddingVertical: 7 },
  actionDisabled: { opacity: 0.45 }, actionText: { color: "#276D5D", fontSize: 9, fontWeight: "800" },
});
