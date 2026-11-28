from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import json
from .profile import plating_CLASSIFICATION, plating_BASE_CAPACITY, plating_AREA_NAMES
from .rack_slip.service import plating_reconcile_delivery
from .tank_chronicle.contracts import plating_Clock
from .tank_chronicle.service import plating_for_decision, plating_revision_chain, plating_embargo_audit, plating_clock_diagnostics, plating_cutoff_comparison
from .copper_signals.service import plating_learn_geometry, plating_signal_row, plating_support_check, plating_perturbation_paths, plating_feature_quality, plating_summarize_feature_flags
from .dose_tree.service import plating_fit, plating_paired, plating_local_sensitivity, plating_measurement_uncertainty, plating_grouped_fit_effects, plating_attribution_breakdown, plating_scored_revisions, plating_low_high_accounts
from .bath_backtest.service import plating_calibrate, plating_evaluate, plating_benchmark, plating_audit_residuals, plating_reliability_points, plating_choose_operating_threshold
from .bath_backtest.zone_service import plating_build_zone_gates
from .bath_shift.service import plating_watch, plating_conditional_population, plating_isolate_mix, plating_paired_historical_reasons, plating_observable_shift_alerts
from .anode_issue.service import plating_build_plan, plating_judge, plating_affected, plating_reserve_sensitivity, plating_availability_impact
from .plating_issuebook.service import plating_fingerprint

plating_DATA = Path(__file__).resolve().parents[2]/'sample_data'
plating_DEFAULT_INPUT = plating_DATA/'platecell-business-export.csv'
plating_DEFAULT_CLOCK = plating_DATA/'decision-window.json'


