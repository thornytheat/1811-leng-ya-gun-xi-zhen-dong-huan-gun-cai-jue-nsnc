from dataclasses import asdict, replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path
import json
from .profile import rolling_CLASSIFICATION, rolling_BASE_CAPACITY
from .roll_signal.service import rolling_reconcile_delivery
from .bearing_history.contracts import rolling_Clock
from .bearing_history.service import rolling_for_decision, rolling_revision_chain, rolling_embargo_audit, rolling_clock_diagnostics, rolling_cutoff_comparison
from .strip_features.service import rolling_learn_geometry, rolling_signal_row, rolling_support_check, rolling_perturbation_paths, rolling_feature_quality, rolling_summarize_feature_flags
from .vibration_lda.service import rolling_fit, rolling_paired, rolling_local_sensitivity, rolling_measurement_uncertainty, rolling_grouped_fit_effects, rolling_attribution_breakdown, rolling_scored_revisions, rolling_low_high_accounts
from .roll_validation.service import rolling_calibrate, rolling_evaluate, rolling_benchmark, rolling_audit_residuals, rolling_reliability_points, rolling_choose_operating_threshold
from .stand_drift.service import rolling_watch, rolling_conditional_population, rolling_isolate_mix, rolling_paired_historical_reasons, rolling_observable_shift_alerts
from .roll_crew.service import rolling_build_plan, rolling_judge, rolling_affected, rolling_reserve_sensitivity, rolling_availability_impact
from .maintenance_permit.service import rolling_fingerprint
from .measurement_uncertainty.service import rolling_audit_ticket, rolling_coerce_profile

rolling_DATA = Path(__file__).resolve().parents[2]/'sample_data'
rolling_DEFAULT_INPUT = rolling_DATA/'millbearing-business-export.csv'
rolling_DEFAULT_CLOCK = rolling_DATA/'decision-window.json'


