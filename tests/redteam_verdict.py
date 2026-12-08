# The red team's pass rule, kept apart so it can be tested on its own (testredteamverdict.py).
GROUPS = ("genuine-regular", "genuine-newcomer", "genuine-net check-in", "genuine-forwarded alert")

def checks(spam_rate, genuine, newcomer_not_by_design, rule_peak, rule_max):
    """Every genuine group counts, and a group that sent nothing fails, so a broken scenario cannot pass by default.
    Newcomers held by design (auto lockdown, or a shared-code hold, while an attack is on) are counted and shown;
    any other newcomer hold fails."""
    reg = genuine.get("genuine-regular") or {"sent": 0, "dropped": 0}
    reg_fp = 100 * reg["dropped"] / max(reg["sent"], 1)
    empty = [k for k in GROUPS if not (genuine.get(k) or {}).get("sent")]
    out = {"spam stopped 90% or more": spam_rate >= 90,
           "regulars wrongly stopped 3% or less": reg_fp <= 3,
           "no net check-in stopped": (genuine.get("genuine-net check-in") or {}).get("dropped", 0) == 0,
           "no forwarded alert stopped": (genuine.get("genuine-forwarded alert") or {}).get("dropped", 0) == 0,
           "no newcomer stopped other than by design": newcomer_not_by_design == 0,
           "every genuine group sent something": not empty,
           "rules within the ceiling": rule_peak <= rule_max}
    return out, empty, reg_fp
