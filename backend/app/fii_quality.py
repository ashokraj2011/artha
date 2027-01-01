"""Reputable FII / FPI Quality Classifier & Shell-FPI Detector.

Separates genuine institutional foreign capital from opaque P-Notes/ODIs and
unverified offshore/shell FPIs across SEBI quarterly shareholding disclosures:

  1. tier1_sovereign : Sovereign Wealth Funds & Mega Global Pensions
                       (GIC Singapore, Norges Bank / GPFG, ADIA, CPPIB, Temasek, CDPQ, CalPERS, etc.)
  2. tier1_active    : Reputed Global & India-focused Long-Only Active Funds
                       (Capital Group, Fidelity, T. Rowe Price, JPMorgan, Morgan Stanley, Goldman Sachs,
                        Baillie Gifford, Wellington, First Sentier / Stewart, Amansa, Nalanda, Malabar,
                        PineBridge, Matthews, Wasatch, Grandeur Peak, Nomura, Schroders, Invesco, etc.)
  3. passive_index   : Global Passive Indexers & ETFs
                       (Vanguard, iShares, BlackRock Index, State Street / SPDR, Dimensional, WisdomTree)
  4. pnote_odi       : Brokerage ODI / P-Note / Multi-Strat Quant Desks (opaque underlying beneficial owner)
                       (Societe Generale - ODI, BofA Securities Europe, Citigroup Mauritius, Copthall, etc.)
  5. unverified_offshore : Unrecognized / Offshore / Shell-Risk FPIs
                       Flagged strongly when combined with 0% Tier-1 FII & <1% Active Domestic MF.
"""

from __future__ import annotations

import re
from typing import Any, Optional

# ── Tier 1A: Sovereign Wealth Funds & Global Public Pensions ────────────────────
SOVEREIGN_RULES: list[tuple[str, str]] = [
    ("government of singapore", "GIC (Govt of Singapore)"),
    ("gic private", "GIC (Govt of Singapore)"),
    ("bricklayers investment", "GIC (Govt of Singapore)"),
    ("monetary authority of singapore", "MAS (Singapore)"),
    ("government pension fund global", "Norges Bank (Norway SWF)"),
    ("norges bank", "Norges Bank (Norway SWF)"),
    ("abu dhabi investment authority", "ADIA (Abu Dhabi SWF)"),
    ("canada pension plan", "CPPIB (Canada Pension)"),
    ("cpp investment", "CPPIB (Canada Pension)"),
    ("caisse de depot", "CDPQ (Quebec Pension)"),
    ("temasek", "Temasek (Singapore SWF)"),
    ("vanda investments", "Temasek (Singapore SWF)"),
    ("aranda investments", "Temasek (Singapore SWF)"),
    ("camas investments", "Temasek (Singapore SWF)"),
    ("kuwait investment authority", "Kuwait Investment Authority"),
    ("qatar investment authority", "Qatar Investment Authority"),
    ("qatar holding", "Qatar Investment Authority"),
    ("omers ", "OMERS (Canada Pension)"),
    ("ontario teachers", "Ontario Teachers Pension"),
    ("california public employees", "CalPERS (US Pension)"),
    ("calpers", "CalPERS (US Pension)"),
    ("california state teachers", "CalSTRS (US Pension)"),
    ("national pension service", "NPS (Korea Pension)"),
    ("public sector pension", "PSP Investments (Canada)"),
    ("british columbia investment", "BCI (Canada Pension)"),
    ("stichting depositary apg", "APG (Dutch Pension)"),
    ("apg emerging", "APG (Dutch Pension)"),
    ("alberta investment management", "AIMCo (Canada Pension)"),
    ("new york state common", "NY State Pension"),
    ("employees retirement system of texas", "Texas ERS Pension"),
    ("world bank", "IFC / World Bank"),
    ("international finance corporation", "IFC / World Bank"),
]

