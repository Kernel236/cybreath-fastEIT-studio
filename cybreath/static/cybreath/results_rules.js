// The rules of the Results page that need no browser: tested with node --test (tests/js/). The numbers are those of
// fastEIT (its tables and its summary, cybreath/review.py): here they are only chosen, written and put in order.

// The indices of fastEIT's summary as the page writes them, in the order of the page. digits: decimals shown;
// percent: a share (0-1) written as a percentage.
const INDICES = {
  respiratory_rate: { label: "Respiratory rate", unit: "/min", digits: 1 },
  tidal_volume_used: { label: "Vt used", unit: "mL", digits: 0 },
  tiv: { label: "TIV", unit: "a.u.", digits: 2 },
  share: { label: "Share of the ventilation", unit: "%", percent: true },
  peep: { label: "PEEP", unit: "cmH2O", digits: 1 },
  plateau: { label: "Plateau", unit: "cmH2O", digits: 1 },
  driving_pressure: { label: "Driving pressure", unit: "cmH2O", digits: 1 },
  compliance_ml: { label: "Compliance", unit: "mL/cmH2O", digits: 1 },
  compliance: { label: "Compliance, EIT units", unit: "a.u./cmH2O", digits: 2 },
  gi: { label: "Global inhomogeneity (GI)", unit: "", digits: 2 },
  cov_vd: { label: "Centre of ventilation, ventral → dorsal", unit: "%", percent: true },
  cov_rl: { label: "Centre of ventilation, right → left", unit: "%", percent: true },
  eeli: { label: "EELI", unit: "a.u.", digits: 2 },
};
const REGIONS = ["ventral", "dorsal", "right", "left"];

/** A number of fastEIT written for reading: `digits` decimals at most; a share as a whole percentage; "-" if none. */
export function written(number, digits = 1, percent = false) {
  if (number === null || number === undefined) return "-";
  return percent ? String(Math.round(number * 100)) : String(Number(number.toFixed(digits)));
}

const find = (summary, feature, region = "global") =>
  (summary ?? []).find((row) => row.feature === feature && row.region === region) ?? {};

// Where the tidal volume of the breaths comes from, as fastEIT says it (tidal_volume_source).
const VT_SOURCES = { typed_recording: "typed in the Information", breaths: "measured (median)" };

/** The four numbers on the left of a tidal phase, from fastEIT's summary. */
export function tidalKeyNumbers(phase) {
  const s = phase.summary;
  const vt = find(s, "tidal_volume_used");
  const dp = find(s, "driving_pressure");
  const source = phase.breaths.find((b) => b.mark === "used")?.tidal_volume_source;
  const ventral = written(find(s, "share", "ventral").median, 0, true);
  const dorsal = written(find(s, "share", "dorsal").median, 0, true);
  const gi = find(s, "gi");
  return [
    { name: "Tidal volume", value: written(vt.median, 0), unit: "mL", how: VT_SOURCES[source] ?? "no tidal volume" },
    {
      name: "Driving pressure · compliance",
      value: written(dp.median),
      unit: `cmH2O · ${written(find(s, "compliance_ml").median)} mL/cmH2O`,
      how: dp.n_breaths ? `${dp.n_breaths} breaths with a plateau of ${phase.n_used}` : "no plateau",
    },
    {
      name: "Ventilation ventral / dorsal",
      value: `${ventral} / ${dorsal}`,
      unit: "%",
      how: `centre of ventilation ${written(find(s, "cov_vd").median, 0, true)} % (ventral → dorsal)`,
    },
    {
      name: "Global inhomogeneity (GI)",
      value: written(gi.median, 2),
      unit: "",
      how: `Q1 - Q3: ${written(gi.q1, 2)} - ${written(gi.q3, 2)}`,
    },
  ];
}

/** The step fastEIT marks as the best compliance (100 % of the best): in mL, else in EIT units; null if none. */
export function bestStep(steps) {
  const ml = steps.findIndex((step) => step.compliance_ml_pct_of_best === 100);
  if (ml >= 0) return ml;
  const eit = steps.findIndex((step) => step.compliance_pct_of_best === 100);
  return eit >= 0 ? eit : null;
}

