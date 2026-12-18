import { useCallback, useEffect, useState } from "react";
import {
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  useWindowDimensions,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { OfferDetail } from "../components/OfferDetail";
import { LanguageProvider, useI18n } from "../i18n";
import type { TranslationKey } from "../i18n/translations";
import { GenerateScreen } from "../screens/GenerateScreen";
import { HistoryScreen } from "../screens/HistoryScreen";
import { AnalyticsScreen } from "../screens/AnalyticsScreen";
import { api } from "../services/api";
import type { Commerce, Offer, OfferUpdatePayload } from "../services/types";

type Tab = "generate" | "detail" | "history" | "analytics";

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

const NAV_ITEMS: { key: Tab; label: TranslationKey; short: string }[] = [
  { key: "generate", label: "nav.generate", short: "+" },
  { key: "detail", label: "nav.detail", short: "✓" },
  { key: "history", label: "nav.history", short: "≡" },
  { key: "analytics", label: "nav.analytics", short: "A" },
];

export default function AppRoot() {
  return (
    <LanguageProvider>
      <AppContent />
    </LanguageProvider>
  );
}

function AppContent() {
  const { t, isRTL, toggleLang, categoryLabel, cityLabel } = useI18n();
  const { width } = useWindowDimensions();
  const isDesktop = width >= 860;
  const [tab, setTab] = useState<Tab>("generate");
  const [commerces, setCommerces] = useState<Commerce[]>([]);
  const [selectedCommerceId, setSelectedCommerceId] = useState<number | null>(null);
  const [showNewCommerce, setShowNewCommerce] = useState(false);
  const [cName, setCName] = useState("");
  const [cCategory, setCCategory] = useState("");
  const [cCity, setCCity] = useState("");
  const [userText, setUserText] = useState("");
  const [refDate, setRefDate] = useState(() => {
    const today = new Date();
    const localDate = new Date(today.getTime() - today.getTimezoneOffset() * 60_000);
    return localDate.toISOString().slice(0, 10);
  });
  const [activeOffer, setActiveOffer] = useState<Offer | null>(null);
  const [history, setHistory] = useState<Offer[]>([]);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<Offer | null>(null);

  const selectedCommerce = commerces.find((item) => item.id === selectedCommerceId) ?? null;

  const loadCommerces = useCallback(async () => {
    try {
      const list = await api.listCommerces();
      setCommerces(list);
      if (list.length > 0 && selectedCommerceId === null) setSelectedCommerceId(list[0].id);
    } catch (error: unknown) {
      setErrorMsg(errorMessage(error, t("err.service")));
    }
  }, [selectedCommerceId]);

  const loadHistory = useCallback(async () => {
    try {
      setHistory(await api.listOffers(selectedCommerceId ?? undefined));
    } catch (error: unknown) {
      setErrorMsg(errorMessage(error, t("err.loadOffers")));
    }
  }, [selectedCommerceId]);

  useEffect(() => {
    loadCommerces();
  }, [loadCommerces]);

  useEffect(() => {
    if (tab === "history") loadHistory();
  }, [tab, loadHistory]);

  const clearMessages = () => {
    setErrorMsg(null);
    setInfoMsg(null);
  };

  const handleCreateCommerce = async () => {
    if (!cName.trim() || !cCategory.trim() || !cCity.trim()) {
      setErrorMsg(t("err.commerceFields"));
      return;
    }
    setBusy(true);
    clearMessages();
    try {
      const created = await api.createCommerce({
        name: cName.trim(),
        category: cCategory.trim(),
        city: cCity.trim(),
      });
      setCommerces((previous) => [created, ...previous]);
      setSelectedCommerceId(created.id);
      setCName("");
      setCCategory("");
      setCCity("");
      setShowNewCommerce(false);
      setInfoMsg(t("info.commerceReady", { name: created.name }));
    } catch (error: unknown) {
      setErrorMsg(errorMessage(error, t("err.service")));
    } finally {
      setBusy(false);
    }
  };

  const handleGenerate = async () => {
    if (selectedCommerceId === null) {
      setErrorMsg(t("err.selectCommerce"));
      return;
    }
    if (!userText.trim()) {
      setErrorMsg(t("err.describe"));
      return;
    }
    setBusy(true);
    clearMessages();
    try {
      const generated = await api.generateOffer({
        commerce_id: selectedCommerceId,
        user_text: userText.trim(),
        ref_date: refDate.trim() || undefined,
      });
      setActiveOffer(generated);
      setTab("detail");
    } catch (error: unknown) {
      setErrorMsg(errorMessage(error, t("err.service")));
    } finally {
      setBusy(false);
    }
  };

  const handleSaveOffer = async (payload: OfferUpdatePayload): Promise<Offer | null> => {
    if (!activeOffer) return null;
    setBusy(true);
    clearMessages();
    try {
      const updated = await api.updateOffer(activeOffer.id, payload);
      setActiveOffer(updated);
      setInfoMsg(t("info.saved"));
      return updated;
    } catch (error: unknown) {
      setErrorMsg(errorMessage(error, t("err.service")));
      return null;
    } finally {
      setBusy(false);
    }
  };

  const handleApproveOffer = async () => {
    if (!activeOffer) return;
    setBusy(true);
    clearMessages();
    try {
      setActiveOffer(await api.approveOffer(activeOffer.id));
      setInfoMsg(t("info.approved"));
    } catch (error: unknown) {
      setErrorMsg(errorMessage(error, t("err.service")));
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!pendingDelete) return;
    const target = pendingDelete;
    setBusy(true);
    clearMessages();
    try {
      await api.deleteOffer(target.id);
      setHistory((previous) => previous.filter((item) => item.id !== target.id));
      if (activeOffer?.id === target.id) {
        setActiveOffer(null);
        if (tab === "detail") setTab("history");
      }
      setInfoMsg(t("info.deleted"));
    } catch (error: unknown) {
      setErrorMsg(errorMessage(error, t("err.service")));
    } finally {
      setPendingDelete(null);
      setBusy(false);
    }
  };

  const navigation = (
    <View style={isDesktop ? styles.sideNav : styles.mobileNav}>
      {NAV_ITEMS.map((item) => (
        <TouchableOpacity
          key={item.key}
          accessibilityRole="button"
          style={[styles.navItem, !isDesktop && styles.mobileNavItem, tab === item.key && styles.navItemActive]}
          onPress={() => setTab(item.key)}
        >
          <View style={[styles.navIcon, tab === item.key && styles.navIconActive]}>
            <Text style={[styles.navIconText, tab === item.key && styles.navIconTextActive]}>{item.short}</Text>
          </View>
          <Text style={[styles.navLabel, tab === item.key && styles.navLabelActive]}>{t(item.label)}</Text>
          {isDesktop && item.key === "detail" && activeOffer?.missing_fields.length ? (
            <View style={styles.navCount}><Text style={styles.navCountText}>{activeOffer.missing_fields.length}</Text></View>
          ) : null}
        </TouchableOpacity>
      ))}
    </View>
  );

  return (
    <SafeAreaView style={[styles.safe, { direction: isRTL ? "rtl" : "ltr" }]}>
      <StatusBar style="dark" />
      <View style={styles.shell}>
        {isDesktop && (
          <View style={styles.sidebar}>
            <View style={styles.brandRow}>
              <View style={styles.brandMark}><Text style={styles.brandMarkText}>D</Text></View>
              <View><Text style={styles.brandName}>Dellel</Text><Text style={styles.brandProduct}>{t("brand.product")}</Text></View>
            </View>
            {navigation}
            <View style={styles.trustCard}>
              <Text style={styles.trustEyebrow}>{t("trust.eyebrow")}</Text>
              <Text style={styles.trustTitle}>{t("trust.title")}</Text>
              <Text style={styles.trustCopy}>{t("trust.copy")}</Text>
            </View>
            <View style={styles.profileRow}>
              <View style={styles.avatar}><Text style={styles.avatarText}>{selectedCommerce?.name?.slice(0, 2).toUpperCase() || "DL"}</Text></View>
              <View style={styles.profileCopy}>
                <Text style={styles.profileName} numberOfLines={1}>{selectedCommerce?.name || t("profile.default")}</Text>
                <Text style={styles.profileMeta} numberOfLines={1}>{selectedCommerce ? `${categoryLabel(selectedCommerce.category)} · ${cityLabel(selectedCommerce.city)}` : t("profile.configure")}</Text>
              </View>
            </View>
          </View>
        )}

        <View style={styles.main}>
          <View style={styles.topbar}>
            {!isDesktop && (
              <View style={styles.brandRowMobile}>
                <View style={styles.brandMark}><Text style={styles.brandMarkText}>D</Text></View>
                <Text style={styles.brandName}>Dellel</Text>
              </View>
            )}
            <View style={styles.topbarCopy}>
              <Text style={styles.pageEyebrow}>{t("top.eyebrow")}</Text>
              <Text style={styles.pageTitle}>{t(NAV_ITEMS.find((item) => item.key === tab)!.label)}</Text>
            </View>
            <TouchableOpacity
              accessibilityRole="button"
              accessibilityLabel={t("lang.switchLabel")}
              style={styles.langButton}
              onPress={toggleLang}
            >
              <Text style={styles.langGlobe}>🌐</Text>
              <Text style={styles.langText}>{t("lang.switch")}</Text>
            </TouchableOpacity>
            <View style={styles.securePill}><View style={styles.secureDot} /><Text style={styles.secureText}>{t("top.secure")}</Text></View>
          </View>

          {!isDesktop && navigation}

          <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
            <View style={styles.content}>
              {errorMsg && (
                <TouchableOpacity style={styles.errorBanner} onPress={() => setErrorMsg(null)}>
                  <View style={styles.bannerIconError}><Text style={styles.bannerIconText}>!</Text></View>
                  <Text style={styles.errorText}>{errorMsg}</Text><Text style={styles.closeText}>×</Text>
                </TouchableOpacity>
              )}
              {infoMsg && (
                <TouchableOpacity style={styles.infoBanner} onPress={() => setInfoMsg(null)}>
                  <View style={styles.bannerIconSuccess}><Text style={styles.bannerIconText}>✓</Text></View>
                  <Text style={styles.infoText}>{infoMsg}</Text><Text style={styles.closeText}>×</Text>
                </TouchableOpacity>
              )}

              {tab === "generate" && (
                <GenerateScreen
                  commerces={commerces}
                  selectedCommerceId={selectedCommerceId}
                  onSelectCommerce={setSelectedCommerceId}
                  showNewCommerce={showNewCommerce}
                  onToggleNewCommerce={() => setShowNewCommerce((value) => !value)}
                  cName={cName}
                  onChangeCName={setCName}
                  cCategory={cCategory}
                  onChangeCCategory={setCCategory}
                  cCity={cCity}
                  onChangeCCity={setCCity}
                  onCreateCommerce={handleCreateCommerce}
                  userText={userText}
                  onChangeUserText={setUserText}
                  refDate={refDate}
                  onChangeRefDate={setRefDate}
                  onGenerate={handleGenerate}
                  busy={busy}
                />
              )}

              {tab === "detail" && (activeOffer ? (
                <OfferDetail offer={activeOffer} onSave={handleSaveOffer} onApprove={handleApproveOffer} onDelete={() => setPendingDelete(activeOffer)} busy={busy} />
              ) : (
                <View style={styles.emptyCard}>
                  <View style={styles.emptyIcon}><Text style={styles.emptyIconText}>✓</Text></View>
                  <Text style={styles.emptyTitle}>{t("empty.title")}</Text>
                  <Text style={styles.emptyText}>{t("empty.text")}</Text>
                  <TouchableOpacity style={styles.emptyAction} onPress={() => setTab("generate")}><Text style={styles.emptyActionText}>{t("nav.generate")}</Text></TouchableOpacity>
                </View>
              ))}

              {tab === "history" && (
                <HistoryScreen history={history} onSelectOffer={(item) => { setActiveOffer(item); setTab("detail"); }} onDeleteOffer={setPendingDelete} />
              )}
              {tab === "analytics" && <AnalyticsScreen />}
            </View>
          </ScrollView>
        </View>
      </View>

      <ConfirmDialog
        visible={pendingDelete !== null}
        title={t("del.title")}
        message={t("del.message", { title: pendingDelete?.title || t("hist.untitled") })}
        warning={pendingDelete?.status === "approved" ? t("del.approvedWarn") : undefined}
        confirmLabel={t("del.confirm")}
        cancelLabel={t("del.cancel")}
        busy={busy}
        onConfirm={handleConfirmDelete}
        onCancel={() => setPendingDelete(null)}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: "#F5F7F4" },
  shell: { flex: 1, flexDirection: "row" },
  sidebar: { width: 248, backgroundColor: "#FFFFFF", borderEndWidth: 1, borderEndColor: "#E4E9E5", padding: 20 },
  brandRow: { flexDirection: "row", alignItems: "center", gap: 11, marginBottom: 34 },
  brandRowMobile: { flexDirection: "row", alignItems: "center", gap: 9 },
  brandMark: { width: 38, height: 38, borderRadius: 12, backgroundColor: "#116B5B", alignItems: "center", justifyContent: "center" },
  brandMarkText: { color: "#FFFFFF", fontSize: 20, fontWeight: "900" },
  brandName: { color: "#132A26", fontSize: 19, fontWeight: "800", letterSpacing: -0.4 },
  brandProduct: { color: "#7A8985", fontSize: 10, marginTop: 1 },
  sideNav: { gap: 7 },
  mobileNav: { flexDirection: "row", backgroundColor: "#FFFFFF", borderBottomWidth: 1, borderBottomColor: "#E4E9E5", paddingHorizontal: 10 },
  navItem: { minHeight: 48, borderRadius: 12, paddingHorizontal: 10, flexDirection: "row", alignItems: "center", gap: 10 },
  mobileNavItem: { flex: 1, justifyContent: "center", paddingHorizontal: 4, borderRadius: 0 },
  navItemActive: { backgroundColor: "#EAF5F1" },
  navIcon: { width: 28, height: 28, borderRadius: 9, backgroundColor: "#F1F4F2", alignItems: "center", justifyContent: "center" },
  navIconActive: { backgroundColor: "#116B5B" },
  navIconText: { color: "#667671", fontWeight: "800", fontSize: 15 },
  navIconTextActive: { color: "#FFFFFF" },
  navLabel: { color: "#62716D", fontSize: 13, fontWeight: "600" },
  navLabelActive: { color: "#135E52", fontWeight: "800" },
  navCount: { marginStart: "auto", minWidth: 20, height: 20, paddingHorizontal: 5, borderRadius: 10, backgroundColor: "#E8A23A", alignItems: "center", justifyContent: "center" },
  navCountText: { color: "#FFFFFF", fontSize: 10, fontWeight: "800" },
  trustCard: { marginTop: "auto", backgroundColor: "#F3F8F5", borderRadius: 16, padding: 14, borderWidth: 1, borderColor: "#DCEAE3" },
  trustEyebrow: { color: "#38806F", fontSize: 9, fontWeight: "800", letterSpacing: 0.8 },
  trustTitle: { color: "#193B34", fontSize: 13, fontWeight: "800", marginTop: 7 },
  trustCopy: { color: "#70807B", fontSize: 11, lineHeight: 16, marginTop: 4 },
  profileRow: { flexDirection: "row", alignItems: "center", gap: 10, borderTopWidth: 1, borderTopColor: "#EBEFEC", paddingTop: 16, marginTop: 16 },
  avatar: { width: 36, height: 36, borderRadius: 12, backgroundColor: "#E9B45F", alignItems: "center", justifyContent: "center" },
  avatarText: { color: "#513B17", fontSize: 11, fontWeight: "900" },
  profileCopy: { flex: 1 },
  profileName: { color: "#20342F", fontSize: 12, fontWeight: "800" },
  profileMeta: { color: "#87938F", fontSize: 9, marginTop: 2 },
  main: { flex: 1, minWidth: 0 },
  topbar: { minHeight: 76, backgroundColor: "#FFFFFF", borderBottomWidth: 1, borderBottomColor: "#E4E9E5", paddingHorizontal: 24, flexDirection: "row", alignItems: "center", gap: 16 },
  topbarCopy: { flex: 1 },
  pageEyebrow: { color: "#91A09B", fontSize: 9, fontWeight: "800", letterSpacing: 1.1 },
  pageTitle: { color: "#172E29", fontSize: 19, fontWeight: "800", marginTop: 2, letterSpacing: -0.3 },
  langButton: { flexDirection: "row", alignItems: "center", gap: 6, backgroundColor: "#EAF5F1", borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7, borderWidth: 1, borderColor: "#CFE5DC" },
  langGlobe: { fontSize: 12 },
  langText: { color: "#135E52", fontSize: 11, fontWeight: "800" },
  securePill: { flexDirection: "row", alignItems: "center", gap: 7, backgroundColor: "#F4F7F5", borderRadius: 999, paddingHorizontal: 11, paddingVertical: 7 },
  secureDot: { width: 7, height: 7, borderRadius: 4, backgroundColor: "#4A9E79" },
  secureText: { color: "#61716C", fontSize: 10, fontWeight: "700" },
  scroll: { padding: 24, paddingBottom: 48 },
  content: { width: "100%", maxWidth: 1120, alignSelf: "center", gap: 14 },
  errorBanner: { backgroundColor: "#FFF2F0", borderWidth: 1, borderColor: "#F2C3BB", borderRadius: 13, padding: 11, flexDirection: "row", alignItems: "center", gap: 10 },
  infoBanner: { backgroundColor: "#EDF8F2", borderWidth: 1, borderColor: "#B9DECB", borderRadius: 13, padding: 11, flexDirection: "row", alignItems: "center", gap: 10 },
  bannerIconError: { width: 24, height: 24, borderRadius: 8, backgroundColor: "#D85C4A", alignItems: "center", justifyContent: "center" },
  bannerIconSuccess: { width: 24, height: 24, borderRadius: 8, backgroundColor: "#318261", alignItems: "center", justifyContent: "center" },
  bannerIconText: { color: "#FFFFFF", fontWeight: "900" },
  errorText: { color: "#8F382E", fontSize: 12, fontWeight: "600", flex: 1 },
  infoText: { color: "#246247", fontSize: 12, fontWeight: "600", flex: 1 },
  closeText: { color: "#7C8A86", fontSize: 18 },
  emptyCard: { backgroundColor: "#FFFFFF", borderRadius: 20, padding: 34, borderWidth: 1, borderColor: "#E2E8E4", alignItems: "center" },
  emptyIcon: { width: 50, height: 50, borderRadius: 17, backgroundColor: "#EAF5F1", alignItems: "center", justifyContent: "center" },
  emptyIconText: { color: "#19705E", fontSize: 22, fontWeight: "900" },
  emptyTitle: { color: "#19332D", fontSize: 17, fontWeight: "800", marginTop: 14 },
  emptyText: { color: "#71807B", fontSize: 12, textAlign: "center", marginTop: 6, maxWidth: 360, lineHeight: 18 },
  emptyAction: { backgroundColor: "#116B5B", borderRadius: 11, paddingHorizontal: 18, paddingVertical: 11, marginTop: 17 },
  emptyActionText: { color: "#FFFFFF", fontWeight: "800", fontSize: 12 },
});