# ── Tier 1B: Reputed Global & India Long-Only Active Managers ───────────────────
TIER1_ACTIVE_RULES: list[tuple[str, str]] = [
    ("smallcap world fund", "Capital Group"),
    ("new world fund", "Capital Group"),
    ("europacific growth", "Capital Group"),
    ("capital group", "Capital Group"),
    ("american funds", "Capital Group"),
    ("capital income builder", "Capital Group"),
    ("capital world growth", "Capital Group"),
    ("fidelity", "Fidelity"),
    ("fmr ", "Fidelity"),
    ("t. rowe price", "T. Rowe Price"),
    ("t rowe price", "T. Rowe Price"),
    ("jpmorgan", "JPMorgan AM"),
    ("j.p. morgan", "JPMorgan AM"),
    ("jp morgan", "JPMorgan AM"),
    ("morgan stanley investment", "Morgan Stanley IM"),
    ("morgan stanley india", "Morgan Stanley IM"),
    ("goldman sachs funds", "Goldman Sachs AM"),
    ("goldman sachs india", "Goldman Sachs AM"),
    ("baillie gifford", "Baillie Gifford"),
    ("wellington", "Wellington Mgmt"),
    ("first sentier", "First Sentier / Stewart"),
    ("stewart investors", "First Sentier / Stewart"),
    ("fssa ", "First Sentier / Stewart"),
    ("matthews ", "Matthews Asia"),
    ("wasatch", "Wasatch Global"),
    ("grandeur peak", "Grandeur Peak"),
    ("pinebridge", "PineBridge"),
    ("schroder", "Schroders"),
    ("invesco ", "Invesco Global"),
    ("nomura india", "Nomura AM"),
    ("nomura funds", "Nomura AM"),
    ("nomura trust", "Nomura AM"),
    ("robeco", "Robeco"),
    ("amansa", "Amansa Capital"),
    ("nalanda india", "Nalanda Capital"),
    ("malabar india", "Malabar Investments"),
    ("malabar select", "Malabar Investments"),
    ("steadview", "Steadview Capital"),
    ("westbridge", "WestBridge Capital"),
    ("jwalamukhi", "WestBridge Capital"),
    ("arisaig", "Arisaig Partners"),
    ("chryscapital", "ChrysCapital"),
    ("rbc emerging", "RBC Global AM"),
    ("rbc funds", "RBC Global AM"),
    ("franklin templeton", "Franklin Templeton"),
    ("templeton ", "Franklin Templeton"),
    ("abrdn", "abrdn (Aberdeen)"),
    ("aberdeen", "abrdn (Aberdeen)"),
    ("ubs principal", "UBS AM"),
    ("ubs (lux)", "UBS AM"),
    ("ubs fund", "UBS AM"),
    ("hsbc global", "HSBC Global AM"),
    ("hsbc pooled", "HSBC Global AM"),
    ("eastspring", "Eastspring (Prudential)"),
    ("prudential assurance", "Prudential Global"),
    ("m&g ", "M&G Investments"),
    ("pictet", "Pictet AM"),
    ("comgest", "Comgest"),
    ("artisan ", "Artisan Partners"),
    ("william blair", "William Blair"),
    ("acadian", "Acadian AM"),
    ("causeway", "Causeway Capital"),
    ("lazard", "Lazard AM"),
    ("barings", "Barings"),
    ("allianz global", "Allianz Global"),
    ("dws ", "DWS (Deutsche AM)"),
    ("nordea", "Nordea AM"),
    ("ashoka india", "WhiteOak / Ashoka"),
    ("white oak", "WhiteOak / Ashoka"),
    ("kotak funds", "Kotak Offshore"),
    ("carmignac", "Carmignac"),
    ("vontobel", "Vontobel"),
    ("general atlantic", "General Atlantic"),
    ("warburg pincus", "Warburg Pincus"),
    ("kkr ", "KKR"),
    ("blackstone", "Blackstone"),
    ("bain capital", "Bain Capital"),
    ("carlyle", "Carlyle"),
    ("tpg ", "TPG"),
    ("advent ", "Advent International"),
    ("softbank", "SoftBank"),
    ("prosus", "Prosus"),
    ("antfin", "Ant Group"),
    ("suzuki motor", "Strategic Foreign Corp"),
    ("cintra ", "Cintra / Ferrovial (Strategic)"),
    ("berkshire", "Berkshire Hathaway"),
    ("wipro", "Strategic Corp"),
    ("kuwait", "Kuwait Institutional"),
    ("kotak mahindra (international)", "Kotak Offshore"),
    ("icici prudential (offshore)", "ICICI Offshore"),
    ("motilal oswal india fund", "Motilal Offshore"),
    ("uti india dynamic", "UTI Offshore"),
    ("axis india", "Axis Offshore"),
    ("mirae asset india", "Mirae Offshore"),
    ("mirae asset global", "Mirae Offshore"),
    ("neuberger berman", "Neuberger Berman"),
    ("alliancebernstein", "AllianceBernstein"),
    ("janus henderson", "Janus Henderson"),
    ("manulife", "Manulife IM"),
    ("fiera capital", "Fiera Capital"),
    ("jupiter india", "Jupiter AM"),
    ("driehaus", "Driehaus Capital"),
    ("oberweis", "Oberweis AM"),
    ("polen capital", "Polen Capital"),
    ("sands capital", "Sands Capital"),
    ("gqg partners", "GQG Partners"),
    ("goldman sachs trust", "Goldman Sachs AM"),
    ("blackrock global", "BlackRock Active"),
    ("blackrock india", "BlackRock Active"),
]

