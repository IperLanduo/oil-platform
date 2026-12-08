"""
viz.py：平台所有「進階圖表」都放在這裡（只負責畫圖，不碰資料庫、不碰網頁排版）。

配色規則（照資料視覺化的原則，而且用色盲檢查工具驗證過）：
- 不同的「東西」（例如不同天）用不同色相：藍、橘、綠，固定順序。
- 「有大小順序」的東西（例如腦波頻段由慢到快）用同一個藍色由淺到深。
- 「變多 / 變少」用藍 ↔ 紅，中間（沒變）是灰色。
- 每張圖都有滑鼠移上去顯示數字的提示框。
"""
import pandas as pd
import plotly.graph_objects as go

# 科技賽博風格（深色）：底色 #0b1020，配色都用工具驗證過「深色底 + 色盲」也分得出來
BLUE, ORANGE, AQUA, VIOLET = "#338ced", "#e76624", "#00a888", "#9887ef"
DAY_COLORS = [BLUE, ORANGE, AQUA, "#d28e05", "#e24d8b", "#0aac23", VIOLET, "#eb6263"]   # 固定順序，不循環
GRAY, INK, INK2 = "#7d8aa8", "#e6f1ff", "#9fb0d0"
NEON = "#22d3ee"            # 霓虹青：只用在格線、外框這些「裝飾」，不拿來代表資料
NEUTRAL = "#2a3150"         # 熱圖的「沒變」= 深灰藍
GRID = "rgba(34,211,238,0.10)"
BAND_FAMILIES = [   # 腦波頻段由慢到快，合成 5 組，配同一個藍色由淺到深
    ("δ Delta（深睡）", ["Delta"], "#1757ac"),
    ("θ Theta（想睡、放空）", ["Theta"], "#2370cd"),
    ("α Alpha（放鬆）", ["Low Alpha", "High Alpha"], "#338ced"),
    ("β Beta（清醒、緊張）", ["Low Beta", "High Beta"], "#6aabf1"),
    ("γ Gamma（高度專注）", ["Low Gamma", "High Gamma"], "#b6d5f8"),
]
STAGE_FILL = {"擦前": "rgba(125,138,168,0.16)", "擦油中（不算）": "rgba(231,102,36,0.16)",
              "擦後": "rgba(51,140,237,0.12)"}


def _style(fig, height=340, y_title="", x_title=""):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=40, b=10), plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)", font=dict(color=INK), hovermode="closest",
                      hoverlabel=dict(bgcolor="#121a33", bordercolor=NEON, font=dict(color=INK)),
                      yaxis_title=y_title, xaxis_title=x_title,
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0))
    fig.update_xaxes(showgrid=False, linecolor="rgba(34,211,238,0.35)")
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def stage_label(stage) -> str:
    s = str(stage)
    if s == "pre":
        return "擦前"
    k = int(s.split()[0])
    return f"擦後 {k}～{k + 5} 分"


# ---------------------------------------------------------------------------
# 腦波
# ---------------------------------------------------------------------------
def eeg_timeline(good: pd.DataFrame, oil_time, metric="Meditation", pre_min=5, skip_min=5, after_min=30):
    """
    一次實驗的「每秒」變化：細線是每秒的值，粗線是 30 秒移動中位數（把雜訊磨平），
    背景標出 擦前 / 擦油中（不算）/ 擦後 三段。
    """
    oil = pd.Timestamp(oil_time)
    d = good[(good["time"] >= oil - pd.Timedelta(minutes=pre_min + 1)) &
             (good["time"] <= oil + pd.Timedelta(minutes=after_min + 1))].set_index("time")[metric]
    smooth = d.rolling("30s").median()
    fig = go.Figure()
    fig.add_scatter(x=d.index, y=d.values, mode="lines", name="每秒", line=dict(color="rgba(106,171,241,0.35)", width=1),
                    hovertemplate="%{x|%H:%M:%S}<br>每秒：%{y}<extra></extra>")
    fig.add_scatter(x=smooth.index, y=smooth.values, mode="lines", name="30 秒中位數",
                    line=dict(color=NEON, width=2.5), hovertemplate="%{x|%H:%M:%S}<br>30 秒中位數：%{y:.0f}<extra></extra>")
    spans = [("擦前", oil - pd.Timedelta(minutes=pre_min), oil),
             ("擦油中（不算）", oil, oil + pd.Timedelta(minutes=skip_min)),
             ("擦後", oil + pd.Timedelta(minutes=skip_min), oil + pd.Timedelta(minutes=after_min))]
    for name, a, b in spans:
        fig.add_vrect(x0=a, x1=b, fillcolor=STAGE_FILL[name], line_width=0, layer="below",
                      annotation_text=name, annotation_position="top left",
                      annotation_font=dict(color=INK2, size=12))
    _style(fig, 300, metric, "時間")
    fig.update_xaxes(tickformat="%H:%M")
    return fig


