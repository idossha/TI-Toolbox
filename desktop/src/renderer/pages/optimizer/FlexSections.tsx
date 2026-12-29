/**
 * Flex-search's method-specific sections: objective, electrode parameters, solver, post-run.
 * Ported from the v2.5.0 `tit/gui/flex_search_tab.py` and `tit/gui/components/{electrode_config,
 * solver_params}.py` (removed in v3.0.0; see git tag v2.5.0).
 */
import { FormSection } from "../../ui/Layout";
import { Field, TextInput } from "../../ui/Field";
import { NumberInput } from "../../ui/NumberInput";
import { Select } from "../../ui/Select";
import { Checkbox } from "../../ui/Toggle";
import { SegmentedControl } from "../../ui/SegmentedControl";
import { RoiPicker, type RoiValue } from "../_shared/roi";
import type { EegNet } from "./api";
import {
  type ElectrodeShape,
  type FlexBoundKey,
  type FlexFormState,
  type NonRoiMethod,
  type FocalityMode,
  FLEX_BOUNDS,
  flexFieldError,
  multiThresholdReason,
  sweepCombinationCount,
  thresholdsReason,
} from "./flexConfig";
import { flexCost } from "./cost";
import { ElectrodeHelp } from "../_shared/electrodes/ElectrodeSettings";

/** The option text is the goal's name; what each one optimizes is the field's `help`. A select
 *  whose longest option is a sentence sets its own min-content width and pushes past its grid
 *  column (the label/control overlap measured in round 1). */
export const GOAL_OPTIONS = [
  { value: "mean", label: "Mean TImax" },
  { value: "max", label: "Max TImax (99.9%)" },
  { value: "focality_tf", label: "Threshold-free focality" },
  { value: "focality", label: "Threshold-based focality" },
];

const GOAL_HELP = "Mean TImax maximizes average TImax in the ROI. Max TImax maximizes the 99.9th percentile in the ROI. Threshold-free focality maximizes mean ROI / mean non-ROI TImax, weighted by your intensity preference. Threshold-based focality balances ROI coverage above a threshold against non-ROI exposure above a threshold.";

const POSTPROC_OPTIONS = [
  { value: "max_TI", label: "max_TI" },
  { value: "dir_TI_normal", label: "dir_TI_normal" },
  { value: "dir_TI_tangential", label: "dir_TI_tangential" },
];

const POSTPROC_HELP = "max_TI: the maximum TI envelope over all directions. dir_TI_normal: the envelope along the surface normal. dir_TI_tangential: the maximum envelope over directions within the surface plane.";

/** Offered only on a network target: nothing else has fibers to follow. */
const ALONG_OPTION = { value: "ti_along", label: "TI along the fibers" };
const ALONG_HELP = " TI along the fibers: the envelope along each fiber of the network, instead of in the mask's volume. It takes a Mean or Max goal.";

// `FlexConfig.anisotropy_type` per contracts/generated/config.schema.json documents "scalar"/"vn" only; the v2.5.0
// Qt tab also offered "dir"/"mc", left out pending confirmation `run_flex_search` takes them.
const ANISOTROPY_OPTIONS = [
  { value: "scalar", label: "Isotropic (scalar)" },
  { value: "vn", label: "Volume-normalized (vn)" },
];

const NON_ROI_METHOD_OPTIONS = [
  { value: "everything_else", label: "Everything else (default)" },
  { value: "specific", label: "Specific region" },
];

const FOCALITY_MODE_OPTIONS = [
  { value: "manual", label: "Fixed thresholds" },
  { value: "adaptive", label: "Adaptive thresholds" },
  { value: "multi_threshold", label: "Multi-threshold" },
];

const SHAPE_OPTIONS = [
  { value: "ellipse", label: "Ellipse" },
  { value: "rect", label: "Rectangle" },
];

export type FlexPatch = (patch: Partial<FlexFormState>) => void;

/** A bounded field's input attributes and invalid mark, read from `FLEX_BOUNDS` so the input, its
 *  error and the row gate (`flexFormReason`) cannot drift apart. */