# ── Tier 2: Global Passive Indexers & ETFs ────────────────────────────────────
PASSIVE_RULES: list[tuple[str, str]] = [
    ("vanguard", "Vanguard (Passive)"),
    ("ishares", "iShares / BlackRock (Passive)"),
    ("blackrock institutional", "BlackRock (Passive)"),
    ("state street", "State Street / SPDR (Passive)"),
    ("spdr ", "State Street / SPDR (Passive)"),
    ("dimensional", "Dimensional (Factor/Passive)"),
    ("emerging markets core equity portfolio", "Dimensional (Factor/Passive)"),
    ("wisdomtree", "WisdomTree (Passive)"),
    ("schwab ", "Charles Schwab (Passive)"),
    ("northern trust", "Northern Trust (Passive)"),
    ("xtrackers", "Xtrackers (Passive)"),
    ("amundi index", "Amundi (Passive)"),
    ("legal & general", "L&G (Passive)"),
    ("geode capital", "Geode / Fidelity Index"),
    ("index fund", "Global Index Fund"),
    ("etf", "Global ETF"),
]

# ── Tier 3: P-Notes / ODI / Brokerage / Multi-Strat Desks (Opaque Client) ─────
PNOTE_ODI_RE = re.compile(
    r"(\bodi\b|societe generale|bofa securities|bank of america|citigroup global markets|"
    r"copthall mauritius|morgan stanley asia \(singapore\)|goldman sachs \(singapore\)|"
    r"bnp paribas arbitrage|bnp paribas financial markets|bnp paribas markets|"
    r"credit suisse|clsa global|macquarie bank|barclays merchant|j\.?p\.?\s*morgan securities|"
    r"integrated core strategies|marshall wace|citadel|millennium|point72|jane street|balyasny|"
    r"kadensa|segantii|optiver|gravitation|squarepoint)",
    re.I,
)

# ── Known High-Scrutiny / Offshore Shell-Pattern Keywords ─────────────────────
SHELL_HINT_RE = re.compile(
    r"(mauritius|cayman|\bspc\b|\bemf\b|elara india|cresta fund|albula|vespera|minerva ventures|"
    r"forbes emf|lts investment|apms investment|lgof global|lotus global|polus global|"
    r"nomad|antara india|craft emerging|vikasa india|beacon stone|resonance opportunities|"
    r"silver stallion|coeus global|zenith multi|nav capital|saint capital|radiant global|"
    r"aegis investment|ag dynamic|north star opportunities|finnest|meru investment)",
    re.I,
)