def eeg_pre_post(eeg: pd.DataFrame, metric="Meditation"):
    """每天一條線：左邊是擦前、右邊是擦後平均。線往上 = 擦後變高。"""
    w = eeg.pivot_table(index="date", columns="stage", values=metric, observed=True)
    if "pre" not in w or w.shape[1] < 2:
        return None
    pre, post = w["pre"], w.drop(columns="pre").mean(axis=1)
    fig = go.Figure()
    for i, d in enumerate(w.index):
        color = DAY_COLORS[i % len(DAY_COLORS)] if len(w) <= len(DAY_COLORS) else GRAY
        label = pd.Timestamp(d).strftime("%m/%d")
        fig.add_scatter(x=["擦前", "擦後（平均）"], y=[pre[d], post[d]], mode="lines+markers+text",
                        name=label, line=dict(color=color, width=2), marker=dict(size=10, color=color,
                        line=dict(color="#0b1020", width=2)),
                        text=["", label], textposition="middle right", textfont=dict(color=INK2),
                        hovertemplate=f"{label}<br>%{{x}}：%{{y:.1f}}<extra></extra>")
    fig.add_scatter(x=["擦前", "擦後（平均）"], y=[pre.mean(), post.mean()], mode="lines+markers",
                    name="所有天平均", line=dict(color=INK, width=3, dash="dash"), marker=dict(size=10, color=INK),
                    hovertemplate="平均<br>%{x}：%{y:.1f}<extra></extra>")
    _style(fig, 340, metric)
    fig.update_xaxes(range=[-0.3, 1.5])
    return fig


def band_composition(eeg: pd.DataFrame):
    """
    每個時段，5 種腦波各占多少比例（加起來 100%）。
    例如擦後 α（放鬆）那段變厚，代表放鬆的腦波占比變多。
    """
    fams = [(n, [c for c in cols if c in eeg], col) for n, cols, col in BAND_FAMILIES]
    fams = [f for f in fams if f[1]]
    if not fams:
        return None
    avg = eeg.groupby("stage", observed=True)[[c for _, cols, _ in fams for c in cols]].mean()
    totals = pd.DataFrame({n: avg[cols].sum(axis=1) for n, cols, _ in fams})
    share = totals.div(totals.sum(axis=1), axis=0) * 100
    x = [stage_label(s) for s in share.index]
    fig = go.Figure()
    for n, _, col in fams:
        fig.add_bar(x=x, y=share[n], name=n, marker=dict(color=col, line=dict(color="#0b1020", width=2)),
                    hovertemplate=f"{n}<br>%{{x}}：%{{y:.1f}}%<extra></extra>")
    fig.update_layout(barmode="stack", bargap=0.35)
    _style(fig, 380, "占全部腦波的 %")
    fig.update_yaxes(range=[0, 100], ticksuffix="%")
    return fig


