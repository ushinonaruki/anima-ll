"""K4 の閉ループの研究用の部品（実験 0045 の関門の道具と、後の ③ の道具が共通に使う）。

【位置づけ】正式な実験ではない。#221 で受理した設計（README §2・§7、`gate_declaration.json` v0.2）を実現する部品で、
Core（Unit の力学・可塑性の規則・Pulse の順序）と、AS1・AS2b の道具（`experiments/as1_closed_loop/as1.py`・
`experiments/as2b_choice/as2b.py`）は変えない。AS2b の部品（I2Decider・CompetitionTap・AS2bWorld・AS2bEffector・
TrialSchedule・audit・sigma・clone・advance_to・sigma_diff）を、そのまま読み込んで使う。

足すもの
- 設計図の選択：K3（0012 の設計図）と K4（`neuroarchitecture_k4.yaml`）。閉ループの足し分（Effector 1 つと
  sK.intent → Effector）は AS1・AS2b と同じ形（`as1_manifest_raw`）で、全 Unit に張る。K3 の足し分は `as1_manifest_raw` と同じ
- K4World：AS2bWorld に「結果の行き先」を足した世界。W_C では手がかりの Receptor、W_R では R（s4）の Receptor x4。
  規則（行動 ID が c の意図にだけ、意図の Pulse ＋ L − 1 に 1 つ予約する）は AS2bWorld と同じ。Σ の世界の規則の欄に
  `consequence_receptor` が一つ増える（AS2b の道具の Σ との違いはこの欄だけ）
- 役：s1〜s3 は AS2b と同じ名前の乱数の流れ `as2b-roles-{seed}` で手がかりの Unit・源 1・源 2。K4 の s4 は結果の Unit R
  （外からの固定の指定。意味の機能の焼き付けではない）
- 受け身の形（K のそれぞれの C0 に当たる）：出口のない設計図そのものと、行動に依らない刺激の列（WB-9 型の還元の基準）
- 配線と脳の値の読み出し（関門の有効性の検査 5 のため。読むだけで変えない）

K3 の閉ループの本体の出生の札（individual_id）は `anima-k3-{seed}` で、AS2b の道具（`anima-as2b-{seed}`）と違う。札は来歴の
ログの RUN の出来事と Snapshot の札にだけ入り、出生の値（乱数は seed だけから引く）・軌道・Σ には入らない。AS2b の道具との同一性は、RUN の来歴を
除いた、発火・感覚・層 A・層 B・Σ（世界の規則の consequence_receptor の欄のほか）で見る。
"""

import importlib.util
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

import yaml

from anima_ll.adapter.clock.fixed_step_clock import FixedStepClock
from anima_ll.adapter.config.yaml_config_source import (
    parse_birth_state,
    parse_environment,
    parse_neuroarchitecture,
)
from anima_ll.bootstrap import Application, build_application
from anima_ll.domain.model.identifiers import ComponentId, JsonValue, PulseNumber, UnitId
from anima_ll.domain.model.manifest import NeuroarchitectureManifest
from anima_ll.domain.port.cognitive_unit import CognitiveUnit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
K4_MANIFEST = HERE / "neuroarchitecture_k4.yaml"
K3_MANIFEST = ROOT / "experiments" / "0012_passive_world" / "neuroarchitecture.yaml"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


AS2B = _load("as2b_tools_for_0045", ROOT / "experiments" / "as2b_choice" / "as2b.py")
AS1 = AS2B.AS1

INTENT_PORT = AS2B.INTENT_PORT
EFFECTOR_ID = AS2B.EFFECTOR_ID
ACTION_IDS = AS2B.ACTION_IDS
PULSE_INTERVAL_SECONDS = AS2B.PULSE_INTERVAL_SECONDS
RESULT_UNIT = "s4"
WORLDS = ("W_C", "W_R")

CONFIGS: dict[str, dict] = {
    "K3": {"manifest": K3_MANIFEST, "units": ("s1", "s2", "s3"),
           "receptor_of": {"s1": "receptor.x1", "s2": "receptor.x2", "s3": "receptor.x3"}},
    "K4": {"manifest": K4_MANIFEST, "units": ("s1", "s2", "s3", "s4"),
           "receptor_of": {"s1": "receptor.x1", "s2": "receptor.x2", "s3": "receptor.x3", "s4": "receptor.x4"}},
}


def _config(config: str) -> dict:
    if config not in CONFIGS:
        raise ValueError(f"構成は {sorted(CONFIGS)} のどれか（{config}）")
    return CONFIGS[config]


# ---- 設計図と実行環境 ----------------------------------------------------------------

