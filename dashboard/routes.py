from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, session
from flask_login import login_required, current_user
import os
import json
from io import BytesIO
from datetime import datetime, timezone, timedelta

import pandas as pd

from db import supabase, supabase_admin
from dashboard.analytics.loaders import load_listening_history
from dashboard.analytics.loaders_spotify import load_spotify_history
from dashboard.analytics.spotify import (
    get_spotify_token, search_track_by_isrc, image_getter,
    get_album_by_id, get_artist_by_id, resolve_spotify_isrcs,
    search_artist, search_album, _cache_get_batch, _norm as _sp_norm,
)
from dashboard.analytics.track import get_track_kpis, track_monthly_listening_chart_html
from dashboard.analytics.album import get_album_kpis_by_id, get_album_top_titles_by_listen_time_by_id, album_monthly_listening_chart_html_by_id
from dashboard.analytics.artist import get_artist_kpis_by_id, get_top_10_titles_by_listen_time, get_top_10_albums_by_listen_time
from dashboard.processor import (
    process_df_and_build_stats,
    upload_df_to_storage,
    download_df_from_storage,
    build_search_index,
    _pil_to_b64,
)

dashboard_bp = Blueprint("dashboard", __name__)

MARKET = os.getenv("SPOTIFY_MARKET", "FR")


def _load_df_from_supabase(user_id: str) -> pd.DataFrame:
    res = supabase.table("users").select("df_path").eq("id", user_id).execute()
    if not res.data or not res.data[0].get("df_path"):
        raise ValueError("Aucun historique trouvé. Merci d'uploader ton fichier Excel.")
    return download_df_from_storage(res.data[0]["df_path"], supabase_admin)


@dashboard_bp.route("/home")
@login_required
def home():
    res = supabase.table("users").select("stats_json, df_path, search_index_json").eq("id", current_user.id).execute()
    stats = None
    if res.data and res.data[0].get("stats_json"):
        stats = json.loads(res.data[0]["stats_json"])

    if not stats:
        return redirect(url_for("dashboard.upload"))

    if not res.data[0].get("search_index_json") and res.data[0].get("df_path"):
        try:
            df = _load_df_from_supabase(current_user.id)
            index = build_search_index(df)
            supabase.table("users").update({
                "search_index_json": json.dumps(index, ensure_ascii=False)
            }).eq("id", current_user.id).execute()
        except Exception:
            pass

    return render_template("dashboard/home.html", user=current_user, stats=stats)


@dashboard_bp.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST":
        files = request.files.getlist("file")
        if not files or all(f.filename == "" for f in files):
            return render_template("dashboard/upload.html", error="Aucun fichier sélectionné.")

        dfs = []
        spotify_files = []

        for f in files:
            fname = f.filename.lower()
            content = f.read()
            if fname.endswith(".xlsx"):
                loaded = load_listening_history(excel_path=BytesIO(content))
                if loaded.df_tracks is not None and not loaded.df_tracks.empty:
                    dfs.append(loaded.df_tracks)
            elif fname.endswith(".json") or fname.endswith(".zip"):
                spotify_files.append((f.filename, content))

        if spotify_files:
            df_sp = load_spotify_history(spotify_files)
            if df_sp is not None and not df_sp.empty:
                dfs.append(df_sp)

        if not dfs:
            return render_template("dashboard/upload.html",
                error="Aucun historique valide trouvé dans les fichiers sélectionnés.")

        df = pd.concat(dfs, ignore_index=True)

        if "source" in df.columns and (df["source"] == "spotify").any():
            tok = get_spotify_token()
            if tok:
                df = resolve_spotify_isrcs(df, tok)

        if "date_écoute" in df.columns:
            df = df.sort_values("date_écoute", ascending=False).reset_index(drop=True)

        try:
            stats = process_df_and_build_stats(df, market=MARKET)
            stats_json = json.dumps(stats, ensure_ascii=False)
            df_path = upload_df_to_storage(df, current_user.id, supabase_admin)

            supabase.table("users").update({
                "stats_json": stats_json,
                "df_path": df_path,
            }).eq("id", current_user.id).execute()

            try:
                index = build_search_index(df)
                supabase.table("users").update({
                    "search_index_json": json.dumps(index, ensure_ascii=False)
                }).eq("id", current_user.id).execute()
            except Exception:
                pass

            flash("Ton historique a bien été importé !", "success")

            # Purge des entrées Spotify cache expirées (> 30 jours)
            try:
                cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
                supabase.table("spotify_cache").delete().lt("updated_at", cutoff).execute()
            except Exception:
                pass

            return redirect(url_for("dashboard.home"))

        except Exception as e:
            return render_template("dashboard/upload.html", error=f"Erreur lors du traitement : {e}")

    return render_template("dashboard/upload.html")


