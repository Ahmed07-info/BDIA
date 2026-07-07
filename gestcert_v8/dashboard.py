import dash
from dash import dcc, html, Input, Output
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import sqlite3, os, base64

DB_PATH = os.path.join(os.path.dirname(__file__), 'edu_cert.db')
LOGO_PATH = os.path.join(os.path.dirname(__file__), 'static', 'logo.jpg')

TYPE_COLORS = {
    'Certificat de maladie':  '#FBBF24',
    'Congé maternité':        '#06B6D4',
    'Congé paternel':         '#3B82F6',
    'Congé personnel':        '#00843D',
    'Absence non justifiée':  '#EF4444',
}

STATUT_COLORS = {
    'Validé':     '#00843D',
    'En attente': '#F59E0B',
    'Rejeté':     '#EF4444',
}

CARD = {'background':'white','borderRadius':'10px','padding':'20px','flex':'1',
        'border':'1px solid #EAEAE6','boxShadow':'0 2px 12px rgba(0,0,0,0.06)','minWidth':'280px'}

LAYOUT = dict(paper_bgcolor='white', plot_bgcolor='white',
              font=dict(family='Tajawal', size=12, color='#1A1A14'),
              margin=dict(l=10, r=10, t=10, b=10))

def get_logo_b64():
    try:
        with open(LOGO_PATH, 'rb') as f:
            return 'data:image/jpeg;base64,' + base64.b64encode(f.read()).decode()
    except Exception:
        return None

def load():
    try:
        conn = sqlite3.connect(DB_PATH)
        df = pd.read_sql_query('''
            SELECT c.id, c.type_certificat, c.date_debut, c.date_fin, c.duree_jours,
                   c.remarques, c.statut,
                   e.ppr, e.nom, e.prenom
            FROM certificats c JOIN enseignants e ON c.enseignant_id = e.id
        ''', conn)
        n_ens = pd.read_sql_query("SELECT COUNT(*) as n FROM enseignants", conn).iloc[0]['n']
        conn.close()
        return df, int(n_ens)
    except Exception:
        return pd.DataFrame(), 0

def kpi(label, value, color):
    return html.Div([
        html.Div(label, style={'fontSize':'11px','color':'#7A7A72','textTransform':'uppercase',
                               'letterSpacing':'0.8px','marginBottom':'6px'}),
        html.Div(str(value), style={'fontSize':'34px','fontWeight':'900',
                                    'fontFamily':'IBM Plex Mono,monospace','color':'#1A1A14'}),
        html.Div(style={'height':'3px','background':color,'borderRadius':'2px','marginTop':'10px'})
    ], style={'background':'white','borderRadius':'10px','padding':'20px',
              'border':'1px solid #EAEAE6','boxShadow':'0 2px 12px rgba(0,0,0,0.06)'})

