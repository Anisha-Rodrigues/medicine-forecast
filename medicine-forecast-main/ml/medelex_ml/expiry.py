"""Expiry handling: date parsing (OCR text), status bands, FEFO deduction, units at risk."""
from __future__ import annotations
import calendar, re
import numpy as np, pandas as pd
from . import config as C

_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
_FIX = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "S": "5", "B": "8"})


def _end_of_month(y, m):
    return pd.Timestamp(y, m, calendar.monthrange(y, m)[1]).date()


def parse_expiry_text(text: str):
    """Pull an expiry date out of OCR text. Returns ISO date string (end of month) or None.

    Handles: EXP 03/2027, EXP: 03-27, 03.2027, MAR 2027, EXP DATE 2027-03, 'EXP. 12 / 26'.
    Pack dates give month and year only, so the last day of that month is used.
    """
    if not text:
        return None
    t = " ".join(text.split())
    t = re.sub(r"(?<=\d)[Oo](?=\d)|(?<=\d)[Oo]\b|\b[Oo](?=\d)", "0", t)       # 2O27 -> 2027
    pats = [
        (r"\b(\d{4})\s*[-/.]\s*(0?[1-9]|1[0-2])\b", "ym"),
        (r"\b(0?[1-9]|1[0-2])\s*[-/.]\s*(\d{4})\b", "my"),
        (r"\b(0?[1-9]|1[0-2])\s*[-/.]\s*(\d{2})\b", "my2"),
        (r"\b([A-Za-z]{3})[A-Za-z]*\.?[\s,-]*(\d{4}|\d{2})\b", "mon"),
    ]
    for pat, kind in pats:
        for m in re.finditer(pat, t):
            try:
                if kind == "ym":
                    y, mo = int(m.group(1)), int(m.group(2))
                elif kind == "my":
                    mo, y = int(m.group(1)), int(m.group(2))
                elif kind == "my2":
                    mo, y = int(m.group(1)), 2000 + int(m.group(2))
                else:
                    mo = _MONTHS.get(m.group(1).lower())
                    if not mo:
                        continue
                    y = int(m.group(2)); y = y + 2000 if y < 100 else y
                if 2000 <= y <= 2100:
                    return _end_of_month(y, mo).isoformat()
            except ValueError:
                continue
    return None


def expiry_band(days_left: int) -> str:
    if days_left < 0:
        return "expired"
    if days_left <= C.RED_DAYS:
        return "red"
    if days_left <= C.AMBER_DAYS:
        return "amber"
    return "ok"


def expiry_status(batches: pd.DataFrame, today: str | None = None) -> pd.DataFrame:
    """batches: batch_id, medicine_id, quantity, expiry_date. Adds days_left and band, earliest first."""
    b = batches.copy()
    now = pd.Timestamp(today) if today else pd.Timestamp.today().normalize()
    b["days_left"] = (pd.to_datetime(b.expiry_date) - now).dt.days
    b["band"] = b.days_left.map(expiry_band)
    return b.sort_values(["days_left", "batch_id"]).reset_index(drop=True)


def fefo_allocate(batches: pd.DataFrame, qty: int, today: str | None = None) -> dict:
    """Take `qty` units from the batches with the earliest expiry first. Expired batches are never used.

    Returns {'allocations': [{batch_id, take}], 'short': units that could not be supplied}.
    Person 2: run this inside the sale transaction and decrement each batch by `take`.
    """
    b = expiry_status(batches, today)
    b = b[(b.days_left >= 0) & (b.quantity > 0)]
    left, out = int(qty), []
    for _, r in b.iterrows():
        if left <= 0:
            break
        take = int(min(left, r.quantity))
        out.append(dict(batch_id=int(r.batch_id), take=take))
        left -= take
    return dict(allocations=out, short=int(left))


def units_at_risk(batches: pd.DataFrame, daily_forecast, today: str | None = None) -> pd.DataFrame:
    """For one medicine: how many units of each batch are expected to stay unsold before expiry (FEFO order).

    daily_forecast: expected units per day; the last value is repeated beyond its length.
    """
    f = np.asarray(daily_forecast, float)
    b = expiry_status(batches, today)
    b = b[b.days_left >= 0].copy()
    cum_prior, risk = 0, []
    for _, r in b.iterrows():
        tau = int(r.days_left)
        cum_demand = f[:tau].sum() + (f[-1] * max(0, tau - len(f)) if len(f) else 0)
        sellable = float(np.clip(cum_demand - cum_prior, 0, r.quantity))
        risk.append(int(round(r.quantity - sellable)))
        cum_prior += r.quantity
    b["units_at_risk"] = risk
    return b
