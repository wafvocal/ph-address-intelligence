import pandas as pd
from ph_address.eval.metrics import outcomes
from ph_address.eval.aggregate import metric_table
from ph_address.eval.intervals import wilson
from ph_address.eval.slices import slice_attributes
SUITES=["realistic","adversarial","shifted"]; RES={"B0":"b0","B0′":"b0p","R1":"r1"}
rows=[]; tables={}
for s in SUITES:
    c=pd.read_parquet(f"data/gate1/{s}/cases.parquet")
    for name,f in RES.items():
        p=pd.read_parquet(f"data/gate1/{f}_{s}.parquet")
        t=outcomes(c,p[["case_id","pred_city_code","pred_barangay_code","pred_province"]]); tables[(name,s)]=(c,p,t)
        m=metric_table(t,by=["field"])
        for r in m.itertuples(): rows.append(dict(resolver=name,suite=s,field=r.field,metric=r.metric,rate=r.rate,low=r.low,high=r.high,n=r.n))
M=pd.DataFrame(rows)

# R1 on the realistic suite: recall by region, by kind of place, by content noise; evidence
c, p, t = tables[("R1", "realistic")]
town = t[t.field == "town"].merge(c[["case_id", "truth_region", "profile", "content_noise"]], on="case_id")
settled = town[town.expectation == "fill"]


def rate_rows(frame, by, hits, among=None):
    out = []
    for value, group in frame.groupby(by):
        pool = group if among is None else group[group.outcome.isin(among)]
        w = wilson(int(pool.outcome.isin(hits).sum()), len(pool))
        out.append({by: value, "rate": w.estimate, "low": w.low, "high": w.high, "n": len(pool)})
    return pd.DataFrame(out)


REGION_SHORT = lambda r: r.split("(")[-1].rstrip(")") if "(" in r else r  # noqa: E731
by_region = rate_rows(settled.assign(region=settled.truth_region.map(REGION_SHORT)), "region",
                      ["right", "right_empty"])
by_profile = rate_rows(settled, "profile", ["right", "right_empty"])
noise = settled.assign(noise=settled.content_noise.replace("", "none").str.split("|")).explode("noise")
by_noise = rate_rows(noise, "noise", ["right", "right_empty"])
by_noise = by_noise[by_noise.n >= 200]
filled = town[town.outcome.isin(["right", "wrong", "lucky_guess"])].merge(
    p[["case_id", "evidence"]], on="case_id")
evidence = []
for value, group in filled.groupby("evidence"):
    w = wilson(int((group.outcome == "right").sum()), len(group))
    evidence.append({"evidence": value, "fills": len(group), "precision": w.estimate,
                     "low": w.low, "high": w.high})
evidence = pd.DataFrame(evidence)
