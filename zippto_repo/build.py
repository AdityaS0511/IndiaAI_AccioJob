"""Rebuild every table and number. Usage: python build.py <folder with the unzipped dataset>"""
import sys, json, re, duckdb, numpy as np, pandas as pd
from scipy import stats
src = sys.argv[1]; db = duckdb.connect()
for t, f in dict(raw='orders', stores='stores', experiment='experiment_assignment', rider_cost='cost_rider_by_hour', customers='customers').items():
    opt = ", types={'created_at':'VARCHAR'}" if t == 'raw' else ''
    db.execute(f"CREATE TABLE {t} AS SELECT * FROM read_csv('{src}/{f}.csv'{opt})")
db.execute(open('sql/01_clean.sql').read())
one = lambda q: db.execute(q).fetchone()[0]

# 12 answers, each with its query
answers = []
for block in re.split(r'(?m)^(?=-- Q\d)', open('sql/02_questions.sql').read())[1:]:
    head, sql = block.split('\n', 1)
    n, title = re.match(r'-- (Q\d+): (.*)', head).groups()
    res = db.execute(sql).df()
    answers.append(dict(q=n, title=title, answer=res.to_dict('records'), sql=sql.strip()))
    print(n, res.to_dict('records'))
json.dump(answers, open('data/answers.json', 'w'), indent=1, default=float)

# data-quality log
cnt = lambda t, w='true': one(f"SELECT count(*) FROM {t} WHERE {w}")
dq = pd.DataFrame([
 ['City written 13 ways (Bombay, BLR, trailing spaces...)', cnt('raw', "city NOT IN ('Mumbai','Bengaluru','Gurugram','Hyderabad')"), 'Trim, lower-case, map to 4 cities', cnt('raw'), cnt('std')],
 ['UTC timestamps (legacy_pos) mixed with IST (app)', cnt('raw', "created_at LIKE '%Z'"), 'Add 5h30m to the Z-suffixed rows', cnt('std'), cnt('std')],
 ['Duplicate rows (same order_id and status)', cnt('std') - cnt('dedup'), 'Keep one row, after time and city are fixed', cnt('std'), cnt('dedup')],
 ['Test orders (customer C_TEST_QA, GMV 1)', cnt('dedup', 'is_test'), 'Drop', cnt('dedup'), cnt('valid')],
 ['Cancelled orders', cnt('valid', "status='CANCELLED'"), 'Exclude from delivered base', cnt('valid'), cnt('valid', "status<>'CANCELLED'")],
 ['Refunds stored as separate negative rows, stamped 6h after the order', cnt('valid', "status='REFUNDED'"), 'Join to original order; use the original order time', cnt('valid', "status<>'CANCELLED'"), cnt('base')],
], columns=['issue', 'rows_affected', 'fix', 'rows_before', 'rows_after'])
dq.to_csv('data/data_quality.csv', index=False)
# proof that the time fix is right: night orders before launch
checks = dict(
 prelaunch_night_after_fix=cnt('base', "ts<'2026-09-28' AND hour(ts)<4"),
 prelaunch_night_without_fix=one("SELECT count(*) FROM raw WHERE NOT is_test AND status='DELIVERED' AND CAST(replace(replace(created_at,'T',' '),'Z','') AS TIMESTAMP) < TIMESTAMP '2026-09-28' AND hour(CAST(replace(replace(created_at,'T',' '),'Z','') AS TIMESTAMP))<4"),
 empty_store_nights=cnt('store_night', 'n=0'), store_nights=cnt('store_night'))

o = db.execute("SELECT * FROM orders_clean").df()
o.drop(columns=['promo_code', 'promised_minutes', 'delivered_minutes']).to_parquet('data/orders.parquet', compression='zstd', index=False)

# ---------- experiment (intention to treat: all assigned users) ----------
e = db.execute("SELECT e.customer_id, e.experiment_group grp, c.city, c.signup_date FROM experiment e JOIN customers c USING(customer_id)").df().set_index('customer_id')
p = o[o.since_launch]; pre = o[~o.since_launch]
def per_user(df, col=None):
    g = df.groupby('customer_id'); s = g.size() if col is None else g[col].sum()
    return s.reindex(e.index, fill_value=0).astype(float)