class Session:
    def __init__(self, source=plating_DEFAULT_INPUT, specification=plating_DEFAULT_CLOCK):
        payload = Path(source).read_bytes()
        raw_clock = json.loads(Path(specification).read_text(encoding='utf-8'))
        self.clock = plating_Clock(*(datetime.fromisoformat(raw_clock[key]) for key in
                             ('opened','fit_end','calibration_end','scored')), raw_clock['embargo_hours'])
        self.source = plating_reconcile_delivery(payload)
        self.replay = plating_for_decision(self.source.rows,self.clock)
        plating_training = tuple(plating_signal_row(row) for row in self.replay.fit.booked)
        cal_rows = tuple(plating_signal_row(row) for row in self.replay.calibration.booked)
        audit_rows = tuple(plating_signal_row(row) for row in self.replay.audit.booked)
        self.training = plating_training
        self.audit = audit_rows
        self.calibration_rows = cal_rows
        self.by_reference = {row.reference:row for row in self.replay.live}
        self.live_signals = {row.reference:plating_signal_row(row) for row in self.replay.live}
        self.geometry = plating_learn_geometry(plating_training)
        self.model = plating_fit(plating_training)
        self.calibration = plating_calibrate(plating_paired(self.model,cal_rows),plating_CLASSIFICATION)
        baseline = plating_benchmark([row.target for row in plating_training if not row.censored],plating_CLASSIFICATION)
        self.validation = plating_evaluate(plating_paired(self.model,audit_rows),self.calibration,baseline,plating_CLASSIFICATION)
        # 分区校准只看校准窗；留出窗实耗仅用于覆盖率验收，不回灌校准，防止数据泄漏。
        self.zone_gates = plating_build_zone_gates(
            plating_paired(self.model,cal_rows), plating_paired(self.model,audit_rows),
            plating_CLASSIFICATION, plating_AREA_NAMES)
        self.shift = plating_watch(plating_training,tuple(self.live_signals.values()),self.geometry)
        self.candidates = tuple(plating_judge(ticket,self.live_signals[ticket.reference],self.calibration,
                                      plating_support_check(self.live_signals[ticket.reference],self.geometry,
                                                    {row.area for row in plating_training}),self.model,
                                      self.zone_gates[ticket.area].calibration.mapping,
                                      self.zone_gates[ticket.area])
                                for ticket in self.replay.live)
        self.data_key = plating_fingerprint({'payload':self.source.digest,'window':raw_clock,
                                     'estimator':self.model.describe(),'policy':'platecell-1'})

    def evidence(self):
        return {'source': {'delivered':self.source.delivery_count,'accepted':len(self.source.rows),
                            'rejected':len(self.source.rejected),'digest':self.source.digest},
                'replay':plating_embargo_audit(self.replay),'validation':self.validation.public(),
                'model':self.model.describe(),'calibration':self.calibration.public(),
                'zone_gates':[self.zone_gates[area].public() for area in plating_AREA_NAMES],
                'geometry':self.geometry.inspect(),'shift':self.shift.public(),'as_of':self.clock.scored.isoformat()}

    def diagnostics(self):
        incoming = tuple(self.live_signals.values())
        evaluation = plating_paired(self.model,self.audit)
        return {'timeline':plating_clock_diagnostics(self.source.rows,self.replay,self.clock),
                'training_support':plating_feature_quality(self.training,self.geometry),
                'training_residuals':plating_grouped_fit_effects(self.model,self.training),
                'projection_boundaries':plating_low_high_accounts(self.model,incoming),
                'shift_alerts':plating_observable_shift_alerts(incoming,self.training,self.geometry),
                'flagged_signals':plating_summarize_feature_flags(incoming,self.geometry,{row.area for row in self.training}),
                'residuals':plating_audit_residuals(evaluation,self.calibration),
                'reliability':plating_reliability_points(evaluation,self.calibration),
                'operating_threshold':plating_choose_operating_threshold(plating_paired(self.model,self.calibration_rows),self.calibration),
                'outlier_reasons':plating_paired_historical_reasons(incoming,self.geometry,self.training),
                'audited_records':plating_scored_revisions(self.model,self.audit),
                'conditional_drift':plating_conditional_population(self.shift,self.training,incoming),
                'composition':plating_isolate_mix(self.training,incoming),
                'capacity_sensitivity':plating_reserve_sensitivity(self.candidates,plating_BASE_CAPACITY,()),
                'area_impact':plating_availability_impact(self.candidates,plating_BASE_CAPACITY)}

    def preview(self, capacity=plating_BASE_CAPACITY, unavailable=()):
        scenario = {'capacity':capacity,'unavailable':sorted(set(unavailable))}
        plan = plating_build_plan(self.candidates,capacity,scenario['unavailable'])
        key = plating_fingerprint({'source':self.data_key,'scenario':scenario})
        return key, plan, scenario

    def document(self, capacity=plating_BASE_CAPACITY, unavailable=()):
        key,plan,scenario = self.preview(capacity,unavailable)
        return {'scenario':scenario,'fingerprint':key,'summary':plan.summary(),
                'queue':[item.public() for item in plan.queue], 'evidence':self.evidence()}

    def explain(self, reference):
        source = self.by_reference[reference]
        ticket = next(item for item in self.candidates if item.reference==reference)
        return {**ticket.public(),'record':source.public(),
                'revisions':plating_revision_chain(self.source.rows,reference,self.clock.scored),
                'sensitivity':plating_local_sensitivity(self.model,self.live_signals[reference]),
                'measurement_bounds':plating_measurement_uncertainty(self.model,plating_perturbation_paths(source,self.geometry)),
                'importance':plating_attribution_breakdown(self.model,self.live_signals[reference]),
                'cutoff_transition':plating_cutoff_comparison(self.source.rows,reference,self.clock.calibration_end,self.clock.scored)}

    def rejection_manifest(self):
        return [asdict(item) for item in self.source.rejected]

    def difference(self, capacity, unavailable):
        before = self.preview()[1]
        after = self.preview(capacity,unavailable)[1]
        return {'before':before.summary(),'after':after.summary(),'changed':plating_affected(before,after)}
