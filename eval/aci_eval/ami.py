"""AMI Meeting Corpus: download audio, diarization references and manual word transcripts.

Sources
- Audio (headset mix): https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/
- Splits, RTTM and UEM (Full-corpus-ASR partition, "only_words" references):
  https://github.com/pyannote/AMI-diarization-setup
- Manual annotations v1.6.2 (NXT words XML):
  https://groups.inf.ed.ac.uk/ami/AMICorpusAnnotations/ami_public_manual_1.6.2.zip
"""

import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

import requests

AUDIO_URL = (
    "https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/{m}/audio/{m}.Mix-Headset.wav"
)
SETUP_URL = "https://raw.githubusercontent.com/pyannote/AMI-diarization-setup/main"
ANNOTATIONS_URL = "https://groups.inf.ed.ac.uk/ami/AMICorpusAnnotations/ami_public_manual_1.6.2.zip"
SPLITS = ("train", "dev", "test")


@dataclass(frozen=True)
class RefWord:
    start: float
    end: float
    speaker: str
    text: str


def _download(url: str, dst: Path, chunk: int = 1 << 20) -> Path:
    if dst.exists() and dst.stat().st_size > 0:
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with tmp.open("wb") as f:
            for block in r.iter_content(chunk):
                f.write(block)
    tmp.rename(dst)
    return dst


def meeting_list(split: str, root: Path) -> list[str]:
    path = _download(f"{SETUP_URL}/lists/{split}.meetings.txt", root / "lists" / f"{split}.txt")
    return [ln.strip() for ln in path.read_text().splitlines() if ln.strip()]


def prepare(split: str, root: Path, limit: int | None = None) -> list[str]:
    """Download everything needed to evaluate `limit` meetings of a split."""
    meetings = meeting_list(split, root)[:limit]
    _download(ANNOTATIONS_URL, root / "ami_public_manual_1.6.2.zip")
    for m in meetings:
        _download(AUDIO_URL.format(m=m), audio_path(root, m))
        _download(f"{SETUP_URL}/only_words/rttms/{split}/{m}.rttm", rttm_path(root, m))
        _download(f"{SETUP_URL}/uems/{split}/{m}.uem", uem_path(root, m))
    return meetings


def audio_path(root: Path, m: str) -> Path:
    return root / "audio" / f"{m}.Mix-Headset.wav"


def rttm_path(root: Path, m: str) -> Path:
    return root / "rttm" / f"{m}.rttm"


def uem_path(root: Path, m: str) -> Path:
    return root / "uem" / f"{m}.uem"


def parse_words_xml(xml_bytes: bytes, speaker: str) -> list[RefWord]:
    """Parse one NXT `<meeting>.<spk>.words.xml` file into timed words.

    Punctuation tokens (punc="true") and non-word events are skipped.
    """
    root = ET.fromstring(xml_bytes)
    out: list[RefWord] = []
    for el in root:
        tag = el.tag.rsplit("}", 1)[-1]
        if tag != "w":  # skip vocalsound, disfmarker, pause, gap, ...
            continue
        if el.get("punc") == "true":
            continue
        text = (el.text or "").strip()
        start, end = el.get("starttime"), el.get("endtime")
        if not text or start is None or end is None:
            continue
        out.append(RefWord(float(start), float(end), speaker, text))
    return out


ABSTRACTIVE_SECTIONS = ("abstract", "actions", "decisions", "problems")


def parse_abstractive_xml(xml_bytes: bytes) -> dict[str, list[str]]:
    """Parse `<meeting>.abssumm.xml`: sentences under abstract, actions, decisions, problems."""
    root = ET.fromstring(xml_bytes)
    out: dict[str, list[str]] = {k: [] for k in ABSTRACTIVE_SECTIONS}
    for section in root:
        name = section.tag.rsplit("}", 1)[-1]
        if name not in out:
            continue
        for sent in section.iter():
            if sent.tag.rsplit("}", 1)[-1] == "sentence" and (sent.text or "").strip():
                out[name].append(" ".join(sent.text.split()))
    return out


def abstractive_summary(root: Path, meeting: str) -> dict[str, list[str]] | None:
    """Gold abstract, actions, decisions and problems; None if the meeting has no summary."""
    with zipfile.ZipFile(root / "ami_public_manual_1.6.2.zip") as z:
        for name in z.namelist():
            if Path(name).name == f"{meeting}.abssumm.xml":
                return parse_abstractive_xml(z.read(name))
    return None


def reference_segments(words: list[RefWord], max_gap_s: float = 1.5) -> list[dict]:
    """Group manual words into speaker turns, the same shape the backend stores."""
    segs: list[dict] = []
    for w in words:
        cur = segs[-1] if segs else None
        if cur and cur["speaker"] == f"SPEAKER_{w.speaker}" and w.start - cur["end"] <= max_gap_s:
            cur["text"] += " " + w.text
            cur["end"] = max(cur["end"], w.end)
        else:
            segs.append(
                {"start": w.start, "end": w.end, "speaker": f"SPEAKER_{w.speaker}", "text": w.text}
            )
    for i, s in enumerate(segs):
        s["idx"] = i
    return segs


def reference_words(root: Path, meeting: str) -> list[RefWord]:
    """All speakers' words for a meeting, in time order."""
    words: list[RefWord] = []
    with zipfile.ZipFile(root / "ami_public_manual_1.6.2.zip") as z:
        for name in z.namelist():
            base = Path(name).name
            if base.startswith(f"{meeting}.") and base.endswith(".words.xml"):
                speaker = base.split(".")[1]
                words.extend(parse_words_xml(z.read(name), speaker))
    words.sort(key=lambda w: (w.start, w.end))
    return words
