from django.test import SimpleTestCase
from .demo import extract


class PersianTranscriptTests(SimpleTestCase):
    def test_two_voice_samples(self):
        for intro, age, tooth in [
            ('محمد احمدی 35 ساله', '35', 'درد دندان شماره شش'),
            ('محمد احمدی، سی و پنج ساله،', 'سی و پنج', 'درد دندان، موقعیت شماره شش'),
        ]:
            text = (f'بیمار {intro} با شکایت از {tooth} فک پایین، سمت راست مراجعه کرد. '
                    'پوسیدگی عمیق تشخیص داده شد. درمان ریشه انجام شد و جلسه بعدی برای 25 آذر تعیین شد.')
            self.assertEqual(extract(text), dict(name='محمد احمدی', age=age, tooth='شش',
                position='فک پایین سمت راست', complaint='درد دندان', diagnosis='پوسیدگی عمیق',
                treatment='درمان ریشه', date='25 آذر'))

    def test_spacing(self):
        self.assertEqual(extract('جلسه بعدی برای ۲۵ آذر')['date'], '۲۵ آذر')
        self.assertEqual(extract('جلسه بعدی برای\u200f ۲۵\u00a0آذر')['date'], '۲۵ آذر')
        self.assertEqual(extract('فك بالا،سمت چپ')['position'], 'فک بالا سمت چپ')

    def test_missing(self):
        self.assertEqual(extract('فک پایین')['position'], '')
        self.assertEqual(extract('متولد ۲۵ آذر')['date'], '')
        self.assertEqual(extract('جلسه بعدی برای ۴۵ آذر')['date'], '')

    def test_reordered_and_uncertain(self):
        record = extract('با شکایت از درد دندان، شماره شش، فک پایین، سمت راست مراجعه کرد. بیمار محمد احمدی، سیاه پنج ساله، پوسیدگی عمیق تشخیص داده شد. درمان ریشه انجام شد. بیست و پنج آزاد جلسه بعدی برای ایشان تعیین شد.')
        self.assertEqual(record['name'], 'محمد احمدی')
        self.assertEqual(record['age'], '')
        self.assertEqual(record['date'], '')

    def test_spoken_date(self):
        for text in ['جلسه بعدی برای بیست و پنج آذر تعیین شد.', 'بیست و پنج آذر جلسه بعدی برای ایشان تعیین شد.']:
            self.assertEqual(extract(text)['date'], 'بیست و پنج آذر')
        self.assertFalse(extract('جلسه بعدی برای ۲۵ آذر لغو شد')['date'])

    def test_short_complaint(self):
        self.assertEqual(extract('با شکایت درد دندان شماره شش')['complaint'], 'درد دندان')

    def test_homophones(self):
        from .demo import date_hint
        text = 'جلسه بعدی برای بیست و پنج آزر تعیین شد.'
        self.assertFalse(extract(text)['date'])
        self.assertEqual(date_hint(text), 'بیست و پنج آذر')
        self.assertFalse(date_hint('جلسه بعدی برای ۲۵ آزاد تعیین شد.'))
        self.assertEqual(extract('جلسه بعدی برای ۲۵ آ‌ذر')['date'], '۲۵ آذر')
