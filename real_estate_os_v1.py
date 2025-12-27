# real_estate_os_v1.py
from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import streamlit as st

# PDF export (ReportLab)
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

# =========================
# Personal Real Estate Operating System — V1.5
# - Auto-save snapshot + candidates + history log
# - Monthly check-in (milestones + congrats)
# - Property Filter (Green/Amber/Red) + Diligence checklist + Multiple candidates
# - 7/9/11 year roadmap (Base/Best/Worst)
# - PDF export report
# =========================

st.set_page_config(page_title="Real Estate OS", page_icon="🏠", layout="wide")


# -------------------------
# File storage helpers
# -------------------------
def data_dir() -> str:
    d = os.path.join(os.path.dirname(__file__) if "__file__" in globals() else ".", "data")
    os.makedirs(d, exist_ok=True)
    return d


def load_json(path: str, default: Any) -> Any:
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return default


def save_json(path: str, obj: Any) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, path)


def now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


# -------------------------
# Data models
# -------------------------
@dataclass
class Snapshot:
    name: str = "Juan"
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)

    # Baseline finances
    annual_income_gbp: float = 32000.0
    monthly_savings_gbp: float = 800.0
    cash_savings_gbp: float = 15000.0
    emergency_fund_months: float = 3.0

    # Property readiness
    target_deposit_gbp: float = 20000.0
    deposit_saved_gbp: float = 12000.0
    purchase_costs_gbp: float = 6000.0  # fees + initial buffer
    credit_ok: bool = True
    stable_income_months: int = 12

    # Risk preferences
    risk_tolerance: str = "Medium"  # Low / Medium / High

    # Current property status
    properties_owned: int = 0
    owns_property_1: bool = False
    property_1_stable: bool = False
    value_add_done: bool = False
    rental_fallback_viable: bool = False

    # Plan preferences
    wants_hybrid_path: bool = True
    notes: str = ""


@dataclass
class CandidateProperty:
    id: str
    label: str = "Candidate A"

    # Basic numbers
    asking_price_gbp: float = 220000.0
    estimated_market_value_now_gbp: float = 230000.0
    estimated_market_value_after_gbp: float = 250000.0
    deposit_percent: float = 10.0
    interest_rate_percent: float = 5.5
    mortgage_term_years: int = 30

    # Rent / fallback
    monthly_rent_conservative_gbp: float = 1100.0
    rental_demand: str = "Medium"  # Strong / Medium / Weak
    can_be_lodger_househack: bool = False

    # Property characteristics
    condition: str = "Light refurb"  # Turnkey / Light refurb / Medium refurb / Heavy refurb
    value_add_types: List[str] = field(default_factory=lambda: ["Kitchen/Bath"])
    planning_or_structural_risk: str = "None"  # None / Medium / High
    property_type_risk: str = "Standard"  # Standard / Somewhat niche / Niche
    already_optimised: bool = False

    # Diligence (progress)
    diligence: Dict[str, bool] = field(default_factory=dict)
    notes: str = ""


@dataclass
class CheckInEntry:
    date: str
    deposit_saved_gbp: float
    cash_savings_gbp: float
    emergency_fund_months: float
    monthly_savings_gbp: float
    annual_income_gbp: float
    notes: str = ""
    stage: int = 0
    stage_title: str = ""


# -------------------------
# Business logic helpers
# -------------------------
def gbp(x: float) -> str:
    return f"£{x:,.0f}"


def clamp(n: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, n))


def safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0


def monthly_payment_interest_only(loan_amount: float, annual_rate_pct: float) -> float:
    r = annual_rate_pct / 100.0
    return loan_amount * r / 12.0


# -------------------------
# Stage logic
# -------------------------
def determine_stage(s: Snapshot) -> Tuple[int, str]:
    """
    Stages:
      0: Foundation (build capital + optionality)
      1: Ready to pursue Property #1 (structurally ready)
      2: Owns Property #1, stabilising / preparing hybrid
      3: Hybrid-ready (can consider #2 in a durable way)
    """
    if s.owns_property_1 or s.properties_owned >= 1:
        if not s.property_1_stable:
            return 2, "Stage 2 — Stabilise Property #1"
        if s.wants_hybrid_path:
            if s.value_add_done and s.rental_fallback_viable and s.emergency_fund_months >= 3 and s.monthly_savings_gbp > 0:
                return 3, "Stage 3 — Hybrid-ready (save + optional refi path alive)"
            return 2, "Stage 2 — Stabilise + Prepare Hybrid"
        return 2, "Stage 2 — Stabilise + Plan Next Move"

    deposit_total = s.deposit_saved_gbp
    costs_total = s.purchase_costs_gbp

    readiness_score = 0
    if s.credit_ok:
        readiness_score += 1
    if s.stable_income_months >= 12:
        readiness_score += 1
    if s.emergency_fund_months >= 3:
        readiness_score += 1
    if deposit_total >= s.target_deposit_gbp:
        readiness_score += 1
    if (s.cash_savings_gbp - deposit_total) >= costs_total:
        readiness_score += 1

    if readiness_score >= 4:
        return 1, "Stage 1 — Ready to pursue Property #1 (structurally ready)"
    return 0, "Stage 0 — Foundation (build capital + optionality)"


def milestones_for_stage(s: Snapshot, stage: int) -> List[Tuple[str, bool, str]]:
    deposit_total = s.deposit_saved_gbp
    costs_total = s.purchase_costs_gbp

    if stage == 0:
        return [
            ("Emergency fund ≥ 3 months", s.emergency_fund_months >= 3, "Prevents forced selling if life happens."),
            ("Stable income ≥ 12 months", s.stable_income_months >= 12, "Improves approval odds and reduces fragility."),
            ("Deposit saved ≥ target", deposit_total >= s.target_deposit_gbp, "Unlocks serious viewings."),
            ("Purchase costs buffer covered", (s.cash_savings_gbp - deposit_total) >= costs_total, "Stops you draining safety reserves."),
            ("Savings rate positive", s.monthly_savings_gbp > 0, "You need ongoing capital formation."),
        ]
    if stage == 1:
        return [
            ("Deposit + costs ready", (deposit_total >= s.target_deposit_gbp) and ((s.cash_savings_gbp - deposit_total) >= costs_total),
             "Allows you to offer without breaking your safety net."),
            ("Emergency fund ≥ 3 months", s.emergency_fund_months >= 3, "Your first property must not create panic."),
            ("Stable income ≥ 12 months", s.stable_income_months >= 12, "Mortgage process is smoother and less fragile."),
            ("Credit profile ok", s.credit_ok, "Bad credit reduces options and worsens terms."),
        ]
    if stage == 2:
        return [
            ("Property #1 stable", s.property_1_stable, "You only scale from stability."),
            ("Savings restarted", s.monthly_savings_gbp > 0, "2nd purchase comes from savings + (optional) released equity."),
            ("Rental fallback viable", s.rental_fallback_viable, "Protects you if you need to move/change strategy."),
            ("Value-add completed", s.value_add_done, "Hybrid acceleration needs bank-recognised improvements."),
            ("Emergency fund ≥ 3 months", s.emergency_fund_months >= 3, "Prevents cascade failure."),
        ]
    if stage == 3:
        return [
            ("Buffer maintained (≥ 3 months)", s.emergency_fund_months >= 3, "Portfolio growth must not reduce resilience."),
            ("Savings positive", s.monthly_savings_gbp > 0, "You need ongoing capital formation."),
            ("Rental fallback remains viable", s.rental_fallback_viable, "Base must remain robust while you add complexity."),
        ]
    return []


