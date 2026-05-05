"""Local Streamlit control panel for Vietnamese Video Factory.

Run with:

    streamlit run ui/app.py

Tabs:
  - Pipeline      script → narration + SRT (Phase 1).
  - Voice Tester  render any voice without writing a script.
  - Cache         browse / prune / clear the TTS cache.
  - Outputs       file browser per video — audio player, SRT, cost report.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass

from src.core.cache_manager import _load_index as load_cache_index, _save_index  # noqa: E402
from src.core.cost_tracker import write_cost_report  # noqa: E402
from src.core.paths import (  # noqa: E402
    OUTPUTS_DIR,
    PROJECT_ROOT as _PR,
    SCRIPTS_DIR,
    load_providers,
    load_tts_profiles,
    save_json,
    video_output_dir,
)
from src.core.workflow_state import WorkflowState  # noqa: E402
from src.narration import provider_manager  # noqa: E402
from src.narration.extract import write_narration  # noqa: E402
from src.narration.providers import TTSError, get_provider  # noqa: E402
from src.narration.srt import write_srt  # noqa: E402
from src.narration.tts import generate_tts_for_script  # noqa: E402
from src.validators import ScriptValidationError, load_and_validate, write_normalized  # noqa: E402


st.set_page_config(page_title="Vietnamese Video Factory", layout="wide")
st.title("Vietnamese Video Factory — local control panel")

tab_editor, tab_pipeline, tab_voices, tab_cache, tab_outputs = st.tabs(
    ["Script Editor", "Pipeline", "Voice Tester", "Cache", "Outputs"]
)


# =============================================================================
# Script Editor tab — create / edit / save scripts under inputs/scripts/
# =============================================================================


def _slugify_video_id(s: str) -> str:
    """Turn anything into a safe filename stem."""
    import re
    s = (s or "").strip().lower()
    s = re.sub(r"[^\w\s-]", "", s)
    s = re.sub(r"[\s-]+", "_", s).strip("_")
    return s or "video"


def _new_blank_state() -> dict:
    return {
        "video_id": "video_002",
        "title": "",
        "language": "vi-VN",
        "tts_profile": load_tts_profiles().get("default_profile", "vn_male_tiktok"),
        "scenes": [
            {"id": "s1", "narration": "", "duration_hint_seconds": 0.0},
        ],
        "loaded_from": None,
    }


def _load_existing_into_state(path: Path) -> None:
    raw = json.loads(path.read_text(encoding="utf-8"))
    st.session_state.editor_state = {
        "video_id": str(raw.get("video_id", path.stem)),
        "title": str(raw.get("title", "")),
        "language": str(raw.get("language", "vi-VN")),
        "tts_profile": raw.get("tts_profile") or load_tts_profiles().get("default_profile"),
        "scenes": [
            {
                "id": s.get("id") or f"s{i+1}",
                "narration": s.get("narration", ""),
                "duration_hint_seconds": float(s.get("duration_hint_seconds") or 0.0),
            }
            for i, s in enumerate(raw.get("scenes", []))
        ] or [{"id": "s1", "narration": "", "duration_hint_seconds": 0.0}],
        "loaded_from": str(path),
    }


with tab_editor:
    st.subheader("Create or edit a script")
    st.caption(f"Scripts live under `{SCRIPTS_DIR.relative_to(PROJECT_ROOT)}/`. Save here, then switch to the **Pipeline** tab to render.")

    if "editor_state" not in st.session_state:
        st.session_state.editor_state = _new_blank_state()

    # ---- top action row -----------------------------------------------------
    existing = sorted(SCRIPTS_DIR.glob("*.json"))
    col_a, col_b, col_c = st.columns([2, 2, 1])
    with col_a:
        load_choice = st.selectbox(
            "Load existing script",
            options=["(none)"] + [p.name for p in existing],
            index=0,
            key="editor_load_pick",
        )
    with col_b:
        if st.button("Load", disabled=load_choice == "(none)"):
            for p in existing:
                if p.name == load_choice:
                    _load_existing_into_state(p)
                    st.success(f"Loaded {p.name}")
                    st.rerun()
    with col_c:
        if st.button("New blank", type="secondary"):
            st.session_state.editor_state = _new_blank_state()
            st.rerun()

    state = st.session_state.editor_state

    # ---- header fields ------------------------------------------------------
    h1, h2 = st.columns(2)
    with h1:
        state["video_id"] = st.text_input(
            "Video ID (used as filename + output folder)",
            value=state["video_id"],
            help="Lowercase, alphanumeric + underscore. Becomes inputs/scripts/<video_id>.json.",
        )
        if state["video_id"]:
            state["video_id"] = _slugify_video_id(state["video_id"])
    with h2:
        state["title"] = st.text_input(
            "Title",
            value=state["title"],
            help="Free-form Vietnamese title. Stored in metadata, not used for routing.",
        )

    h3, h4 = st.columns(2)
    with h3:
        state["language"] = st.text_input(
            "Language tag",
            value=state["language"],
            help="BCP-47 tag, e.g. vi-VN.",
        )
    with h4:
        profile_names = list(load_tts_profiles()["profiles"].keys())
        cur_prof = state["tts_profile"] if state["tts_profile"] in profile_names else profile_names[0]
        state["tts_profile"] = st.selectbox(
            "Default TTS profile",
            options=profile_names,
            index=profile_names.index(cur_prof),
        )

    st.markdown("---")
    st.markdown("**Scenes**")

    # ---- scenes editor ------------------------------------------------------
    to_remove: int | None = None
    move_up: int | None = None
    move_down: int | None = None

    for idx, scene in enumerate(state["scenes"]):
        with st.container(border=True):
            r1c1, r1c2, r1c3, r1c4, r1c5 = st.columns([1.2, 1, 1.2, 0.6, 0.6])
            scene["id"] = r1c1.text_input(
                "ID",
                value=scene.get("id") or f"s{idx+1}",
                key=f"sid_{idx}",
                help="Stable scene identifier. Used as the cache file stem.",
            ) or f"s{idx+1}"
            scene["duration_hint_seconds"] = r1c2.number_input(
                "Duration hint (s)",
                min_value=0.0,
                value=float(scene.get("duration_hint_seconds") or 0.0),
                step=0.5,
                key=f"sdur_{idx}",
                help="Used for SRT timing when audio hasn't been rendered yet. 0 = estimate from word count.",
            )
            chars = len(scene.get("narration", ""))
            r1c3.metric("Chars", chars)
            if r1c4.button("↑", key=f"sup_{idx}", disabled=(idx == 0)):
                move_up = idx
            if r1c5.button("↓", key=f"sdown_{idx}", disabled=(idx == len(state["scenes"]) - 1)):
                move_down = idx

            scene["narration"] = st.text_area(
                "Narration",
                value=scene.get("narration", ""),
                key=f"stext_{idx}",
                height=110,
                placeholder="Nhập nội dung lời đọc cho scene này (tiếng Việt)...",
            )

            c_del = st.columns([4, 1])[1]
            if c_del.button("Remove scene", key=f"sdel_{idx}", disabled=(len(state["scenes"]) == 1)):
                to_remove = idx

    if to_remove is not None:
        state["scenes"].pop(to_remove)
        st.rerun()
    if move_up is not None and move_up > 0:
        state["scenes"][move_up - 1], state["scenes"][move_up] = (
            state["scenes"][move_up], state["scenes"][move_up - 1],
        )
        st.rerun()
    if move_down is not None and move_down < len(state["scenes"]) - 1:
        state["scenes"][move_down + 1], state["scenes"][move_down] = (
            state["scenes"][move_down], state["scenes"][move_down + 1],
        )
        st.rerun()

    add_col = st.columns([1, 4])[0]
    if add_col.button("+ Add scene"):
        next_id = f"s{len(state['scenes']) + 1}"
        state["scenes"].append({"id": next_id, "narration": "", "duration_hint_seconds": 0.0})
        st.rerun()

    # ---- summary + save -----------------------------------------------------
    st.markdown("---")
    total_chars = sum(len(s.get("narration", "")) for s in state["scenes"])
    total_hint = sum(float(s.get("duration_hint_seconds") or 0) for s in state["scenes"])
    s1, s2, s3 = st.columns(3)
    s1.metric("Scenes", len(state["scenes"]))
    s2.metric("Total chars", total_chars)
    s3.metric("Total hint (s)", f"{total_hint:.1f}")

    save_col, save_run_col, _ = st.columns([1, 1.4, 3])
    save_clicked = save_col.button("Save script", type="primary")
    save_run_clicked = save_run_col.button("Save & run pipeline")

    def _build_script_dict() -> dict:
        return {
            "video_id": state["video_id"],
            "title": state["title"],
            "language": state["language"],
            "tts_profile": state["tts_profile"],
            "scenes": [
                {
                    "id": s["id"] or f"s{i+1}",
                    "narration": (s.get("narration") or "").strip(),
                    "duration_hint_seconds": float(s.get("duration_hint_seconds") or 0.0),
                }
                for i, s in enumerate(state["scenes"])
            ],
        }

    def _validate_and_save() -> tuple[Path | None, str | None]:
        from src.validators import validate_script as _validate

        script_dict = _build_script_dict()
        try:
            _validate(script_dict)
        except ScriptValidationError as e:
            return None, str(e)

        target = SCRIPTS_DIR / f"{script_dict['video_id']}.json"
        SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(script_dict, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return target, None

    if save_clicked or save_run_clicked:
        target, err = _validate_and_save()
        if err:
            st.error(f"Cannot save — script invalid: {err}")
        else:
            st.success(f"Saved → {target}")
            state["loaded_from"] = str(target)
            if save_run_clicked:
                from src.exporters import moneyprinter as mp_exporter

                run_state = WorkflowState(state["video_id"])
                step = run_state.start_step("validate_script")
                write_normalized(_build_script_dict())
                run_state.finish_step(step, message="Script valid")

                step = run_state.start_step("extract_narration")
                np_ = write_narration(_build_script_dict())
                run_state.add_output("narration_text", str(np_))
                run_state.finish_step(step, message="Narration text saved")

                step = run_state.start_step("generate_tts")
                with st.spinner("Calling TTS provider..."):
                    rep = generate_tts_for_script(
                        _build_script_dict(),
                        use_cache=True,
                        force_tts=False,
                        profile_override=None,
                    )
                if rep.error:
                    e = rep.error
                    run_state.finish_step(step, status="failed", message=f"{e['kind']}: {e['message']}")
                    run_state.fail(e["message"])
                    st.error(f"{e['kind']}: {e['message']}")
                    if e.get("hint"):
                        st.info(f"hint: {e['hint']}")
                else:
                    for s in rep.scenes:
                        if s.audio_path:
                            run_state.add_output(f"scene_{s.scene_id}", str(s.audio_path))
                    if rep.narration_path:
                        run_state.add_output("narration_audio", str(rep.narration_path))
                    run_state.finish_step(step, status="success", message=f"{len(rep.scenes)} scenes rendered")

                    step = run_state.start_step("make_srt")
                    sa_map = {
                        s.scene_id: {
                            "duration_seconds": s.duration_seconds,
                            "path": str(s.audio_path) if s.audio_path else None,
                        }
                        for s in rep.scenes
                    }
                    sp = write_srt(_build_script_dict(), scene_audios=sa_map)
                    run_state.add_output("subtitles", str(sp))
                    run_state.finish_step(step, message="SRT generated")

                    step = run_state.start_step("write_metadata")
                    meta_path = video_output_dir(state["video_id"]) / "metadata.json"
                    save_json(
                        meta_path,
                        {
                            "video_id": state["video_id"],
                            "title": state["title"],
                            "language": state["language"],
                            "tts_profile": state["tts_profile"],
                            "scenes": _build_script_dict()["scenes"],
                            "tts": {
                                "narration_path": str(rep.narration_path) if rep.narration_path else None,
                                "narration_extension": rep.narration_extension,
                                "narration_duration_seconds": rep.narration_duration_seconds,
                                "scenes": [
                                    {
                                        "scene_id": s.scene_id,
                                        "audio_path": str(s.audio_path) if s.audio_path else None,
                                        "extension": s.extension,
                                        "duration_seconds": s.duration_seconds,
                                        "provider": s.provider,
                                        "model": s.model,
                                        "voice_name": s.voice_name,
                                        "cache_hit": s.cache_hit,
                                        "cache_key": s.cache_key,
                                    }
                                    for s in rep.scenes
                                ],
                            },
                            "outputs": run_state.data["outputs"],
                        },
                    )
                    run_state.add_output("metadata", str(meta_path))
                    run_state.finish_step(step, message="Metadata written")

                    step = run_state.start_step("write_cost_report")
                    cp = write_cost_report(state["video_id"], scenes=rep.scenes, providers_doc=load_providers())
                    run_state.add_output("cost_report", str(cp))
                    run_state.finish_step(step, message="Cost report written")

                    step = run_state.start_step("export_moneyprinter")
                    ed = mp_exporter.write_placeholder(
                        script_data=_build_script_dict(),
                        tts_report=rep,
                        srt_path=sp,
                        narration_text_path=np_,
                    )
                    run_state.add_output("export_moneyprinter", str(ed))
                    run_state.finish_step(step, message="MoneyPrinter export written (placeholder)")

                    run_state.finish("completed")
                    st.success(f"Pipeline completed for {state['video_id']}. See the **Outputs** tab.")


# =============================================================================
# Pipeline tab
# =============================================================================
with tab_pipeline:
    with st.sidebar:
        st.header("Script")
        script_files = sorted(p for p in SCRIPTS_DIR.glob("*.json"))
        if not script_files:
            st.error(f"No script JSON files in {SCRIPTS_DIR.relative_to(PROJECT_ROOT)}/")
            st.stop()
        script_choice = st.selectbox(
            "Select script", options=script_files, format_func=lambda p: p.name
        )

        st.header("Profile")
        profiles_doc = load_tts_profiles()
        profile_names = list(profiles_doc["profiles"].keys())
        profile_override_label = st.selectbox(
            "Override (Enter = use script's profile)",
            options=["(use script's profile)"] + profile_names,
        )
        profile_override = (
            None if profile_override_label == "(use script's profile)" else profile_override_label
        )

        st.header("Cache")
        use_cache = st.checkbox("Use cache", value=True)
        force_tts = st.checkbox("Force TTS (bypass cache entirely)", value=False)

    try:
        script = load_and_validate(script_choice)
    except ScriptValidationError as e:
        st.error(f"Invalid script: {e}")
        st.stop()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Video ID", script["video_id"])
    c2.metric("Scenes", len(script["scenes"]))
    c3.metric("Language", script.get("language", "vi-VN"))
    c4.metric("Profile", profile_override or script.get("tts_profile", "(default)"))

    st.dataframe(
        [
            {
                "id": s["id"],
                "narration": s["narration"],
                "duration_hint_seconds": s.get("duration_hint_seconds", 0.0),
            }
            for s in script["scenes"]
        ],
        use_container_width=True,
    )

    try:
        plan = provider_manager.preview_plan(script_data=script, profile_override=profile_override)
    except TTSError as e:
        st.error(f"Plan failed: {e}")
        st.stop()

    st.subheader("TTS plan")
    p1, p2, p3, p4 = st.columns(4)
    p1.write(f"**Provider:** {plan.provider}")
    p2.write(f"**Model:** {plan.model}")
    p3.write(f"**Voice:** {plan.voice_name}")
    p4.write(f"**Cache:** {plan.cache_hit_count}/{len(plan.per_scene)} hit")
    with st.expander("Voice style prompt"):
        st.write(plan.profile.get("style", "(none)"))
    with st.expander("Per-scene cache status"):
        st.dataframe(plan.per_scene, use_container_width=True)

    st.subheader("Actions")
    b1, b2, b3, b4, b5 = st.columns(5)
    do_validate = b1.button("Validate")
    do_narration = b2.button("Generate narration")
    do_srt = b3.button("Generate SRT")
    do_tts = b4.button("Generate TTS")
    do_full = b5.button("Run full pipeline", type="primary")

    progress_box = st.empty()
    log_box = st.empty()
    log_lines: list[str] = []

    def _on_progress(idx: int, sa) -> None:
        if sa.error:
            line = f"  scene {sa.scene_id}: FAILED — {sa.error['kind']}: {sa.error['message']}"
        else:
            tag = "cache" if sa.cache_hit else "fresh"
            dur = f"{sa.duration_seconds:.2f}s" if sa.duration_seconds else "?"
            line = f"  scene {sa.scene_id}: {tag} {dur} → {sa.audio_path}"
        log_lines.append(line)
        progress_box.progress(
            min(1.0, (idx + 1) / max(1, len(script["scenes"]))),
            text=f"Scene {idx + 1}/{len(script['scenes'])}",
        )
        log_box.code("\n".join(log_lines), language="text")

    def _full_pipeline() -> dict:
        state = WorkflowState(script["video_id"])

        step = state.start_step("validate_script")
        write_normalized(script)
        state.finish_step(step, message="Script valid")

        step = state.start_step("extract_narration")
        narration_path = write_narration(script)
        state.add_output("narration_text", str(narration_path))
        state.finish_step(step, message="Narration text saved")

        step = state.start_step("generate_tts")
        tts_report = generate_tts_for_script(
            script,
            use_cache=use_cache and not force_tts,
            force_tts=force_tts,
            profile_override=profile_override,
            on_progress=_on_progress,
        )
        if tts_report.error:
            state.finish_step(
                step,
                status="failed",
                message=f"{tts_report.error['kind']}: {tts_report.error['message']}",
            )
            state.fail(tts_report.error["message"])
            return {"ok": False, "tts_report": tts_report, "state": state}
        for s in tts_report.scenes:
            if s.audio_path:
                state.add_output(f"scene_{s.scene_id}", str(s.audio_path))
        if tts_report.narration_path:
            state.add_output("narration_audio", str(tts_report.narration_path))
        state.finish_step(step, status="success", message=f"{len(tts_report.scenes)} scenes rendered")

        step = state.start_step("make_srt")
        scene_audios_map = {
            s.scene_id: {
                "duration_seconds": s.duration_seconds,
                "path": str(s.audio_path) if s.audio_path else None,
            }
            for s in tts_report.scenes
        }
        srt_path = write_srt(script, scene_audios=scene_audios_map)
        state.add_output("subtitles", str(srt_path))
        state.finish_step(step, message="SRT generated against real audio durations")

        step = state.start_step("write_metadata")
        meta_path = video_output_dir(script["video_id"]) / "metadata.json"
        save_json(
            meta_path,
            {
                "video_id": script["video_id"],
                "title": script["title"],
                "language": script.get("language"),
                "tts_profile": script.get("tts_profile"),
                "scenes": script["scenes"],
                "tts": {
                    "narration_path": str(tts_report.narration_path) if tts_report.narration_path else None,
                    "narration_extension": tts_report.narration_extension,
                    "narration_duration_seconds": tts_report.narration_duration_seconds,
                    "scenes": [
                        {
                            "scene_id": s.scene_id,
                            "audio_path": str(s.audio_path) if s.audio_path else None,
                            "extension": s.extension,
                            "duration_seconds": s.duration_seconds,
                            "provider": s.provider,
                            "model": s.model,
                            "voice_name": s.voice_name,
                            "cache_hit": s.cache_hit,
                            "cache_key": s.cache_key,
                            "attempts": s.attempts,
                        }
                        for s in tts_report.scenes
                    ],
                },
                "outputs": state.data["outputs"],
            },
        )
        state.add_output("metadata", str(meta_path))
        state.finish_step(step, message="Metadata written")

        step = state.start_step("write_cost_report")
        cost_path = write_cost_report(
            script["video_id"], scenes=tts_report.scenes, providers_doc=load_providers()
        )
        state.add_output("cost_report", str(cost_path))
        state.finish_step(step, message="Cost report written")

        # Phase 1 export placeholder.
        from src.exporters import moneyprinter as mp_exporter

        step = state.start_step("export_moneyprinter")
        export_dir = mp_exporter.write_placeholder(
            script_data=script,
            tts_report=tts_report,
            srt_path=srt_path,
            narration_text_path=narration_path,
        )
        state.add_output("export_moneyprinter", str(export_dir))
        state.finish_step(step, message="MoneyPrinter export bundle written (placeholder)")

        state.finish("completed")
        return {"ok": True, "tts_report": tts_report, "state": state}

    if do_validate:
        write_normalized(script)
        st.success("Validated. Normalized script saved.")

    if do_narration:
        p = write_narration(script)
        st.success(f"Narration text saved → {p}")

    if do_srt:
        p = write_srt(script)
        st.success(f"SRT saved → {p}")

    if do_tts:
        with st.spinner("Calling TTS provider..."):
            report = generate_tts_for_script(
                script,
                use_cache=use_cache and not force_tts,
                force_tts=force_tts,
                profile_override=profile_override,
                on_progress=_on_progress,
            )
        if report.error:
            err = report.error
            st.error(f"{err['kind']}: {err['message']}")
            if err.get("hint"):
                st.info(f"hint: {err['hint']}")
        else:
            st.success(
                f"Rendered {len(report.scenes)} scene(s). "
                f"Narration: {report.narration_path or '(per-scene only)'}"
            )

    if do_full:
        with st.spinner("Running full pipeline..."):
            outcome = _full_pipeline()
        if not outcome["ok"]:
            err = outcome["tts_report"].error
            st.error(f"{err['kind']}: {err['message']}")
            if err.get("hint"):
                st.info(f"hint: {err['hint']}")
        else:
            st.success("Pipeline completed.")

    # ------------------------------------------------------------------
    # Phase 2 — render to mp4 via MoneyPrinterTurbo
    # ------------------------------------------------------------------
    with st.expander("Phase 2 — Render to mp4 via MoneyPrinterTurbo", expanded=False):
        from src.render import RenderOptions, render_video

        st.caption(
            "Submits the existing Phase 1 bundle to MoneyPrinterTurbo. Uses our "
            "narration via `custom_audio_file`. MoneyPrinterTurbo picks footage "
            "from the configured source (Pexels / Pixabay / local — needs API key in "
            "MoneyPrinterTurbo's own `config.toml` for online sources)."
        )
        import os as _os
        rcol1, rcol2 = st.columns(2)
        with rcol1:
            mp_url = st.text_input(
                "MoneyPrinterTurbo base URL",
                value=_os.environ.get("MONEYPRINTER_API_URL") or "http://127.0.0.1:8080",
                key="render_url",
            )
            video_aspect = st.selectbox(
                "Aspect", options=("9:16", "16:9", "1:1"), index=0, key="render_aspect"
            )
            video_source = st.selectbox(
                "Footage source", options=("pexels", "pixabay", "local"), index=0, key="render_source"
            )
        with rcol2:
            video_terms_str = st.text_input(
                "Search keywords (comma-separated, blank = derive from title)",
                value="",
                key="render_terms",
            )
            clip_dur = st.number_input("Clip duration (s)", min_value=2, max_value=20, value=5, key="render_clip_dur")
            max_wait = st.number_input("Max wait (s)", min_value=60, max_value=7200, value=1800, key="render_max_wait")

        rcol3, rcol4 = st.columns(2)
        with rcol3:
            do_dry = st.button("Build payload only (dry run)", key="render_dry_btn")
        with rcol4:
            do_real = st.button("Render now", type="primary", key="render_btn")

        def _run_render(*, dry_run: bool) -> None:
            terms = [t.strip() for t in video_terms_str.split(",") if t.strip()] or None
            opts = RenderOptions(
                base_url=mp_url,
                video_aspect=video_aspect,
                video_source=video_source,
                video_terms=terms,
                video_clip_duration=int(clip_dur),
                max_wait_seconds=float(max_wait),
                dry_run=dry_run,
            )
            # Locate narration audio in the existing bundle.
            bundle = video_output_dir(script["video_id"])
            narration_audio = None
            for ext in ("wav", "mp3"):
                p = bundle / f"narration.{ext}"
                if p.exists():
                    narration_audio = p
                    break
            if not narration_audio and not dry_run:
                st.error(
                    f"No narration found at {bundle}. Run Phase 1 first (Generate TTS or Run full pipeline)."
                )
                return

            progress_box = st.empty()

            def _on_p(s) -> None:
                progress_box.progress(
                    min(1.0, s.progress / 100.0),
                    text=f"task {s.task_id}: state={s.state} progress={s.progress}%",
                )

            with st.spinner("Working with MoneyPrinterTurbo..."):
                result = render_video(
                    script_data=script,
                    narration_audio_path=narration_audio or (bundle / "narration.wav"),
                    opts=opts,
                    on_progress=_on_p,
                )
            if not result.ok:
                err = result.error or {}
                st.error(f"{err.get('kind', 'unknown')}: {err.get('message', '?')}")
                if err.get("hint"):
                    st.info(f"hint: {err['hint']}")
                return

            if dry_run:
                st.success(f"Dry run OK. Payload: {result.artifacts_dir / 'task_video_request.json'}")
                with st.expander("View payload"):
                    st.json(result.payload)
                return

            st.success(f"Rendered. task_id={result.task_id}")
            for p in result.final_videos:
                st.video(str(p))
                st.caption(str(p))
            for p in result.combined_videos:
                st.caption(f"Combined: {p}")

        if do_dry:
            _run_render(dry_run=True)
        if do_real:
            _run_render(dry_run=False)


# =============================================================================
# Voice Tester tab
# =============================================================================
with tab_voices:
    st.subheader("Render a sample for any enabled voice")
    sample_text = st.text_area(
        "Sample text",
        value="Xin chào, đây là mẫu giọng đọc tiếng Việt để bạn so sánh.",
    )

    providers_doc = load_providers()["tts_providers"]
    enabled_providers = [pid for pid, cfg in providers_doc.items() if cfg.get("enabled")]
    pid_pick = st.selectbox("Provider", options=enabled_providers)
    cfg = providers_doc[pid_pick]
    model_options = [m["id"] for m in cfg.get("models", [])]
    model_pick = st.selectbox("Model", options=model_options, index=0 if model_options else None)
    voice_pick = st.selectbox("Voice", options=cfg.get("voices", []))
    style_text = st.text_area(
        "Style prompt (Gemini only — ignored by Edge TTS)",
        value="Đọc tiếng Việt rõ chữ, tự nhiên, tốc độ vừa nhanh.",
    )

    if st.button("Render sample", key="voice_tester_btn"):
        if not (model_pick and voice_pick):
            st.error("Pick model and voice first.")
        else:
            try:
                provider = get_provider(pid_pick, cfg)
                provider.preflight()
                model_cfg = next(m for m in cfg["models"] if m["id"] == model_pick)
                profile = {
                    "provider": pid_pick,
                    "model": model_pick,
                    "voice_name": voice_pick,
                    "style": style_text,
                }
                with st.spinner("Calling provider..."):
                    result = provider.generate(
                        model_config=model_cfg,
                        profile=profile,
                        text=sample_text,
                        language="vi-VN",
                    )
                samples_dir = OUTPUTS_DIR / "_voice_samples"
                samples_dir.mkdir(parents=True, exist_ok=True)
                target = samples_dir / f"{pid_pick}_{voice_pick}.{result.extension}"
                target.write_bytes(result.audio_bytes)
                if result.duration_seconds:
                    st.success(f"Saved {target.name} ({result.duration_seconds:.2f}s)")
                else:
                    st.success(f"Saved {target.name}")
                st.audio(str(target))
            except TTSError as e:
                st.error(f"{e.kind}: {e}")
                if e.hint:
                    st.info(f"hint: {e.hint}")
            except Exception as e:  # noqa: BLE001
                st.error(f"Unexpected error: {e}")


# =============================================================================
# Cache tab
# =============================================================================
with tab_cache:
    st.subheader("TTS cache")
    idx = load_cache_index()

    def _resolve(rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else _PR / p

    if not idx:
        st.info("Cache is empty. Run the pipeline once with --use-cache to populate it.")
    else:
        rows = []
        total_bytes = 0
        for k, e in idx.items():
            f = _resolve(e["file"])
            sz = f.stat().st_size if f.exists() else 0
            total_bytes += sz
            rows.append(
                {
                    "key (prefix)": k[:12],
                    "provider": e.get("provider", ""),
                    "voice": e.get("voice_name", ""),
                    "language": e.get("language", ""),
                    "used_count": e.get("used_count", 0),
                    "created_at": e.get("created_at", ""),
                    "bytes": sz,
                    "exists": f.exists(),
                }
            )
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        st.write(f"**{len(idx)} entries**, {total_bytes / 1_048_576:.1f} MiB on disk")
        st.dataframe(rows, use_container_width=True, height=320)

        st.markdown("---")
        st.markdown("**Prune**")
        c1, c2, c3 = st.columns(3)
        days = c1.number_input("Older than (days)", min_value=0, value=0, step=1)
        size_mb = c2.number_input("Keep size <= (MiB)", min_value=0, value=0, step=10)
        if c3.button("Run prune"):
            from datetime import datetime, timedelta

            removed = 0
            freed = 0
            if days > 0:
                cutoff = datetime.now() - timedelta(days=int(days))
                for k in list(idx.keys()):
                    e = idx[k]
                    try:
                        created = datetime.fromisoformat(e.get("created_at", ""))
                    except ValueError:
                        continue
                    if created < cutoff:
                        f = _resolve(e["file"])
                        if f.exists():
                            freed += f.stat().st_size
                            f.unlink()
                        del idx[k]
                        removed += 1
            if size_mb > 0:
                target = int(size_mb) * 1024 * 1024
                items = sorted(
                    idx.items(),
                    key=lambda kv: (kv[1].get("used_count", 0), kv[1].get("created_at", "")),
                )
                total = sum(_resolve(e["file"]).stat().st_size for _, e in items if _resolve(e["file"]).exists())
                for k, e in items:
                    if total <= target:
                        break
                    f = _resolve(e["file"])
                    if f.exists():
                        sz = f.stat().st_size
                        f.unlink()
                        total -= sz
                        freed += sz
                    del idx[k]
                    removed += 1
            _save_index(idx)
            st.success(f"Removed {removed} entries, freed {freed / 1_048_576:.1f} MiB.")
            time.sleep(0.5)
            st.rerun()

        st.markdown("**Clear all**")
        confirm = st.checkbox("I really want to delete every cached audio")
        if st.button("Clear cache", type="secondary") and confirm:
            for k in list(idx):
                f = _resolve(idx[k]["file"])
                if f.exists():
                    f.unlink()
                del idx[k]
            _save_index(idx)
            st.success("Cache cleared.")
            time.sleep(0.5)
            st.rerun()


# =============================================================================
# Outputs tab
# =============================================================================
with tab_outputs:
    video_dirs = sorted(p for p in OUTPUTS_DIR.iterdir() if p.is_dir() and not p.name.startswith("_"))
    if not video_dirs:
        st.info("No output yet. Run the pipeline first.")
    else:
        choice = st.selectbox("Video", options=video_dirs, format_func=lambda p: p.name)
        # Outputs live under {video}/latest/.
        video_dir = Path(choice) / "latest"
        if not video_dir.exists():
            st.info(f"No 'latest' snapshot at {video_dir}. Run the pipeline first.")
        else:
            state_path = video_dir / "workflow_state.json"
            cost_path = video_dir / "cost_report.json"
            srt_path = video_dir / "subtitles.srt"
            scenes_dir = video_dir / "scenes"
            export_dir = video_dir / "exports" / "moneyprinter"

            if state_path.exists():
                try:
                    state_data = json.loads(state_path.read_text(encoding="utf-8"))
                    st.write(f"Workflow status: **{state_data.get('status')}**")
                    st.dataframe(
                        [
                            {
                                "name": s["name"],
                                "status": s["status"],
                                "message": s.get("message", ""),
                            }
                            for s in state_data.get("steps", [])
                        ],
                        use_container_width=True,
                    )
                except Exception:
                    pass

            st.markdown("---")
            st.subheader("Per-scene audio")
            if scenes_dir.exists():
                scene_files = sorted(scenes_dir.iterdir())
                for f in scene_files:
                    if f.suffix.lower() in (".wav", ".mp3"):
                        st.caption(f.name)
                        st.audio(str(f))
            else:
                st.caption("No per-scene audio yet.")

            st.subheader("Concatenated narration")
            for ext in ("wav", "mp3"):
                full = video_dir / f"narration.{ext}"
                if full.exists():
                    st.audio(str(full))
                    st.caption(str(full))
                    break
            else:
                st.caption("No concatenated narration.")

            c1, c2 = st.columns(2)
            with c1:
                st.subheader("Subtitles (.srt)")
                if srt_path.exists():
                    st.code(srt_path.read_text(encoding="utf-8"), language="text")
                else:
                    st.caption("No SRT yet.")
            with c2:
                st.subheader("Cost report")
                if cost_path.exists():
                    st.json(json.loads(cost_path.read_text(encoding="utf-8")))
                else:
                    st.caption("No cost report yet.")

            # Phase 2 — rendered mp4(s).
            mp4_files = sorted(video_dir.glob("video*.mp4"))
            if mp4_files:
                st.markdown("---")
                st.subheader("Rendered video (Phase 2)")
                for f in mp4_files:
                    st.video(str(f))
                    st.caption(str(f))

            if export_dir.exists():
                st.markdown("---")
                st.subheader("MoneyPrinter export bundle")
                manifest = export_dir / "manifest.json"
                payload = export_dir / "payload.json"
                task_video_request = export_dir / "task_video_request.json"
                if manifest.exists():
                    st.json(json.loads(manifest.read_text(encoding="utf-8")))
                if task_video_request.exists():
                    with st.expander("task_video_request.json (Phase 2 — what we POST)"):
                        st.code(task_video_request.read_text(encoding="utf-8"), language="json")
                if payload.exists():
                    with st.expander("payload.json (Phase 1 skeleton)"):
                        st.code(payload.read_text(encoding="utf-8"), language="json")
