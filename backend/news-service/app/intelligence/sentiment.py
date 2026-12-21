"""Deterministic Sri Lankan / CSE financial lexicon sentiment & uncertainty scorer."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Any, Optional, Sequence

SCORING_VERSION = "cse_fin_lexicon_v1"

Q4 = Decimal("0.0001")

# Multi-word phrases matched & span-masked BEFORE single-word tokens so financial
# inversions ("loss narrowed", "profit fell", "rights issue discount") ALWAYS take precedence.
POSITIVE_COMPOUNDS: tuple[tuple[str, str, float], ...] = (
    ("loss_narrowed", r"\b(?:net\s+|operating\s+|group\s+)?loss(?:es)?\s+(?:narrow(?:s|ed|ing)?|shrink(?:s|ing)?|shrank|cut|halved|fell|falls|dropped|drops|declined|declines|eased|eases|trimmed|reduced)\b", 1.4),
    ("narrows_loss", r"\b(?:narrow(?:s|ed|ing)?|cut(?:s|ting)?|trim(?:s|med|ming)?|reduc(?:e|es|ed|ing)|halv(?:e|es|ed))\s+(?:its\s+|group\s+|net\s+)?loss(?:es)?\b", 1.4),
    ("turns_profitable", r"\b(?:turn(?:s|ed)?\s+profitable|swing(?:s|ing)?\s+to\s+(?:a\s+)?(?:net\s+)?profit|return(?:s|ed)?\s+to\s+profit(?:ability)?|back\s+in\s+(?:the\s+)?black|posts?\s+(?:a\s+)?turnaround)\b", 1.5),
    ("profit_rises", r"\b(?:net\s+|group\s+|operating\s+|pre-?tax\s+|after-?tax\s+)?(?:profit|earnings)\s+(?:up|rise(?:s)?|rose|jump(?:s|ed)?|surg(?:e|es|ed)|grow(?:s)?|grew|climb(?:s|ed)?|soar(?:s|ed)?|doubl(?:e|es|ed)|tripl(?:e|es|ed)|expand(?:s|ed)?|gain(?:s|ed)?)\b", 1.4),
    ("record_profit", r"\b(?:record|bumper|strong|robust|higher|improved)\s+(?:net\s+)?(?:profit|earnings|revenue|turnover|dividend|results)\b", 1.3),
    ("revenue_rises", r"\b(?:revenue|turnover|sales|income)\s+(?:up|rise(?:s)?|rose|jump(?:s|ed)?|surg(?:e|es|ed)|grow(?:s)?|grew|expand(?:s|ed)?|climb(?:s|ed)?)\b", 1.1),
    ("rating_upgrade", r"\b(?:rating\s+upgrad(?:e|ed|es)|upgrad(?:e|es|ed)\s+(?:to|rating|outlook)|positive\s+outlook|removes?\s+from\s+watch\s*list|affirms?\s+.*?\b(?:aaa|aa|a\+|a-)\b)\b", 1.3),
    ("imf_approval", r"\b(?:imf\s+(?:approves?|clears?|unlocks?|disburses?|payout|tranche|deal|agreement|review\s+passed)|debt\s+restructuring\s+(?:deal|agreement|completed|finali[sz]ed))\b", 1.3),
    ("rate_cut", r"\b(?:rate\s+cut|cuts?\s+(?:policy\s+|interest\s+)?rates?|reduc(?:e|es|ed)\s+(?:policy\s+|interest\s+)?rates?|monetary\s+easing|eases?\s+policy)\b", 1.1),
    ("rupee_strengthens", r"\b(?:rupee\s+(?:appreciat(?:e|es|ed)|strengthen(?:s|ed)?|gains?|rises?|recovers?|steady|stronger))\b", 1.0),
    ("foreign_buying", r"\b(?:net\s+foreign\s+buying|foreign\s+(?:buying|inflow(?:s)?|investors?\s+buy))\b", 1.0),
    ("oversubscribed", r"\b(?:oversubscribed|fully\s+subscribed|winning\s+bids?|awarded\s+(?:a\s+)?contract|secures?\s+(?:a\s+)?contract)\b", 1.2),
    ("dividend_positive", r"\b(?:declares?\s+(?:a\s+|an\s+)?(?:interim|final|special|first|cash)?\s*dividend|special\s+dividend|higher\s+dividend|share\s+buyback)\b", 1.1),
    ("market_up", r"\b(?:stocks|shares|equities|aspi|index|market|bourse)\s+(?:close(?:s|d)?|end(?:s|ed)?|open(?:s|ed)?|trend(?:s|ed)?)\s+(?:up|higher|stronger|positive|in\s+green)|(?:stocks|shares|equities)\s+(?:rise|rose|gain(?:s|ed)?|rally|rallied|surge(?:s|d)?|rebound(?:s|ed)?|recover(?:s|ed)?|edge\s+up|up\s+\d)\b", 1.1),
)

NEGATIVE_COMPOUNDS: tuple[tuple[str, str, float], ...] = (
    ("profit_fell", r"\b(?:net\s+|group\s+|operating\s+|pre-?tax\s+|after-?tax\s+)?(?:profit|earnings)\s+(?:down|fall(?:s)?|fell|drop(?:s|ped)?|declin(?:e|es|ed)|plung(?:e|es|ed)|slid(?:e|es)?|slump(?:s|ed)?|dip(?:s|ped)?|shrink(?:s)?|shrank|halved|tumbles?|tumbled|contract(?:s|ed)?)\b", 1.4),
    ("revenue_fell", r"\b(?:revenue|turnover|sales|income)\s+(?:down|fall(?:s)?|fell|drop(?:s|ped)?|declin(?:e|es|ed)|shrink(?:s)?|shrank|slump(?:s|ed)?|contract(?:s|ed)?)\b", 1.1),
    ("loss_widens", r"\b(?:net\s+|operating\s+|group\s+)?loss(?:es)?\s+(?:widen(?:s|ed|ing)?|deepen(?:s|ed|ing)?|balloon(?:s|ed)?|surg(?:e|es|ed)|jump(?:s|ed)?|rise(?:s)?|rose|doubl(?:e|es|ed)|up\s+\d)\b", 1.5),
    ("posts_loss", r"\b(?:swings?\s+to\s+(?:a\s+)?(?:net\s+)?loss|slips?\s+into\s+(?:a\s+)?loss|turns?\s+to\s+(?:a\s+)?loss|posts?\s+(?:a\s+)?(?:net\s+|group\s+)?loss|reports?\s+(?:a\s+)?(?:net\s+|group\s+)?loss|incurs?\s+(?:a\s+)?(?:net\s+)?loss)\b", 1.4),
    ("watch_list", r"\b(?:watch\s*list|credit\s+watch|rating\s+watch\s+negative|negative\s+outlook|non-?compliance\s+with\s+listing)\b", 1.5),
    ("rating_downgrade", r"\b(?:rating\s+downgrad(?:e|ed|es)|downgrad(?:e|es|ed)\s+(?:to|rating|outlook)|cuts?\s+rating|junk\s+status|default\s+rating)\b", 1.5),
    ("trading_halt_default", r"\b(?:trading\s+halt|trading\s+suspended|shares\s+suspended|sovereign\s+default|debt\s+default|defaults?\s+on|insolvency|winding\s+up|liquidation|receivership)\b", 1.5),
    ("rights_discount", r"\b(?:rights\s+issue\s+(?:at\s+a\s+)?(?:steep\s+|deep\s+)?discount|dilutive\s+rights\s+issue|deep\s+discount\s+rights)\b", 1.2),
    ("governance_risk", r"\b(?:data\s+breach|cyber\s+attack|fraud|misappropriation|sec\s+probe|investigation\s+into|regulatory\s+penalty|fined\s+by|forensic\s+audit)\b", 1.4),
    ("asset_quality_stress", r"\b(?:impairment\s+(?:charge(?:s)?\s+)?(?:surge|jump|rise|soar|spike)|npl(?:s)?\s+(?:rise|rose|surge|jump|worsen)|capital\s+shortfall|liquidity\s+crunch|haircut\s+on\s+(?:bonds|debt))\b", 1.3),
    ("rate_hike", r"\b(?:rate\s+hike|raises?\s+(?:policy\s+|interest\s+)?rates?|hikes?\s+(?:policy\s+|interest\s+)?rates?|tighten(?:s|ing)\s+(?:monetary\s+)?policy)\b", 1.1),
    ("rupee_weakens", r"\b(?:rupee\s+(?:depreciat(?:e|es|ed)|weaken(?:s|ed)?|falls?|fell|drops?|slumps?|plunges?|hits?\s+record\s+low))\b", 1.1),
    ("foreign_selling", r"\b(?:net\s+foreign\s+selling|foreign\s+(?:selling|outflow(?:s)?|exits?|investors?\s+sell))\b", 1.0),
    ("market_down", r"\b(?:stocks|shares|equities|aspi|index|market|bourse)\s+(?:close(?:s|d)?|end(?:s|ed)?|open(?:s|ed)?|trend(?:s|ed)?)\s+(?:down|lower|weaker|negative|in\s+red)|(?:stocks|shares|equities)\s+(?:fall|fell|drop(?:s|ped)?|slip(?:s|ped)?|slump(?:s|ed)?|plunge(?:s|d)?|sink|sank|retreat(?:s|ed)?|dip(?:s|ped)?|down\s+\d)\b", 1.1),
)

POSITIVE_SINGLE_WORDS: frozenset[str] = frozenset({
    "profitable", "profitability", "growth", "expansion", "surplus", "rally", "rebound",
    "recovery", "upgrade", "upgraded", "stronger", "robust", "outperforms", "outperformed",
    "boom", "inflow", "inflows", "oversubscribed", "dividend", "dividends", "gains",
    "gained", "optimism", "bullish", "resilient", "turnaround", "accelerat", "thriving",
})

NEGATIVE_SINGLE_WORDS: frozenset[str] = frozenset({
    "loss", "losses", "deficit", "downgrade", "downgraded", "default", "defaults",
    "crisis", "impairment", "impairments", "slump", "slumped", "plunge", "plunged",
    "contraction", "shortage", "shortages", "penalty", "litigation", "breach", "fraud",
    "outflow", "outflows", "drag", "dragged", "bearish", "recession", "bankruptcy",
    "suspended", "suspension", "distressed", "haircut", "moratorium", "warning",
})

NEGATION_TOKENS: frozenset[str] = frozenset({
    "not", "no", "never", "without", "neither", "nor", "fails", "failed",
    "halts", "halted", "avoids", "avoided", "prevents", "prevented", "unlikely",
})

RISK_UNCERTAINTY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("default", re.compile(r"\b(?:sovereign\s+)?default(?:s|ed|ing)?\b", re.IGNORECASE)),
    ("restructuring", re.compile(r"\b(?:debt\s+)?restructur(?:e|ed|ing)\b", re.IGNORECASE)),
    ("watch_list", re.compile(r"\bwatch\s*list\b", re.IGNORECASE)),
    ("downgrade", re.compile(r"\bdowngrad(?:e|ed|es|ing)\b", re.IGNORECASE)),
    ("negative_outlook", re.compile(r"\bnegative\s+outlook\b", re.IGNORECASE)),
    ("trading_halt", re.compile(r"\b(?:trading\s+halt|suspended|suspension)\b", re.IGNORECASE)),
    ("crisis", re.compile(r"\b(?:economic\s+|forex\s+|debt\s+|liquidity\s+)?crisis\b", re.IGNORECASE)),
    ("inflation", re.compile(r"\binflation(?:ary)?\b", re.IGNORECASE)),
    ("depreciation", re.compile(r"\b(?:rupee\s+)?depreciat(?:e|ed|ion)\b", re.IGNORECASE)),
    ("shortage", re.compile(r"\bshortage(?:s)?\b", re.IGNORECASE)),
    ("uncertainty", re.compile(r"\buncertain(?:ty|ties)?\b", re.IGNORECASE)),
    ("volatility", re.compile(r"\bvolatil(?:e|ity)\b", re.IGNORECASE)),
    ("breach_fraud", re.compile(r"\b(?:data\s+breach|fraud|misappropriation|investigation)\b", re.IGNORECASE)),
    ("impairment_npl", re.compile(r"\b(?:impairment|non-?performing\s+loans?|\bnpls?\b)\b", re.IGNORECASE)),
    ("protest_strike_curfew", re.compile(r"\b(?:curfew|protests?|strike|emergency\s+law)\b", re.IGNORECASE)),
    ("tax_hike_surcharge", re.compile(r"\b(?:tax\s+hike|surcharge\s+tax|windfall\s+tax|vat\s+hike)\b", re.IGNORECASE)),
)

FX_RATE_POLICY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:cbsl|central\s+bank\s+of\s+sri\s+lanka|central\s+bank)\b", re.IGNORECASE),
    re.compile(r"\b(?:policy\s+rates?|interest\s+rates?|sdfr|slfr|opr|monetary\s+policy)\b", re.IGNORECASE),
    re.compile(r"\b(?:treasury\s+bills?|t-?bills?|treasury\s+bonds?|sovereign\s+bonds?|\bisbs?\b)\b", re.IGNORECASE),
    re.compile(r"\b(?:rupee|exchange\s+rate|forex|\bfx\b|foreign\s+reserves?)\b", re.IGNORECASE),
    re.compile(r"\b(?:\bimf\b|extended\s+fund\s+facility|debt\s+restructur(?:e|ing))\b", re.IGNORECASE),
    re.compile(r"\b(?:inflation|ccpi|ncpi|fiscal\s+deficit|budget\s+deficit)\b", re.IGNORECASE),
)

_COMPILED_POS_COMPOUNDS: tuple[tuple[str, re.Pattern[str], float], ...] = tuple(
    (name, re.compile(pat, re.IGNORECASE), w) for name, pat, w in POSITIVE_COMPOUNDS
)
_COMPILED_NEG_COMPOUNDS: tuple[tuple[str, re.Pattern[str], float], ...] = tuple(
    (name, re.compile(pat, re.IGNORECASE), w) for name, pat, w in NEGATIVE_COMPOUNDS
)
_WORD_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z'-]*")


@dataclass(frozen=True)
class ArticleSentiment:
    headline_polarity: float
    body_polarity: float
    event_prior: float
    polarity_score: float
    uncertainty_risk_score: float
    positive_hits: int
    negative_hits: int
    risk_hits: int
    fx_rate_policy_hits: int
    matched_positive_terms: tuple[str, ...]
    matched_negative_terms: tuple[str, ...]
    matched_risk_terms: tuple[str, ...]


def _q4(val: float) -> float:
    clamped = max(-1.0, min(1.0, float(val)))
    rounded = float(Decimal(str(clamped)).quantize(Q4, rounding=ROUND_HALF_UP))
    return 0.0 if rounded == 0.0 else rounded


def _q4_unit(val: float) -> float:
    clamped = max(0.0, min(1.0, float(val)))
    rounded = float(Decimal(str(clamped)).quantize(Q4, rounding=ROUND_HALF_UP))
    return 0.0 if rounded == 0.0 else rounded


def _score_text_block(text: str) -> dict[str, Any]:
    """Score a text block (headline or body) with compound-first masking + 3-token negation."""
    raw = text or ""
    masked = raw
    pos_weight = 0.0
    neg_weight = 0.0
    pos_terms: list[str] = []
    neg_terms: list[str] = []

    # Step 1: Match negative & positive multi-word financial compounds first (and mask spans)
    # Run loss_narrowed / turns_profitable BEFORE generic posts_loss so "loss narrowed" wins cleanly.
    for label, pat, weight in _COMPILED_POS_COMPOUNDS:
        matches = pat.findall(masked)
        if matches:
            pos_weight += weight * min(len(matches), 3)
            pos_terms.append(label)
            masked = pat.sub(" ", masked)

    for label, pat, weight in _COMPILED_NEG_COMPOUNDS:
        matches = pat.findall(masked)
        if matches:
            neg_weight += weight * min(len(matches), 3)
            neg_terms.append(label)
            masked = pat.sub(" ", masked)

    # Step 2: Residual single-word financial tokens with 3-token negation window
    tokens = [t.lower() for t in _WORD_TOKEN_RE.findall(masked)]
    for idx, tok in enumerate(tokens):
        window = tokens[max(0, idx - 3) : idx]
        negated = any(w in NEGATION_TOKENS for w in window)
        if tok in POSITIVE_SINGLE_WORDS:
            if negated:
                neg_weight += 0.7
                neg_terms.append(f"not_{tok}")
            else:
                pos_weight += 0.7
                pos_terms.append(tok)
        elif tok in NEGATIVE_SINGLE_WORDS:
            if negated:
                pos_weight += 0.7
                pos_terms.append(f"not_{tok}")
            else:
                neg_weight += 0.7
                neg_terms.append(tok)

    # Laplace-damped polarity in (-1, +1)
    polarity = (pos_weight - neg_weight) / (pos_weight + neg_weight + 1.0) if (pos_weight + neg_weight) > 0 else 0.0
    return {
        "polarity": polarity,
        "pos_weight": pos_weight,
        "neg_weight": neg_weight,
        "pos_hits": len(pos_terms),
        "neg_hits": len(neg_terms),
        "pos_terms": sorted(set(pos_terms)),
        "neg_terms": sorted(set(neg_terms)),
    }


def compute_event_prior(event_types: Sequence[str], full_text: str) -> float:
    """Compute a small bounded domain prior from CSE corporate event categories."""
    if not event_types:
        return 0.0
    low = (full_text or "").lower()
    priors: list[float] = []
    for et in event_types:
        if et == "watchlist_rating":
            if re.search(r"\b(?:upgrad(?:e|ed|es)|positive\s+outlook|affirms?|affirmed)\b", low) and "watch" not in low:
                priors.append(0.25)
            else:
                priors.append(-0.35)
        elif et == "rights_issue":
            priors.append(-0.25)
        elif et == "dividend":
            priors.append(0.30)
        elif et == "project_contract":
            priors.append(0.25)
        elif et == "mna_investment":
            priors.append(0.15)
    if not priors:
        return 0.0
    return max(-0.5, min(0.5, sum(priors) / len(priors)))


def score_article(
    headline: str,
    body_text: str,
    event_types: Optional[Sequence[str]] = None,
    *,
    is_market_wrap: bool = False,
) -> ArticleSentiment:
    """Deterministically score an article for polarity, risk, and macro policy mentions."""
    h_res = _score_text_block(headline or "")
    # Score lead + body (cap at first 3,000 chars so long narrative appendices don't dilute lead signal)
    b_res = _score_text_block((body_text or "")[:3000])
    full_lead = f"{headline or ''}\n{(body_text or '')[:3000]}"

    ev_prior = 0.0 if is_market_wrap else compute_event_prior(event_types or (), full_lead)
    if (h_res["pos_hits"] + h_res["neg_hits"]) > 0:
        composite = 0.55 * h_res["polarity"] + 0.30 * b_res["polarity"] + 0.15 * ev_prior
    else:
        composite = 0.75 * b_res["polarity"] + 0.25 * ev_prior

    # Uncertainty / Risk score in [0, 1]
    risk_terms: list[str] = []
    risk_hits = 0
    for rlabel, rpat in RISK_UNCERTAINTY_PATTERNS:
        found = rpat.findall(full_lead)
        if found:
            risk_hits += min(len(found), 3)
            risk_terms.append(rlabel)
    uncertainty_risk = risk_hits / (risk_hits + 4.0) if risk_hits > 0 else 0.0

    # FX / Rate / Policy mentions
    fx_hits = 0
    for fpat in FX_RATE_POLICY_PATTERNS:
        fx_hits += len(fpat.findall(full_lead))

    pos_terms = tuple(sorted(set(h_res["pos_terms"]) | set(b_res["pos_terms"]))[:25])
    neg_terms = tuple(sorted(set(h_res["neg_terms"]) | set(b_res["neg_terms"]))[:25])

    return ArticleSentiment(
        headline_polarity=_q4(h_res["polarity"]),
        body_polarity=_q4(b_res["polarity"]),
        event_prior=_q4(ev_prior),
        polarity_score=_q4(composite),
        uncertainty_risk_score=_q4_unit(uncertainty_risk),
        positive_hits=int(h_res["pos_hits"] + b_res["pos_hits"]),
        negative_hits=int(h_res["neg_hits"] + b_res["neg_hits"]),
        risk_hits=int(risk_hits),
        fx_rate_policy_hits=int(fx_hits),
        matched_positive_terms=pos_terms,
        matched_negative_terms=neg_terms,
        matched_risk_terms=tuple(sorted(set(risk_terms))),
    )
