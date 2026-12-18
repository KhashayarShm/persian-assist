import os
import re
import unicodedata
import subprocess
import logging
from threading import Lock
from functools import lru_cache
from tempfile import TemporaryDirectory
from pathlib import Path

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from .models import DemoVisit

LABELS = dict(name='نام بیمار', age='سن', tooth='شماره دندان', position='موقعیت',
              complaint='شکایت', diagnosis='تشخیص اعلام‌شده', treatment='اقدام انجام‌شده', date='جلسه بعدی')


def extract(text):
    """Limited demo grammar. Preserve the transcript for human review."""
    s = unicodedata.normalize("NFC", text).replace("ي", "ی").replace("ك", "ک")
    s = re.sub(r'[\u200b\u200c\u200d]', ' ', s)
    s = re.sub(r'[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff\u064b-\u0652]', '', s)
    s = ' '.join(s.split())
    clean = re.sub(r'\s*[,،:؛]\s*', ' ', s)
    clean = re.sub(r'\b[آا] *ذ *ر\b', 'آذر', clean)
    months = 'فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|اذر|دی|بهمن|اسفند'
    day = (r'(?:\d{1,2}|(?:بیست|سی)(?: و (?:یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه))?'
           r'|یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه|ده|یازده|دوازده|سیزده|چهارده|پانزده|شانزده|هفده|هجده|نوزده)')

    def find(pattern, source=clean):
        m = re.search(pattern, source)
        return m[1].strip() if m else ''

    # Only associate dates with an explicit follow-up marker.
    marker = r'(?:جلسه|مراجعه|وقت)(?: |‌)*(?:بعدی|بعد)\b'
    stamp = rf'(?<!\w)({day}(?:م|ام)? *(?:{months}))(?!\w)'
    dates = []
    for clause in re.split(r'[.!؟\n]', clean):
        if not re.search(marker, clause) or re.search(r'لغو|نشد|نیست|منتفی|تغییر', clause):
            continue
        for match in re.finditer(stamp, clause):
            left, right = clause[:match.start()], clause[match.end():]
            if (re.search(marker + r'(?: برای| در| به| تاریخ| روز| بیمار| ایشان| مورخ)* *$', left)
                    or re.match(r'\s*(?:برای )?' + marker, right)):
                dates.append(match[1])
    date = dates[0] if len(dates) == 1 else ''
    number = re.match(r'\d+', date)
    if number and not 1 <= int(number[0]) <= 31:
        date = ''

    # A comma may delimit the name even if the following age is garbled.
    name = find(r'\bبیمار\s+([آ-یئء]+(?: +[آ-یئء]+){1,2}?)(?=\s*(?:[،,.]|با |به |سن |\d|سی |$))', s)
    age = find(r'(?<!\w)(\d{1,3}|سی و پنج) سال')
    complaint = find(r'\bشکایت از (.+?)(?= شماره| موقعیت| فک| مراجعه|[،,.]|$)', s)
    if not complaint:
        complaint = find(r'\bبا شکایت (درد دندان)\b', clean)
    return dict(
        name=name,
        age=age,
        tooth=find(r'(?:دندان (?:موقعیت )?(?:شماره )?|موقعیت شماره )(\d{1,2}|شش|شیش)(?!\d)'),
        position=find(r'(فک (?:پایین|بالا)(?: سمت)? (?:راست|چپ))'),
        complaint=complaint,
        diagnosis=find(r'(پوسیدگی(?: عمیق| سطحی)?) تشخیص داده شد(?!ه|نی)'),
        treatment=find(r'(درمان ریشه|عصب کشی|ترمیم|جرم گیری) انجام شد(?!ه|نی)'),
        date=date,
    )


def date_hint(text):
    """Offer a review-only suggestion for a homophone of آذر."""
    candidate, count = re.subn(r'(?<![^\W\d_])[آا][زضظ]ر\b', 'آذر', text)
    return extract(candidate)['date'] if count == 1 else ''


