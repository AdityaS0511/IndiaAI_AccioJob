import json, re, pandas as pd
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, PageBreak, Spacer
from reportlab.lib.styles import getSampleStyleSheet
S = getSampleStyleSheet(); F = []
esc = lambda t: re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', t.replace('&', '&amp;').replace('<', '&lt;')).replace('`', '')
P = lambda t, s='BodyText': F.append(Paragraph(esc(t), S[s]))
def md(path):
    for line in open(path).read().split('\n'):
        if line.startswith('## '): P(line[3:], 'Heading3')
        elif line.startswith('# '): P(line[2:], 'Heading2')
        elif line.strip(): P(line)
def table(df, title):
    P(title, 'Heading3')
    cell = lambda v: Paragraph(esc(f'{v:,.4f}'.rstrip('0').rstrip('.') if isinstance(v, float) else str(v)), S['BodyText'].clone('c', fontSize=7, leading=8.5))
    F.append(Table([[cell(c) for c in df.columns]] + [[cell(v) for v in r] for r in df.itertuples(index=False)],
                   style=[('GRID', (0, 0), (-1, -1), .3, 'grey')], repeatRows=1)); F.append(Spacer(1, 8))
c = lambda n: pd.read_csv(f'data/{n}.csv')
md('docs/CFO_MEMO.md'); F.append(PageBreak())
P('Data quality', 'Heading2'); table(c('data_quality'), 'Issues, rows affected and fixes')
P('Unit economics', 'Heading2'); P('Margin = 22% x (GMV - discount) + delivery fee - rider cost - packaging - night store cost. Night orders are not margin-positive.')
cols = ['band', 'orders', 'gmv', 'net_revenue', 'rider_cost', 'packaging_cost', 'store_cost', 'margin']
table(c('econ_band')[cols], 'By hour band, per order (Rs)'); table(c('econ_city_band')[['city'] + cols], 'By city and hour band')
P('Experiment', 'Heading2'); k = json.load(open('data/checks.json'))
P(f"Intention to treat on all assigned users. Sample-ratio p={k['srm_p']:.2f}, city mix p={k['city_balance_p']:.2f}. Pre-launch orders and spend are balanced; signup date differs slightly and adjusting for it does not change the results.")
table(c('balance'), 'Balance'); table(c('effects'), 'Effects with 95% confidence intervals')
table(c('weekly_lift')[['launch_week', 'lift_pct', 'lift_lo', 'lift_hi', 'p']], 'Novelty: weekly lift in night orders per user (%)')
P('The 12 questions', 'Heading2')
for a in json.load(open('data/answers.json')):
    P(f"{a['q']}. {a['title']}", 'Heading4'); table(pd.DataFrame(a['answer']), 'Answer')
    F.append(Paragraph(esc(a['sql']).replace('\n', '<br/>'), S['Code'].clone('q', fontSize=6.5, leading=8, wordWrap='CJK', leftIndent=0)))
P('Bonus', 'Heading2'); table(c('night_users'), 'Night users do not order more in the day')
P(f"A 4-week night demand forecast is on the dashboard (14-day holdout error {k['forecast_mape_pct']:.1f}%).")
md('docs/AI_JUDGMENT.md')
SimpleDocTemplate('docs/REPORT.pdf', pagesize=A4, leftMargin=42, rightMargin=42, topMargin=36, bottomMargin=36).build(F)