/** The three numbers on the left of a PEEP trial, from its row in the table recordings of fastEIT. */
export function trialKeyNumbers(phase) {
  const r = phase.results;
  const best = bestStep(phase.steps);
  const ml = r.best_peep_compliance_ml !== null;
  return [
    { name: "Crossing PEEP (collapse = overdistension)", value: written(r.crossing_peep), unit: "cmH2O", how: "" },
    {
      name: "Best PEEP, compliance",
      value: written(ml ? r.best_peep_compliance_ml : r.best_peep_compliance),
      unit: ml ? `cmH2O · ${written(phase.steps[best]?.compliance_ml)} mL/cmH2O` : "cmH2O",
      how: ml ? `in EIT units: ${written(r.best_peep_compliance)}` : "in EIT units (no tidal volume)",
    },
    {
      name: `Recruitment-to-inflation (R/I), ${written(r.ri_peep_high)} → ${written(r.ri_peep_low)}`,
      value: written(r.ri, 2),
      unit: "",
      how: `recruited volume ${written(r.recruited_volume_ml, 0)} mL`,
    },
  ];
}

/**
 * Why a PEEP trial fastEIT analysed has no results, and what to do; null when it has them. Without a driving pressure
 * (no plateau in the file, none typed with the steps placed by hand) fastEIT computes no compliance, and without it
 * no collapse, overdistension, crossing PEEP and R/I.
 */
export function missingTrialResults(phase) {
  if (!phase.steps.length) return null; // no steps: the phase needs them, a message of its own
  if (phase.steps.some((step) => step.driving_pressure !== null && step.driving_pressure !== undefined)) return null;
  return (
    "No step has a driving pressure, so fastEIT cannot compute the compliance, collapse and overdistension, the " +
    "crossing PEEP and R/I. Type the ΔP (or the plateau) of each step on the Review page, Steps tab, then Rerun."
  );
}

/** The curves of a trial, its steps by PEEP from low to high (the level of the protocol, else the measured one). */
export function trialCurves(steps) {
  const sorted = [...steps].sort((a, b) => (a.peep_set ?? a.peep) - (b.peep_set ?? b.peep));
  const inMl = sorted.some((step) => step.compliance_ml !== null);
  return {
    peep: sorted.map((step) => step.peep_set ?? step.peep),
    collapse: sorted.map((step) => step.collapse),
    overdistension: sorted.map((step) => step.overdistension),
    compliance: sorted.map((step) => (inMl ? step.compliance_ml : step.compliance)),
    complianceUnit: inMl ? "mL/cmH2O" : "a.u./cmH2O",
    ventral: sorted.map((step) => step.share?.ventral ?? null),
    dorsal: sorted.map((step) => step.share?.dorsal ?? null),
    right: sorted.map((step) => step.share?.right ?? null),
    left: sorted.map((step) => step.share?.left ?? null),
    best: bestStep(sorted), // the best compliance of fastEIT, in this order
  };
}

/**
 * The rows of the Summary tab: one per index fastEIT gave a value for (none without pressure or Vt: those rows would
 * be only dashes), the whole lung (median, quartiles) and the regions.
 */
export function summaryRows(summary) {
  const valued = (feature) => (summary ?? []).some((row) => row.feature === feature && row.median !== null);
  return Object.entries(INDICES)
    .filter(([feature]) => valued(feature))
    .map(([feature, { label, unit, digits = 2, percent = false }]) => {
      const whole = find(summary, feature);
      const known = whole.q1 !== undefined && whole.q1 !== null;
      const quartiles = known ? `${written(whole.q1, digits, percent)} - ${written(whole.q3, digits, percent)}` : "-";
      return {
        feature,
        label,
        unit,
        median: written(whole.median, digits, percent),
        quartiles,
        regions: Object.fromEntries(
          REGIONS.map((region) => [region, written(find(summary, feature, region).median, digits, percent)]),
        ),
      };
    });
}