e['night_orders'] = per_user(p[p.night]); e['day_orders'] = per_user(p[~p.night]); e['orders'] = e.night_orders + e.day_orders
e['night_conv'] = (e.night_orders > 0).astype(float); e['any_conv'] = (e.orders > 0).astype(float)
p = p.assign(var_margin=p.net_revenue - p.rider_cost - p.packaging_cost, var_margin_ref=p.net_revenue - p.rider_cost - p.packaging_cost - p.refund)
e['margin'] = per_user(p, 'var_margin'); e['night_margin'] = per_user(p[p.night], 'var_margin'); e['margin_after_refunds'] = per_user(p, 'var_margin_ref')
e['pre_orders'] = per_user(pre); e['pre_gmv'] = per_user(pre, 'gmv')
T = e.grp == 'free_delivery'; C = ~T
def diff(a, b):
    d = a.mean() - b.mean(); se = np.sqrt(a.var()/len(a) + b.var()/len(b))
    return dict(control=b.mean(), free=a.mean(), diff=d, lo=d-1.96*se, hi=d+1.96*se, lift_pct=100*d/b.mean(), p=2*stats.norm.sf(abs(d/se)))
effects = pd.DataFrame([dict(metric=m, **diff(e.loc[T, c], e.loc[C, c])) for m, c in [
 ('Night conversion (share of users)', 'night_conv'), ('Any-order conversion', 'any_conv'), ('Night orders per user', 'night_orders'),
 ('Day orders per user', 'day_orders'), ('All orders per user', 'orders'), ('Night variable margin per user (Rs)', 'night_margin'),
 ('Total variable margin per user (Rs)', 'margin'), ('Total margin per user after refunds (Rs)', 'margin_after_refunds')]])
def ratio(col, night):  # per-order metric, delta method with users as the unit
    r = {}
    for k, m in (('free', T), ('control', C)):
        d = p[(p.night == night) & p.customer_id.isin(e.index[m])]
        g = d.groupby('customer_id')[col].agg(['sum', 'size']); R = g['sum'].sum()/g['size'].sum()
        r[k] = (R, ((g['sum'] - R*g['size']).var() / len(g)) / g['size'].mean()**2)
    d = r['free'][0] - r['control'][0]; se = np.sqrt(r['free'][1] + r['control'][1])
    return dict(control=r['control'][0], free=r['free'][0], diff=d, lo=d-1.96*se, hi=d+1.96*se, lift_pct=100*d/abs(r['control'][0]), p=2*stats.norm.sf(abs(d/se)))
effects = pd.concat([effects, pd.DataFrame([dict(metric='Night AOV (Rs)', **ratio('gmv', True)), dict(metric='Night variable margin per order (Rs)', **ratio('var_margin', True))])])
effects.to_csv('data/effects.csv', index=False)
balance = pd.DataFrame([dict(metric=m, **diff(e.loc[T, c], e.loc[C, c])) for m, c in [('Pre-launch orders per user', 'pre_orders'), ('Pre-launch GMV per user', 'pre_gmv')]])
ep = pd.Timestamp('2026-01-01'); e['signup_days'] = (pd.to_datetime(e.signup_date) - ep).dt.days
balance = pd.concat([balance, pd.DataFrame([dict(metric='Signup date (days from 1 Jan 2026)', **diff(e.loc[T, 'signup_days'], e.loc[C, 'signup_days']))])])
balance.to_csv('data/balance.csv', index=False)
checks['srm_p'] = stats.chisquare([T.sum(), C.sum()]).pvalue
checks['city_balance_p'] = stats.chi2_contingency(pd.crosstab(e.city, e.grp)).pvalue
checks['users_free'], checks['users_control'] = int(T.sum()), int(C.sum())
wk = []
for w in range(9, 17):
    s = per_user(p[p.night & (p.week == w)]); r = diff(s[T], s[C]); wk.append(dict(launch_week=w-8, **r))
wk = pd.DataFrame(wk); wk['lift_lo'] = 100*wk.lo/wk.control; wk['lift_hi'] = 100*wk.hi/wk.control
wk.to_csv('data/weekly_lift.csv', index=False)
late = per_user(p[p.night & (p.week >= 13)]); first = per_user(p[p.night & (p.week < 13)])
checks['lift_weeks_1_4'] = diff(first[T], first[C]); checks['lift_weeks_5_8'] = diff(late[T], late[C])
checks['decay_test'] = diff((first-late)[T], (first-late)[C])