class Session:
    def __init__(self, source=rolling_DEFAULT_INPUT, specification=rolling_DEFAULT_CLOCK):
        payload = Path(source).read_bytes()
        raw_clock = json.loads(Path(specification).read_text(encoding='utf-8'))
        self.clock = rolling_Clock(*(datetime.fromisoformat(raw_clock[key]) for key in
                             ('opened','fit_end','calibration_end','scored')), raw_clock['embargo_hours'])
        self.source = rolling_reconcile_delivery(payload)
        self.replay = rolling_for_decision(self.source.rows,self.clock)
        rolling_training = tuple(rolling_signal_row(row) for row in self.replay.fit.booked)
        cal_rows = tuple(rolling_signal_row(row) for row in self.replay.calibration.booked)
        audit_rows = tuple(rolling_signal_row(row) for row in self.replay.audit.booked)
        self.training = rolling_training
        self.audit = audit_rows
        self.calibration_rows = cal_rows
        self.by_reference = {row.reference:row for row in self.replay.live}
        self.live_signals = {row.reference:rolling_signal_row(row) for row in self.replay.live}
        self.geometry = rolling_learn_geometry(rolling_training)
        self.model = rolling_fit(rolling_training)
        self.calibration = rolling_calibrate(rolling_paired(self.model,cal_rows),rolling_CLASSIFICATION)
        baseline = rolling_benchmark([row.target for row in rolling_training if not row.censored],rolling_CLASSIFICATION)
        self.validation = rolling_evaluate(rolling_paired(self.model,audit_rows),self.calibration,baseline,rolling_CLASSIFICATION)
        self.shift = rolling_watch(rolling_training,tuple(self.live_signals.values()),self.geometry)
        self.candidates = tuple(rolling_judge(ticket,self.live_signals[ticket.reference],self.calibration,
                                      rolling_support_check(self.live_signals[ticket.reference],self.geometry,
                                                    {row.area for row in rolling_training}),self.model)
                                for ticket in self.replay.live)
        self.data_key = rolling_fingerprint({'payload':self.source.digest,'window':raw_clock,
                                     'estimator':self.model.describe(),'policy':'millbearing-1'})
        self._seen_areas = {row.area for row in rolling_training}

    @lru_cache(maxsize=8)
    def uncertainty_view(self, profile_key):
        """按录入的误差范围重算逐单角点试算，并把稳健风险合并回候选单。"""
        profile = rolling_coerce_profile(dict(zip(('rms_band','oil_heat','strip_speed','run_hours'),profile_key,strict=True)))
        audits = {}
        enriched = []
        for ticket, candidate in zip(self.replay.live, self.candidates, strict=True):
            audit = rolling_audit_ticket(ticket, self.model, self.calibration, self.geometry,
                                         self._seen_areas, profile)
            audits[ticket.reference] = audit
            merged_reasons = candidate.reasons + audit.reasons
            uncertainty = {'margins': profile.public(), 'corner_count': audit.corner_count,
                           'supported_count': audit.supported_count,
                           'robust_risk': audit.robust_risk}
            enriched.append(replace(candidate, reasons=merged_reasons,
                                    risk_value=audit.robust_risk, uncertainty=uncertainty))
        return profile, tuple(enriched), audits

    def evidence(self):
        return {'source': {'delivered':self.source.delivery_count,'accepted':len(self.source.rows),
                            'rejected':len(self.source.rejected),'digest':self.source.digest},
                'replay':rolling_embargo_audit(self.replay),'validation':self.validation.public(),
                'model':self.model.describe(),'calibration':self.calibration.public(),
                'geometry':self.geometry.inspect(),'shift':self.shift.public(),'as_of':self.clock.scored.isoformat()}

    def diagnostics(self):
        incoming = tuple(self.live_signals.values())
        evaluation = rolling_paired(self.model,self.audit)
        return {'timeline':rolling_clock_diagnostics(self.source.rows,self.replay,self.clock),
                'training_support':rolling_feature_quality(self.training,self.geometry),
                'training_residuals':rolling_grouped_fit_effects(self.model,self.training),
                'projection_boundaries':rolling_low_high_accounts(self.model,incoming),
                'shift_alerts':rolling_observable_shift_alerts(incoming,self.training,self.geometry),
                'flagged_signals':rolling_summarize_feature_flags(incoming,self.geometry,{row.area for row in self.training}),
                'residuals':rolling_audit_residuals(evaluation,self.calibration),
                'reliability':rolling_reliability_points(evaluation,self.calibration),
                'operating_threshold':rolling_choose_operating_threshold(rolling_paired(self.model,self.calibration_rows),self.calibration),
                'outlier_reasons':rolling_paired_historical_reasons(incoming,self.geometry,self.training),
                'audited_records':rolling_scored_revisions(self.model,self.audit),
                'conditional_drift':rolling_conditional_population(self.shift,self.training,incoming),
                'composition':rolling_isolate_mix(self.training,incoming),
                'capacity_sensitivity':rolling_reserve_sensitivity(self.candidates,rolling_BASE_CAPACITY,()),
                'area_impact':rolling_availability_impact(self.candidates,rolling_BASE_CAPACITY)}

    def preview(self, capacity=rolling_BASE_CAPACITY, unavailable=(), uncertainty=None):
        profile = rolling_coerce_profile(uncertainty)
        _, candidates, _ = self.uncertainty_view(profile.key())
        scenario = {'capacity':capacity,'unavailable':sorted(set(unavailable)),
                    'uncertainty':profile.public()}
        plan = rolling_build_plan(candidates,capacity,scenario['unavailable'])
        key = rolling_fingerprint({'source':self.data_key,'scenario':scenario})
        return key, plan, scenario

    def document(self, capacity=rolling_BASE_CAPACITY, unavailable=(), uncertainty=None):
        key,plan,scenario = self.preview(capacity,unavailable,uncertainty)
        return {'scenario':scenario,'fingerprint':key,'summary':plan.summary(),
                'queue':[rolling_item.public() for rolling_item in plan.queue], 'evidence':self.evidence()}

    def explain(self, reference, uncertainty=None):
        source = self.by_reference[reference]
        profile = rolling_coerce_profile(uncertainty)
        _, _, audits = self.uncertainty_view(profile.key())
        ticket = next(rolling_item for rolling_item in self.candidates if rolling_item.reference==reference)
        return {**ticket.public(),'record':source.public(),
                'revisions':rolling_revision_chain(self.source.rows,reference,self.clock.scored),
                'sensitivity':rolling_local_sensitivity(self.model,self.live_signals[reference]),
                'measurement_bounds':rolling_measurement_uncertainty(self.model,rolling_perturbation_paths(source,self.geometry)),
                'importance':rolling_attribution_breakdown(self.model,self.live_signals[reference]),
                'uncertainty_audit':audits[reference].public() if profile.active else None,
                'cutoff_transition':rolling_cutoff_comparison(self.source.rows,reference,self.clock.calibration_end,self.clock.scored)}

    def rejection_manifest(self):
        return [asdict(rolling_item) for rolling_item in self.source.rejected]

    def difference(self, capacity, unavailable, uncertainty=None):
        profile = rolling_coerce_profile(uncertainty)
        before = self.preview()[1]
        after = self.preview(capacity,unavailable,profile)[1]
        return {'before':before.summary(),'after':after.summary(),'changed':rolling_affected(before,after)}