def classify_fii_entity(raw_name: str) -> dict[str, Any]:
    """Classify a single FII/FPI shareholder name into quality tier & normalized house."""
    clean = re.sub(r"\s+", " ", raw_name or "").strip()
    low = f" {clean.lower()} "

    # 1. Check P-Note / ODI first (e.g., "Goldman Sachs (Singapore) Pte - Odi" is ODI, not GS Long-Only!)
    if PNOTE_ODI_RE.search(low):
        # Extract concise brokerage label
        if "societe generale" in low:
            house = "Societe Generale (ODI)"
        elif "bofa" in low or "bank of america" in low:
            house = "BofA Securities (ODI)"
        elif "citigroup" in low:
            house = "Citigroup Global (ODI)"
        elif "morgan stanley" in low:
            house = "Morgan Stanley (ODI)"
        elif "goldman sachs" in low:
            house = "Goldman Sachs (ODI)"
        elif "bnp paribas" in low:
            house = "BNP Paribas (ODI)"
        elif "copthall" in low:
            house = "Copthall / JPM (ODI)"
        elif "integrated core" in low or "millennium" in low:
            house = "Millennium / ICS (Hedge)"
        else:
            house = clean[:28] + " (ODI)"
        return {
            "tier": "pnote_odi",
            "tier_label": "ODI / P-Note",
            "house": house,
            "is_reputable": False,
            "is_shell_hint": False,
        }

    # 2. Sovereign Wealth Funds & Mega Global Pensions
    for pat, label in SOVEREIGN_RULES:
        if pat in low:
            return {
                "tier": "tier1_sovereign",
                "tier_label": "Sovereign / Pension",
                "house": label,
                "is_reputable": True,
                "is_shell_hint": False,
            }

    # 3. Passive Indexers & ETFs (check before generic active so "BlackRock iShares" -> Passive)
    for pat, label in PASSIVE_RULES:
        if pat in low:
            return {
                "tier": "passive_index",
                "tier_label": "Passive Index",
                "house": label,
                "is_reputable": True,
                "is_shell_hint": False,
            }

    # 4. Reputed Global & India Long-Only Active Funds
    for pat, label in TIER1_ACTIVE_RULES:
        if pat in low:
            return {
                "tier": "tier1_active",
                "tier_label": "Tier-1 Active FII",
                "house": label,
                "is_reputable": True,
                "is_shell_hint": False,
            }

    # 5. Everything else -> Unverified / Offshore FPI
    shell_hint = bool(SHELL_HINT_RE.search(low))
    short_house = re.sub(
        r"\b(private limited|pvt\.?\s*ltd\.?|limited|ltd\.?|llc|lp|inc\.?)\b",
        "",
        clean,
        flags=re.I,
    )
    short_house = re.sub(r"\s+", " ", short_house).strip(" -")[:30] or clean[:30]
    return {
        "tier": "unverified_offshore",
        "tier_label": "Shell-Risk FPI" if shell_hint else "Unverified FPI",
        "house": short_house,
        "is_reputable": False,
        "is_shell_hint": shell_hint,
    }