def advisory_for_stage(s: Snapshot, stage: int) -> List[Tuple[str, str]]:
    msgs: List[Tuple[str, str]] = []

    if stage == 0:
        msgs.append(("Primary focus", "Build capital + optionality. At 20, your edge is flexibility and time, not leverage."))
        msgs.append(("Next actions", "1) Grow income trajectory. 2) Keep a strict savings rate. 3) Build a real buffer. "
                                    "4) Practice deal analysis weekly with zero pressure."))
        msgs.append(("Avoid", "Don’t rush into BTL/company structures. Don’t buy a forever-home if your goal is a portfolio."))

    elif stage == 1:
        msgs.append(("You’re structurally ready", "Congrats — you’ve met conditions to start serious viewings. Readiness ≠ obligation. Be selective."))
        msgs.append(("Hybrid-safe rule", "Only consider Property #1 if: (a) livable immediately, (b) clear bank-recognised value-add, "
                                         "(c) you can hold it even if refinance never happens, (d) rental fallback is strong."))
        msgs.append(("Order of ops", "1) Broker affordability check. 2) Letting agent rent comps. 3) View 10+ properties. "
                                     "4) Use Property Filter + Diligence checklist for every candidate."))
        msgs.append(("Common trap", "Buying already-optimised property usually kills hybrid acceleration — you’ll be saving-only."))

    elif stage == 2:
        msgs.append(("Primary focus", "Stabilise Property #1 first. Speed = how long you stay able to buy again."))
        if s.wants_hybrid_path:
            msgs.append(("Hybrid guidance", "Hybrid = save + optional partial refinance. Refi is a bonus, not required. "
                                            "Document value-add; keep receipts; before/after photos."))
        msgs.append(("Order of ops", "1) Restore buffer. 2) Finish value-add. 3) Validate rental fallback. 4) Broker re-check before #2."))
        msgs.append(("Do NOT", "Don’t use all equity or all cash. Fragile speed becomes being stuck."))

    elif stage == 3:
        msgs.append(("You’re hybrid-ready", "Congrats — stability gates are met. A second acquisition becomes realistic."))
        msgs.append(("Proceed safely", "Deposit #2 should come from (1) ongoing savings + (2) only conservative equity release. "
                                       "If refi under-delivers, plan still works (just slower)."))
        msgs.append(("Next actions", "1) Broker worst-case affordability. 2) Decide: live-in move vs straight rental. "
                                     "3) Run candidates through filter + diligence."))
        msgs.append(("Structure note", "At 2 properties, LTD structure is often premature. Consider later for new acquisitions when tax drag is real."))

    return msgs


