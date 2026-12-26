"""Independent pandas re-computation of the 12 answers. Usage: python tests/crosscheck.py <dataset folder>"""
import sys, pandas as pd
s = sys.argv[1]
o = pd.read_csv(f'{s}/orders.csv'); raw_utc = o.created_at.str.endswith('Z')
o['ts'] = pd.to_datetime(o.created_at.str.replace('T', ' ').str.rstrip('Z')) + pd.to_timedelta(raw_utc * 330, unit='m')
o['city'] = o.city.str.strip().str.lower().str[:2].map({'bo':'Mumbai','mu':'Mumbai','be':'Bengaluru','ba':'Bengaluru','bl':'Bengaluru','gu':'Gurugram','hy':'Hyderabad'})
u = o.drop_duplicates(['order_id', 'status']); dups = len(o) - len(u); u = u[~u.is_test]
r = u[u.status == 'REFUNDED']; refunds = pd.Series(-r.gmv.values, index=r.order_id.str[:-2])
d = u[u.status == 'DELIVERED'].copy(); d['refund'] = d.order_id.map(refunds).fillna(0)
d['night'] = d.ts.dt.hour < 4; p = d[d.ts >= '2026-09-28'].copy()
rider = pd.read_csv(f'{s}/cost_rider_by_hour.csv').set_index('hour').rider_cost_per_order
p['m'] = .22*(p.gmv-p.discount) + p.delivery_fee - p.ts.dt.hour.map(rider) - 7
stores = pd.read_csv(f'{s}/stores.csv'); fixed = 2300 * 56 * stores.night_enabled.sum()
e = pd.read_csv(f'{s}/experiment_assignment.csv')
n = p[p.night]; per = n.merge(e, on='customer_id').experiment_group.value_counts() / e.experiment_group.value_counts()
nc = n.groupby('city').m.sum() - 2300*56*stores[stores.night_enabled].city.value_counts()
for k, v in [(1, len(d)), (2, (p.gmv-p.refund).groupby(p.city).sum().sort_values(ascending=False).round(2).to_dict()),
    (3, round(100*p.night.mean(), 2)), (4, p.groupby('night').gmv.mean().round(2).to_dict()),
    (5, (100*(p.delivered_minutes <= p.promised_minutes).groupby(p.night).mean()).round(2).to_dict()),
    (6, {'night': round((n.m.sum()-fixed)/len(n), 2), 'day': round(p[~p.night].m.mean(), 2)}),
    (7, (nc / n.city.value_counts()).sort_values().round(2).to_dict()),
    (8, round(100*(n.customer_id.value_counts() >= 2).mean(), 2)),
    (9, (100*p.groupby('night').refund.sum()/p.groupby('night').gmv.sum()).round(3).to_dict()),
    (10, dups), (11, int(raw_utc.sum())), (12, per.round(4).to_dict() | {'lift_pct': round(100*(per['free_delivery']/per['control']-1), 2)})]:
    print(f'Q{k}', v)
