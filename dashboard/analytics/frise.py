from __future__ import annotations

import numpy as np
import pandas as pd


MONTHS_FR = {
    1: "Jan", 2: "Fév", 3: "Mar", 4: "Avr", 5: "Mai", 6: "Jun",
    7: "Jul", 8: "Aoû", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Déc",
}


def _build_monthly_long(df_tracks: pd.DataFrame, group_by: str):
    group_by = str(group_by).lower().strip()
    if group_by not in {"artist", "track", "album"}:
        raise ValueError('group_by must be "artist"|"track"|"album"')

    base_cols = {"date_écoute", "temps_écoute", "artiste", "album"}
    if group_by == "track":
        base_cols |= {"ISRC", "titre"}

    missing = base_cols - set(df_tracks.columns)
    if missing:
        raise ValueError(f"Colonnes manquantes pour group_by={group_by}: {missing}")

    d = df_tracks.copy()
    d["date_écoute"] = pd.to_datetime(d["date_écoute"], errors="coerce")
    d["temps_écoute"] = pd.to_numeric(d["temps_écoute"], errors="coerce").fillna(0).astype(float)
    d = d.dropna(subset=["date_écoute"]).copy()

    d["date_mois"] = d["date_écoute"].dt.to_period("M").dt.to_timestamp()

    if group_by == "artist":
        d["artists_list"] = d["artiste"].astype(str).str.split(r"\s*,\s*")
        d["n_artists"] = d["artists_list"].apply(
            lambda x: len([a for a in x if a]) if isinstance(x, list) else 1
        )
        d = d.explode("artists_list").rename(columns={"artists_list": "key"})
        d["key"] = d["key"].astype(str).str.strip()
        d = d[d["key"] != ""].copy()
        d["w_time"] = np.where(d["n_artists"] > 0, d["temps_écoute"] / d["n_artists"], 0.0)

        meta = d[["key"]].drop_duplicates().assign(label=lambda x: x["key"]).reset_index(drop=True)

    elif group_by == "track":
        d["key"] = d["ISRC"].astype(str)
        d["w_time"] = d["temps_écoute"]

        meta = (
            d.groupby("key", as_index=False)
             .agg(
                 titre=("titre", lambda x: x.mode().iloc[0] if not x.mode().empty else x.iloc[0]),
                 artiste=("artiste", lambda x: x.mode().iloc[0] if not x.mode().empty else x.iloc[0]),
             )
        )
        meta["label"] = meta["titre"].astype(str) + " - " + meta["artiste"].astype(str)
        meta = meta[["key", "label"]]

    else:
        d["key"] = d["album"].astype(str) + "||" + d["artiste"].astype(str)
        d["w_time"] = d["temps_écoute"]

        meta = (
            d.groupby("key", as_index=False)
             .agg(
                 album=("album", lambda x: x.mode().iloc[0] if not x.mode().empty else x.iloc[0]),
                 artiste=("artiste", lambda x: x.mode().iloc[0] if not x.mode().empty else x.iloc[0]),
             )
        )
        meta["label"] = meta["album"].astype(str) + " - " + meta["artiste"].astype(str)
        meta = meta[["key", "label"]]

    g = (
        d.groupby(["date_mois", "key"], as_index=False)["w_time"]
         .sum()
         .rename(columns={"date_mois": "date"})
    )

    start = g["date"].min()
    end = g["date"].max()
    months = pd.date_range(start=start, end=end, freq="MS")
    months = [pd.Timestamp(m) for m in months]
    month_to_idx = {m: i for i, m in enumerate(months)}

    tot = (
        g.groupby("date")["w_time"]
         .sum()
         .reindex(months, fill_value=0.0)
         .rename("tot_time")
         .reset_index()
    )
    # après reset_index, l'ancienne colonne d'index s'appelle "date" (nom de l'index préservé)
    if "index" in tot.columns:
        tot = tot.rename(columns={"index": "date"})

    g = g.merge(tot, on="date", how="right")
    g["key"] = g["key"].fillna("")
    g["w_time"] = g["w_time"].fillna(0.0)

    # Seuil : mois avec moins de 30 min d'écoute totale = bruit, prop forcée à 0
    MIN_MONTH_SECONDS = 1800.0
    g["prop"] = np.where(
        (g["tot_time"] >= MIN_MONTH_SECONDS),
        g["w_time"] / g["tot_time"].clip(lower=1e-9),
        0.0,
    )
    g["mois_idx"] = g["date"].map(month_to_idx).astype(int)

    monthly_long = (
        g[g["key"] != ""][["mois_idx", "date", "key", "prop"]]
        .sort_values(["mois_idx", "key"])
        .reset_index(drop=True)
    )

    keys = sorted(monthly_long["key"].unique().tolist())
    meta = meta.drop_duplicates(subset=["key"]).copy()

    return monthly_long, months, keys, meta