# -------------------------
# Property Filter Scoring (Green/Amber/Red)
# -------------------------
def score_property(candidate: CandidateProperty, snap: Snapshot) -> Dict[str, object]:
    reasons_good: List[str] = []
    warnings: List[str] = []

    deposit_amt = candidate.asking_price_gbp * (candidate.deposit_percent / 100.0)
    loan_amt = max(0.0, candidate.asking_price_gbp - deposit_amt)

    io_payment = monthly_payment_interest_only(loan_amt, candidate.interest_rate_percent)
    stress_rate = candidate.interest_rate_percent + (2.0 if snap.risk_tolerance == "Low" else 3.0)
    io_payment_stress = monthly_payment_interest_only(loan_amt, stress_rate)

    non_mortgage_buffer = 1.15
    rent = candidate.monthly_rent_conservative_gbp
    cover_now = safe_div(rent, io_payment * non_mortgage_buffer) if io_payment > 0 else 0.0
    cover_stress = safe_div(rent, io_payment_stress * non_mortgage_buffer) if io_payment_stress > 0 else 0.0

    uplift = candidate.estimated_market_value_after_gbp - candidate.estimated_market_value_now_gbp
    uplift_pct = safe_div(uplift, candidate.asking_price_gbp)

    discount = candidate.estimated_market_value_now_gbp - candidate.asking_price_gbp
    discount_pct = safe_div(discount, candidate.asking_price_gbp)

    cash_after_deposit_and_costs = snap.cash_savings_gbp - deposit_amt - snap.purchase_costs_gbp

    score = 50

    # A) Hybrid viability / value-add
    if candidate.already_optimised:
        score -= 15
        warnings.append("Already optimised (‘done up’/priced efficiently) — forced upside harder; hybrid acceleration likely slower.")
    else:
        score += 5
        reasons_good.append("Not fully optimised — more room for forced value-add.")

    if uplift >= 15000:
        score += 12
        reasons_good.append(f"Clear value-add potential: uplift {gbp(uplift)}.")
    elif uplift >= 5000:
        score += 5
        reasons_good.append(f"Some value-add potential: uplift {gbp(uplift)}.")
    else:
        score -= 8
        warnings.append("Low/unclear uplift — assume saving-only; don’t rely on refinance.")

    if discount_pct >= 0.05:
        score += 8
        reasons_good.append(f"As-is looks discounted vs your estimate by ~{discount_pct*100:.1f}% (if comps correct).")
    elif discount_pct <= -0.03:
        score -= 10
        warnings.append("Asking appears above your as-is estimate — overpay risk (hybrid becomes fragile).")

    va = set(candidate.value_add_types)
    if "Kitchen/Bath" in va:
        score += 4
    if "EPC upgrade" in va:
        score += 4
        reasons_good.append("EPC/efficiency upgrade is bank-recognised and future-resilient.")
    if "Layout/Bedroom" in va:
        score += 6
        reasons_good.append("Layout/bedroom optimisation can materially change valuation and rent.")

    if len(va) == 0:
        score -= 8
        warnings.append("No clear value-add levers selected — hybrid speed depends on luck/timing.")

    # Condition / execution risk
    if candidate.condition == "Turnkey":
        score -= 6
        warnings.append("Turnkey often means less forced upside (comfort ↑, hybrid speed ↓).")
    elif candidate.condition == "Light refurb":
        score += 5
    elif candidate.condition == "Medium refurb":
        score += 2
        warnings.append("Medium refurb: upside possible, but overruns can slow hybrid.")
    else:
        score -= 10
        warnings.append("Heavy refurb increases timeline/overrun risk — can delay Stage 3 significantly.")

    # B) Downside protection / rental fallback
    if candidate.rental_demand == "Strong":
        score += 8
        reasons_good.append("Rental demand strong — fallback optionality improved.")
    elif candidate.rental_demand == "Medium":
        score += 2
    else:
        score -= 12
        warnings.append("Rental demand weak — fallback poor; lock-in risk ↑.")

    if candidate.can_be_lodger_househack:
        score += 6
        reasons_good.append("Lodger/house-hack potential — accelerates savings/buffer rebuild.")

    # Stress survival proxy (fallback)
    if cover_stress >= 1.1:
        score += 8
        reasons_good.append("Conservative rent covers rough interest-only costs even under stress proxy (strong fallback).")
    elif cover_stress >= 0.9:
        score += 2
        warnings.append("Under stress proxy, fallback is tight. Increase buffers; don’t rely on refi timing.")
    else:
        score -= 10
        warnings.append("Under stress proxy, rental likely won’t cover costs — trapped risk ↑ if life changes.")

    # Risk flags
    if candidate.planning_or_structural_risk == "High":
        score -= 18
        warnings.append("High planning/structural risk — can destroy timelines and refi assumptions.")
    elif candidate.planning_or_structural_risk == "Medium":
        score -= 8
        warnings.append("Medium planning/structural risk — diligence needed before commitment.")

    if candidate.property_type_risk == "Niche":
        score -= 10
        warnings.append("Niche property type can reduce lender appetite and slow exits/refi.")
    elif candidate.property_type_risk == "Somewhat niche":
        score -= 4

    # Cash reality check
    if cash_after_deposit_and_costs < 0:
        score -= 20
        warnings.append("Cash insufficient for deposit + your costs buffer — you may drain safety reserves to complete.")
    else:
        reasons_good.append(f"After deposit + costs buffer, est remaining cash: {gbp(cash_after_deposit_and_costs)}.")

    # Tune by risk tolerance
    if snap.risk_tolerance == "Low":
        if candidate.condition in ("Medium refurb", "Heavy refurb"):
            score -= 4
        if cover_stress < 1.0:
            score -= 4
    elif snap.risk_tolerance == "High":
        if candidate.condition == "Medium refurb":
            score += 2

    score = int(clamp(score, 0, 100))

    hard_red = False
    if cash_after_deposit_and_costs < -1000:
        hard_red = True
    if candidate.planning_or_structural_risk == "High":
        hard_red = True
    if candidate.rental_demand == "Weak" and not candidate.can_be_lodger_househack:
        hard_red = True

    if hard_red or score < 45:
        band = "RED"
    elif score < 70:
        band = "AMBER"
    else:
        band = "GREEN"

    numbers = {
        "deposit_amount": deposit_amt,
        "loan_amount": loan_amt,
        "interest_only_payment": io_payment,
        "stress_rate_used": stress_rate,
        "interest_only_payment_stress": io_payment_stress,
        "rent_coverage_now": cover_now,
        "rent_coverage_stress": cover_stress,
        "uplift": uplift,
        "uplift_pct": uplift_pct,
        "discount": discount,
        "discount_pct": discount_pct,
        "cash_after_deposit_and_costs": cash_after_deposit_and_costs,
    }

    return {
        "score": score,
        "band": band,
        "reasons_good": reasons_good,
        "warnings": warnings,
        "numbers": numbers,
    }


# -------------------------
# Diligence checklist logic
# -------------------------
DILIGENCE_STEPS = [
    ("broker_check", "Mortgage broker affordability check (worst-case rate scenario)"),
    ("letting_agent_rent", "Letting agent confirms conservative rent + demand"),
    ("viewing_notes", "Viewing notes completed + photos (layout, damp, electrics, roof, boiler)"),
    ("survey_plan", "Survey plan decided (HomeBuyer / Building Survey)"),
    ("builder_quotes", "At least 2 builder quotes for value-add works"),
    ("works_budget", "Works budget includes contingency (10–15%)"),
    ("legal_title_redflags", "Solicitor/title red flags checked (lease, covenants, access, boundaries)"),
    ("exit_plan", "Exit plan written (live-in / rent / sell) if refinance fails"),
    ("refi_not_required", "Confirmed you can hold without refinance (buffers + affordability)"),
    ("evidence_pack", "Evidence pack ready (receipts + before/after photos + timeline)"),
]


def init_diligence_dict() -> Dict[str, bool]:
    return {k: False for k, _ in DILIGENCE_STEPS}


def diligence_completion(d: Dict[str, bool]) -> Tuple[int, int]:
    total = len(DILIGENCE_STEPS)
    done = sum(1 for k, _ in DILIGENCE_STEPS if d.get(k, False))
    return done, total


# -------------------------
# Roadmap simulator (simple + honest)
# -------------------------
def simulate_roadmap(
    snap: Snapshot,
    years: int,
    annual_income_growth_pct: float,
    annual_savings_growth_pct: float,
    deposit_target_2: float,
    purchase_costs_2: float,
    refi_equity_release_base: float,
    refi_equity_release_best: float,
    refi_equity_release_worst: float,
) -> Dict[str, Any]:
    """
    A simple planner:
    - Uses savings + optional equity release to estimate when you can fund deposit #2.
    - Outputs Base/Best/Worst tables.
    This does NOT predict markets; it's a capital readiness map.
    """

    def run_scenario(equity_release: float, label: str) -> List[Dict[str, Any]]:
        income = snap.annual_income_gbp
        monthly_sav = snap.monthly_savings_gbp
        cash = snap.cash_savings_gbp
        dep = snap.deposit_saved_gbp

        rows: List[Dict[str, Any]] = []
        unlocked_year: Optional[int] = None

        for y in range(1, years + 1):
            income *= (1 + annual_income_growth_pct / 100.0)
            monthly_sav *= (1 + annual_savings_growth_pct / 100.0)

            # Add annual savings into cash (very simplified)
            annual_savings = monthly_sav * 12.0
            cash += annual_savings

            # If you're Stage 2/3, assume some portion of savings goes specifically to "next deposit pot"
            # Here we just treat deposit pot as growing at 60% of new savings by default.
            dep += annual_savings * 0.60

            # Equity release added once (conservative: not immediate)
            equity_added = 0.0
            if y == 2:  # only consider refi around year 2 (after stabilisation + value-add)
                equity_added = equity_release
                dep += equity_added

            needed = deposit_target_2
            costs = purchase_costs_2

            # Condition: have deposit pot + enough leftover cash for costs buffer
            # We approximate "costs buffer" as cash minus (deposit pot used) >= costs.
            ready = (dep >= needed) and ((cash - needed) >= costs)

            if ready and unlocked_year is None:
                unlocked_year = y

            rows.append({
                "Year": y,
                "Income (est)": income,
                "Monthly savings (est)": monthly_sav,
                "Cash savings (est)": cash,
                "Deposit pot (est)": dep,
                "Equity release added": equity_added,
                "Ready for Property #2": ready,
            })

        return rows

    base = run_scenario(refi_equity_release_base, "Base")
    best = run_scenario(refi_equity_release_best, "Best")
    worst = run_scenario(refi_equity_release_worst, "Worst")

    def first_ready(rows: List[Dict[str, Any]]) -> Optional[int]:
        for r in rows:
            if r["Ready for Property #2"]:
                return int(r["Year"])
        return None

    return {
        "base": base,
        "best": best,
        "worst": worst,
        "first_ready_base": first_ready(base),
        "first_ready_best": first_ready(best),
        "first_ready_worst": first_ready(worst),
    }


