import os
import re
import unicodedata
import subprocess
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
    months = 'فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|اذر|دی|بهمن|اسفند'
    day = (r'(?:\d{1,2}|(?:بیست|سی)(?: و (?:یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه))?'
           r'|یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه|ده|یازده|دوازده|سیزده|چهارده|پانزده|شانزده|هفده|هجده|نوزده)')

    def find(pattern, source=clean):
        m = re.search(pattern, source)
        return m[1].strip() if m else ''

    date = find(r'(?:جلسه|مراجعه|وقت) (?:بعدی|بعد)(?: برای| در| به| تاریخ)* '
                rf'({day}(?:م|ام)? *(?:{months}))\b')
    if date and re.match(r'\d', date) and not 1 <= int(re.match(r'\d+', date)[0]) <= 31:
        date = ''
    return dict(
        name=find(r'بیمار\s+([آ-یئء]+(?: +[آ-یئء]+){1,2}?)(?=[،,. ]*(?:با |به |سن |[۰-۹0-9]|سی |$))', s),
        age=find(r'(\d{1,3}|سی و پنج) سال'),
        tooth=find(r'(?:دندان (?:موقعیت )?(?:شماره )?|موقعیت شماره )(\d{1,2}|شش|شیش)(?!\d)'),
        position=find(r'(فک (?:پایین|بالا)(?: سمت)? (?:راست|چپ))'),
        complaint=find(r'شکایت از (.+?)(?= شماره| موقعیت| فک| مراجعه|[،,.]|$)', s),
        diagnosis=find(r'(پوسیدگی(?: عمیق| سطحی)?) تشخیص داده شد(?!ه|نی)'),
        treatment=find(r'(درمان ریشه|عصب کشی|ترمیم|جرم گیری) انجام شد(?!ه|نی)'),
        date=date,
    )


@lru_cache(maxsize=1)
def engine():
    from faster_whisper import WhisperModel
    device = os.getenv('WHISPER_DEVICE', 'cpu')
    return WhisperModel(os.getenv('WHISPER_MODEL', 'small'), device=device,
                        compute_type='float16' if device == 'cuda' else 'int8')


def transcribe(upload):
    with TemporaryDirectory() as tmp:
        wav = Path(tmp) / 'clip.wav'
        subprocess.run(['ffmpeg', '-v', 'error', '-protocol_whitelist', 'pipe',
                        '-i', 'pipe:0', '-t', '60', '-vn', '-ac', '1', '-ar', '16000', str(wav)],
                       input=upload.read(), timeout=20, check=True, stderr=subprocess.PIPE)
        segments, _ = engine().transcribe(str(wav), language='fa', vad_filter=True)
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
    except (subprocess.SubprocessError, OSError, RuntimeError, ImportError, ValueError):
        return JsonResponse({'error': 'پردازش ناموفق بود. فایل، FFmpeg و بارگیری مدل را بررسی کنید.'}, status=422)
    if not text:
        return JsonResponse({'error': 'گفتاری شناسایی نشد.'}, status=422)
    return JsonResponse({'text': text, 'fields': extract(text)})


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
