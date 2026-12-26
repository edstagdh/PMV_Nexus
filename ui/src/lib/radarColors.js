// 4.4.0: the colours a Radar rule can have (backend library_mixins/radar.py RULE_COLORS); "" = amber.
// Bright enough for every Radar colour scheme, and none is a scheme's own accent by default.
import { t } from "./i18n.js";

export const RULE_COLORS = {
  amber: "#fbbf24", rose: "#fb7185", sky: "#38bdf8", violet: "#a78bfa", lime: "#a3e635",
  teal: "#2dd4bf", orange: "#fb923c", pink: "#f472b6", red: "#f87171", indigo: "#818cf8",
};
export const ruleColor = (key) => RULE_COLORS[key] || RULE_COLORS.amber;
export const colorName = (key) => ({
  amber: t("Amber"), rose: t("Rose"), sky: t("Sky"), violet: t("Violet"), lime: t("Lime"),
  teal: t("Teal"), orange: t("Orange"), pink: t("Pink"), red: t("Red"), indigo: t("Indigo"),
}[key] || t("Amber"));