# -------------------------
# PDF export
# -------------------------
def build_pdf_report(
    snap: Snapshot,
    stage: int,
    stage_title: str,
    milestones: List[Tuple[str, bool, str]],
    last_checkin: Optional[CheckInEntry],
    roadmap: Optional[Dict[str, Any]],
    candidates: List[CandidateProperty],
) -> bytes:
    """
    Generates a concise "Monthly OS Report" PDF.
    """
    import io
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    def t(x_cm: float, y_cm: float, txt: str, size: int = 10) -> None:
        c.setFont("Helvetica", size)
        c.drawString(x_cm * cm, y_cm * cm, txt)

    def line(y_cm: float) -> None:
        c.line(1.5 * cm, y_cm * cm, (width - 1.5 * cm), y_cm * cm)

    y = 28.5
    t(1.5, y, "Personal Real Estate OS — Monthly Report", 16); y -= 0.8
    t(1.5, y, f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}", 9); y -= 0.6
    line(y); y -= 0.6

    # Snapshot summary
    t(1.5, y, f"Name: {snap.name}", 11); y -= 0.55
    t(1.5, y, f"Stage: {stage_title}", 11); y -= 0.55
    t(1.5, y, f"Income: {gbp(snap.annual_income_gbp)} | Monthly savings: {gbp(snap.monthly_savings_gbp)}", 10); y -= 0.5
    t(1.5, y, f"Cash: {gbp(snap.cash_savings_gbp)} | Emergency fund: {snap.emergency_fund_months:.1f} months", 10); y -= 0.5
    t(1.5, y, f"Deposit pot: {gbp(snap.deposit_saved_gbp)} / Target: {gbp(snap.target_deposit_gbp)} | Costs buffer: {gbp(snap.purchase_costs_gbp)}", 10); y -= 0.65

    line(y); y -= 0.55

    # Milestones
    t(1.5, y, "Milestones (current stage)", 12); y -= 0.55
    for title, ok, why in milestones[:8]:
        mark = "[x]" if ok else "[ ]"
        txt = f"{mark} {title}"
        t(1.7, y, txt, 10); y -= 0.42
        if y < 2.0:
            c.showPage()
            y = 28.5
    y -= 0.25
    line(y); y -= 0.55

    # Last check-in
    t(1.5, y, "Latest check-in", 12); y -= 0.55
    if last_checkin:
        t(1.7, y, f"Date: {last_checkin.date} | Stage at check-in: {last_checkin.stage_title}", 10); y -= 0.45
        t(1.7, y, f"Deposit: {gbp(last_checkin.deposit_saved_gbp)} | Cash: {gbp(last_checkin.cash_savings_gbp)} | Buffer: {last_checkin.emergency_fund_months:.1f}m", 10); y -= 0.45
        if last_checkin.notes:
            t(1.7, y, "Notes:", 10); y -= 0.4
            # wrap very simply
            notes = last_checkin.notes.strip().replace("\n", " ")
            chunk = 95
            for i in range(0, len(notes), chunk):
                t(2.0, y, notes[i:i+chunk], 9); y -= 0.35
                if y < 2.0:
                    c.showPage()
                    y = 28.5
    else:
        t(1.7, y, "No check-ins yet.", 10); y -= 0.45

    y -= 0.25
    line(y); y -= 0.55

    # Roadmap summary
    t(1.5, y, "Roadmap summary (Property #2 readiness)", 12); y -= 0.55
    if roadmap:
        br = roadmap.get("first_ready_best")
        ba = roadmap.get("first_ready_base")
        wo = roadmap.get("first_ready_worst")
        t(1.7, y, f"Best-case ready year: {br if br is not None else '—'}", 10); y -= 0.42
        t(1.7, y, f"Base-case ready year: {ba if ba is not None else '—'}", 10); y -= 0.42
        t(1.7, y, f"Worst-case ready year: {wo if wo is not None else '—'}", 10); y -= 0.42
    else:
        t(1.7, y, "Roadmap not generated yet.", 10); y -= 0.42

    y -= 0.25
    line(y); y -= 0.55

    # Candidate evaluations (top few)
    t(1.5, y, "Property candidates (latest)", 12); y -= 0.55
    if candidates:
        for cand in candidates[:5]:
            res = score_property(cand, snap)
            band = res["band"]
            score = res["score"]
            done, total = diligence_completion(cand.diligence)
            t(1.7, y, f"- {cand.label}: {band} {score}/100 | diligence {done}/{total}", 10); y -= 0.42
            if y < 2.0:
                c.showPage()
                y = 28.5
    else:
        t(1.7, y, "No saved candidates yet.", 10); y -= 0.42

    c.showPage()
    c.save()
    buf.seek(0)
    return buf.read()


# -------------------------
# Load persisted state
# -------------------------
SNAP_PATH = os.path.join(data_dir(), "snapshot.json")
CANDS_PATH = os.path.join(data_dir(), "candidates.json")
HIST_PATH = os.path.join(data_dir(), "history.json")

raw_snap = load_json(SNAP_PATH, {})
raw_cands = load_json(CANDS_PATH, [])
raw_hist = load_json(HIST_PATH, [])

def dict_to_snapshot(d: Dict[str, Any]) -> Snapshot:
    base = Snapshot()
    for k, v in d.items():
        if hasattr(base, k):
            setattr(base, k, v)
    return base

def dict_to_candidate(d: Dict[str, Any]) -> CandidateProperty:
    cid = d.get("id") or f"cand_{abs(hash(d.get('label','Candidate')))}"
    cand = CandidateProperty(id=cid)
    for k, v in d.items():
        if hasattr(cand, k):
            setattr(cand, k, v)
    # Ensure diligence keys exist
    if not cand.diligence:
        cand.diligence = init_diligence_dict()
    else:
        for k, _ in DILIGENCE_STEPS:
            cand.diligence.setdefault(k, False)
    return cand

