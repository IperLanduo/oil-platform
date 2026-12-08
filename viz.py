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


# ---------------------------------------------------------------------------
# 動態（會播放的）圖：plotly 的 frames = 一格一格的畫面，按 ▶ 就依序播放，像翻頁動畫
# ---------------------------------------------------------------------------
def _player(frame_ms: int, transition_ms: int, labels, prefix: str, tick_labels=True):
    """播放 / 暫停按鈕和下面的時間拉桿（每一動態圖都一樣）。"""
    play = dict(label="▶ 播放", method="animate",
                args=[None, dict(frame=dict(duration=frame_ms, redraw=True), fromcurrent=True,
                                 transition=dict(duration=transition_ms, easing="cubic-in-out"))])
    pause = dict(label="⏸ 暫停", method="animate",
                 args=[[None], dict(frame=dict(duration=0, redraw=False), mode="immediate")])
    menus = [dict(type="buttons", direction="left", x=0, y=-0.12, xanchor="left", yanchor="top",
                  showactive=False, buttons=[play, pause], bgcolor="#121a33", bordercolor=NEON,
                  font=dict(color=INK), pad=dict(r=8, t=4))]
    slider = dict(active=0, x=0.2, len=0.8, y=-0.08, yanchor="top", currentvalue=dict(prefix=prefix, font=dict(color=INK), visible=tick_labels),
                  font=dict(color=INK2 if tick_labels else "rgba(0,0,0,0)", size=10 if tick_labels else 1),
                  ticklen=4 if tick_labels else 0, bgcolor="#121a33", bordercolor=NEON, activebgcolor=NEON,
                  tickcolor=INK2, pad=dict(t=30),
                  steps=[dict(label=lab, method="animate",
                              args=[[str(i)], dict(frame=dict(duration=0, redraw=True), mode="immediate")])
                         for i, lab in enumerate(labels)])
    return menus, [slider]


def eeg_replay(good: pd.DataFrame, oil_time, pre_min=5, skip_min=5, after_min=30, step_s=10):
    """
    ▶ 腦波重播：把一次實驗從頭「播」一遍。放鬆度、專注度的線跟著時間慢慢畫出來，
    背景標出 擦前 / 擦油中 / 擦後。橫軸 0 = 開始擦精油的那一刻（負的 = 擦油前幾分鐘）。
    每 step_s 秒一格畫面；數值是 30 秒移動中位數（磨掉每秒的雜訊）。
    """
    oil = pd.Timestamp(oil_time)
    d = good[(good["time"] >= oil - pd.Timedelta(minutes=pre_min)) &
             (good["time"] <= oil + pd.Timedelta(minutes=after_min))].set_index("time").sort_index()
    cols = [c for c in ("Meditation", "Attention") if c in d]
    if d.empty or not cols:
        return None
    sm = d[cols].rolling("30s").median().resample(f"{step_s}s").last().dropna(how="all")
    x = ((sm.index - oil).total_seconds() / 60).round(2)
    style = {"Meditation": ("放鬆度", BLUE), "Attention": ("專注度", ORANGE)}

    def phase(m):
        return "擦前" if m < 0 else "擦油中（不算）" if m < skip_min else "擦後"

    def traces(k):
        out = []
        for c in cols:
            name, color = style[c]
            out.append(go.Scatter(x=x[:k + 1], y=sm[c].values[:k + 1], mode="lines", name=name,
                                  line=dict(color=color, width=3)))
        for c in cols:   # 目前位置的發光圓點
            name, color = style[c]
            out.append(go.Scatter(x=[x[k]], y=[sm[c].values[k]], mode="markers", showlegend=False,
                                  marker=dict(size=14, color=color, line=dict(color=INK, width=2)),
                                  hovertemplate=f"{name}：%{{y:.0f}}<extra></extra>"))
        return out

    def title(k):
        vals = "　".join(f"{style[c][0]} <b>{sm[c].values[k]:.0f}</b>" for c in cols if pd.notna(sm[c].values[k]))
        m = x[k]
        t = f"{abs(m):.0f} 分 {abs(m) * 60 % 60:02.0f} 秒"
        when = f"擦油前 {t}" if m < 0 else f"擦油後 {t}"
        return f"⏱ {when}（{phase(m)}）　{vals}"

    frames = [go.Frame(name=str(k), data=traces(k), layout=dict(title_text=title(k))) for k in range(len(sm))]
    fig = go.Figure(data=traces(0), frames=frames)
    for name, a, b in [("擦前", -pre_min, 0), ("擦油中（不算）", 0, skip_min), ("擦後", skip_min, after_min)]:
        fig.add_vrect(x0=a, x1=b, fillcolor=STAGE_FILL[name], line_width=0, layer="below",
                      annotation_text=name, annotation_position="top left", annotation_font=dict(color=INK2, size=12))
    _style(fig, 430, "分數（0～100）", "擦油後幾分鐘（0 = 開始擦精油）")
    labels = [("擦油前 " if v < 0 else "擦油後 ") + f"{int(abs(v))} 分 {round(abs(v) * 60) % 60:02d} 秒" for v in x]
    menus, sliders = _player(80, 0, labels, "", tick_labels=False)   # 格數太多，拉桿下面不寫刻度字
    fig.update_layout(title=dict(text=title(0), font=dict(size=15, color=INK), x=0, y=0.98),
                      margin=dict(l=10, r=10, t=80, b=120), updatemenus=menus, sliders=sliders,
                      legend=dict(orientation="h", yanchor="bottom", y=1.0, x=1, xanchor="right"))
    fig.update_xaxes(range=[-pre_min - 0.3, after_min + 0.3], dtick=5)
    fig.update_yaxes(range=[0, 100])
    return fig


