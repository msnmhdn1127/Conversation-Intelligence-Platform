"""aci-eval: run AMI benchmarks and write reports.

aci-eval prepare --split test --limit 4
aci-eval transcription --split test --limit 4 --whisper-model small
"""

import argparse
import json
import platform
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from aci_eval import ami, metrics


def _pipeline(args):
    """Build the backend pipeline. Needs `pip install -e backend[ml]`."""
    from app.config import Settings
    from app.pipeline.asr import FasterWhisperTranscriber
    from app.pipeline.diarization import PyannoteDiarizer
    from app.pipeline.runner import Pipeline

    settings = Settings()
    transcriber = FasterWhisperTranscriber(
        args.whisper_model, args.device, args.compute_type, settings.whisper_beam_size
    )
    diarizer = None
    if not args.no_diarization:
        diarizer = PyannoteDiarizer(settings.diarization_model, settings.hf_token, args.device)
    return Pipeline(transcriber=transcriber, diarizer=diarizer, use_default_diarizer=False)


def cmd_prepare(args) -> None:
    meetings = ami.prepare(args.split, args.root, args.limit)
    print(f"prepared {len(meetings)} meetings of {args.split} in {args.root}")


def cmd_transcription(args) -> None:
    meetings = ami.prepare(args.split, args.root, args.limit)
    pipeline = _pipeline(args)
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out_dir = args.out / f"transcription-{args.split}-{run_id}"
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for m in meetings:
        print(f"[{m}] processing...", flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            t0 = time.perf_counter()
            segments, meta = pipeline.run_file(
                ami.audio_path(args.root, m), Path(tmp), language=args.language
            )
            wall = time.perf_counter() - t0

        ref_words = ami.reference_words(args.root, m)
        ref_text = " ".join(w.text for w in ref_words)
        hyp_text = " ".join(s.text for s in segments)
        row = {
            "meeting": m,
            "audio_s": meta["duration_s"],
            "processing_s": wall,
            "rtf": metrics.rtf(wall, meta["duration_s"]),
            "stage_s": meta["timings"],
            "language": meta["language"],
            **metrics.wer(ref_text, hyp_text),
            "cer": metrics.cer(ref_text, hyp_text),
        }
        if not args.no_diarization:
            hyp_turns = [(t.start, t.end, t.speaker) for t in meta["turns"]]
            metrics.write_rttm(out_dir / f"{m}.rttm", m, hyp_turns)
            row.update(
                metrics.der(
                    metrics.read_rttm(ami.rttm_path(args.root, m)),
                    hyp_turns,
                    uem=metrics.read_uem(ami.uem_path(args.root, m)),
                    collar=args.collar,
                )
            )
        (out_dir / f"{m}.hyp.txt").write_text(hyp_text)
        rows.append(row)
        print(json.dumps({k: row[k] for k in row if k != "stage_s"}, default=str), flush=True)

    summary = aggregate(rows)
    config = {
        "split": args.split,
        "meetings": meetings,
        "whisper_model": args.whisper_model,
        "device": args.device,
        "compute_type": args.compute_type,
        "diarization": not args.no_diarization,
        "der_collar_s": args.collar,
        "der_overlap": "scored",
        "audio": "Mix-Headset",
        "host": platform.platform(),
        "python": sys.version.split()[0],
    }
    (out_dir / "results.json").write_text(
        json.dumps({"config": config, "summary": summary, "meetings": rows}, indent=2)
    )
    (out_dir / "report.md").write_text(render_report(config, summary, rows))
    print(f"\nreport: {out_dir / 'report.md'}")


def aggregate(rows: list[dict]) -> dict:
    """Corpus-level numbers: errors over total reference words, time over total audio."""
    ref = sum(r["ref_words"] for r in rows) or 1
    errs = sum(r["substitutions"] + r["deletions"] + r["insertions"] for r in rows)
    audio = sum(r["audio_s"] for r in rows) or 1
    out = {
        "meetings": len(rows),
        "audio_hours": round(audio / 3600, 3),
        "wer": errs / ref,
        "cer_mean": sum(r["cer"] for r in rows) / max(len(rows), 1),
        "rtf": sum(r["processing_s"] for r in rows) / audio,
    }
    if rows and "der" in rows[0]:
        total = sum(r["total_s"] for r in rows) or 1
        out["der"] = sum(r["der"] * r["total_s"] for r in rows) / total
    return out


def render_report(config: dict, summary: dict, rows: list[dict]) -> str:
    pct = lambda v: f"{100 * v:.1f}%"  # noqa: E731
    lines = [
        f"# AMI transcription benchmark ({config['split']})",
        "",
        f"{summary['meetings']} meetings, {summary['audio_hours']} h of {config['audio']} audio, "
        f"Faster-Whisper `{config['whisper_model']}` on `{config['device']}`.",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| WER | {pct(summary['wer'])} |",
        f"| CER (mean) | {pct(summary['cer_mean'])} |",
    ]
    if "der" in summary:
        lines.append(
            f"| DER (collar {config['der_collar_s']} s, overlap scored) | {pct(summary['der'])} |"
        )
    lines += [f"| Real-time factor | {summary['rtf']:.3f} |", "", "## Per meeting", ""]
    head = "| Meeting | Audio (min) | WER | CER | DER | RTF |"
    lines += [head, "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        d = pct(r["der"]) if "der" in r else "-"
        lines.append(
            f"| {r['meeting']} | {r['audio_s'] / 60:.1f} | {pct(r['wer'])} | {pct(r['cer'])} "
            f"| {d} | {r['rtf']:.3f} |"
        )
    lines += [
        "",
        "Notes: WER and CER compare the whole-meeting transcript against all speakers' manual",
        "words in time order, after lowercasing, removing punctuation and fillers. Overlapping",
        "speech makes this stricter than per-utterance scoring. Host: " + config["host"],
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="aci-eval")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--split", choices=ami.SPLITS, default="test")
        sp.add_argument("--limit", type=int, default=None, help="first N meetings of the split")
        sp.add_argument("--root", type=Path, default=Path("data/ami"))

    sp = sub.add_parser("prepare", help="download AMI audio and references")
    common(sp)
    sp.set_defaults(func=cmd_prepare)

    sp = sub.add_parser("transcription", help="WER, CER, DER and RTF on AMI")
    common(sp)
    sp.add_argument("--whisper-model", default="small")
    sp.add_argument("--device", default="auto")
    sp.add_argument("--compute-type", default="default")
    sp.add_argument("--language", default="en", help="'auto' to let Whisper detect")
    sp.add_argument("--no-diarization", action="store_true")
    sp.add_argument("--collar", type=float, default=0.0)
    sp.add_argument("--out", type=Path, default=Path("eval/reports"))
    sp.set_defaults(func=cmd_transcription)

    args = p.parse_args(argv)
    if getattr(args, "language", None) == "auto":
        args.language = None
    args.func(args)


if __name__ == "__main__":
    main()