def manifest_raw(config: str, *, closed_loop: bool = True) -> dict:
    """設計図の YAML を読み、closed_loop なら Effector 1 つと全 Unit の `intent → effector` の投射だけを足す。

    力学・可塑性・前の投射の値と順は YAML のまま。K3 の閉ループの形は AS1 の `as1_manifest_raw` と同じ（契約テストで照合）。
    """
    c = _config(config)
    raw = yaml.safe_load(c["manifest"].read_text(encoding="utf-8"))
    if closed_loop:
        raw["interfaces"]["effectors"] = [EFFECTOR_ID]
        raw["projections"] = list(raw["projections"]) + [
            {"from": f"{u}.{INTENT_PORT}", "to": EFFECTOR_ID} for u in c["units"]
        ]
    return raw


def environment_raw(config: str, *, with_effector: bool) -> dict:
    raw: dict = {
        "receptors": {r: {"kind": "scripted", "script": {}} for r in _config(config)["receptor_of"].values()},
        "runtime": {"pulse_interval_seconds": PULSE_INTERVAL_SECONDS},
    }
    if with_effector:
        raw["effectors"] = {EFFECTOR_ID: {"kind": "recording"}}
    return raw


# ---- 役 ------------------------------------------------------------------------------

@dataclass(frozen=True)
class K4Roles:
    """AS2b の役（手がかりの Unit・源 1・源 2）に、K4 の結果の Unit R を足す。K3 では result は None。"""

    cue: UnitId
    source1: UnitId
    source2: UnitId
    result: UnitId | None
    config: str

    @property
    def receptor_of(self) -> dict[UnitId, ComponentId]:
        return dict(_config(self.config)["receptor_of"])

    @property
    def cue_receptor(self) -> ComponentId:
        return self.receptor_of[self.cue]

    @property
    def source_receptors(self) -> tuple[ComponentId, ComponentId]:
        return self.receptor_of[self.source1], self.receptor_of[self.source2]

    @property
    def result_receptor(self) -> ComponentId | None:
        return None if self.result is None else self.receptor_of[self.result]

    @property
    def action_of(self) -> dict[UnitId, str]:
        return {self.source1: ACTION_IDS[0], self.source2: ACTION_IDS[1]}

    def consequence_receptor(self, world: str) -> ComponentId:
        """世界の結果の行き先：W_C は手がかりの Receptor、W_R は R の Receptor（K4 だけ）。"""
        if world == "W_C":
            return self.cue_receptor
        if world == "W_R":
            if self.result is None:
                raise ValueError("W_R は K4 だけ（K3 には結果の Unit R がない）")
            return self.result_receptor
        raise ValueError(f"世界は {WORLDS} のどれか（{world}）")

    def as_dict(self) -> dict[str, str | None]:
        return {"cue": self.cue, "source1": self.source1, "source2": self.source2, "result": self.result,
                "cue_receptor": self.cue_receptor, "result_receptor": self.result_receptor,
                "source1_action": ACTION_IDS[0], "source2_action": ACTION_IDS[1], "config": self.config}


def assign_roles(seed: int, config: str = "K4") -> K4Roles:
    """s1〜s3 の並べ替えは AS2b と同じ流れ（`as2b-roles-{seed}`）。K4 の s4 は R。"""
    base = AS2B.assign_roles(seed)
    return K4Roles(base.cue, base.source1, base.source2, RESULT_UNIT if config == "K4" else None, config)


# ---- 世界 ----------------------------------------------------------------------------

class K4World(AS2B.AS2bWorld):
    """AS2bWorld に結果の行き先を足した世界（WB-1〜WB-9 は AS2bWorld のまま）。

    規則：中身が c の意図が Pulse e に来たら、結果の行き先の Receptor に Pulse e ＋ L − 1 の刺激を 1 つ予約する。
    中身が c でない意図には何もしない。respond が偽なら意図を記録するだけ。手がかりの予約は手がかりの Receptor にだけ置く。
    """

    def __init__(self, *, cue_receptor: ComponentId, consequence_receptor: ComponentId, delay: int, rule_c: str,
                 cues: Iterable[PulseNumber] = (), respond: bool = True,
                 exogenous: Iterable[tuple[PulseNumber, ComponentId]] = ()) -> None:
        super().__init__(cue_receptor=cue_receptor, delay=delay, rule_c=rule_c, cues=cues, respond=respond,
                         exogenous=exogenous)
        self.consequence_receptor = consequence_receptor

    def receive_intent(self, pulse: PulseNumber, delta_id: str, source_id: str, action: str) -> None:
        self.intents.append((pulse, delta_id, source_id, action))
        if self.respond and action == self.rule_c:      # 規則が読むのは中身だけ（出どころを使わない：EC-9）
            self.reserve(AS2B.CONSEQUENCE, self.consequence_receptor, pulse + self.delay - 1, origin=delta_id)

    def export_state(self) -> dict[str, JsonValue]:
        state = super().export_state()
        state["rule"]["consequence_receptor"] = self.consequence_receptor
        return state