@dashboard_bp.route("/track/<isrc>")
@login_required
def track(isrc):
    try:
        df_tracks = _load_df_from_supabase(current_user.id)
    except Exception as e:
        return render_template("dashboard/upload.html", error=f"Erreur chargement données : {e}")

    tok = get_spotify_token()
    sp = search_track_by_isrc(isrc, token=tok) if tok else None

    track_name = None
    if "ISRC" in df_tracks.columns:
        match = df_tracks[df_tracks["ISRC"].astype(str).str.strip() == isrc]
        track_name = match["titre"].iloc[0] if not match.empty else None
    if not track_name:
        track_name = sp.get("name") if sp else isrc

    kpis, main_artist = get_track_kpis(df_tracks, track_name)

    cover_b64 = None
    if sp and sp.get("image_url"):
        img = image_getter(sp["image_url"])
        cover_b64 = _pil_to_b64(img)
    kpis["cover"] = cover_b64

    try:
        chart_html = track_monthly_listening_chart_html(df_tracks, track_name)
    except Exception:
        chart_html = ""

    return render_template("dashboard/track.html", kpis=kpis, chart_html=chart_html)


@dashboard_bp.route("/album/<album_id>")
@login_required
def album(album_id):
    try:
        df_tracks = _load_df_from_supabase(current_user.id)
    except Exception as e:
        return render_template("dashboard/upload.html", error=f"Erreur chargement données : {e}")

    kpis, _ = get_album_kpis_by_id(df_tracks, album_id, market=MARKET)

    tok = get_spotify_token()
    al = get_album_by_id(album_id, token=tok, market=MARKET) if tok else None
    cover_b64 = None
    if al and al.get("image_url"):
        img = image_getter(al["image_url"])
        cover_b64 = _pil_to_b64(img)
    kpis["cover"] = cover_b64

    top_tracks = get_album_top_titles_by_listen_time_by_id(df_tracks, album_id, market=MARKET)
    top_tracks_list = top_tracks.to_dict(orient="records") if not top_tracks.empty else []

    try:
        chart_html = album_monthly_listening_chart_html_by_id(df_tracks, album_id, market=MARKET)
    except Exception:
        chart_html = ""

    return render_template("dashboard/album.html", kpis=kpis, top_tracks=top_tracks_list, chart_html=chart_html)


@dashboard_bp.route("/artist/<artist_id>")
@login_required
def artist(artist_id):
    try:
        df_tracks = _load_df_from_supabase(current_user.id)
    except Exception as e:
        return render_template("dashboard/upload.html", error=f"Erreur chargement données : {e}")

    kpis = get_artist_kpis_by_id(df_tracks, df_tracks, artist_id, market=MARKET)

    tok = get_spotify_token()
    ar = get_artist_by_id(artist_id, token=tok) if tok else None
    cover_b64 = None
    if ar and ar.get("image_url"):
        img = image_getter(ar["image_url"])
        cover_b64 = _pil_to_b64(img)

    artist_name = kpis.get("artist_name", "")
    top_tracks = get_top_10_titles_by_listen_time(df_tracks, artist_name, market=MARKET)
    top_albums = get_top_10_albums_by_listen_time(df_tracks, artist_name, market=MARKET)

    top_tracks_list = top_tracks.to_dict(orient="records") if not top_tracks.empty else []
    top_albums_list = top_albums.to_dict(orient="records") if not top_albums.empty else []

    return render_template("dashboard/artist.html",
        kpis=kpis,
        cover=cover_b64,
        top_tracks=top_tracks_list,
        top_albums=top_albums_list,
    )