def segment_timeline_with_scoring(
    df_tracks: pd.DataFrame,
    K: int = 5,
    min_len: int = 2,
    max_len: int = 60,
    lambda_len: float = 0.25,
    lambda_short: float = 0.80,
    lambda_long: float = 0.40,
    forbid_consecutive_same: bool = True,
    group_by: str = "artist",
):
    monthly_long, months, keys, meta = _build_monthly_long(df_tracks, group_by=group_by)

    N = len(months)
    if N == 0:
        return pd.DataFrame(columns=["seg", "key", "label", "debut", "fin", "nb_mois", "prop_moy"])

    K = int(min(K, N))
    if K <= 0:
        raise ValueError("K doit être >= 1.")
    if K * min_len > N:
        raise ValueError(
            f"Contraintes impossibles : K*min_len={K*min_len} > N={N}. Baisse K ou min_len."
        )

    cums = {}
    for key in keys:
        v = np.zeros(N, dtype=float)
        sub = monthly_long.loc[monthly_long["key"] == key, ["mois_idx", "prop"]]
        if not sub.empty:
            v[sub["mois_idx"].to_numpy()] = sub["prop"].to_numpy()
        c = np.zeros(N + 1)
        c[1:] = np.cumsum(v)
        cums[key] = c

    def avg_prop(cum, s, t):
        return float((cum[t + 1] - cum[s]) / (t - s + 1))

    L0 = N / K

    def score_segment(cum, s, t):
        L = t - s + 1
        base = avg_prop(cum, s, t)
        pen_len = lambda_len * ((L / L0) - 1) ** 2
        pen_short = lambda_short * max(0.0, (min_len - L) / min_len) ** 2
        pen_long = lambda_long * max(0.0, (L - max_len) / max_len) ** 2
        return float(base - pen_len - pen_short - pen_long)

    score = np.full((K + 1, N), -np.inf)
    prev_t = np.full((K + 1, N), -1, dtype=int)
    prev_key = np.full((K + 1, N), "", dtype=object)

    for t in range(min_len - 1, min(max_len, N)):
        best, best_key = -np.inf, ""
        for key in keys:
            val = score_segment(cums[key], 0, t)
            if val > best:
                best, best_key = val, key
        score[1, t] = best
        prev_key[1, t] = best_key
        prev_t[1, t] = 0

    for k in range(2, K + 1):
        for t in range(N):
            best_val = -np.inf
            best_s = -1
            best_key = ""

            s_min = max(1, t - max_len + 1)
            s_max = t - min_len + 1
            if s_max < s_min:
                continue

            for s in range(s_min, s_max + 1):
                prev_val = score[k - 1, s - 1]
                if prev_val == -np.inf:
                    continue

                prev_k = prev_key[k - 1, s - 1]

                for key in keys:
                    if forbid_consecutive_same and prev_k == key:
                        continue
                    val = prev_val + score_segment(cums[key], s, t)
                    if val > best_val:
                        best_val = val
                        best_s = s
                        best_key = key

            score[k, t] = best_val
            prev_t[k, t] = best_s
            prev_key[k, t] = best_key

    t_end = N - 1
    if score[K, t_end] == -np.inf:
        raise ValueError(
            "Impossible de couvrir toute la période avec ces contraintes. "
            "Essaie : baisser K, baisser min_len, augmenter max_len."
        )

    res = []
    t = t_end
    for k in range(K, 0, -1):
        s = prev_t[k, t]
        key = prev_key[k, t]
        if s < 0 or key == "":
            raise ValueError("Reconstruction impossible (état DP invalide).")

        res.append({
            "seg": k,
            "key": key,
            "debut": months[s],
            "fin": months[t],
            "nb_mois": int(t - s + 1),
            "prop_moy": round(avg_prop(cums[key], s, t), 3),
        })
        t = s - 1

    out = pd.DataFrame(res[::-1])
    out = out.merge(meta, on="key", how="left")

    if group_by == "artist":
        out["artiste"] = out["key"]

    out["seg"] = range(1, len(out) + 1)

    cols = ["seg", "key", "label", "debut", "fin", "nb_mois", "prop_moy"]
    if group_by == "artist":
        cols.append("artiste")
    return out[cols]


def build_frise_data(df_tracks: pd.DataFrame) -> list:
    K = 5

    df_tracks = df_tracks.copy()
    df_tracks["date_écoute"] = pd.to_datetime(df_tracks["date_écoute"], errors="coerce")
    valid = df_tracks["date_écoute"].dropna()
    if valid.empty:
        return []

    date_min = valid.min()
    date_max = valid.max()
    N = max(1, int((date_max - date_min).days / 30))

    min_len = max(2, N // (K * 4))
    max_len = max(min_len + 1, N // 2)

    try:
        seg_df = segment_timeline_with_scoring(
            df_tracks,
            K=K,
            min_len=min_len,
            max_len=max_len,
            lambda_len=0.25,
            lambda_short=0.40,
            lambda_long=0.40,
            forbid_consecutive_same=True,
            group_by="artist",
        )
    except Exception:
        return []

    if seg_df.empty:
        return []

    total_mois = seg_df["nb_mois"].sum()

    def fmt_date(ts) -> str:
        t = pd.to_datetime(ts)
        return f"{MONTHS_FR[t.month]} {t.year}"

    result = []
    for _, row in seg_df.iterrows():
        result.append({
            "seg":         int(row["seg"]),
            "artist_name": str(row["key"]),
            "debut":       fmt_date(row["debut"]),
            "fin":         fmt_date(row["fin"]),
            "nb_mois":     int(row["nb_mois"]),
            "prop_moy":    float(row["prop_moy"]),
            "width_pct":   round(100.0 * row["nb_mois"] / total_mois, 2),
            "cover_url":   None,
        })

    return result