# ---- 組み立て ------------------------------------------------------------------------

def _birth(seed: int, tag: str):
    return parse_birth_state({"individual_id": f"anima-{tag}-{seed}", "seed": seed})


def build(seed: int, *, config: str = "K4", world: str = "W_C", schedule, delay: int = 2,
          rule_c: str = ACTION_IDS[0], respond: bool = True, outlet: bool = True, world_cues: bool = True,
          exogenous: Iterable[tuple[PulseNumber, ComponentId]] = (), interventions: bool = True,
          log=None, state_sample_interval: int = 0):
    """K3・K4 の閉ループの個体と世界と出口を組み立てる（`as2b.build` と同じ手順。違うのは設計図・役・結果の行き先）。

    - 源の中身は、同じ設計図・同じ seed で組み立てた個体のものをそのまま使う（初期の状態とばらつきが同じ）
    - outlet が偽なら源を包まない（出口を外した個体）。respond が偽なら世界は意図を記録するだけ
    - 返すのは AS2b の AS2bSystem（AS2b の sigma・audit・clone がそのまま使える）。roles は K4Roles
    """
    c = _config(config)
    schedule.check(delay)
    roles = assign_roles(seed, config)
    consequence_receptor = roles.consequence_receptor(world)
    exogenous = list(exogenous)
    if world_cues:
        doubled = sorted(set(exogenous) & {(cue, roles.cue_receptor) for cue in schedule.cues})
        if doubled:
            raise AS2B.ScheduleConflict(f"手がかりを二重に予約する（{doubled[:3]}…）。再生の系では world_cues=False にする")
    the_world = K4World(cue_receptor=roles.cue_receptor, consequence_receptor=consequence_receptor, delay=delay,
                        rule_c=rule_c, cues=schedule.cues if world_cues else (), respond=respond, exogenous=exogenous)
    manifest = parse_neuroarchitecture(manifest_raw(config))
    env = parse_environment(environment_raw(config, with_effector=True))
    log = log if log is not None else AS1.AS1Log()
    tag = config.lower()

    decider = None
    unit_overrides: dict[str, CognitiveUnit] = {}
    if outlet:
        scratch = build_application(manifest, env, _birth(seed, f"{tag}-scratch"),
                                    clock=FixedStepClock(PULSE_INTERVAL_SECONDS), event_log=AS1.AS1Log(keep=()))
        decider = AS2B.I2Decider(schedule.windows, roles.action_of)
        for uid in (roles.source1, roles.source2):
            unit_overrides[uid] = AS2B.CompetitionTap(scratch.units.get(uid), decider)

    holder: dict = {}

    def wrap(store):
        holder["c"] = AS1.InterventionConnections(store, manifest)
        return holder["c"]

    app = build_application(
        manifest, env, _birth(seed, tag),
        clock=FixedStepClock(PULSE_INTERVAL_SECONDS),
        event_log=log,
        receptor_overrides={r: AS1.WorldReceptor(r, the_world) for r in c["receptor_of"].values()},
        effector_overrides={EFFECTOR_ID: AS2B.AS2bEffector(EFFECTOR_ID, the_world)},
        unit_overrides=unit_overrides,
        run_metadata={"tool": "experiments/0045_k4_forward_gate/k4.py", "config": config, "world": world,
                      "roles": roles.as_dict(), "delay": delay, "rule_c": rule_c, "respond": respond,
                      "outlet": outlet, "world_cues": world_cues, "schedule": schedule.as_dict()},
        state_sample_interval=state_sample_interval,
        connection_wrapper=wrap if interventions else None,
    )
    meta = {"config": config, "world": world, "consequence_receptor": consequence_receptor, "delay": delay,
            "rule_c": rule_c, "respond": respond, "outlet": outlet, "world_cues": world_cues}
    return AS2B.AS2bSystem(app, the_world, decider, holder.get("c"), roles, seed, schedule, log, meta)


def build_passive(seed: int, config: str, exogenous: Iterable[tuple[PulseNumber, ComponentId]], log=None):
    """受け身の形（K のそれぞれの C0 に当たる）：出口も Effector もない設計図そのものと、行動に依らない刺激の列。

    AS2b の `build_c0`（AS1 の `build_c0`）と同じ形で、設計図だけを K に替える。世界は意図を受けない（respond=False）。
    """
    c = _config(config)
    receptor_of = c["receptor_of"]
    the_world = AS1.AS1World(consequence_receptor=receptor_of["s1"], delay=2, respond=False, exogenous=exogenous)
    env = parse_environment(environment_raw(config, with_effector=False))
    app = build_application(
        parse_neuroarchitecture(manifest_raw(config, closed_loop=False)), env, _birth(seed, f"{config.lower()}-passive"),
        clock=FixedStepClock(PULSE_INTERVAL_SECONDS), event_log=log if log is not None else AS1.AS1Log(),
        receptor_overrides={r: AS1.WorldReceptor(r, the_world) for r in receptor_of.values()},
    )
    return app, the_world