def band_race(eeg: pd.DataFrame):
    """
    ▶ 腦波組成動畫：一個時段一個畫面，5 種腦波各占多少 %，長條會「長長縮縮」地切換。
    方便一眼看出擦前 → 擦後哪一種腦波變多、變少。
    """
    fams = [(n, [c for c in cols if c in eeg], col) for n, cols, col in BAND_FAMILIES]
    fams = [f for f in fams if f[1]]
    if not fams:
        return None
    avg = eeg.groupby("stage", observed=True)[[c for _, cols, _ in fams for c in cols]].mean()
    if len(avg) < 2:
        return None
    share = pd.DataFrame({n: avg[cols].sum(axis=1) for n, cols, _ in fams})
    share = share.div(share.sum(axis=1), axis=0) * 100
    names = [n for n, _, _ in fams]
    colors = [c for _, _, c in fams]
    pre = share.loc["pre"] if "pre" in share.index else None

    def bar(stage):
        row = share.loc[stage]
        text = [f"{v:.1f}%" + ("" if pre is None or stage == "pre" else f"（{v - pre[n]:+.1f}）")
                for n, v in row.items()]
        return [go.Bar(x=row.values, y=names, orientation="h", marker=dict(color=colors, line=dict(color="#0b1020", width=2)),
                       text=text, textposition="outside", textfont=dict(color=INK), cliponaxis=False,
                       hovertemplate="%{y}：%{x:.1f}%<extra></extra>")]

    stages = list(share.index)
    frames = [go.Frame(name=str(i), data=bar(s), layout=dict(title_text=f"🎞 {stage_label(s)}"))
              for i, s in enumerate(stages)]
    fig = go.Figure(data=bar(stages[0]), frames=frames)
    _style(fig, 380, "", "占全部腦波的 %")
    menus, sliders = _player(1200, 700, [stage_label(s) for s in stages], "")
    fig.update_layout(title=dict(text=f"🎞 {stage_label(stages[0])}", font=dict(size=15, color=INK), x=0),
                      margin=dict(l=10, r=40, t=50, b=120), updatemenus=menus, sliders=sliders, showlegend=False)
    fig.update_xaxes(range=[0, min(100, share.values.max() * 1.25)], ticksuffix="%", gridcolor=GRID, showgrid=True)
    fig.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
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