@dashboard_bp.route("/api/search")
@login_required
def search():
    q = request.args.get("q", "").strip().lower()
    if len(q) < 2:
        return jsonify([])

    res = supabase.table("users").select("search_index_json").eq("id", current_user.id).execute()
    if not res.data or not res.data[0].get("search_index_json"):
        return jsonify([])
    try:
        index = json.loads(res.data[0]["search_index_json"])
    except Exception:
        return jsonify([])

    results = []

    count = 0
    for item in index["artists"]:
        if count >= 4: break
        if q in item["search_key"]:
            results.append({"type": "artist", "label": item["name"], "name": item["name"],
                "url": url_for("dashboard.resolve_artist", name=item["name"])})
            count += 1

    count = 0
    for item in index["albums"]:
        if count >= 3: break
        if q in item["search_key"]:
            results.append({"type": "album", "label": f"{item['album']} — {item['artist']}",
                "album": item["album"], "artist": item["artist"],
                "url": url_for("dashboard.resolve_album", album=item["album"], artist=item["artist"])})
            count += 1

    count = 0
    for item in index["tracks"]:
        if count >= 3: break
        if q in item["search_key"]:
            results.append({"type": "track", "label": f"{item['titre']} — {item['artist']}",
                "url": url_for("dashboard.track", isrc=item["isrc"]), "isrc": item["isrc"]})
            count += 1

    return jsonify(results)


@dashboard_bp.route("/top/artists")
@login_required
def top_artists():
    try:
        df = _load_df_from_supabase(current_user.id)
    except Exception as e:
        return render_template("dashboard/upload.html", error=f"Erreur chargement données : {e}")

    df_exp = df[["artiste", "temps_écoute", "date_écoute"]].copy()
    df_exp["temps_écoute"] = pd.to_numeric(df_exp["temps_écoute"], errors="coerce").fillna(0)
    df_exp["date_écoute"] = pd.to_datetime(df_exp["date_écoute"], errors="coerce")
    df_exp = df_exp[df_exp["temps_écoute"] > 0].dropna(subset=["date_écoute"])
    df_exp["artiste"] = df_exp["artiste"].astype(str).str.split(",")
    df_exp = df_exp.explode("artiste")
    df_exp["artiste"] = df_exp["artiste"].str.strip()
    df_exp = df_exp[df_exp["artiste"] != ""]
    df_exp["date_day"] = df_exp["date_écoute"].dt.strftime("%Y-%m-%d")

    totals = (
        df_exp.groupby("artiste")["temps_écoute"].sum()
        .reset_index().rename(columns={"temps_écoute": "total"})
        .sort_values("total", ascending=False).head(300).reset_index(drop=True)
    )
    top_set = set(totals["artiste"])
    daily = (
        df_exp[df_exp["artiste"].isin(top_set)]
        .groupby(["artiste", "date_day"])["temps_écoute"].sum()
        .reset_index().rename(columns={"temps_écoute": "time_s"})
    )
    daily_map: dict = {}
    for row in daily.itertuples():
        daily_map.setdefault(row.artiste, []).append([row.date_day, float(row.time_s)])

    date_min = df_exp["date_écoute"].min().strftime("%Y-%m-%d")
    date_max = df_exp["date_écoute"].max().strftime("%Y-%m-%d")

    tok = get_spotify_token()
    entries = []
    for rank_i, (_, row) in enumerate(totals.iterrows()):
        artist_id, cover_url = "", None
        if tok and rank_i < 50:
            a = search_artist(row["artiste"], token=tok, market=MARKET)
            if a:
                artist_id = a.get("id", "")
                cover_url = a.get("image_url")
        entries.append({
            "name": row["artiste"],
            "cover_url": cover_url,
            "url": url_for("dashboard.artist", artist_id=artist_id) if artist_id else "#",
            "daily": daily_map.get(row["artiste"], []),
        })

    return render_template("dashboard/top_artists.html",
        entries=entries, date_min=date_min, date_max=date_max)


