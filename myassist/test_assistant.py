from unittest.mock import patch
import httpx
from django.test import SimpleTestCase
from .assistant import DentalRecord, LLMService


def record(**values):
    return DentalRecord(**{key: values.get(key, '') for key in DentalRecord.model_fields})


class SuggestTests(SimpleTestCase):
    def test_bad_input(self):
        self.assertEqual(self.client.post('/suggest/').status_code, 400)

    @patch.object(LLMService, 'generate_structured')
    def test_fields(self, call):
        call.return_value = record(age='چهل و دو', name='علی رضایی', tooth='چهار',
                                   treatment='ترمیم', date='پانزده بهمن')
        text = 'بیمار علی رزایی چهل و دو ساله دندان شماره چهار. ترمیم انجام نشد. جلسه بعدی برای یازده بهمن.'
        result = self.client.post('/suggest/', {'transcript': text}).json()
        self.assertEqual(set(result['suggestions']), {'age', 'tooth'})

    @patch('httpx.Client.post')
    def test_schema(self, post):
        post.return_value.json.return_value = {'message': {'content': record(age='42').model_dump_json()}}
        self.assertEqual(LLMService().generate_structured('42 ساله').age, '42')
        self.assertEqual(post.call_args.kwargs['json']['format'], DentalRecord.model_json_schema())

    @patch.object(LLMService, 'generate_structured')
    def test_fallback(self, call):
        for error, status in [(httpx.ReadTimeout('slow'),504),(httpx.ConnectError('offline'),503),(ValueError(),502)]:
            call.side_effect = error
            self.assertEqual(self.client.post('/suggest/',{'transcript':'نمونه'}).status_code, status)