def change_heatmap(eeg: pd.DataFrame, metrics):
    """每個指標、每個擦後時段，比擦前變多少 %。藍 = 變多、紅 = 變少、灰 = 差不多。"""
    avg = eeg.groupby("stage", observed=True)[metrics].mean()
    if "pre" not in avg.index or len(avg) < 2:
        return None
    pct = (avg.drop(index="pre") - avg.loc["pre"]) / avg.loc["pre"].abs() * 100
    z = pct.T.clip(-100, 100)
    fig = go.Figure(go.Heatmap(
        z=z.values, x=[stage_label(s) for s in z.columns], y=list(z.index), zmin=-100, zmax=100, zmid=0,
        colorscale=[[0, "#eb6263"], [0.25, "#8c3f4f"], [0.5, NEUTRAL], [0.75, "#235ea8"], [1, "#338ced"]],
        text=pct.T.map(lambda v: f"{v:+.0f}%").values, texttemplate="%{text}", textfont=dict(size=12),
        xgap=2, ygap=2, colorbar=dict(title=dict(text="比擦前", side="top"), ticksuffix="%", thickness=14, len=0.9),
        hovertemplate="%{y}<br>%{x}：比擦前 %{text}<extra></extra>"))
    _style(fig, 60 + 34 * len(metrics))
    fig.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
    return fig


# ---------------------------------------------------------------------------
# 睡眠
# ---------------------------------------------------------------------------
SLEEP_STAGES = [("deep_min", "深眠", BLUE), ("light_min", "淺眠", AQUA), ("rem_min", "REM", VIOLET),
                ("awake_min", "清醒", ORANGE)]


def sleep_stages(df: pd.DataFrame):
    """每晚一條橫條：深眠、淺眠、REM、清醒各幾分鐘。前面有 🌿 的是有用精油的晚上。"""
    d = df.sort_values("date")
    y = [("🌿 " if u == 1 else "　 ") + pd.Timestamp(t).strftime("%m/%d") for t, u in zip(d["date"], d["used_oil"])]
    fig = go.Figure()
    for col, name, color in SLEEP_STAGES:
        mins = d[col].fillna(0)
        fig.add_bar(y=y, x=mins, name=name, orientation="h",
                    marker=dict(color=color, line=dict(color="#0b1020", width=2)),
                    customdata=[f"{int(m) // 60}h {int(m) % 60:02d}m" for m in mins],
                    hovertemplate=f"{name}：%{{customdata}}<extra>%{{y}}</extra>")
    fig.update_layout(barmode="stack", bargap=0.3)
    _style(fig, 120 + 40 * len(d), "", "分鐘")
    return fig


def sleep_compare_bars(table: pd.DataFrame):
    """有用精油 vs 沒用精油：睡眠分數、深眠比例、REM 比例、清醒比例（都是 0～100，可以放同一個軸）。"""
    fig = go.Figure()
    for col, name, color in [("用精油 平均", "有用精油", BLUE), ("沒用精油 平均", "沒用精油", GRAY)]:
        fig.add_bar(x=table["指標"], y=table[col], name=name, marker=dict(color=color, line=dict(color="#0b1020", width=2)),
                    text=table[col].map(lambda v: "" if v is None or pd.isna(v) else f"{v:.0f}"),
                    textposition="outside", textfont=dict(color=INK2),
                    hovertemplate=f"{name}<br>%{{x}}：%{{y:.1f}}<extra></extra>")
    fig.update_layout(barmode="group", bargap=0.3, bargroupgap=0.08)
    _style(fig, 340)
    fig.update_yaxes(range=[0, 105])
    return fig



# ---------------------------------------------------------------------------
# 全平台共用的 plotly 樣式：其他檔案的圖只要 import viz，就會自動變成深色科技風
# ---------------------------------------------------------------------------
import plotly.io as pio

pio.templates["cyber"] = go.layout.Template(layout=dict(
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color=INK),
    colorway=DAY_COLORS, xaxis=dict(gridcolor=GRID, linecolor="rgba(34,211,238,0.35)", zeroline=False),
    yaxis=dict(gridcolor=GRID, linecolor="rgba(34,211,238,0.35)", zeroline=False),
    hoverlabel=dict(bgcolor="#121a33", bordercolor=NEON, font=dict(color=INK))))
pio.templates.default = "plotly_dark+cyber"


def dark(fig):
    """舊的圖表原本寫死白底，套上這個就變成透明底、霓虹格線。"""
    fig.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", font=dict(color=INK))
    fig.update_xaxes(gridcolor=GRID)
    fig.update_yaxes(gridcolor=GRID)
    return fig