def dict_to_checkin(d: Dict[str, Any]) -> CheckInEntry:
    return CheckInEntry(**d)

snapshot = dict_to_snapshot(raw_snap) if isinstance(raw_snap, dict) and raw_snap else Snapshot()
candidates: List[CandidateProperty] = [dict_to_candidate(x) for x in raw_cands] if isinstance(raw_cands, list) else []
history: List[CheckInEntry] = [dict_to_checkin(x) for x in raw_hist] if isinstance(raw_hist, list) else []

# Ensure at least one candidate exists (optional)
if not candidates:
    candidates.append(CandidateProperty(id="cand_1", label="Candidate A", diligence=init_diligence_dict()))

# -------------------------
# Sidebar: editable snapshot (auto-saved)
# -------------------------
st.title("🏠 Personal Real Estate Operating System")
st.caption("Your stage-based manual. Progress is unlocked by conditions, not by time.")

with st.sidebar:
    st.header("Your snapshot (auto-saved)")

    snapshot.name = st.text_input("Name", value=snapshot.name)
    snapshot.risk_tolerance = st.selectbox("Risk tolerance", ["Low", "Medium", "High"], index=["Low","Medium","High"].index(snapshot.risk_tolerance if snapshot.risk_tolerance in ["Low","Medium","High"] else "Medium"))

    st.subheader("Income & savings")
    snapshot.annual_income_gbp = st.number_input("Annual income (£)", min_value=0.0, value=float(snapshot.annual_income_gbp), step=1000.0)
    snapshot.monthly_savings_gbp = st.number_input("Monthly savings (£)", min_value=0.0, value=float(snapshot.monthly_savings_gbp), step=50.0)
    snapshot.cash_savings_gbp = st.number_input("Total cash savings (£)", min_value=0.0, value=float(snapshot.cash_savings_gbp), step=500.0)
    snapshot.emergency_fund_months = st.number_input("Emergency fund (months)", min_value=0.0, value=float(snapshot.emergency_fund_months), step=0.5)

    st.subheader("First purchase targets")
    snapshot.target_deposit_gbp = st.number_input("Target deposit (£)", min_value=0.0, value=float(snapshot.target_deposit_gbp), step=500.0)
    snapshot.deposit_saved_gbp = st.number_input("Deposit saved so far (£)", min_value=0.0, value=float(snapshot.deposit_saved_gbp), step=500.0)
    snapshot.purchase_costs_gbp = st.number_input("Purchase costs buffer (£)", min_value=0.0, value=float(snapshot.purchase_costs_gbp), step=250.0)
    snapshot.credit_ok = st.checkbox("Credit profile ok (no major issues)", value=bool(snapshot.credit_ok))
    snapshot.stable_income_months = int(st.number_input("Stable income history (months)", min_value=0, value=int(snapshot.stable_income_months), step=1))

    st.subheader("Current property status")
    snapshot.properties_owned = int(st.number_input("Properties owned", min_value=0, value=int(snapshot.properties_owned), step=1))
    snapshot.owns_property_1 = st.checkbox("I already own Property #1", value=bool(snapshot.owns_property_1))

    if snapshot.owns_property_1 or snapshot.properties_owned >= 1:
        snapshot.property_1_stable = st.checkbox("Property #1 stable (buffer rebuilt, no urgent repairs)", value=bool(snapshot.property_1_stable))
        snapshot.value_add_done = st.checkbox("Value-add completed (bank-recognised improvements)", value=bool(snapshot.value_add_done))
        snapshot.rental_fallback_viable = st.checkbox("Rental fallback viable (agent-confirmed demand)", value=bool(snapshot.rental_fallback_viable))
    else:
        snapshot.property_1_stable = False
        snapshot.value_add_done = False
        snapshot.rental_fallback_viable = False

    snapshot.wants_hybrid_path = st.checkbox("Prefer hybrid path (save + optional partial refi)", value=bool(snapshot.wants_hybrid_path))

    snapshot.notes = st.text_area("Notes", value=snapshot.notes, height=90, placeholder="Constraints, target areas, timeline, etc.")

    st.divider()
    if st.button("Reset all data (snapshot + history + candidates)", type="secondary"):
        try:
            if os.path.exists(SNAP_PATH): os.remove(SNAP_PATH)
            if os.path.exists(CANDS_PATH): os.remove(CANDS_PATH)
            if os.path.exists(HIST_PATH): os.remove(HIST_PATH)
        except Exception:
            pass
        st.success("Reset done. Restart the app.")
        st.stop()

# Auto-save snapshot each run
snapshot.updated_at = now_iso()
save_json(SNAP_PATH, asdict(snapshot))

stage, stage_title = determine_stage(snapshot)
milestones = milestones_for_stage(snapshot, stage)
advice = advisory_for_stage(snapshot, stage)

# -------------------------
# Tabs
# -------------------------
tabs = st.tabs([
    "📍 Dashboard",
    "🗓️ Monthly Check-in",
    "🏡 Property Filter + Diligence",
    "🧭 7/9/11-Year Roadmap",
    "🧾 Report (PDF)",
    "⚙️ Data"
])

# -------------------------
# Tab 1 — Dashboard
# -------------------------
with tabs[0]:
    colA, colB, colC = st.columns([1.6, 1, 1])

    with colA:
        st.subheader(stage_title)
        st.caption("You progress by meeting conditions, not by time passing.")

    with colB:
        st.metric("Deposit progress", f"{gbp(snapshot.deposit_saved_gbp)} / {gbp(snapshot.target_deposit_gbp)}")

    with colC:
        health = "Good" if snapshot.emergency_fund_months >= 3 and snapshot.monthly_savings_gbp > 0 else "Needs work"
        st.metric("Safety + savings", health)

    st.divider()

    left, right = st.columns([1.2, 1])

    with left:
        st.markdown("### ✅ Milestones (current stage)")
        achieved = sum(1 for _, ok, _ in milestones if ok)
        total = len(milestones) if milestones else 0
        if total > 0:
            st.progress(achieved / total)
            st.caption(f"{achieved}/{total} milestones achieved")

        for title, ok, why in milestones:
            if ok:
                st.success(f"{title}\n\n**Why it matters:** {why}")
            else:
                st.warning(f"{title}\n\n**Why it matters:** {why}")

    with right:
        st.markdown("### 🧭 Advisory guidance")
        for t, m in advice:
            st.info(f"**{t}**\n\n{m}")

    st.divider()
    st.markdown("### 🎯 Next unlock")
    if stage == 0:
        st.write("Unlock **Stage 1** by meeting buffer + income stability + deposit target + costs coverage.")
    elif stage == 1:
        st.write("You can start **serious viewings** now. Use the Property Filter + Diligence for every candidate.")
        st.write("Unlock **Stage 2** once you buy Property #1 and begin stabilising.")
    elif stage == 2:
        st.write("Unlock **Stage 3 (Hybrid-ready)** when Property #1 is stable, value-add is done, fallback is viable, and buffers are healthy.")
    else:
        st.write("You’re in **Stage 3**. Next is repeatable acquisition while protecting downside risk.")