@dashboard_bp.route("/top/tracks")
@login_required
def top_tracks():
    try:
        df = _load_df_from_supabase(current_user.id)
    except Exception as e:
        return render_template("dashboard/upload.html", error=f"Erreur chargement données : {e}")

    df2 = df[["titre", "artiste", "ISRC", "temps_écoute", "date_écoute"]].copy()
    df2["temps_écoute"] = pd.to_numeric(df2["temps_écoute"], errors="coerce").fillna(0)
    df2["date_écoute"] = pd.to_datetime(df2["date_écoute"], errors="coerce")
    df2 = df2[df2["temps_écoute"] > 0].dropna(subset=["date_écoute"])
    df2["ISRC"] = df2["ISRC"].astype(str).str.strip()
    df2 = df2[df2["ISRC"] != ""]
    df2["date_day"] = df2["date_écoute"].dt.strftime("%Y-%m-%d")

    totals = (
        df2.groupby(["ISRC", "titre", "artiste"])["temps_écoute"].sum()
        .reset_index().rename(columns={"temps_écoute": "total"})
        .sort_values("total", ascending=False).head(300).reset_index(drop=True)
    )
    top_isrcs = set(totals["ISRC"])
    daily = (
        df2[df2["ISRC"].isin(top_isrcs)]
        .groupby(["ISRC", "date_day"])["temps_écoute"].sum()
        .reset_index().rename(columns={"temps_écoute": "time_s"})
    )
    daily_map: dict = {}
    for row in daily.itertuples():
        daily_map.setdefault(row.ISRC, []).append([row.date_day, float(row.time_s)])

    date_min = df2["date_écoute"].min().strftime("%Y-%m-%d")
    date_max = df2["date_écoute"].max().strftime("%Y-%m-%d")

    tok = get_spotify_token()

    # Batch Supabase sur TOUS les ISRCs (1 requête SQL, rangs 1-300)
    # → les ISRCs déjà connus retournent leur cover sans appel Spotify ni JS fetch
    all_isrcs = totals["ISRC"].tolist()
    sb_cache = _cache_get_batch(all_isrcs, "track") if all_isrcs else {}

    entries = []
    for rank_i, (_, row) in enumerate(totals.iterrows()):
        cover_url = None
        isrc = row["ISRC"]
        if isrc in sb_cache:
            # Cache Supabase : valable pour n'importe quel rang
            cover_url = sb_cache[isrc].get("cover_url")
        elif tok and rank_i < 50:
            # Appel Spotify uniquement pour le top 50 non encore caché
            sp = search_track_by_isrc(isrc, token=tok)
            if sp:
                cover_url = sp.get("image_url")
        entries.append({
            "name":      row["titre"],
            "sub":       row["artiste"],
            "isrc":      isrc,
            "cover_url": cover_url,
            "url":       url_for("dashboard.track", isrc=isrc),
            "daily":     daily_map.get(isrc, []),
        })

    return render_template("dashboard/top_tracks.html",
        entries=entries, date_min=date_min, date_max=date_max)


@dashboard_bp.route("/top/albums")
@login_required
def top_albums():
    try:
        df = _load_df_from_supabase(current_user.id)
    except Exception as e:
        return render_template("dashboard/upload.html", error=f"Erreur chargement données : {e}")

    df2 = df[["album", "artiste", "temps_écoute", "date_écoute"]].copy()
    df2["temps_écoute"] = pd.to_numeric(df2["temps_écoute"], errors="coerce").fillna(0)
    df2["date_écoute"] = pd.to_datetime(df2["date_écoute"], errors="coerce")
    df2 = df2[df2["temps_écoute"] > 0].dropna(subset=["date_écoute"])
    df2["album"] = df2["album"].astype(str).str.strip()
    df2 = df2[df2["album"] != ""]
    df2["date_day"] = df2["date_écoute"].dt.strftime("%Y-%m-%d")

    totals = (
        df2.groupby(["album", "artiste"])["temps_écoute"].sum()
        .reset_index().rename(columns={"temps_écoute": "total"})
        .sort_values("total", ascending=False).head(300).reset_index(drop=True)
    )
    daily = (
        df2.groupby(["album", "artiste", "date_day"])["temps_écoute"].sum()
        .reset_index().rename(columns={"temps_écoute": "time_s"})
    )
    daily_map: dict = {}
    for row in daily.itertuples():
        daily_map.setdefault(f"{row.album}|||{row.artiste}", []).append([row.date_day, float(row.time_s)])

    date_min = df2["date_écoute"].min().strftime("%Y-%m-%d")
    date_max = df2["date_écoute"].max().strftime("%Y-%m-%d")

    tok = get_spotify_token()
    entries = []
    for rank_i, (_, row) in enumerate(totals.iterrows()):
        album_id, cover_url = "", None
        if tok and rank_i < 50:
            al = search_album(row["album"], row["artiste"], token=tok, market=MARKET)
            if al:
                album_id = al.get("id", "")
                cover_url = al.get("image_url")
        entries.append({
            "name": row["album"],
            "sub": row["artiste"],
            "cover_url": cover_url,
            "url": url_for("dashboard.album", album_id=album_id) if album_id else "#",
            "daily": daily_map.get(f"{row['album']}|||{row['artiste']}", []),
        })

    return render_template("dashboard/top_albums.html",
        entries=entries, date_min=date_min, date_max=date_max)


