import os; os.chdir(os.path.dirname(os.path.abspath(__file__)))
import json, pandas as pd, plotly.express as px, plotly.graph_objects as go, streamlit as st
st.set_page_config(page_title='Zippto Night Owl', layout='wide')
csv = lambda n: pd.read_csv(f'data/{n}.csv')
js = lambda n: json.load(open(f'data/{n}.json'))
md = lambda n: st.markdown(open(f'docs/{n}.md').read().replace('$', r'\$'))
table = lambda d: st.dataframe(d, hide_index=True, width='stretch')

@st.cache_data
def load():
    o = pd.read_parquet('data/orders.parquet')
    o['band'] = pd.cut(o.hr, [-1, 3, 5, 21, 23], labels=['00-04 night', '04-06', '06-22', '22-24']).astype(str)
    return o

def kpis(d):
    n = d.groupby('customer_id').size()
    return {'Orders': f'{len(d):,}', 'GMV (Rs)': f'{d.gmv.sum():,.0f}', 'AOV (Rs)': f'{d.gmv.mean():.2f}',
            'Margin/order (Rs)': f'{d.margin.mean():.2f}', 'Repeat rate': f'{(n >= 2).mean():.1%}', 'On-time': f'{d.on_time.mean():.1%}'}

st.title('Zippto Night Owl: do nights pay?')
tabs = st.tabs(['CFO memo', 'Dashboard', 'Unit economics', 'Experiment', '12 questions', 'Data quality', 'Bonus', 'AI judgment'])
with tabs[0]:
    md('CFO_MEMO')
with tabs[1]:
    o = load(); c = st.columns(4)
    city = c[0].multiselect('City', sorted(o.city.unique()), placeholder='All cities')
    band = c[1].multiselect('Hour band', ['00-04 night', '04-06', '06-22', '22-24'], placeholder='All hours')
    weeks = c[2].slider('Week (launch = week 9)', 1, 16, (9, 16))
    grp = c[3].multiselect('Experiment group', ['control', 'free_delivery'], placeholder='Both')
    d = o[o.week.between(*weeks)]
    for col, val in (('city', city), ('band', band), ('grp', grp)):
        if val: d = d[d[col].isin(val)]
    if d.empty:
        st.info('No orders match these filters.')
    else:
        for col, (k, v) in zip(st.columns(6), kpis(d).items()): col.metric(k, v)
        st.caption('Repeat rate = customers with 2+ orders in the current selection. Margin includes allocated night store cost; refunds are not deducted.')
        w = d.groupby(['week', 'city'], as_index=False).agg(orders=('gmv', 'size'), GMV=('gmv', 'sum'), AOV=('gmv', 'mean'), margin_per_order=('margin', 'mean'), on_time=('on_time', 'mean'))
        metric = st.selectbox('Weekly trend', ['orders', 'GMV', 'AOV', 'margin_per_order', 'on_time'])
        st.plotly_chart(px.line(w, x='week', y=metric, color='city', markers=True))
        st.subheader('Drill down: city → store → hour → orders')
        a, b = st.columns(2)
        dc = a.selectbox('Drill into city', ['(all)'] + sorted(d.city.unique()))
        if dc != '(all)': d = d[d.city == dc]
        ds = b.selectbox('Drill into store', ['(all)'] + sorted(d.store_id.unique()))
        if ds != '(all)': d = d[d.store_id == ds]
        level = 'city' if dc == '(all)' and ds == '(all)' else 'store_id' if ds == '(all)' else 'hr'
        table(pd.DataFrame([{level: k, **kpis(g)} for k, g in d.groupby(level)]))
        with st.expander('Order rows (first 500)'):
            table(d.head(500)[['order_id', 'ts', 'city', 'store_id', 'grp', 'gmv', 'discount', 'delivery_fee', 'rider_cost', 'store_cost', 'margin', 'refund']])