# -------------------------
# Tab 2 — Monthly Check-in
# -------------------------
with tabs[1]:
    st.subheader("🗓️ Monthly check-in")
    st.caption("Update your numbers once a month. The system logs progress and celebrates unlocks.")

    prev_stage = history[-1].stage if history else None

    with st.form("checkin_form", clear_on_submit=False):
        st.markdown("#### Enter updated figures")
        c1, c2, c3 = st.columns(3)
        with c1:
            ci_income = st.number_input("Annual income (£)", min_value=0.0, value=float(snapshot.annual_income_gbp), step=1000.0)
            ci_monthly_save = st.number_input("Monthly savings (£)", min_value=0.0, value=float(snapshot.monthly_savings_gbp), step=50.0)
        with c2:
            ci_cash = st.number_input("Total cash savings (£)", min_value=0.0, value=float(snapshot.cash_savings_gbp), step=500.0)
            ci_deposit = st.number_input("Deposit saved (£)", min_value=0.0, value=float(snapshot.deposit_saved_gbp), step=500.0)
        with c3:
            ci_buffer = st.number_input("Emergency fund (months)", min_value=0.0, value=float(snapshot.emergency_fund_months), step=0.5)

        ci_notes = st.text_area("Check-in notes", height=90, placeholder="What changed this month? (job, expenses, new goal, property viewings, etc.)")
        submitted = st.form_submit_button("Save check-in")

    if submitted:
        # Update snapshot with check-in values
        snapshot.annual_income_gbp = float(ci_income)
        snapshot.monthly_savings_gbp = float(ci_monthly_save)
        snapshot.cash_savings_gbp = float(ci_cash)
        snapshot.deposit_saved_gbp = float(ci_deposit)
        snapshot.emergency_fund_months = float(ci_buffer)
        snapshot.updated_at = now_iso()
        save_json(SNAP_PATH, asdict(snapshot))

        new_stage, new_title = determine_stage(snapshot)

        entry = CheckInEntry(
            date=datetime.utcnow().strftime("%Y-%m-%d"),
            deposit_saved_gbp=snapshot.deposit_saved_gbp,
            cash_savings_gbp=snapshot.cash_savings_gbp,
            emergency_fund_months=snapshot.emergency_fund_months,
            monthly_savings_gbp=snapshot.monthly_savings_gbp,
            annual_income_gbp=snapshot.annual_income_gbp,
            notes=ci_notes.strip(),
            stage=new_stage,
            stage_title=new_title,
        )
        history.append(entry)
        save_json(HIST_PATH, [asdict(x) for x in history])

        # Congrats moments
        st.success("Check-in saved ✅")
        if prev_stage is not None and new_stage > prev_stage:
            st.balloons()
            st.success(f"🎉 Congrats — you progressed from Stage {prev_stage} to Stage {new_stage}!")
            if new_stage == 1:
                st.info("You can start serious viewings now — use the Property Filter + Diligence checklist.")
            elif new_stage == 3:
                st.info("Hybrid-ready means you can start planning the 2nd acquisition *without fragility*.")
        else:
            # Congratulate milestone hits even if stage unchanged
            m = milestones_for_stage(snapshot, new_stage)
            achieved = sum(1 for _, ok, _ in m if ok)
            st.info(f"Milestones achieved for your current stage: {achieved}/{len(m)}")

    st.divider()
    st.markdown("### 📈 Progress history")
    if history:
        # Show a compact table
        rows = []
        for h in reversed(history[-24:]):  # last 24 months
            rows.append({
                "Date": h.date,
                "Stage": f"{h.stage}",
                "Deposit": gbp(h.deposit_saved_gbp),
                "Cash": gbp(h.cash_savings_gbp),
                "Buffer (months)": f"{h.emergency_fund_months:.1f}",
                "Monthly save": gbp(h.monthly_savings_gbp),
                "Income": gbp(h.annual_income_gbp),
            })
        st.dataframe(rows, use_container_width=True)
    else:
        st.info("No history yet. Do your first check-in to start logging progress.")

