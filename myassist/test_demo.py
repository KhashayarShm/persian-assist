from unittest.mock import patch

from django.test import TestCase

from .demo import extract
from .models import DemoVisit

TEXT = 'بیمار محمد احمدی، ۳۵ ساله، با شکایت از درد دندان شماره شش فک پایین سمت راست مراجعه کرد. پوسیدگی عمیق تشخیص داده شد. درمان ریشه انجام شد و جلسه بعدی برای بیست و پنجم آذر تعیین شد.'


class DemoTests(TestCase):
    def test_extract(self):
        self.assertEqual(list(extract(TEXT).values()), [
            'محمد احمدی', '۳۵', 'شش', 'فک پایین سمت راست', 'درد دندان',
            'پوسیدگی عمیق', 'درمان ریشه', 'بیست و پنجم آذر'])

    def test_negative(self):
        self.assertFalse(extract('درمان ریشه انجام نشد')['treatment'])

    def test_page(self):
        self.assertContains(self.client.get('/'), 'شروع ضبط')

    def test_missing(self):
        self.assertEqual(self.client.post('/draft/').status_code, 400)

    @patch('myassist.demo.transcribe', return_value=TEXT)
    def test_review(self, mock):
        from django.core.files.uploadedfile import SimpleUploadedFile
        data = self.client.post('/draft/', {'audio': SimpleUploadedFile('a.wav', b'fake')}).json()
        payload = dict(data['fields'], mode='voice', elapsed=5678, transcript=data['text'])
        self.assertEqual(self.client.post('/save/', payload).status_code, 400)
        self.assertFalse(DemoVisit.objects.exists())
        payload.update(confirm='yes', age='۳۶')
        self.assertEqual(self.client.post('/save/', payload).json()['edits'], 1)
        self.assertEqual(DemoVisit.objects.get().fields['age'], '۳۶')

    def test_manual(self):
        self.client.post('/save/',dict(mode='manual', name='نمونه', elapsed=1200, confirm='yes'))
        self.assertEqual(DemoVisit.objects.get().mode, 'manual')