# ---------- bonus 1: do night users order more in the day? ----------
nu = set(p[p.night].customer_id); e['night_user'] = e.index.isin(nu)
pre_d = per_user(pre)/8; post_d = e.day_orders/8
pd.DataFrame([dict(segment='Night users' if k else 'Never ordered at night', users=int((e.night_user == k).sum()),
   day_orders_per_week_before=pre_d[e.night_user == k].mean(), day_orders_per_week_after=post_d[e.night_user == k].mean()) for k in (True, False)]).to_csv('data/night_users.csv', index=False)

# ---------- bonus 2: 4-week night demand forecast (level x weekday index) ----------
daily = p[p.night].assign(d=p.ts.dt.normalize()).groupby(['city', 'd']).size().unstack(0)
def fc(train, days):
    idx = train.groupby(train.index.dayofweek).mean() / train.mean(); level = train.tail(28).mean()
    return pd.DataFrame([level * idx.loc[d.dayofweek] for d in days], index=days)
test = daily.iloc[-14:]; pred = fc(daily.iloc[:-14], test.index)
checks['forecast_mape_pct'] = float((abs(pred.sum(axis=1) - test.sum(axis=1)) / test.sum(axis=1)).mean()*100)
future = pd.date_range(daily.index.max() + pd.Timedelta('1D'), periods=28)
pd.concat([daily.assign(kind='actual'), fc(daily, future).assign(kind='forecast')]).rename_axis('date').reset_index().to_csv('data/forecast.csv', index=False)
json.dump(checks, open('data/checks.json', 'w'), indent=1, default=float)

# ---------- unit economics ----------
p = p.assign(band=pd.cut(p.hr, [-1, 3, 5, 21, 23], labels=['00-04 night', '04-06', '06-22', '22-24']))
def econ(keys):
    g = p.groupby(keys, observed=True)[['gmv', 'discount', 'net_revenue', 'rider_cost', 'packaging_cost', 'store_cost', 'margin', 'refund']].mean()
    return g.assign(orders=p.groupby(keys, observed=True).size()).reset_index()
econ(['band']).to_csv('data/econ_band.csv', index=False); econ(['city', 'band']).to_csv('data/econ_city_band.csv', index=False)
print(dq.to_string()); print(json.dumps(checks, default=float)); print(effects.round(4).to_string()); print(balance.round(3).to_string())
print(wk[['launch_week','lift_pct','lift_lo','lift_hi','p']].round(3).to_string()); print(econ(['band']).round(2).T); print(econ(['city','band']).query("band=='00-04 night'").round(2).T)
print(pd.read_csv('data/night_users.csv').T)

# ---------- decision scenarios (per store-night, since launch) ----------
ng = p[p.night]; rows = []
assigned = e.groupby(['city', 'grp']).size()
for city, g in ng.groupby('city'):
    nights = 56 * 4; n_users = assigned[city].sum()
    for name, grp in (('Fee Rs 25 for everyone', 'control'), ('Free for everyone', 'free_delivery')):
        x = g[g.grp == grp]; orders = len(x) / assigned[city][grp] * n_users
        vm = x.var_margin.mean(); cm = vm - 2300 * nights / orders
        rows.append(dict(city=city, scenario=name, orders_per_store_night=orders/nights, cm_per_order=cm,
            cm_after_refunds=cm - x.refund.mean(), breakeven_orders_per_store_night=2300/vm))
sc = pd.DataFrame(rows); sc.to_csv('data/scenarios.csv', index=False)
# adjusted estimates: control for signup date and pre-launch orders
X = np.column_stack([np.ones(len(e)), T.astype(float), e.signup_days, e.pre_orders])
adj = {c: float(np.linalg.lstsq(X, e[c].values, rcond=None)[0][1]) for c in ['night_orders', 'margin']}
did = (e.day_orders/8 - per_user(pre)/8); d = diff(did[e.night_user], did[~e.night_user])
extra = dict(adjusted=adj, night_user_day_did=d, night_margin_after_refunds=float((ng.margin - ng.refund).mean()),
    eligible_users=int(pre[pre.store_id.isin(ng.store_id.unique())].customer_id.nunique()), pre_users=int(pre.customer_id.nunique()))
json.dump(extra, open('data/extra.json', 'w'), indent=1, default=float)
print(sc.round(2).to_string()); print(json.dumps(extra, default=float))