# -------------------------
# Tab 3 — Property Filter + Diligence + Multiple candidates
# -------------------------
with tabs[2]:
    st.subheader("🏡 Property Filter + Diligence")
    st.caption("Use this for every candidate you view. The goal is to keep the hybrid path alive (refi is a bonus, never required).")

    # Candidate picker
    cand_ids = [c.id for c in candidates]
    cand_labels = {c.id: c.label for c in candidates}
    selected_id = st.selectbox(
        "Select candidate",
        options=cand_ids,
        format_func=lambda x: cand_labels.get(x, x),
        index=0 if cand_ids else 0,
    )
    cand = next((c for c in candidates if c.id == selected_id), candidates[0])

    ctop1, ctop2, ctop3 = st.columns([1.2, 1, 1])
    with ctop1:
        new_label = st.text_input("Candidate label", value=cand.label)
        cand.label = new_label.strip() or cand.label
    with ctop2:
        if st.button("➕ Add new candidate"):
            new_id = f"cand_{int(datetime.utcnow().timestamp())}"
            candidates.append(CandidateProperty(id=new_id, label=f"Candidate {len(candidates)+1}", diligence=init_diligence_dict()))
            save_json(CANDS_PATH, [asdict(x) for x in candidates])
            st.rerun()
    with ctop3:
        if st.button("🗑️ Delete selected"):
            if len(candidates) == 1:
                st.warning("Keep at least one candidate.")
            else:
                candidates = [x for x in candidates if x.id != cand.id]
                save_json(CANDS_PATH, [asdict(x) for x in candidates])
                st.rerun()

    st.divider()

    col1, col2 = st.columns(2)

    with col1:
        cand.asking_price_gbp = st.number_input("Asking price (£)", min_value=0.0, value=float(cand.asking_price_gbp), step=1000.0)
        cand.estimated_market_value_now_gbp = st.number_input("Estimated market value NOW (£) (conservative)", min_value=0.0, value=float(cand.estimated_market_value_now_gbp), step=1000.0)
        cand.estimated_market_value_after_gbp = st.number_input("Estimated market value AFTER works (£) (conservative)", min_value=0.0, value=float(cand.estimated_market_value_after_gbp), step=1000.0)

        cand.deposit_percent = float(st.select_slider("Deposit %", options=[5, 10, 15, 20, 25, 30], value=int(cand.deposit_percent)))
        cand.interest_rate_percent = st.number_input("Interest rate % (rough)", min_value=0.0, value=float(cand.interest_rate_percent), step=0.1)
        cand.mortgage_term_years = int(st.number_input("Mortgage term (years)", min_value=5, value=int(cand.mortgage_term_years), step=1))

        cand.already_optimised = st.checkbox("Already optimised ('done up', priced efficiently)", value=bool(cand.already_optimised))

    with col2:
        st.markdown("**Rental fallback**")
        cand.monthly_rent_conservative_gbp = st.number_input("Conservative monthly rent (£)", min_value=0.0, value=float(cand.monthly_rent_conservative_gbp), step=25.0)
        cand.rental_demand = st.selectbox("Rental demand", ["Strong", "Medium", "Weak"], index=["Strong","Medium","Weak"].index(cand.rental_demand if cand.rental_demand in ["Strong","Medium","Weak"] else "Medium"))
        cand.can_be_lodger_househack = st.checkbox("Can house-hack / lodger possible", value=bool(cand.can_be_lodger_househack))

        st.markdown("**Execution & risk**")
        cand.condition = st.selectbox("Condition", ["Turnkey", "Light refurb", "Medium refurb", "Heavy refurb"], index=["Turnkey","Light refurb","Medium refurb","Heavy refurb"].index(cand.condition if cand.condition in ["Turnkey","Light refurb","Medium refurb","Heavy refurb"] else "Light refurb"))

        cand.value_add_types = st.multiselect(
            "Value-add types (bank-recognised)",
            ["Kitchen/Bath", "EPC upgrade", "Layout/Bedroom", "Loft/Extension (advanced)"],
            default=cand.value_add_types,
        )
        cand.planning_or_structural_risk = st.selectbox("Planning/structural risk", ["None", "Medium", "High"], index=["None","Medium","High"].index(cand.planning_or_structural_risk if cand.planning_or_structural_risk in ["None","Medium","High"] else "None"))
        cand.property_type_risk = st.selectbox("Property type risk", ["Standard", "Somewhat niche", "Niche"], index=["Standard","Somewhat niche","Niche"].index(cand.property_type_risk if cand.property_type_risk in ["Standard","Somewhat niche","Niche"] else "Standard"))

        cand.notes = st.text_area("Candidate notes", value=cand.notes, height=90)

    # Ensure diligence exists
    if not cand.diligence:
        cand.diligence = init_diligence_dict()
    for k, _ in DILIGENCE_STEPS:
        cand.diligence.setdefault(k, False)

    # Score
    result = score_property(cand, snapshot)

    st.divider()
    head_left, head_right = st.columns([1, 1])

    score = int(result["score"])
    band = str(result["band"])
    numbers: Dict[str, float] = result["numbers"]  # type: ignore

    with head_left:
        st.markdown("### Result")
        if band == "GREEN":
            st.success(f"🟢 GREEN — Hybrid-friendly (Score: {score}/100)")
        elif band == "AMBER":
            st.warning(f"🟠 AMBER — Hybrid possible but slower/fragile (Score: {score}/100)")
        else:
            st.error(f"🔴 RED — Likely breaks hybrid / increases lock-in risk (Score: {score}/100)")

        st.caption("Advisory only. You decide — but warnings protect future-you.")

    with head_right:
        st.markdown("### Quick numbers (rough)")
        st.write(f"- Deposit amount: **{gbp(numbers['deposit_amount'])}** ({cand.deposit_percent:.0f}%)")
        st.write(f"- Loan amount: **{gbp(numbers['loan_amount'])}**")
        st.write(f"- Interest-only payment (rough): **{gbp(numbers['interest_only_payment'])}/mo**")
        st.write(f"- Stress rate used: **{numbers['stress_rate_used']:.1f}%** → payment **{gbp(numbers['interest_only_payment_stress'])}/mo**")
        st.write(f"- Rent coverage now (proxy): **{numbers['rent_coverage_now']:.2f}x**")
        st.write(f"- Rent coverage stress (proxy): **{numbers['rent_coverage_stress']:.2f}x**")
        st.write(f"- Value uplift estimate: **{gbp(numbers['uplift'])}** (~{numbers['uplift_pct']*100:.1f}%)")
        st.write(f"- Discount vs as-is estimate: **{gbp(numbers['discount'])}** (~{numbers['discount_pct']*100:.1f}%)")
        st.write(f"- Cash after deposit + costs buffer: **{gbp(numbers['cash_after_deposit_and_costs'])}**")

    st.divider()
    col_g, col_w = st.columns(2)
    with col_g:
        st.markdown("### ✅ Why this helps your plan")
        goods = result["reasons_good"]
        if goods:
            for x in goods:
                st.success(x)
        else:
            st.write("No strong positives detected — treat as caution.")
    with col_w:
        st.markdown("### ⚠️ Warnings / what could go wrong")
        warns = result["warnings"]
        if warns:
            for x in warns:
                st.warning(x)
        else:
            st.write("No major warnings detected (still do diligence).")

    st.divider()
    st.markdown("### ✅ Diligence checklist (who to talk to / what to do next)")
    done, total = diligence_completion(cand.diligence)
    st.progress(done / total)
    st.caption(f"Diligence complete: {done}/{total}")

    # Checklist UI
    for k, label in DILIGENCE_STEPS:
        cand.diligence[k] = st.checkbox(label, value=bool(cand.diligence.get(k, False)), key=f"{cand.id}_{k}")

    st.divider()
    st.markdown("### Next actions (based on your current situation)")
    if band == "GREEN":
        st.write(
            "- Confirm rent with **1–2 letting agents** (don’t rely on listing estimates).\n"
            "- If proceeding: choose **survey level** and book early.\n"
            "- Get **2 builder quotes** before exchanging.\n"
            "- Build an **evidence pack** (photos + receipts) to support refinance conversations later.\n"
        )
    elif band == "AMBER":
        st.write(
            "- Treat as **slower hybrid**: assume refinance under-delivers.\n"
            "- Tighten assumptions (lower after-value, lower rent, higher costs).\n"
            "- Increase buffers and avoid relying on refinance timing.\n"
        )
    else:
        st.write(
            "- RED usually means **lock-in risk**.\n"
            "- If you still buy, do it for stability, not speed — assume saving-only for Property #2.\n"
            "- Prefer to keep searching for clearer value-add + stronger fallback.\n"
        )

    # Persist candidates after edits
    save_json(CANDS_PATH, [asdict(x) for x in candidates])