def create_dash_app(server):
    app = dash.Dash(__name__, server=server, url_base_pathname='/dashboard/',
        external_stylesheets=['https://fonts.googleapis.com/css2?family=Tajawal:wght@400;700;900&family=IBM+Plex+Mono:wght@400;600&display=swap'])

    logo_b64 = get_logo_b64()
    logo_el = html.Img(src=logo_b64, style={'height':'60px','objectFit':'contain','marginRight':'16px'}) if logo_b64 else html.Div()

    app.layout = html.Div([
        # TOPBAR with logo
        html.Div([
            logo_el,
            html.Div([
                html.Div("المديرية الإقليمية خنيفرة — DPENSPS Khénifra",
                         style={'fontSize':'10px','letterSpacing':'1.5px','color':'#C9A84C',
                                'textTransform':'uppercase','marginBottom':'4px','fontFamily':'Tajawal'}),
                html.H1("لوحة التحليل — شهادات الأساتذة | Dashboard Analytique — Certificats",
                        style={'fontFamily':'Tajawal','fontSize':'16px','fontWeight':'900','color':'white','margin':0}),
            ], style={'flex':'1'}),
            html.A("← Retour", href="/",
                   style={'background':'rgba(255,255,255,0.12)','color':'white',
                          'padding':'8px 18px','borderRadius':'7px','textDecoration':'none',
                          'fontSize':'14px','fontFamily':'Tajawal','whiteSpace':'nowrap'})
        ], style={'background':'#1A1A14','padding':'14px 32px','display':'flex',
                  'alignItems':'center','justifyContent':'space-between'}),

        dcc.Interval(id='iv', interval=30000, n_intervals=0),

        html.Div(id='kpis', style={'display':'grid','gridTemplateColumns':'repeat(4,1fr)',
                                   'gap':'16px','padding':'24px 32px 0'}),

        html.Div([
            html.Div([html.Div("Répartition par type", style={'fontFamily':'Tajawal','fontWeight':'700','fontSize':'14px','marginBottom':'8px'}),
                      dcc.Graph(id='pie', config={'displayModeBar':False})], style=CARD),
            html.Div([html.Div("Évolution mensuelle", style={'fontFamily':'Tajawal','fontWeight':'700','fontSize':'14px','marginBottom':'8px'}),
                      dcc.Graph(id='monthly', config={'displayModeBar':False})], style={**CARD,'flex':'2'}),
        ], style={'display':'flex','gap':'20px','padding':'20px 32px 0','flexWrap':'wrap'}),

        html.Div([
            html.Div([html.Div("Jours par type de certificat", style={'fontFamily':'Tajawal','fontWeight':'700','fontSize':'14px','marginBottom':'8px'}),
                      dcc.Graph(id='jours', config={'displayModeBar':False})], style=CARD),
            html.Div([html.Div("Top 10 — jours d'absence par enseignant", style={'fontFamily':'Tajawal','fontWeight':'700','fontSize':'14px','marginBottom':'8px'}),
                      dcc.Graph(id='top', config={'displayModeBar':False})], style={**CARD,'flex':'2'}),
        ], style={'display':'flex','gap':'20px','padding':'20px 32px 0','flexWrap':'wrap'}),

        # NEW ROW: Statut charts
        html.Div([
            html.Div([
                html.Div([
                    html.Span("📊 Statut des certificats par type",
                              style={'fontFamily':'Tajawal','fontWeight':'700','fontSize':'14px'})
                ], style={'marginBottom':'8px'}),
                dcc.Graph(id='statut_by_type', config={'displayModeBar':False})
            ], style={**CARD,'flex':'2'}),
            html.Div([
                html.Div([
                    html.Span("✅ Répartition globale des statuts",
                              style={'fontFamily':'Tajawal','fontWeight':'700','fontSize':'14px'})
                ], style={'marginBottom':'8px'}),
                dcc.Graph(id='statut_pie', config={'displayModeBar':False})
            ], style=CARD),
        ], style={'display':'flex','gap':'20px','padding':'20px 32px 24px','flexWrap':'wrap'}),

    ], style={'fontFamily':'Tajawal','background':'#F5F5F3','minHeight':'100vh'})

    @app.callback(
        [Output('kpis','children'), Output('pie','figure'), Output('monthly','figure'),
         Output('jours','figure'), Output('top','figure'),
         Output('statut_by_type','figure'), Output('statut_pie','figure')],
        Input('iv','n_intervals')
    )
    def refresh(_):
        df, n_ens = load()
        total_c = len(df)
        total_j = int(df['duree_jours'].sum()) if not df.empty else 0
        n_abs   = len(df[df['type_certificat']=='Absence non justifiée']) if not df.empty else 0

        kpis = html.Div([
            kpi("👤 Enseignants",       n_ens,   "#00843D"),
            kpi("📋 Certificats",       total_c, "#2563EB"),
            kpi("📅 Jours enregistrés", total_j, "#C9A84C"),
            kpi("⚠️ Absences non just.", n_abs,  "#C1121F"),
        ], style={'display':'contents'})

        # PIE
        if not df.empty:
            pie_d = df['type_certificat'].value_counts().reset_index()
            pie_d.columns = ['type','cnt']
            fig_pie = go.Figure(go.Pie(
                labels=pie_d['type'], values=pie_d['cnt'],
                marker=dict(colors=[TYPE_COLORS.get(t,'#aaa') for t in pie_d['type']]),
                hole=0.42, textinfo='percent+label',
                textfont=dict(family='Tajawal', size=11)
            ))
        else:
            fig_pie = go.Figure()
        fig_pie.update_layout(**LAYOUT, height=280,
            annotations=[dict(text='Types',x=0.5,y=0.5,font_size=13,showarrow=False,font_family='Tajawal')])

        # MONTHLY
        if not df.empty:
            df2 = df.copy()
            df2['mois'] = pd.to_datetime(df2['date_debut'], errors='coerce').dt.to_period('M').astype(str)
            m = df2.groupby(['mois','type_certificat']).size().reset_index(name='cnt')
            fig_m = px.bar(m, x='mois', y='cnt', color='type_certificat',
                           color_discrete_map=TYPE_COLORS,
                           labels={'mois':'Mois','cnt':'Certificats','type_certificat':'Type'})
            fig_m.update_layout(**LAYOUT, height=280,
                legend=dict(orientation='h',y=-0.35,font=dict(family='Tajawal',size=10)))
        else:
            fig_m = go.Figure(); fig_m.update_layout(**LAYOUT, height=280)

        # JOURS PAR TYPE
        if not df.empty:
            jt = df.groupby('type_certificat')['duree_jours'].sum().reset_index()
            jt.columns = ['type','jours']
            fig_j = go.Figure(go.Bar(
                x=jt['type'], y=jt['jours'],
                marker_color=[TYPE_COLORS.get(t,'#aaa') for t in jt['type']],
                text=jt['jours'].astype(int), textposition='outside',
                textfont=dict(family='IBM Plex Mono',size=12)
            ))
        else:
            fig_j = go.Figure()
        fig_j.update_layout(**LAYOUT, height=260, showlegend=False,
                            xaxis_tickangle=-15, yaxis_title='Jours')

        # TOP 10
        if not df.empty:
            top = df.groupby(['ppr','nom','prenom'])['duree_jours'].sum().reset_index()
            top = top.sort_values('duree_jours', ascending=True).tail(10)
            top['label'] = top['prenom'] + ' ' + top['nom'] + ' (' + top['ppr'] + ')'
            fig_top = go.Figure(go.Bar(
                x=top['duree_jours'], y=top['label'], orientation='h',
                marker_color='#C1121F',
                text=top['duree_jours'].astype(int).astype(str) + 'j',
                textposition='outside',
                textfont=dict(family='IBM Plex Mono',size=12)
            ))
        else:
            fig_top = go.Figure()
        fig_top.update_layout(**LAYOUT, height=300, showlegend=False,
                              xaxis_title='Jours', yaxis_title='')

        # NEW: STATUT PAR TYPE (grouped bar)
        if not df.empty and 'statut' in df.columns:
            st = df.groupby(['type_certificat','statut']).size().reset_index(name='cnt')
            fig_st = go.Figure()
            for statut in ['Validé','En attente','Rejeté']:
                sub = st[st['statut']==statut]
                fig_st.add_trace(go.Bar(
                    name=statut,
                    x=sub['type_certificat'],
                    y=sub['cnt'],
                    marker_color=STATUT_COLORS.get(statut,'#9CA3AF'),
                    text=sub['cnt'],
                    textposition='auto',
                    textfont=dict(family='IBM Plex Mono', size=11, color='white'),
                ))
            fig_st.update_layout(
                **LAYOUT, height=300, barmode='group',
                xaxis_tickangle=-10,
                legend=dict(orientation='h', y=1.12, font=dict(family='Tajawal', size=11)),
                yaxis_title='Nombre de certificats',
            )
        else:
            fig_st = go.Figure(); fig_st.update_layout(**LAYOUT, height=300)

        # NEW: PIE STATUT GLOBAL
        if not df.empty and 'statut' in df.columns:
            sp = df['statut'].value_counts().reset_index()
            sp.columns = ['statut','cnt']
            fig_sp = go.Figure(go.Pie(
                labels=sp['statut'], values=sp['cnt'],
                marker=dict(colors=[STATUT_COLORS.get(s,'#9CA3AF') for s in sp['statut']]),
                hole=0.5, textinfo='percent+label',
                textfont=dict(family='Tajawal', size=12),
                pull=[0.05 if s=='En attente' else 0 for s in sp['statut']],
            ))
            fig_sp.update_layout(
                **LAYOUT, height=300,
                annotations=[dict(text='Statuts', x=0.5, y=0.5, font_size=13,
                                  showarrow=False, font_family='Tajawal')]
            )
        else:
            fig_sp = go.Figure(); fig_sp.update_layout(**LAYOUT, height=300)

        return kpis, fig_pie, fig_m, fig_j, fig_top, fig_st, fig_sp

    return app