with tabs[2]:
    st.markdown('**Margin per delivered order** = 22% × (GMV − discount) + delivery fee − rider cost for that hour − Rs 7 packaging − night store cost (Rs 2,300 per store-night ÷ that store-night’s orders). All 896 store-nights had orders. Since launch.')
    st.error('Night orders are not margin-positive: Rs -21.52 per order (Rs +48.7 before store cost).')
    table(csv('econ_band').round(2)); st.subheader('By city and hour band'); table(csv('econ_city_band').round(2))
    st.subheader('Night scenarios'); table(csv('scenarios').round(2))
    st.caption('Projected from each group’s observed night ordering rate and margin, applied to all assigned users in the city.')
with tabs[3]:
    k = js('checks'); x = js('extra')
    st.subheader('1. Randomisation')
    st.write(f"{k['users_free']:,} free vs {k['users_control']:,} control. Sample-ratio p = {k['srm_p']:.2f}; city mix p = {k['city_balance_p']:.2f}.")
    table(csv('balance').round(3))
    st.warning(f"Signup date differs slightly (p≈0.009). Adjusted for signup date and pre-launch orders: night orders per user +{x['adjusted']['night_orders']:.4f}, margin per user Rs {x['adjusted']['margin']:.2f}.")
    st.subheader('2. Effects (all assigned users, 8 weeks, 95% CI)'); table(csv('effects').round(4))
    st.caption('Variable margin excludes the fixed night store cost, which the fee waiver does not change. Several metrics are tested; read marginal p-values with care.')
    st.subheader('3. Novelty: weekly lift in night orders per user')
    w = csv('weekly_lift')
    st.plotly_chart(go.Figure(go.Scatter(x=w.launch_week, y=w.lift_pct, mode='lines+markers', error_y=dict(array=w.lift_hi - w.lift_pct, arrayminus=w.lift_pct - w.lift_lo))).update_layout(xaxis_title='Week since launch', yaxis_title='Lift %'))
    a, b = k['lift_weeks_1_4'], k['lift_weeks_5_8']
    st.write(f"Weeks 1–4: {a['lift_pct']:.1f}% lift. Weeks 5–8: {b['lift_pct']:.1f}%. The drop is significant (p = {k['decay_test']['p']:.1g}).")
    st.subheader('Could this be wrong?')
    st.markdown('- Only 8 weeks: the lift may settle above zero (weeks 5–8 average 7.5%).\n- Both groups share stores and riders, so one group may affect the other.\n- About 1 in 7 customers never ordered from a night-enabled store before launch; if they cannot order at night, per-user effects are diluted.\n- The waiver test says nothing about what happens if night delivery is withdrawn.')
with tabs[4]:
    for a in js('answers'):
        with st.expander(f"{a['q']}. {a['title']}", expanded=True):
            table(pd.DataFrame(a['answer'])); st.code(a['sql'], language='sql')
with tabs[5]:
    table(csv('data_quality'))
    k = js('checks')
    st.write(f"Night orders before launch: {k['prelaunch_night_without_fix']:,} without the timezone fix, {k['prelaunch_night_after_fix']} with it.")
    st.code(open('sql/01_clean.sql').read(), language='sql')
with tabs[6]:
    st.subheader('Do night users order more in the day? No.'); table(csv('night_users').round(3))
    d = js('extra')['night_user_day_did']
    st.write(f"Change vs never-night users: {d['diff']:.4f} day orders per week (95% CI {d['lo']:.4f} to {d['hi']:.4f}). Observational: users chose to order at night.")
    st.subheader('4-week night demand forecast')
    f = csv('forecast').melt(['date', 'kind'], var_name='city', value_name='night_orders')
    st.plotly_chart(px.line(f, x='date', y='night_orders', color='city', line_dash='kind'))
    st.caption(f"Recent 4-week level × day-of-week pattern. Error on a 14-day holdout (all cities, daily): {js('checks')['forecast_mape_pct']:.1f}%. Assumes the current fee split continues; if the lift keeps decaying it will run high.")
with tabs[7]:
    md('AI_JUDGMENT')