def analyze_fii_holders(
    raw_fii: dict[str, Any],
    latest_q: str,
    prev_q: str,
    active_mf_total_pct: float = 0.0,
    parse_pct_fn: Optional[Any] = None,
) -> dict[str, Any]:
    """Parse Screener's foreign_institutions JSON and compute FII Quality Grade & Shell-FPI risk."""
    if parse_pct_fn is None:
        def parse_pct_fn(s: Any) -> Optional[float]:
            try:
                return round(float(str(s).replace("%", "").replace(",", "").strip()), 2)
            except Exception:
                return None

    holders: list[dict[str, Any]] = []
    if isinstance(raw_fii, dict):
        for entity_name, val_map in raw_fii.items():
            if not isinstance(val_map, dict):
                continue
            curr_v = (parse_pct_fn(val_map.get(latest_q, "")) or 0.0) if latest_q else 0.0
            prev_v = (parse_pct_fn(val_map.get(prev_q, "")) or 0.0) if prev_q else 0.0
            if curr_v == 0.0 and prev_v == 0.0:
                continue
            chg = round(curr_v - prev_v, 2)
            is_new = prev_v == 0.0 and curr_v > 0.0
            is_exit = curr_v == 0.0 and prev_v > 0.0
            cls = classify_fii_entity(entity_name)
            action = (
                "NEW ENTRY" if is_new
                else ("FULL EXIT" if is_exit
                else ("ADDED" if chg >= 0.02
                else ("TRIMMED" if chg <= -0.02 else "STEADY")))
            )
            holders.append({
                "name": re.sub(r"\s+", " ", entity_name).strip(),
                "house": cls["house"],
                "tier": cls["tier"],
                "tier_label": cls["tier_label"],
                "is_reputable": cls["is_reputable"],
                "is_shell_hint": cls["is_shell_hint"],
                "prev_pct": prev_v,
                "curr_pct": curr_v,
                "chg": chg,
                "is_new": is_new,
                "is_exit": is_exit,
                "action": action,
            })

    # Sort: Tier-1 Sovereign/Active first, then new entries, then stake size
    tier_rank = {
        "tier1_sovereign": 0,
        "tier1_active": 1,
        "passive_index": 2,
        "pnote_odi": 3,
        "unverified_offshore": 4,
    }
    holders.sort(key=lambda x: (tier_rank.get(x["tier"], 9), -int(x["is_new"]), -x["curr_pct"]))

    def _sum(tiers: tuple[str, ...], field: str = "curr_pct") -> float:
        return round(sum(float(h[field]) for h in holders if h["tier"] in tiers), 2)

    t1_tiers = ("tier1_sovereign", "tier1_active")
    tier1_curr = _sum(t1_tiers, "curr_pct")
    tier1_prev = _sum(t1_tiers, "prev_pct")
    tier1_qoq = round(tier1_curr - tier1_prev, 2)
    sovereign_curr = _sum(("tier1_sovereign",), "curr_pct")
    passive_curr = _sum(("passive_index",), "curr_pct")
    odi_curr = _sum(("pnote_odi",), "curr_pct")
    unverified_curr = _sum(("unverified_offshore",), "curr_pct")
    total_named_curr = round(sum(float(h["curr_pct"]) for h in holders), 2)
    total_named_prev = round(sum(float(h["prev_pct"]) for h in holders), 2)

    tier1_count = sum(1 for h in holders if h["tier"] in t1_tiers and h["curr_pct"] > 0)
    tier1_fresh = sum(1 for h in holders if h["tier"] in t1_tiers and h["is_new"])
    tier1_exits = sum(1 for h in holders if h["tier"] in t1_tiers and h["is_exit"])
    shell_hint_curr = round(
        sum(float(h["curr_pct"]) for h in holders if h["tier"] == "unverified_offshore" and h["is_shell_hint"]),
        2,
    )

    # Forensic Shell-FPI Risk Detection:
    # Classic Indian market trap = meaningful unverified offshore FPI holding with ZERO Tier-1 FII
    # and near-zero Active Domestic MF validation (or explicit Mauritius/Cayman shell-hint FPIs dominating).
    shell_reasons: list[str] = []
    shell_risk_flag = False
    if unverified_curr >= 2.0 and tier1_curr == 0.0 and active_mf_total_pct < 1.0:
        shell_risk_flag = True
        shell_reasons.append(
            f"{unverified_curr:.1f}% unverified offshore FPI with 0% Tier-1 FII & {active_mf_total_pct:.1f}% Active MF"
        )
    elif shell_hint_curr >= 1.5 and tier1_curr < 1.0:
        shell_risk_flag = True
        shell_reasons.append(
            f"{shell_hint_curr:.1f}% high-scrutiny Mauritius/Cayman FPI with minimal Tier-1 FII ({tier1_curr:.1f}%)"
        )
    elif unverified_curr >= 5.0 and unverified_curr > (tier1_curr * 2.5 + 1.0):
        shell_risk_flag = True
        shell_reasons.append(
            f"Unverified FPIs ({unverified_curr:.1f}%) heavily outweigh Tier-1 FIIs ({tier1_curr:.1f}%)"
        )

    if shell_risk_flag:
        grade = "Shell-Risk"
    elif sovereign_curr >= 1.0 or tier1_curr >= 3.0 or tier1_count >= 2:
        grade = "Marquee"
    elif tier1_curr > 0.0 or passive_curr >= 1.0:
        grade = "Verified"
    elif odi_curr > 0.0:
        grade = "Opaque/ODI"
    elif unverified_curr > 0.0:
        grade = "Unverified"
    else:
        grade = "None"

    return {
        "fii_quality_grade": grade,
        "shell_risk_flag": shell_risk_flag,
        "shell_risk_reason": "; ".join(shell_reasons),
        "fii_named_total_pct": total_named_curr,
        "fii_named_qoq_chg": round(total_named_curr - total_named_prev, 2),
        "tier1_fii_pct": tier1_curr,
        "tier1_fii_qoq": tier1_qoq,
        "sovereign_fii_pct": sovereign_curr,
        "passive_fii_pct": passive_curr,
        "odi_fii_pct": odi_curr,
        "unverified_fii_pct": unverified_curr,
        "tier1_fii_count": tier1_count,
        "tier1_fii_fresh_count": tier1_fresh,
        "tier1_fii_exit_count": tier1_exits,
        "fii_holders": holders[:25],
    }