advance_to = AS2B.advance_to
sigma = AS2B.sigma
sigma_diff = AS2B.sigma_diff
audit = AS2B.audit
clone = AS2B.clone


def cue_events(system) -> list[tuple[PulseNumber, ComponentId]]:
    return [(cue, system.roles.cue_receptor) for cue in system.schedule.cues]


# ---- 配線と脳の値の読み出し（読むだけ） ---------------------------------------------

def wiring_of_manifest(manifest: NeuroarchitectureManifest) -> list[list[JsonValue]]:
    """投射を、設計図の順に [接続の ID, 送り手, 出力路, 受け手, 重み, 可塑か] で並べる。"""
    return [[p.connection_id, p.source_id, p.source_port, p.target_id, p.weight, p.plastic]
            for p in manifest.projections]


def brain_values_of_manifest(manifest: NeuroarchitectureManifest) -> dict[str, JsonValue]:
    """Unit の ID・順・力学と出力の部品の値、可塑性の値、Receptor・Effector、版と Delta の寿命。"""
    plasticity = manifest.plasticity
    return {
        "version": manifest.version,
        "delta_ttl_pulses": manifest.delta_ttl_pulses,
        "receptors": list(manifest.receptor_ids),
        "effectors": list(manifest.effector_ids),
        "units": [[u.unit_id, u.dynamics.kind, dict(sorted(u.dynamics.params.items())), u.output.kind,
                   dict(sorted(u.output.params.items()))] for u in manifest.units],
        "plasticity": None if plasticity is None else {
            "rule": plasticity.rule, "trace": plasticity.trace, "bounds": plasticity.bounds,
            "trace_tau_seconds": plasticity.trace_tau_seconds, "w_min": plasticity.w_min,
            "w_max": plasticity.w_max, "amplitude": plasticity.amplitude},
    }


def runtime_manifest(app: Application) -> NeuroarchitectureManifest:
    """組み立てた個体の Runtime が実際に使う設計図（投射の経路の部品が持つもの）。読むだけ。"""
    return app.pulse_runtime._router._manifest


def expected_manifest(config: str) -> NeuroarchitectureManifest:
    """照合の基準：ハッシュで固定した YAML に、閉ループの足し分だけを足して読み込んだ設計図。"""
    return parse_neuroarchitecture(manifest_raw(config))


def connection_weights(app: Application, manifest: NeuroarchitectureManifest) -> dict[str, float]:
    """固定と可塑の全投射の今の重みを、設計図の接続の ID ごとに読む（読むだけ）。

    介入の包み（AS1 の InterventionConnections）があれば、その中の ConnectionStore の公開の weights() を読む。包みの weights() は
    観察用の写し（last_inner・last_returned）を更新するので使わない（どちらも軌道に効かないが、読み出しで状態を変えない）。
    ConnectionStore の weights() は、内部の値の写しを読むだけの公開の口。export_state() は可塑の辺だけなので使わない。
    """
    store = app.connections
    inner = store.inner if isinstance(store, AS1.InterventionConnections) else store
    weights = inner.weights()
    return {p.connection_id: weights[(p.source_id, p.source_port, p.target_id)] for p in manifest.projections}


def unit_states(app: Application) -> dict[str, JsonValue]:
    return {u.unit_id: u.export_state() for u in app.units.all()}


def receptor_events(log) -> list[list[JsonValue]]:
    """来歴のログの感覚の出来事 [Pulse, Receptor]（ログの順）。"""
    return [[p, r] for p, r in log.sensory()]


def log_intents(log) -> list[list[JsonValue]]:
    """来歴のログの意図の Delta を [作った Pulse, 出どころ, 中身（行動 ID）, Delta の ID] で並べる（CT-E10 の独立の照合のため）。"""
    from anima_ll.domain.model.delta import DeltaKind
    from anima_ll.domain.model.runtime_event import RuntimeEventType
    return [[e.data["created_pulse"], e.data["source_id"], e.data["payload"], e.data["delta_id"]]
            for e in log.of(RuntimeEventType.DELTA) if e.data["kind"] == DeltaKind.INTENT]


def weights_snapshot(app: Application) -> Mapping[str, float]:
    return {cid: v["weight"] for cid, v in app.connections.export_state().items()}