_inference_lock = Lock()
_cpu_fallback = False
logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def engine():
    from faster_whisper import WhisperModel
    device = 'cpu' if _cpu_fallback else os.getenv('WHISPER_DEVICE', 'cpu')
    return WhisperModel(os.getenv('WHISPER_MODEL', 'small'), device=device,
                        compute_type=os.getenv('WHISPER_COMPUTE', 'float16') if device == 'cuda' else 'int8')


def transcribe(upload):
    with TemporaryDirectory() as tmp:
        wav = Path(tmp) / 'clip.wav'
        subprocess.run(['ffmpeg', '-v', 'error', '-protocol_whitelist', 'pipe',
                        '-i', 'pipe:0', '-t', '60', '-vn', '-ac', '1', '-ar', '16000', str(wav)],
                       input=upload.read(), timeout=20, check=True, stderr=subprocess.PIPE)
        return _run_whisper(wav)


def _run_whisper(wav):
    global _cpu_fallback
    with _inference_lock:
        beam = int(os.getenv('WHISPER_BEAM', '5'))
        try:
            return _decode(wav, beam)
        except RuntimeError as exc:
            message = str(exc).lower()
            if (_cpu_fallback or os.getenv('WHISPER_DEVICE') != 'cuda'
                    or 'cuda' not in message or 'out of memory' not in message):
                raise
        # The exception and its generator frames have left scope.
        engine.cache_clear()
        _cpu_fallback = True
        logger.warning('Whisper CUDA OOM: retrying on CPU int8 until server restart')
        return _decode(wav, 1)


def _decode(wav, beam):
    segments, _ = engine().transcribe(
        str(wav),
        language="fa",
        task="transcribe",
        beam_size=beam,
        temperature=0.0,
        vad_filter=False,
        condition_on_previous_text=False,
        initial_prompt=(
            "گزارش معاینه دندانپزشکی. "
            "نام بیمار، سن، شماره دندان، فک پایین، "
            "فک بالا، سمت راست، سمت چپ، "
            "پوسیدگی عمیق، درمان ریشه، عصب کشی، "
            "ترمیم، جرم گیری، ایمپلنت، "
            "تاریخ مراجعه بعدی."
        )
    )
    return ' '.join(seg.text.strip() for seg in segments).strip()


def home(request):
    return render(request, 'demo.html', {'labels': LABELS})


@require_POST
def draft(request):
    clip = request.FILES.get('audio')
    if not clip or clip.size > 10 * 1024**2:
        return JsonResponse({'error': 'فایل صوتی تا ۱۰ مگابایت انتخاب کنید.'}, status=400)
    try:
        text = transcribe(clip)
    except (
        subprocess.SubprocessError,
        OSError,
        RuntimeError,
        ImportError,
        ValueError
    ) as e:
        import traceback

        traceback.print_exc()

        if isinstance(e, subprocess.CalledProcessError):
            print("FFmpeg Error:", e.stderr.decode(errors="replace"))

        return JsonResponse(
            {"error": "خطا در پردازش صوت؛ ترمینال را بررسی کنید."},
            status=422
        )
    if not text:
        return JsonResponse({'error': 'گفتاری شناسایی نشد.'}, status=422)
    fields = extract(text)
    return JsonResponse({'text': text, 'fields': fields,
                         'date_hint': date_hint(text) if not fields['date'] else ''})


@require_POST
def save(request):
    p = request.POST
    fields = {k: p.get(k, '').strip() for k in LABELS}
    mode = p.get('mode')
    text = p.get('transcript', '').strip()
    try:
        elapsed = int(p.get('elapsed', ''))
    except ValueError:
        elapsed = 0
    if (p.get('confirm') != 'yes' or not fields['name'] or mode not in ('manual', 'voice')
            or not 0 < elapsed <= 86400000 or len(text) > 5000 or (mode == 'voice' and not text)
            or any(len(v) > 200 for v in fields.values())):
        return JsonResponse({'error': 'نام، زمان و تأیید رکورد را بررسی کنید.'}, status=400)
    edits = sum(fields[k] != v for k, v in extract(text).items()) if mode == 'voice' else 0
    row = DemoVisit.objects.create(fields=fields, transcript=text, mode=mode,
                                   elapsed_ms=elapsed, edits=edits)
    return JsonResponse({'id': row.pk, 'edits': edits})