@dashboard_bp.route("/api/cover/artist")
@login_required
def api_cover_artist():
    name = request.args.get("name", "").strip()
    if not name:
        return jsonify({"url": None})
    tok = get_spotify_token()
    a = search_artist(name, token=tok, market=MARKET) if tok else None
    return jsonify({"url": a.get("image_url") if a else None})


@dashboard_bp.route("/api/cover/track")
@login_required
def api_cover_track():
    isrc = request.args.get("isrc", "").strip()
    if not isrc:
        return jsonify({"url": None})
    tok = get_spotify_token()
    sp = search_track_by_isrc(isrc, token=tok) if tok else None
    return jsonify({"url": sp.get("image_url") if sp else None})


@dashboard_bp.route("/api/cover/album")
@login_required
def api_cover_album():
    album = request.args.get("album", "").strip()
    artist = request.args.get("artist", "").strip()
    if not album:
        return jsonify({"url": None})
    tok = get_spotify_token()
    al = search_album(album, artist, token=tok, market=MARKET) if tok else None
    return jsonify({"url": al.get("image_url") if al else None})


@dashboard_bp.route("/api/covers/batch/tracks", methods=["POST"])
@login_required
def api_covers_batch_tracks():
    data = request.get_json(silent=True) or {}
    isrcs = [str(i).strip() for i in (data.get("isrcs") or []) if str(i).strip()]
    if not isrcs:
        return jsonify({})
    hits = _cache_get_batch(isrcs, "track")
    return jsonify({k: v.get("cover_url") for k, v in hits.items()})


@dashboard_bp.route("/api/covers/batch/artists", methods=["POST"])
@login_required
def api_covers_batch_artists():
    data = request.get_json(silent=True) or {}
    names = [str(n).strip() for n in (data.get("names") or []) if str(n).strip()]
    if not names:
        return jsonify({})
    keys = ["~" + _sp_norm(n) for n in names]
    hits = _cache_get_batch(keys, "artist")
    return jsonify({
        name: hits[key]["cover_url"]
        for name, key in zip(names, keys)
        if key in hits and hits[key].get("cover_url")
    })


@dashboard_bp.route("/api/covers/batch/albums", methods=["POST"])
@login_required
def api_covers_batch_albums():
    data = request.get_json(silent=True) or {}
    # ckeys = ["Album|||Artist", ...]  (format du coverCache JS)
    ckeys = [str(k).strip() for k in (data.get("keys") or []) if str(k).strip()]
    if not ckeys:
        return jsonify({})
    sb_keys = []
    for ck in ckeys:
        parts = ck.split("|||", 1)
        album_n  = _sp_norm(parts[0]) if parts else ""
        artist_n = _sp_norm(parts[1]) if len(parts) > 1 else ""
        sb_keys.append("~" + album_n + "||" + artist_n)
    hits = _cache_get_batch(sb_keys, "album")
    return jsonify({
        orig: hits[sb_key]["cover_url"]
        for orig, sb_key in zip(ckeys, sb_keys)
        if sb_key in hits and hits[sb_key].get("cover_url")
    })


@dashboard_bp.route("/search/resolve/artist")
@login_required
def resolve_artist():
    name = request.args.get("name", "").strip()
    if not name:
        return redirect(url_for("dashboard.home"))
    tok = get_spotify_token()
    a = search_artist(name, token=tok, market=MARKET) if tok else None
    artist_id = (a or {}).get("id", "")
    if artist_id:
        return redirect(url_for("dashboard.artist", artist_id=artist_id))
    return redirect(url_for("dashboard.home"))


@dashboard_bp.route("/search/resolve/album")
@login_required
def resolve_album():
    album = request.args.get("album", "").strip()
    artist = request.args.get("artist", "").strip()
    if not album:
        return redirect(url_for("dashboard.home"))
    tok = get_spotify_token()
    al = search_album(album, artist, token=tok, market=MARKET) if tok else None
    album_id = (al or {}).get("id", "")
    if album_id:
        return redirect(url_for("dashboard.album", album_id=album_id))
    return redirect(url_for("dashboard.home"))