function bounded(form: FlexFormState, key: FlexBoundKey) {
  const b: { min: number; max?: number } = FLEX_BOUNDS[key];
  return { min: b.min, max: b.max, invalid: flexFieldError(form, key) !== undefined };
}

/** Tier 1: the goal, its post-processing, and — when the goal is focal — the focality machinery. */
export function ObjectiveSection({
  form,
  onChange,
  networkTarget,
  nonRoi,
  onNonRoiChange,
  subject,
}: {
  form: FlexFormState;
  onChange: FlexPatch;
  networkTarget: boolean;
  nonRoi: RoiValue;
  onNonRoiChange: (v: RoiValue) => void;
  subject: string | undefined;
}) {
  const isThreshold = form.goal === "focality";
  const isTf = form.goal === "focality_tf";
  const isFocality = isThreshold || isTf;

  return (
    <FormSection title="Objective">
      <>
        <Field label="Goal" help={GOAL_HELP}>
          <Select value={form.goal} onValueChange={(v) => onChange({ goal: v as FlexFormState["goal"] })} options={GOAL_OPTIONS} />
        </Field>
        <Field label="Post-processing" help={networkTarget ? POSTPROC_HELP + ALONG_HELP : POSTPROC_HELP}>
          <Select value={form.postproc} onValueChange={(v) => onChange({ postproc: v as FlexFormState["postproc"] })} options={networkTarget ? [...POSTPROC_OPTIONS, ALONG_OPTION] : POSTPROC_OPTIONS} />
        </Field>
        {isFocality && (
          <Field label="Non-ROI">
            <Select value={form.nonRoiMethod} onValueChange={(v) => onChange({ nonRoiMethod: v as NonRoiMethod })} options={NON_ROI_METHOD_OPTIONS} />
          </Field>
        )}
        {isTf && (
          <Field label="Intensity preference" help="0 optimizes mean ROI / mean non-ROI TImax without an absolute intensity preference. Increasing the weight favors stronger ROI intensity: score = mean(ROI)^(1 + weight) / mean(non-ROI)." error={flexFieldError(form, "intensityWeight")}>
            <NumberInput value={form.intensityWeight} onValueChange={(v) => onChange({ intensityWeight: v ?? 0 })} {...bounded(form, "intensityWeight")} step={0.05} />
          </Field>
        )}
        {isThreshold && (
          <Field label="Threshold mode" className="optimizer-span">
            <SegmentedControl value={form.focalityMode} onValueChange={(v) => onChange({ focalityMode: v as FocalityMode })} options={FOCALITY_MODE_OPTIONS} aria-label="Threshold mode" />
          </Field>
        )}
        {isThreshold && form.focalityMode === "manual" && (
          <Field label="E-field thresholds" help="One value: non-ROI max = ROI min. Two: non-ROI max, ROI min. In V/m." error={thresholdsReason(form.manualThresholds) ?? undefined}>
            <TextInput value={form.manualThresholds} onChange={(e) => onChange({ manualThresholds: e.target.value })} placeholder="e.g. 0.2 or 0.2,0.5" aria-invalid={thresholdsReason(form.manualThresholds) !== null || undefined} />
          </Field>
        )}
        {isThreshold && form.focalityMode === "adaptive" && (
          <>
            <Field label="Non-ROI share" help="Percent of the achievable intensity found by a first mean-optimization run." error={flexFieldError(form, "adaptiveNonRoiPct")}>
              <NumberInput value={form.adaptiveNonRoiPct} onValueChange={(v) => onChange({ adaptiveNonRoiPct: v ?? 30 })} {...bounded(form, "adaptiveNonRoiPct")} unit="%" />
            </Field>
            <Field
              label="ROI share"
              error={flexFieldError(form, "adaptiveRoiPct") ?? (form.adaptiveNonRoiPct >= form.adaptiveRoiPct ? "The non-ROI share must be below the ROI share." : undefined)}
            >
              <NumberInput value={form.adaptiveRoiPct} onValueChange={(v) => onChange({ adaptiveRoiPct: v ?? 70 })} {...bounded(form, "adaptiveRoiPct")} unit="%" />
            </Field>
          </>
        )}
        {isThreshold && form.focalityMode === "multi_threshold" && (
          <>
            <Field label="ROI thresholds" help="Comma-separated percentages, e.g. 70 or 80,70.">
              <TextInput value={form.multiThresholdRoiPcts} onChange={(e) => onChange({ multiThresholdRoiPcts: e.target.value })} />
            </Field>
            <Field label="Non-ROI thresholds" help="Comma-separated percentages, e.g. 20,30,40." error={multiThresholdReason(form) ?? undefined}>
              <TextInput value={form.multiThresholdNonRoiPcts} onChange={(e) => onChange({ multiThresholdNonRoiPcts: e.target.value })} />
            </Field>
          </>
        )}
      </>
      {isThreshold && form.focalityMode === "multi_threshold" && (
        <p className="optimizer-cost optimizer-span">{sweepCombinationCount(form)} threshold combinations · {flexCost(form).line}</p>
      )}
      {isFocality && form.nonRoiMethod === "specific" && (
        <Field label="Non-ROI region" className="optimizer-span" layout="stacked">
          <RoiPicker value={nonRoi} onChange={onNonRoiChange} modes={["cortical", "subcortical", "spherical", "mask"]} subject={subject} />
        </Field>
      )}
    </FormSection>
  );
}

