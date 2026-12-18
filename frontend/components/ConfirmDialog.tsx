import React from "react";
import { Modal, StyleSheet, Text, TouchableOpacity, View } from "react-native";
import { useI18n } from "../i18n";

interface Props {
  visible: boolean;
  title: string;
  message: string;
  warning?: string;
  confirmLabel: string;
  cancelLabel: string;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

/** In-app confirmation (Alert.alert does nothing on web, so we use a Modal). */
export const ConfirmDialog: React.FC<Props> = ({
  visible, title, message, warning, confirmLabel, cancelLabel, busy, onConfirm, onCancel,
}) => {
  const { isRTL } = useI18n();
  return (
    <Modal transparent visible={visible} animationType="fade" onRequestClose={onCancel}>
      <View style={[styles.overlay, { direction: isRTL ? "rtl" : "ltr" }]}>
        <View style={styles.dialog} accessibilityRole="alert">
          <View style={styles.icon}><Text style={styles.iconText}>!</Text></View>
          <Text style={styles.title}>{title}</Text>
          <Text style={styles.message}>{message}</Text>
          {!!warning && <Text style={styles.warning}>{warning}</Text>}
          <View style={styles.actions}>
            <TouchableOpacity style={styles.cancel} onPress={onCancel} disabled={busy}>
              <Text style={styles.cancelText}>{cancelLabel}</Text>
            </TouchableOpacity>
            <TouchableOpacity style={[styles.confirm, busy && styles.confirmBusy]} onPress={onConfirm} disabled={busy}>
              <Text style={styles.confirmText}>{confirmLabel}</Text>
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: "rgba(19,42,38,0.45)", alignItems: "center", justifyContent: "center", padding: 20 },
  dialog: { width: "100%", maxWidth: 400, backgroundColor: "#FFFFFF", borderRadius: 20, padding: 22, alignItems: "center" },
  icon: { width: 44, height: 44, borderRadius: 15, backgroundColor: "#FDEBE8", alignItems: "center", justifyContent: "center" },
  iconText: { color: "#CE5B48", fontSize: 20, fontWeight: "900" },
  title: { color: "#19332D", fontSize: 16, fontWeight: "800", marginTop: 12, textAlign: "center" },
  message: { color: "#5F6F6A", fontSize: 12, lineHeight: 18, marginTop: 8, textAlign: "center" },
  warning: { color: "#8F382E", fontSize: 11, fontWeight: "700", lineHeight: 16, marginTop: 10, textAlign: "center", backgroundColor: "#FFF2F0", borderRadius: 10, padding: 9, width: "100%" },
  actions: { flexDirection: "row", gap: 10, marginTop: 18, width: "100%" },
  cancel: { flex: 1, height: 42, borderRadius: 11, backgroundColor: "#EEF2F0", alignItems: "center", justifyContent: "center" },
  cancelText: { color: "#42564F", fontSize: 12, fontWeight: "800" },
  confirm: { flex: 1, height: 42, borderRadius: 11, backgroundColor: "#CE5B48", alignItems: "center", justifyContent: "center" },
  confirmBusy: { opacity: 0.6 },
  confirmText: { color: "#FFFFFF", fontSize: 12, fontWeight: "800" },
});