# -------------------------
# Tab 4 — 7/9/11-year roadmap
# -------------------------
with tabs[3]:
    st.subheader("🧭 7/9/11-Year Roadmap")
    st.caption("A capital readiness map (not market timing). Shows when you can *reasonably* fund Property #2 under scenarios.")

    colA, colB, colC = st.columns(3)
    with colA:
        horizon = st.selectbox("Horizon (years)", [7, 9, 11], index=0)
        income_g = st.number_input("Annual income growth (%)", min_value=0.0, value=4.0, step=0.5)
    with colB:
        savings_g = st.number_input("Annual savings growth (%)", min_value=0.0, value=3.0, step=0.5)
        deposit2 = st.number_input("Target deposit for Property #2 (£)", min_value=0.0, value=float(snapshot.target_deposit_gbp), step=500.0)
    with colC:
        costs2 = st.number_input("Costs buffer for Property #2 (£)", min_value=0.0, value=float(snapshot.purchase_costs_gbp), step=250.0)

    st.markdown("#### Optional equity release assumptions (hybrid bonus — not required)")
    c1, c2, c3 = st.columns(3)
    with c1:
        eq_worst = st.number_input("Worst-case equity release (£)", min_value=0.0, value=0.0, step=500.0)
    with c2:
        eq_base = st.number_input("Base-case equity release (£)", min_value=0.0, value=8000.0, step=500.0)
    with c3:
        eq_best = st.number_input("Best-case equity release (£)", min_value=0.0, value=15000.0, step=500.0)

    roadmap = simulate_roadmap(
        snap=snapshot,
        years=int(horizon),
        annual_income_growth_pct=float(income_g),
        annual_savings_growth_pct=float(savings_g),
        deposit_target_2=float(deposit2),
        purchase_costs_2=float(costs2),
        refi_equity_release_base=float(eq_base),
        refi_equity_release_best=float(eq_best),
        refi_equity_release_worst=float(eq_worst),
    )

    st.divider()
    st.markdown("### Readiness summary (Property #2)")
    s1, s2, s3 = st.columns(3)
    with s1:
        st.metric("Best-case ready (year)", roadmap["first_ready_best"] if roadmap["first_ready_best"] is not None else "—")
    with s2:
        st.metric("Base-case ready (year)", roadmap["first_ready_base"] if roadmap["first_ready_base"] is not None else "—")
    with s3:
        st.metric("Worst-case ready (year)", roadmap["first_ready_worst"] if roadmap["first_ready_worst"] is not None else "—")

    st.caption("Interpretation: ‘ready year’ means you likely have deposit pot + costs buffer. It is not a guarantee of mortgage approval.")

    st.divider()
    st.markdown("### Scenario tables")
    tabA, tabB, tabC = st.tabs(["Base", "Best", "Worst"])

    def pretty_table(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out = []
        for r in rows:
            out.append({
                "Year": r["Year"],
                "Income (est)": gbp(r["Income (est)"]),
                "Monthly savings (est)": gbp(r["Monthly savings (est)"]),
                "Cash (est)": gbp(r["Cash savings (est)"]),
                "Deposit pot (est)": gbp(r["Deposit pot (est)"]),
                "Equity added": gbp(r["Equity release added"]),
                "Ready?": "YES" if r["Ready for Property #2"] else "no",
            })
        return out

    with tabA:
        st.dataframe(pretty_table(roadmap["base"]), use_container_width=True)
    with tabB:
        st.dataframe(pretty_table(roadmap["best"]), use_container_width=True)
    with tabC:
        st.dataframe(pretty_table(roadmap["worst"]), use_container_width=True)

    st.divider()
    st.markdown("### What to do next (actionable)")
    base_ready = roadmap["first_ready_base"]
    if base_ready is None:
        st.warning("Base case does not reach Property #2 readiness within your horizon. Increase savings rate, reduce targets, or treat refi as later.")
    elif base_ready <= 2:
        st.info("Your base-case suggests you could be ready relatively soon, but only if buffers stay healthy. Do not force refinance.")
    else:
        st.info("Base-case suggests a medium runway. That’s normal. Focus on keeping hybrid optionality alive while building deposit pot and buffers.")

# -------------------------
# Tab 5 — PDF Report
# -------------------------
with tabs[4]:
    st.subheader("🧾 Monthly OS Report (PDF)")
    st.caption("Exports a PDF summary of your stage, milestones, latest check-in, roadmap snapshot, and saved candidates.")

    last_checkin = history[-1] if history else None

    # Roadmap: use a small default if user hasn't generated in this session
    # (We’ll generate a conservative quick one)
    if "roadmap_cache" not in st.session_state:
        st.session_state["roadmap_cache"] = None

    # Let user optionally cache the roadmap from Roadmap tab by a button here
    if st.button("Use current Roadmap settings from the Roadmap tab (if you visited it)", type="secondary"):
        # If they visited tab 4, 'roadmap' might exist in local scope there but not here.
        # So we just keep the conservative fallback below.
        st.info("Tip: generate your roadmap in the Roadmap tab, then come back here. (PDF will still export without it.)")

    # Conservative fallback roadmap for report
    fallback_roadmap = simulate_roadmap(
        snap=snapshot,
        years=7,
        annual_income_growth_pct=3.0,
        annual_savings_growth_pct=2.0,
        deposit_target_2=float(snapshot.target_deposit_gbp),
        purchase_costs_2=float(snapshot.purchase_costs_gbp),
        refi_equity_release_base=8000.0,
        refi_equity_release_best=15000.0,
        refi_equity_release_worst=0.0,
    )

    pdf_bytes = build_pdf_report(
        snap=snapshot,
        stage=stage,
        stage_title=stage_title,
        milestones=milestones,
        last_checkin=last_checkin,
        roadmap=fallback_roadmap,
        candidates=candidates,
    )

    st.download_button(
        "Download PDF report",
        data=pdf_bytes,
        file_name=f"real_estate_os_report_{datetime.utcnow().strftime('%Y%m%d')}.pdf",
        mime="application/pdf",
    )

    st.divider()
    st.markdown("### What this report is good for")
    st.write(
        "- Keeping a monthly audit trail of your decisions\n"
        "- Sharing with a mentor/accountability partner\n"
        "- Staying honest about readiness (not hype)\n"
    )

# -------------------------
# Tab 6 — Data management
# -------------------------
with tabs[5]:
    st.subheader("⚙️ Data")
    st.caption("Your app saves automatically to ./data/ (snapshot, candidates, history).")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Snapshot (current)")
        st.code(json.dumps(asdict(snapshot), indent=2), language="json")
    with c2:
        st.markdown("#### Files")
        st.write(f"- Snapshot: `{SNAP_PATH}`")
        st.write(f"- Candidates: `{CANDS_PATH}`")
        st.write(f"- History: `{HIST_PATH}`")

    st.divider()
    st.markdown("#### Export data bundle")
    bundle = {
        "snapshot": asdict(snapshot),
        "candidates": [asdict(x) for x in candidates],
        "history": [asdict(x) for x in history],
    }
    st.download_button(
        "Download data bundle (JSON)",
        data=json.dumps(bundle, indent=2),
        file_name="real_estate_os_data_bundle.json",
        mime="application/json",
    )

st.caption("V1.5: auto-save + history + check-ins + multi-candidate diligence + roadmap + PDF export. Keep it simple, use it monthly, and let it guide your decisions.")
