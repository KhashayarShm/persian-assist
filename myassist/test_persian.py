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
