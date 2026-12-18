import React, { useState } from "react";
import { StyleSheet, Text, TouchableOpacity, View } from "react-native";
import { useI18n } from "../i18n";
import type { Offer } from "../services/types";

interface Props {
  history: Offer[];
  onSelectOffer: (offer: Offer) => void;
  onDeleteOffer: (offer: Offer) => void;
}

type Filter = "all" | "draft" | "approved";

export const HistoryScreen: React.FC<Props> = ({ history, onSelectOffer, onDeleteOffer }) => {
  const { t, tn, formatDate } = useI18n();
  const [filter, setFilter] = useState<Filter>("all");
  const approved = history.filter((item) => item.status === "approved").length;
  const drafts = history.length - approved;
  const visible = filter === "all" ? history : history.filter((item) => item.status === filter);

  return (
    <View style={styles.stack}>
      <View style={styles.hero}>
        <View style={styles.heroCopy}>
          <Text style={styles.eyebrow}>{t("hist.eyebrow")}</Text>
          <Text style={styles.heroTitle}>{t("hist.title")}</Text>
          <Text style={styles.heroText}>{t("hist.text")}</Text>
        </View>
        <View style={styles.metrics}>
          <View style={styles.metric}><Text style={styles.metricValue}>{history.length}</Text><Text style={styles.metricLabel}>{t("hist.total")}</Text></View>
          <View style={styles.metricDivider} />
          <View style={styles.metric}><Text style={styles.metricValue}>{approved}</Text><Text style={styles.metricLabel}>{t("hist.approvedCap")}</Text></View>
          <View style={styles.metricDivider} />
          <View style={styles.metric}><Text style={styles.metricValue}>{drafts}</Text><Text style={styles.metricLabel}>{t("hist.draftsCap")}</Text></View>
        </View>
      </View>

      <View style={styles.toolbar}>
        <View style={styles.filters}>
          {([
            { key: "all", label: t("hist.all"), count: history.length },
            { key: "draft", label: t("hist.drafts"), count: drafts },
            { key: "approved", label: t("hist.approved"), count: approved },
          ] as { key: Filter; label: string; count: number }[]).map((item) => (
            <TouchableOpacity key={item.key} style={[styles.filter, filter === item.key && styles.filterActive]} onPress={() => setFilter(item.key)}>
              <Text style={[styles.filterText, filter === item.key && styles.filterTextActive]}>{item.label}</Text>
              <View style={[styles.filterCount, filter === item.key && styles.filterCountActive]}><Text style={[styles.filterCountText, filter === item.key && styles.filterCountTextActive]}>{item.count}</Text></View>
            </TouchableOpacity>
          ))}
        </View>
        <Text style={styles.resultText}>{tn("hist.result", visible.length)}</Text>
      </View>

      {visible.length === 0 ? (
        <View style={styles.emptyCard}>
          <View style={styles.emptyIcon}><Text style={styles.emptyIconText}>≡</Text></View>
          <Text style={styles.emptyTitle}>{t("hist.emptyTitle")}</Text>
          <Text style={styles.emptyText}>{t("hist.emptyText")}</Text>
        </View>
      ) : (
        <View style={styles.list}>
          {visible.map((item) => {
            const complete = item.missing_fields.length === 0;
            return (
              <TouchableOpacity key={item.id} style={styles.offerCard} onPress={() => onSelectOffer(item)} activeOpacity={0.75}>
                <View style={[styles.offerAccent, item.status === "approved" ? styles.offerAccentApproved : styles.offerAccentDraft]} />
                <View style={styles.offerBody}>
                  <View style={styles.offerTop}>
                    <View style={styles.offerTitleWrap}>
                      <View style={styles.offerIcon}><Text style={styles.offerIconText}>{item.title?.slice(0, 1).toUpperCase() || "O"}</Text></View>
                      <View style={styles.offerCopy}>
                        <Text style={styles.offerTitle} numberOfLines={1}>{item.title || t("hist.untitled")}</Text>
                        <Text style={styles.offerDate}>{formatDate(item.created_at)} · {t("hist.offerNo", { id: item.id })}</Text>
                      </View>
                    </View>
                    <View style={[styles.status, item.status === "approved" ? styles.statusApproved : styles.statusDraft]}>
                      <View style={[styles.statusDot, item.status === "approved" ? styles.dotApproved : styles.dotDraft]} />
                      <Text style={[styles.statusText, item.status === "approved" ? styles.statusTextApproved : styles.statusTextDraft]}>{item.status === "approved" ? t("hist.statusApproved") : t("hist.statusDraft")}</Text>
                    </View>
                  </View>

                  <View style={styles.offerMeta}>
                    <View style={styles.metaItem}><Text style={styles.metaLabel}>{t("hist.products")}</Text><Text style={styles.metaValue} numberOfLines={1}>{item.products.join(", ") || t("hist.toComplete")}</Text></View>
                    <View style={styles.metaDivider} />
                    <View style={styles.metaItem}><Text style={styles.metaLabel}>{t("hist.priceDiscount")}</Text><Text style={styles.metaValue} numberOfLines={1}>{item.price !== null ? `${item.price} DT` : item.discount || t("hist.toComplete")}</Text></View>
                    <View style={styles.metaDivider} />
                    <View style={styles.metaItem}><Text style={styles.metaLabel}>{t("hist.period")}</Text><Text style={styles.metaValue} numberOfLines={1}>{item.start_date && item.end_date ? `${item.start_date} ${t("range.sep")} ${item.end_date}` : t("hist.toComplete")}</Text></View>
                  </View>

                  <View style={styles.offerFooter}>
                    <View style={[styles.completion, complete ? styles.completionReady : styles.completionMissing]}>
                      <Text style={[styles.completionText, complete ? styles.completionTextReady : styles.completionTextMissing]}>{complete ? t("hist.complete") : tn("hist.missing", item.missing_fields.length)}</Text>
                    </View>
                    {item.alerts.length > 0 && <Text style={styles.alertText}>! {tn("hist.alert", item.alerts.length)}</Text>}
                    <TouchableOpacity
                      accessibilityRole="button"
                      accessibilityLabel={`${t("hist.delete")} — ${item.title || t("hist.offerNo", { id: item.id })}`}
                      style={styles.deleteButton}
                      onPress={() => onDeleteOffer(item)}
                    >
                      <Text style={styles.deleteIcon}>🗑</Text>
                      <Text style={styles.deleteText}>{t("hist.delete")}</Text>
                    </TouchableOpacity>
                    <Text style={styles.openText}>{t("hist.open")}</Text>
                  </View>
                </View>
              </TouchableOpacity>
            );
          })}
        </View>
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  stack: { gap: 15 },
  hero: { backgroundColor: "#173E35", borderRadius: 21, padding: 22, flexDirection: "row", alignItems: "center", gap: 20 },
  heroCopy: { flex: 1 },
  eyebrow: { color: "#87C7B5", fontSize: 8, fontWeight: "900", letterSpacing: 1.1 },
  heroTitle: { color: "#FFFFFF", fontSize: 22, fontWeight: "800", letterSpacing: -0.5, marginTop: 8 },
  heroText: { color: "#BDD0CA", fontSize: 10, lineHeight: 16, marginTop: 6 },
  metrics: { flexDirection: "row", backgroundColor: "#225247", borderRadius: 16, paddingVertical: 13, paddingHorizontal: 8, alignItems: "center" },
  metric: { minWidth: 66, alignItems: "center" },
  metricValue: { color: "#F0C06D", fontSize: 19, fontWeight: "900" },
  metricLabel: { color: "#B2C9C2", fontSize: 7, fontWeight: "800", letterSpacing: 0.5, marginTop: 2 },
  metricDivider: { width: 1, height: 30, backgroundColor: "#3C6B60" },
  toolbar: { backgroundColor: "#FFFFFF", borderWidth: 1, borderColor: "#E2E8E4", borderRadius: 15, padding: 10, flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 12 },
  filters: { flexDirection: "row", gap: 5 },
  filter: { borderRadius: 9, paddingHorizontal: 10, paddingVertical: 7, flexDirection: "row", alignItems: "center", gap: 6 },
  filterActive: { backgroundColor: "#EAF5F1" },
  filterText: { color: "#71807B", fontSize: 9, fontWeight: "700" },
  filterTextActive: { color: "#226B5B", fontWeight: "800" },
  filterCount: { minWidth: 18, height: 18, borderRadius: 9, backgroundColor: "#F0F3F1", alignItems: "center", justifyContent: "center" },
  filterCountActive: { backgroundColor: "#CDE8DE" },
  filterCountText: { color: "#87938F", fontSize: 8, fontWeight: "800" },
  filterCountTextActive: { color: "#276D5D" },
  resultText: { color: "#96A19E", fontSize: 8 },
  list: { gap: 10 },
  offerCard: { backgroundColor: "#FFFFFF", borderRadius: 17, borderWidth: 1, borderColor: "#E2E8E4", flexDirection: "row", overflow: "hidden" },
  offerAccent: { width: 4 },
  offerAccentApproved: { backgroundColor: "#4C9B78" },
  offerAccentDraft: { backgroundColor: "#E3A643" },
  offerBody: { flex: 1, padding: 15 },
  offerTop: { flexDirection: "row", justifyContent: "space-between", gap: 12, alignItems: "flex-start" },
  offerTitleWrap: { flexDirection: "row", gap: 10, alignItems: "center", flex: 1 },
  offerIcon: { width: 38, height: 38, borderRadius: 12, backgroundColor: "#EEF5F2", alignItems: "center", justifyContent: "center" },
  offerIconText: { color: "#2C7463", fontSize: 13, fontWeight: "900" },
  offerCopy: { flex: 1 },
  offerTitle: { color: "#253C36", fontSize: 13, fontWeight: "800" },
  offerDate: { color: "#939E9B", fontSize: 8, marginTop: 4 },
  status: { borderRadius: 999, paddingHorizontal: 8, paddingVertical: 5, flexDirection: "row", alignItems: "center", gap: 5 },
  statusApproved: { backgroundColor: "#E9F6F0" },
  statusDraft: { backgroundColor: "#FFF5E4" },
  statusDot: { width: 6, height: 6, borderRadius: 3 },
  dotApproved: { backgroundColor: "#3E916E" },
  dotDraft: { backgroundColor: "#D99B35" },
  statusText: { fontSize: 7, fontWeight: "900", letterSpacing: 0.3 },
  statusTextApproved: { color: "#287354" },
  statusTextDraft: { color: "#9B681C" },
  offerMeta: { backgroundColor: "#F8FAF8", borderRadius: 11, padding: 10, flexDirection: "row", marginTop: 13 },
  metaItem: { flex: 1, paddingHorizontal: 5 },
  metaLabel: { color: "#99A39F", fontSize: 7, fontWeight: "800", letterSpacing: 0.4 },
  metaValue: { color: "#4B5F59", fontSize: 9, fontWeight: "700", marginTop: 4 },
  metaDivider: { width: 1, backgroundColor: "#E3E9E5" },
  offerFooter: { flexDirection: "row", alignItems: "center", gap: 10, marginTop: 11 },
  completion: { borderRadius: 999, paddingHorizontal: 8, paddingVertical: 5 },
  completionReady: { backgroundColor: "#EDF7F2" },
  completionMissing: { backgroundColor: "#FFF5E5" },
  completionText: { fontSize: 8, fontWeight: "700" },
  completionTextReady: { color: "#347257" },
  completionTextMissing: { color: "#A06D21" },
  alertText: { color: "#B85B4B", fontSize: 8, fontWeight: "700" },
  openText: { color: "#287363", fontSize: 9, fontWeight: "900", marginStart: "auto" },
  deleteButton: { flexDirection: "row", alignItems: "center", gap: 5, borderRadius: 999, paddingHorizontal: 9, paddingVertical: 5, backgroundColor: "#FFF2F0", borderWidth: 1, borderColor: "#F2C3BB" },
  deleteIcon: { fontSize: 9 },
  deleteText: { color: "#B24A3A", fontSize: 8, fontWeight: "800" },
  emptyCard: { backgroundColor: "#FFFFFF", borderWidth: 1, borderColor: "#E2E8E4", borderRadius: 18, padding: 34, alignItems: "center" },
  emptyIcon: { width: 48, height: 48, borderRadius: 16, backgroundColor: "#EEF5F2", alignItems: "center", justifyContent: "center" },
  emptyIconText: { color: "#2B7765", fontSize: 20, fontWeight: "900" },
  emptyTitle: { color: "#2A403A", fontSize: 14, fontWeight: "800", marginTop: 12 },
  emptyText: { color: "#83908C", fontSize: 10, lineHeight: 15, textAlign: "center", maxWidth: 390, marginTop: 5 },
});