/**
 * Electrode geometry and the current-ratio search. Kept apart from the solver box: electrode
 * parameters belong in an electrode section (memory: feedback_gui_param_placement.md).
 */
export function ElectrodesSection({ form, onChange }: { form: FlexFormState; onChange: FlexPatch }) {
  return (
    <FormSection
      title="Electrodes"
      helpSlot={<ElectrodeHelp />}
      collapsible
      summary={`${form.electrodeShape} · ${form.dimensionWidth}×${form.dimensionHeight} mm · gel ${form.gelThickness} mm · min dist ${form.minElectrodeDistance} mm`}
    >
      <>
        <Field label="Current" required error={flexFieldError(form, "currentMA")}>
          <NumberInput value={form.currentMA} onValueChange={(v) => onChange({ currentMA: v ?? 1 })} unit="mA" {...bounded(form, "currentMA")} step={0.1} />
        </Field>
        <Field label="Shape">
          <SegmentedControl
            value={form.electrodeShape}
            // A flex electrode is a disc: switching to it keeps one diameter (the width).
            onValueChange={(v) => onChange(v === "ellipse" ? { electrodeShape: "ellipse", dimensionHeight: form.dimensionWidth } : { electrodeShape: v as ElectrodeShape })}
            options={SHAPE_OPTIONS}
            aria-label="Electrode shape"
          />
        </Field>
        {form.electrodeShape === "ellipse" ? (
          <Field
            label="Diameter"
            required
            // The full row the (x, y) pair held, so the fields after it keep their columns.
            className="optimizer-span"
            help="Flex-search electrodes are discs (SimNIBS takes one radius)."
            error={flexFieldError(form, "dimensionWidth") ?? (form.dimensionWidth !== form.dimensionHeight ? "Unequal ellipse dimensions are unsupported. Use equal dimensions or a rectangle." : undefined)}
          >
            <NumberInput value={form.dimensionWidth} onValueChange={(v) => onChange({ dimensionWidth: v ?? 8, dimensionHeight: v ?? 8 })} unit="mm" {...bounded(form, "dimensionWidth")} step={0.5} aria-label="Electrode diameter" />
          </Field>
        ) : (
          <Field label="Dimensions (x, y)" required className="optimizer-span" error={flexFieldError(form, "dimensionWidth") ?? flexFieldError(form, "dimensionHeight")}>
            <div style={{ display: "flex", gap: "var(--space-2)" }}>
              <NumberInput value={form.dimensionWidth} onValueChange={(v) => onChange({ dimensionWidth: v ?? 8 })} unit="mm" {...bounded(form, "dimensionWidth")} step={0.5} aria-label="Electrode width" />
              <NumberInput value={form.dimensionHeight} onValueChange={(v) => onChange({ dimensionHeight: v ?? 8 })} unit="mm" {...bounded(form, "dimensionHeight")} step={0.5} aria-label="Electrode height" />
            </div>
          </Field>
        )}
        <Field label="Gel thickness" required error={flexFieldError(form, "gelThickness")}>
          <NumberInput value={form.gelThickness} onValueChange={(v) => onChange({ gelThickness: v ?? 1 })} unit="mm" {...bounded(form, "gelThickness")} step={0.5} />
        </Field>
        <Field
          label="Min distance"
          help="SimNIBS keeps the skin-mesh nodes under any two electrodes at least this far apart. It is not an edge-to-edge gap: the gap between two discs can be a few millimetres smaller."
          error={flexFieldError(form, "minElectrodeDistance")}
        >
          <NumberInput value={form.minElectrodeDistance} onValueChange={(v) => onChange({ minElectrodeDistance: v ?? 5 })} unit="mm" {...bounded(form, "minElectrodeDistance")} step={1} />
        </Field>
        <Field label="Current ratio" help="Search the two-channel current split alongside electrode placement." error={form.optimizeCurrentRatio ? flexFieldError(form, "ratioLevels") : undefined}>
          <div style={{ display: "flex", alignItems: "center", gap: "var(--space-3)" }}>
            <Checkbox checked={form.optimizeCurrentRatio} onCheckedChange={(v) => onChange({ optimizeCurrentRatio: v })} label="Optimize" />
            <NumberInput
              value={form.ratioLevels}
              onValueChange={(v) => onChange({ ratioLevels: v ?? 21 })}
              {...bounded(form, "ratioLevels")}
              invalid={form.optimizeCurrentRatio && flexFieldError(form, "ratioLevels") !== undefined}
              step={1}
              disabled={!form.optimizeCurrentRatio}
              aria-label="Ratio levels"
            />
          </div>
        </Field>
        <Field label="Ratio total current" help="Blank = 2 × electrode current (the 1:1 split stays in range)." error={form.optimizeCurrentRatio ? flexFieldError(form, "ratioTotalMA") : undefined}>
          <NumberInput
            value={form.ratioTotalMA}
            onValueChange={(v) => onChange({ ratioTotalMA: v })}
            unit="mA"
            {...bounded(form, "ratioTotalMA")}
            invalid={form.optimizeCurrentRatio && flexFieldError(form, "ratioTotalMA") !== undefined}
            step={0.1}
            disabled={!form.optimizeCurrentRatio}
          />
        </Field>
      </>
    </FormSection>
  );
}

/** Differential-evolution settings + the conductivity model. The cost line lives beside them. */
export function SolverSection({ form, onChange, eegNets }: { form: FlexFormState; onChange: FlexPatch; eegNets: EegNet[] }) {
  const cost = flexCost(form);
  return (
    <FormSection
      title="Solver"
      collapsible
      summary={`DE · pop ${form.populationSize} · ${form.maxIterations} iter · tol ${form.tolerance}`}
    >
      <>
        <Field label="Optimization runs" help="Higher values increase the chance of finding the global optimum but take longer." error={flexFieldError(form, "nMultistart")}>
          <NumberInput value={form.nMultistart} onValueChange={(v) => onChange({ nMultistart: v ?? 1 })} {...bounded(form, "nMultistart")} step={1} />
        </Field>
        <Field label="Max iterations">
          <NumberInput value={form.maxIterations} onValueChange={(v) => onChange({ maxIterations: v ?? 500 })} min={50} max={2000} step={10} />
        </Field>
        <Field label="Population size">
          <NumberInput value={form.populationSize} onValueChange={(v) => onChange({ populationSize: v ?? 13 })} min={4} max={100} step={1} />
        </Field>
        <Field label="Tolerance" help="Convergence tolerance for the differential evolution optimizer.">
          <NumberInput value={form.tolerance} onValueChange={(v) => onChange({ tolerance: v ?? 0.1 })} min={0.0001} max={1} step={0.01} />
        </Field>
        <Field label="Mutation (min, max)" className="optimizer-span">
          <div style={{ display: "flex", gap: "var(--space-2)", alignItems: "center" }}>
            <NumberInput value={form.mutationMin} onValueChange={(v) => onChange({ mutationMin: v ?? 0.01 })} min={0} max={2} step={0.01} aria-label="Mutation min" />
            <span className="field-help">to</span>
            <NumberInput value={form.mutationMax} onValueChange={(v) => onChange({ mutationMax: v ?? 0.5 })} min={0} max={2} step={0.01} aria-label="Mutation max" />
          </div>
        </Field>
        <Field label="Recombination" help="Recombination probability for differential evolution.">
          <NumberInput value={form.recombination} onValueChange={(v) => onChange({ recombination: v ?? 0.7 })} min={0} max={1} step={0.05} />
        </Field>
      </>
      <Field label="Anisotropy type">
        <Select value={form.anisotropyType} onValueChange={(v) => onChange({ anisotropyType: v as FlexFormState["anisotropyType"] })} options={ANISOTROPY_OPTIONS} />
      </Field>
      <Field label="Anisotropy max ratio">
        <NumberInput value={form.anisoMaxratio} onValueChange={(v) => onChange({ anisoMaxratio: v ?? 10 })} min={1} step={0.5} />
      </Field>
      <Field label="Anisotropy max conductivity" help="S/m">
        <NumberInput value={form.anisoMaxcond} onValueChange={(v) => onChange({ anisoMaxcond: v ?? 2 })} min={0.1} step={0.1} />
      </Field>
      <Field label="Skin region margin" help="Signed valid-skin-region margin. Positive expands the region; negative constricts it.">
        {/* Empty or a lone "-" is NaN, not 0: a 0 written back over the "-" turned -15 into +15. */}
        <NumberInput
          value={Number.isNaN(form.skinRegionMarginMm) ? undefined : form.skinRegionMarginMm}
          onValueChange={(v) => onChange({ skinRegionMarginMm: v ?? Number.NaN })}
          invalid={!Number.isFinite(form.skinRegionMarginMm)}
          unit="mm"
          step={5}
          min={-20}
          max={40}
        />
      </Field>
      <Field label="Landmark exclusion">
        <Checkbox checked={form.avoidLandmarkRegions} onCheckedChange={(v) => onChange({ avoidLandmarkRegions: v })} label="Avoid eye/ear landmarks" />
      </Field>
      <Field label="Skin visualization" help="Overlay valid and invalid electrodes from a net on the valid-skin-region visualization.">
        <Checkbox
          checked={form.visualizeSkinElectrodes}
          onCheckedChange={(v) => onChange({ visualizeSkinElectrodes: v, skinVisualizationNet: v ? form.skinVisualizationNet : undefined })}
          label="Plot EEG net electrodes"
        />
      </Field>
      {form.visualizeSkinElectrodes && (
        <Field label="Visualization EEG net" required>
          <Select
            value={form.skinVisualizationNet}
            onValueChange={(v) => onChange({ skinVisualizationNet: v })}
            options={eegNets.map((n) => ({ value: n.name, label: n.name }))}
            placeholder="Select a net…"
          />
        </Field>
      )}
      <p className="optimizer-cost optimizer-span" data-testid="optimizer-cost-flex">
        {cost.line}
      </p>
    </FormSection>
  );
}

/** Simulations the search runs for you once it has a winner. */
export function PostRunSection({ form, onChange, eegNets }: { form: FlexFormState; onChange: FlexPatch; eegNets: EegNet[] }) {
  return (
    <FormSection title="After the search">
      <>
        <Field label="Simulate" className="optimizer-span">
          <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-2)" }}>
            <Checkbox
              checked={form.runFinalElectrodeSimulation}
              onCheckedChange={(v) => onChange({ runFinalElectrodeSimulation: v })}
              label="Run final electrode simulation"
            />
            <Checkbox
              checked={form.enableMapping}
              onCheckedChange={(v) => onChange({ enableMapping: v, eegNet: v ? form.eegNet : undefined })}
              label="Run simulation with mapped electrodes"
            />
          </div>
        </Field>
        {form.enableMapping && (
          <Field label="EEG net template" required>
            <Select
              value={form.eegNet}
              onValueChange={(v) => onChange({ eegNet: v })}
              options={eegNets.map((n) => ({ value: n.name, label: n.name }))}
              placeholder="Select a net…"
            />
          </Field>
        )}
      </>
    </FormSection>
  );
}
